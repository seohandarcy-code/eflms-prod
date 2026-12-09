"""EF1(변압기) 설비유형 계산기.

`ref_data/schema_eflms.py`의 INPUT_COLUMNS/CALCULATED_COLUMNS 로직을 그대로 이식했다.
다른 설비유형(EF2~)은 이 파일과 같은 패턴으로 별도 모듈을 추가하고 registry.py에 등록한다
(app/equipment_types/base.py의 EquipmentTypeModule 인터페이스).

원본과 다른 점:
- **Furan 연평균 = 합계 ÷ 진단 시점 사용년수(2026-11-19, 사용자 결정)**: 원본은 오늘까지의 운전년수로 나눠 측정값이
  그대로여도 해가 갈수록 판정이 좋아졌다(5개년 예측에서 POF 상승, 설치 18일 이내는 0으로 나눔). 이제 (Furan 진단일 -
  가동년월)로 나눠 기준일과 무관하다. 진단일 ≤ 가동년월이면 평가 불가(감점 0, 임포트 경고). 새 계산 칸 furan_diag_year.
- **변압기 로직 개정(2026-12-07, 사용자 수정본 → ref_data_revised/schema_eflms.py)**: DGA 감점을 POF 합계에 더한다
  (원본은 합산 줄이 주석 처리돼 감점 사유에만 보였다). 절연내력은 평균값을 직접 입력(측정값 6개·계산 칸 평균 삭제),
  진단일 3개(절연내력·산가도·수분시험)와 절연유(oil_type — 2026-12-08부터 DGA 판정 기준을 고름) 추가, DGA O₂·N₂·변동 삭제(IGNORED_COLUMNS),
  보호요소 3개 이상 0 / 2개 −2 / 2개 미만 −4.
- **감점 소수 계산(2026-11-19, 사용자 결정)**: 원본이 감점을 정수로 만들던 floor()/round()/int()를 빼고 소수 그대로
  계산한다(경과연수 감점 = -운전년수 등). 감점 항목은 na.evaluate()가 float·소수 첫째 자리로 통일한다(rounding.py).

공개 인터페이스:
- generate_input_row() -> dict      : mock 입력 1건 생성 (시드용)
- calculate(input_row, as_of=None) -> dict : 입력 dict 하나로 전체 계산 컬럼을 산출(as_of=계산 기준일, 기본 오늘)
- ingest_domain(row, equipment_id, session) : EF1 전용 테이블 upsert (Stage 8-2에 ingest.py에서 이동)
- load_inputs / last_diag_dates / load_detail / BREAKDOWN : 조회용 (Stage 8-4)
"""
import itertools
import random
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    DesignAttribute,
    DgaReading,
    DielectricTest,
    Equipment,
    FuranReading,
    LoadCondition,
    OilTest,
    PeriodicInspection,
    TransformerScoreDetail,
    TransformerSpec,
)
from app.equipment_types import formula_docs as fd
from app.equipment_types.na import evaluate
from app.equipment_types.rounding import round1
from app.schemas.ef1 import (
    DesignAttributeOut,
    DgaReadingOut,
    DielectricTestOut,
    Ef1Detail,
    FuranReadingOut,
    LoadConditionOut,
    OilTestOut,
    PeriodicInspectionOut,
    TransformerScoreDetailOut,
    TransformerSpecOut,
)

EF_CODE = "EF1"
EF_NAME = "변압기"
# 입력 행의 이 컬럼이 공통 equipment.equipment_name으로 들어간다(사내 입력파일 헤더는 그대로).
NAME_FIELD = "transformer_name"
# 유형 단위 리셋 시 지울 EF1 전용 테이블(모두 equipment_id FK).
DOMAIN_TABLES = [
    TransformerScoreDetail,
    TransformerSpec,
    DgaReading,
    FuranReading,
    DielectricTest,
    OilTest,
    LoadCondition,
    PeriodicInspection,
    DesignAttribute,
]
# 계산 결과 테이블 — 점수 기준일(today)을 여기서 읽는다(Stage 21-1, 요약 API의 점수 기준일)
SCORE_DETAIL_MODEL = TransformerScoreDetail

# ------------------------------------------------------------------
# 1. INPUT COLUMNS
# ------------------------------------------------------------------
_tr_name_counters = {"TR": itertools.count(1), "BANK": itertools.count(1)}


def _gen_transformer_name():
    prefix = random.choice(["TR", "BANK"])
    return f"{prefix}{next(_tr_name_counters[prefix])}"


def _gen_applied(applied_ratio=0.8):
    """설계기준 적용/미적용 목업 값. 현실적으로 대부분 적용된 상태를 기본으로 한다(적용 80% : 미적용 20%)."""
    return random.choices(["적용", "미적용"], weights=[applied_ratio, 1 - applied_ratio])[0]


def _gen_redundancy():
    """예비화 등급. N+N(완전이중화) 50% / N+1(부분이중화) 30% / N+0(미이중화) 20%."""
    return random.choices(["N+N", "N+1", "N+0"], weights=[0.5, 0.3, 0.2])[0]


# label: 각 항목이 무엇인지 설명하는 한글 부연 라벨(문서/화면 표시용 메타데이터).
# 사내 입력파일은 영문 헤더로만 오므로 컬럼 매칭에는 쓰이지 않는다 — 매칭은 항상 name
# 기준(app/services/import_service.py 참고). ref_data/schema_eflms.py의 라벨을 그대로
# 이식하되, 그쪽에 있던 중복/오기 3건(coil_max_temp가 "부하율"과 중복, furan_diag_time이
# dga_diag_time과 "진단일" 중복, furan_2FOL이 "dga_2fol"로 오기)은 여기서 바로잡았다.
INPUT_COLUMNS = [
    {"name": "factory_code", "label": "사업장명", "dtype": "str", "generator": lambda: random.choice(["H1", "H2", "K1", "P1"])},
    {"name": "EF_code", "label": "전기설비코드", "dtype": "str", "generator": lambda: EF_CODE},
    {"name": "transformer_name", "label": "변압기명", "dtype": "str", "generator": _gen_transformer_name},
    {"name": "voltage", "label": "전압", "dtype": "int", "generator": lambda: random.choice([22900, 154000])},
    {"name": "ONAN_val", "label": "자냉식용량", "dtype": "int", "generator": lambda: random.choice([25, 30, 35, 80])},
    {"name": "ONAF_val", "label": "풍냉식용량", "dtype": "float", "generator": lambda: random.choice([30, 37.5, 43.75, 100])},
    # 절연유 종류(2026-12-07) — 지금은 저장·표시만 하고 계산에는 쓰지 않는다
    {"name": "oil_type", "label": "절연유", "dtype": "str", "generator": lambda: random.choice(["광유", "식물유"])},
    {
        "name": "operation_start_time",
        "label": "가동년월",
        "dtype": "date",
        "generator": lambda: date(2015, 1, 1) + timedelta(days=random.randint(0, 3650)),
    },
    {"name": "dga_diag_time", "label": "DGA진단일", "dtype": "date", "generator": lambda: date(2020, 6, 1)},
    # 목업 가스 값(2026-12-08): TCG 판정이 생겨 원본 목업 범위(C₂H₆ 288·394 등)로는 대부분 TCG 200 이상이라 낮췄다 —
    # 대부분 TCG 100 미만(정상 쪽). 원본 생성기는 ref_data_revised/schema_eflms.py 그대로.
    {"name": "dga_h2", "label": "dga_h2", "dtype": "int", "generator": lambda: random.randint(0, 40)},
    {"name": "dga_c2h2", "label": "dga_c2h2", "dtype": "float", "generator": lambda: random.choice([0])},
    {"name": "dga_c2h4", "label": "dga_c2h4", "dtype": "int", "generator": lambda: random.randint(0, 30)},
    {"name": "dga_c2h6", "label": "dga_c2h6", "dtype": "int", "generator": lambda: random.randint(0, 30)},
    {"name": "dga_ch4", "label": "dga_ch4", "dtype": "int", "generator": lambda: random.randint(0, 30)},
    {"name": "dga_c3h8", "label": "dga_c3h8", "dtype": "int", "generator": lambda: random.randint(0, 20)},
    {"name": "dga_co", "label": "dga_co", "dtype": "int", "generator": lambda: random.randint(50, 650)},
    {"name": "dga_co2", "label": "dga_co2", "dtype": "int", "generator": lambda: random.randint(500, 3000)},
    {"name": "load_percent", "label": "부하율", "dtype": "float", "generator": lambda: random.randint(0, 1000) / 10},
    {"name": "coil_max_temp", "label": "권선최고온도", "dtype": "int", "generator": lambda: random.randint(40, 60)},
    # 절연내력·산가도·수분시험 진단일(2026-12-07) — 목업은 Furan처럼 가동년월과 오늘 사이(generate_input_row)
    {"name": "dielec_str_te_time", "label": "절연내력시험진단일", "dtype": "date", "generator": None},
    {"name": "dielec_str_te_avg", "label": "절연내력시험_평균값", "dtype": "float", "generator": lambda: random.randint(500, 1500) / 10},
    {"name": "acid_measure_time", "label": "산가도시험진단일", "dtype": "date", "generator": None},
    {"name": "acid_measure_val", "label": "산가도시험측정값", "dtype": "float", "generator": lambda: random.choice([0.02, 0.03])},
    {"name": "moisture_diag_time", "label": "수분시험진단일", "dtype": "date", "generator": None},
    {"name": "moisture_rslt", "label": "수분시험결과", "dtype": "float", "generator": lambda: random.randint(150, 350) / 10},
    # 목업 진단일은 가동년월과 오늘 사이(2026-11-19 — 원본 목업은 2020-06-01 고정이라 가동일보다 빠른 진단일이 생겼다)
    {"name": "furan_diag_time", "label": "Furan진단일", "dtype": "date", "generator": None},
    {"name": "furan_5H2F", "label": "furan_5h2f", "dtype": "int", "generator": lambda: random.choice([0])},
    {"name": "furan_2FOL", "label": "furan_2fol", "dtype": "float", "generator": lambda: random.choice([0])},
    {"name": "furan_2FAL", "label": "furan_2FAL", "dtype": "int", "generator": lambda: random.randint(0, 20)},
    {"name": "furan_2ACF", "label": "furan_2acf", "dtype": "int", "generator": lambda: random.choice([0])},
    {"name": "furan_5M2F", "label": "furan_5m2f", "dtype": "int", "generator": lambda: random.choice([0])},
    {"name": "part_discharge_diag", "label": "부분방전_진단결과", "dtype": "str", "generator": lambda: random.choice(["양호", "이상"])},
    {"name": "oltc_96T_diag", "label": "96T_동작유무", "dtype": "str", "generator": lambda: random.choice(["정상", "이상"])},
    {"name": "oltc_rslt", "label": "탭절환회수", "dtype": "int", "generator": lambda: random.choice([0, 6000, 9000, 13000, 18000])},
    {"name": "oltc_type", "label": "탭절환회수타입", "dtype": "str", "generator": lambda: random.choice(["Vaccum", "Oil"])},
    {"name": "thermal_img_temp", "label": "발열변색여부", "dtype": "str", "generator": lambda: random.choice(["정상", "이상"])},
    {"name": "noise_diag", "label": "이상소음발생여부", "dtype": "str", "generator": lambda: random.choice(["정상", "이상"])},
    {"name": "fire_vul_type", "label": "화재취약성타입", "dtype": "str", "generator": lambda: random.choice(["유입", "몰드"])},
    {"name": "fire_spread_loc", "label": "화재확산장소", "dtype": "str", "generator": lambda: random.choice(["옥내", "옥외"])},
    {"name": "emerge_response_1s", "label": "비상대응시간", "dtype": "str", "generator": lambda: random.choice(["가능", "불가"])},
    {"name": "redundancy", "label": "예비화", "dtype": "str", "generator": _gen_redundancy},
    {"name": "ato", "label": "계통자동전환", "dtype": "str", "generator": _gen_applied},
    {"name": "online_og_chk", "label": "온라인_유중가스", "dtype": "str", "generator": _gen_applied},
    {"name": "offline_safety_chk", "label": "안전공사_정밀점검", "dtype": "str", "generator": _gen_applied},
    {"name": "sec_num", "label": "보호요소수량", "dtype": "int", "generator": lambda: random.choice([4])},
    {"name": "alarm_num", "label": "알람요소수량", "dtype": "int", "generator": lambda: random.choice([5])},
    {"name": "insul_1st_lvup", "label": "절연1단계상승", "dtype": "str", "generator": _gen_applied},
    {"name": "high_insul_adt", "label": "고밀도절연지", "dtype": "str", "generator": _gen_applied},
    {"name": "double_insul", "label": "이중절연", "dtype": "str", "generator": _gen_applied},
    {"name": "55k_install", "label": "온도상승한도", "dtype": "str", "generator": _gen_applied},
    {"name": "sfra_test", "label": "sfra_시험", "dtype": "str", "generator": _gen_applied},
    {"name": "rip_install", "label": "부싱", "dtype": "str", "generator": _gen_applied},
    {"name": "vacuum_set", "label": "OLTC", "dtype": "str", "generator": _gen_applied},
]


def generate_input_row() -> dict:
    row = {col["name"]: col["generator"]() for col in INPUT_COLUMNS if col["generator"] is not None}
    start = row["operation_start_time"]
    for name in ("furan_diag_time", "dielec_str_te_time", "acid_measure_time", "moisture_diag_time"):
        row[name] = start + timedelta(days=random.randint(30, max(30, (date.today() - start).days)))
    return row


# 원본(이전 양식)에 있었지만 2026-12-07 개정으로 뺀 입력 — 옛 양식 파일이 와도 저장하지 않고 건너뛴다(결과에 "사용 안 하는 컬럼")
IGNORED_COLUMNS = (
    "dga_o2", "dga_n2", "dga_fluc",
    "dielec_str_te_1", "dielec_str_te_2", "dielec_str_te_3", "dielec_str_te_4", "dielec_str_te_5", "dielec_str_te_6",
)


# ------------------------------------------------------------------
# 2. CALCULATED COLUMNS (ref_data/schema_eflms.py 그대로)
# ------------------------------------------------------------------
def dga_tcg_cal(row):
    return row["dga_h2"] + row["dga_c2h2"] + row["dga_c2h4"] + row["dga_c2h6"] + row["dga_ch4"] + row["dga_c3h8"]


DGA_GASES = ("dga_h2", "dga_c2h2", "dga_c2h4", "dga_c2h6", "dga_ch4", "dga_c3h8", "dga_co", "dga_co2")
# 가스별 판정 기준 — 절연유별(2026-12-08 사용자 수정, ref_data_revised/schema_eflms.py 그대로). (가스, 기준, 등급):
# 위에서부터 보고 처음 기준을 "초과"하는 줄의 등급(원본 순서 그대로 — 가장 나쁜 등급이 아님). 줄이 없는 가스는 판정 안 함.
DGA_LIMITS = {
    "광유": (
        ("dga_h2", 800, "이상"), ("dga_h2", 400, "추적관리2"), ("dga_h2", 200, "추적관리1"),
        ("dga_c2h2", 1, "이상"),
        ("dga_c2h4", 500, "이상"), ("dga_c2h4", 200, "추적관리2"), ("dga_c2h4", 100, "추적관리1"),
        ("dga_c2h6", 750, "이상"), ("dga_c2h6", 350, "추적관리2"), ("dga_c2h6", 200, "추적관리1"),
        ("dga_ch4", 750, "이상"), ("dga_ch4", 250, "추적관리2"), ("dga_ch4", 150, "추적관리1"),
        ("dga_c3h8", 750, "이상"), ("dga_c3h8", 250, "추적관리2"), ("dga_c3h8", 150, "추적관리1"),
        ("dga_co", 1200, "추적관리2"), ("dga_co", 800, "추적관리1"),
        ("dga_co2", 7000, "추적관리2"), ("dga_co2", 5000, "추적관리1"),
    ),
    "식물유": (
        ("dga_h2", 800, "이상"), ("dga_h2", 400, "추적관리2"), ("dga_h2", 200, "추적관리1"),
        ("dga_c2h2", 1, "이상"),
        ("dga_c2h4", 250, "이상"), ("dga_c2h4", 100, "추적관리2"), ("dga_c2h4", 50, "추적관리1"),
        ("dga_c2h6", 750, "이상"), ("dga_c2h6", 400, "추적관리1"),
        ("dga_ch4", 375, "이상"), ("dga_ch4", 125, "추적관리2"), ("dga_ch4", 75, "추적관리1"),
        ("dga_c3h8", 375, "이상"), ("dga_c3h8", 125, "추적관리2"), ("dga_c3h8", 75, "추적관리1"),
        ("dga_co", 800, "추적관리1"),  # CO₂ 기준 없음
    ),
}
DGA_DEFAULT_OIL = "광유"  # 절연유가 N/A·모르는 값이면 이 기준
# CO₂/CO 비 — 이 값 "미만"이면 추적관리1, None이면 비율 판정 안 함
DGA_CO2_CO_RATIO = {"광유": 3, "식물유": None}
# TCG(dga_tcg) 보정 — 절연유 상관없이, 기준 "이상"(≥)
DGA_TCG_WATCH1 = 100  # 정상 → 추적관리1
DGA_TCG_WATCH2 = 200  # 정상 → 추적관리2 / 추적관리1·2 → 이상


def dga_oil(row) -> str:
    oil = row.get("oil_type")
    return oil if oil in DGA_LIMITS else DGA_DEFAULT_OIL


def dga_gas_grade(row):
    """가스별 기준 + CO₂/CO 비로 낸 판정(TCG 보정 전). 빈(N/A) 가스는 기준을 넘지 않은 것으로 보고 있는 가스로 판정하고
    (2026-12-08 사용자 결정 — 하나만 비어도 판정 전체가 멈추던 것), CO₂/CO 비는 둘 다 있고 CO > 0일 때만 본다.
    8종이 모두 비면 판정 없음(None). row.get은 N/A 규칙(na.py)의 '읽으면 멈춤'을 거치지 않고 null을 돌려준다."""
    gas = {k: row.get(k) for k in DGA_GASES}
    if all(v is None for v in gas.values()):
        return None
    oil = dga_oil(row)
    for name, limit, grade in DGA_LIMITS[oil]:
        if gas[name] is not None and gas[name] > limit:
            return grade
    ratio = DGA_CO2_CO_RATIO[oil]
    co, co2 = gas["dga_co"], gas["dga_co2"]
    if ratio is not None and co is not None and co2 is not None and co > 0 and co2 / co < ratio:
        return '추적관리1'
    return '정상'


def dga_diag_cal(row):
    """가스 판정 + TCG 보정(2026-12-08 사용자 수정): 정상이면 TCG 100 이상 추적관리1·200 이상 추적관리2,
    추적관리1·2면 TCG 200 이상 이상. TCG가 N/A(6종 중 하나라도 빔)면 보정 없이 가스 판정만."""
    grade = dga_gas_grade(row)
    tcg = row.get("dga_tcg")
    if grade is None or tcg is None:
        return grade
    if grade == '정상':
        if tcg >= DGA_TCG_WATCH2: return '추적관리2'
        if tcg >= DGA_TCG_WATCH1: return '추적관리1'
        return '정상'
    if grade in ('추적관리1', '추적관리2') and tcg >= DGA_TCG_WATCH2:
        return '이상'
    return grade


def dga_minus_cal(row):
    s = row["dga_diag"]
    if s == '정상': return 0
    if s == '추적관리1': return -12
    if s == '추적관리2': return -24
    return -36


def load_minus_cal(row):
    s = row["load_percent"]
    if s >= 81: return -20
    if s >= 71: return -15
    if s >= 61: return -10
    if s >= 51: return -5
    return 0


def temp_minus_cal(row):
    s = row["coil_max_temp"]
    if s > 90: return -36
    if s > 80: return -24
    if s > 70: return -12
    return 0


def dielec_str_te_diag_cal(row):
    return "적합" if row["dielec_str_te_avg"] >= 20 else "부적합"


def dielec_str_te_minus_cal(row):
    return 0 if row["dielec_str_te_diag"] == '적합' else -8


def acid_measure_desc_cal(row):
    s = row["acid_measure_val"]
    if s >= 0.4: return "부적합"
    if s >= 0.2: return "요주의"
    return "적합"


def acid_measure_minus_cal(row):
    s = row["acid_measure_desc"]
    if s == '적합': return 0
    if s == '요주의': return -4
    return -8


def moisture_desc_cal(row):
    s = row["moisture_rslt"]
    if s > 50: return "이상"
    if s >= 40: return "요주의"
    return "정상"


def moisture_minus_cal(row):
    s = row["moisture_desc"]
    if s == '정상': return 0
    if s == '요주의': return -4
    return -8


def furan_total_cal(row):
    return row["furan_5H2F"] + row["furan_2FOL"] + row["furan_2FAL"] + row["furan_2ACF"] + row["furan_5M2F"]


def _furan_diag_days(row) -> int:
    """Furan 진단일까지의 사용일수 — 가동년월부터 진단일까지(2026-11-19 사용자 결정, 원본은 오늘까지의 운전년수)."""
    return (row["furan_diag_time"] - row["operation_start_time"]).days


def furan_diag_year_cal(row):
    """Furan 진단 시점 사용년수(표시용, 소수 첫째 자리). 진단일이 가동년월보다 늦지 않으면 평가 불가(null)."""
    days = _furan_diag_days(row)
    return round1(days / 365) if days > 0 else None


def furan_total_per_year_cal(row):
    # 합계 ÷ 진단 시점 사용년수(반올림 전 값) — 기준일과 무관하므로 5개년 예측·매일 갱신에도 바뀌지 않는다.
    # 진단일 ≤ 가동년월이면 평가 불가(null) → 판정 null → 감점 0(na.evaluate)
    days = _furan_diag_days(row)
    if days <= 0:
        return None
    return row["furan_total"] / (days / 365)


def import_warnings(numbered_rows: list[tuple[int, dict]]) -> list[str]:
    """임포트 경고(선택 훅, import_service가 부른다) — Furan진단일이 가동년월 이전이거나 같아 Furan을 평가하지 않은 행."""
    bad = [i for i, row in numbered_rows
           if row.get("furan_diag_time") is not None and row.get("furan_total") is not None and row.get("furan_diag_year") is None]
    if not bad:
        return []
    shown = ", ".join(map(str, bad[:10])) + (f" 외 {len(bad) - 10}건" if len(bad) > 10 else "")
    return [f"Furan진단일이 가동년월 이전이거나 같은 행 {len(bad)}건({shown}행) — Furan 평가 안 함(감점 0). 진단일을 확인해 주세요."]


def furan_desc_cal(row):
    return "이상" if row["furan_total_per_year"] > 5 else "정상"


def furan_minus_cal(row):
    return 0 if row["furan_desc"] == '정상' else -24


def part_discharge_minus_cal(row):
    return 0 if row["part_discharge_diag"] == '양호' else -20


def oltc_96T_minus_cal(row):
    return 0 if row["oltc_96T_diag"] == '정상' else -12


def oltc_diag_cal(row):
    if row["oltc_type"] == 'Oil' and row["oltc_rslt"] >= 50000: return '이상'
    if row["oltc_type"] == 'Vacuum' and row["oltc_rslt"] >= 300000: return '이상'
    return '정상'


def oltc_minus_cal(row):
    return 0 if row["oltc_diag"] == '정상' else -12


def thermal_img_minus_cal(row):
    return 0 if row["thermal_img_temp"] == '정상' else -8


def noise_minus_cal(row):
    return 0 if row["noise_diag"] == '정상' else -2


def pof_minus_cal(row):
    # DGA 감점 합산(2026-12-07 변압기 로직 개정 — 원본은 dga_minus를 빼고 더했다)
    return (
        row["age_minus"] + row["dga_minus"] + row["load_minus"] + row["temp_minus"]
        + row["dielec_str_te_minus"] + row["acid_measure_minus"] + row["moisture_minus"]
        + row["furan_minus"] + row["part_discharge_minus"] + row["oltc_96T_minus"]
        + row["oltc_minus"] + row["thermal_img_minus"] + row["noise_minus"]
    )


def first_voltage_minus_cal(row):
    s = row["1st_voltage"]
    if s > 154000: return -24
    if s > 22900: return -18
    if s > 6600: return -12
    if s > 440: return -6
    return 0


def productivity_minus_cal(row):
    s = row["capa_times_load"]
    if s > 100: return -36
    if s > 50: return -30
    if s > 20: return -24
    if s > 10: return -18
    if s > 5: return -12
    if s > 1: return -6
    return 0


def fire_minus_cal(row):
    return -8 if row["fire_vul_type"] == '유입' else 0


def fire_spread_minus_cal(row):
    s = row["fire_spread_loc"]
    if s == '옥외': return -12
    if s == '미분리': return -8
    if s == '미설치': return -4
    return 0


def emerge_response_minus_cal(row):
    return -6 if row["emerge_response_1s"] == '불가' else 0


def rep_cost_cal(row):
    s = row["1st_voltage"]
    if s > 154000: return 30
    if s > 22900: return 20
    if s > 11000: return 8
    if s > 6600: return 1.5
    return 1


def rep_cost_minus_cal(row):
    s = row["rep_cost"]
    if s > 50: return -8
    if s > 20: return -6
    if s > 10: return -4
    if s > 5: return -2
    return 0


def rep_time_cal(row):
    s = row["1st_voltage"]
    if s > 154000: return 10
    if s > 22900: return 8
    if s > 11000: return 6
    if s > 6600: return 3
    return 3


def rep_time_minus_cal(row):
    s = row["rep_cost"]
    if s > 12: return -8
    if s > 6: return -6
    if s > 3: return -4
    if s > 1: return -2
    return 0


def cof_minus_cal(row):
    return (
        row["1st_voltage_minus"] + row["productivity_minus"] + row["fire_minus"]
        + row["fire_spread_minus"] + row["emerge_response_minus"] + row["rep_cost_minus"]
        + row["rep_time_minus"]
    )


def redundancy_minus_cal(row):
    s = row["redundancy"]
    if s == 'N+N': return 0
    if s == 'N+1': return -18
    return -36


def ato_minus_cal(row):
    return -36 if row["ato"] == '미적용' else 0


def online_og_minus_cal(row):
    return -30 if row["online_og_chk"] == '미적용' else 0


def offline_safety_minus_cal(row):
    return -25 if row["offline_safety_chk"] == '미적용' else 0


def sec_minus_cal(row):
    s = row["sec_num"]
    if s >= 3: return 0  # 2026-12-07 개정: 3개 이상 0 / 2개 −2 / 2개 미만 −4(이전 4·3)
    if s >= 2: return -2
    return -4


def alarm_minus_cal(row):
    s = row["alarm_num"]
    if s >= 5: return 0
    if s >= 4: return -1
    if s >= 3: return -2
    return -3


def winding_minus_cal(row):
    return -16 if row["insul_1st_lvup"] == '미적용' else 0


def prod_life_minus_cal(row):
    return -6 if row["high_insul_adt"] == '미적용' else 0


def connect_part_minus_cal(row):
    return -2 if row["double_insul"] == '미적용' else 0


def temp_inc_limit_minus_cal(row):
    return -9 if row["55k_install"] == '미적용' else 0


def test_reliability_minus_cal(row):
    return -8 if row["sfra_test"] == '미적용' else 0


def bushing_minus_cal(row):
    return -8 if row["rip_install"] == '미적용' else 0


def oltc2_minus_cal(row):
    return -8 if row["vacuum_set"] == '미적용' else 0


def dof_minus_cal(row):
    return (
        row["redundancy_minus"] + row["ato_minus"] + row["online_og_minus"]
        + row["offline_safety_minus"] + row["sec_minus"] + row["alarm_minus"]
        + row["winding_minus"] + row["prod_life_minus"] + row["connect_part_minus"]
        + row["temp_inc_limit_minus"] + row["test_reliability_minus"] + row["bushing_minus"]
        + row["oltc2_minus"]
    )


CALCULATED_COLUMNS = [
    # 계산 기준일은 calculate(as_of=)로 받는다(기본 오늘) — Stage 8-4, N년 뒤 점수 예측용. 결과는 이전과 같다.
    {"name": "today", "formula": lambda row: row["_as_of"]},
    {"name": "operation_year", "formula": lambda row: round1((row["today"] - row["operation_start_time"]).days / 365)},
    {"name": "age_minus", "formula": lambda row: -row["operation_year"]},
    {"name": "dga_tcg", "formula": dga_tcg_cal},
    {"name": "dga_diag", "formula": dga_diag_cal},
    {"name": "dga_minus", "formula": dga_minus_cal},
    {"name": "load_minus", "formula": load_minus_cal},
    {"name": "temp_minus", "formula": temp_minus_cal},
    {"name": "dielec_str_te_diag", "formula": dielec_str_te_diag_cal},
    {"name": "dielec_str_te_minus", "formula": dielec_str_te_minus_cal},
    {"name": "acid_measure_desc", "formula": acid_measure_desc_cal},
    {"name": "acid_measure_minus", "formula": acid_measure_minus_cal},
    {"name": "moisture_desc", "formula": moisture_desc_cal},
    {"name": "moisture_minus", "formula": moisture_minus_cal},
    {"name": "furan_total", "formula": furan_total_cal},
    {"name": "furan_diag_year", "formula": furan_diag_year_cal},
    {"name": "furan_total_per_year", "formula": furan_total_per_year_cal},
    {"name": "furan_desc", "formula": furan_desc_cal},
    {"name": "furan_minus", "formula": furan_minus_cal},
    {"name": "part_discharge_minus", "formula": part_discharge_minus_cal},
    {"name": "oltc_96T_minus", "formula": oltc_96T_minus_cal},
    {"name": "oltc_diag", "formula": oltc_diag_cal},
    {"name": "oltc_minus", "formula": oltc_minus_cal},
    {"name": "thermal_img_minus", "formula": thermal_img_minus_cal},
    {"name": "noise_minus", "formula": noise_minus_cal},
    {"name": "pof_minus", "formula": pof_minus_cal},
    {"name": "pof", "formula": lambda row: 100 + row["pof_minus"]},
    {"name": "1st_voltage", "formula": lambda row: row["voltage"]},
    {"name": "1st_voltage_minus", "formula": first_voltage_minus_cal},
    {"name": "capa_times_load", "formula": lambda row: (row["ONAN_val"] * row["load_percent"]) / 100},
    {"name": "productivity_minus", "formula": productivity_minus_cal},
    {"name": "fire_minus", "formula": fire_minus_cal},
    {"name": "fire_spread_minus", "formula": fire_spread_minus_cal},
    {"name": "emerge_response_minus", "formula": emerge_response_minus_cal},
    {"name": "rep_cost", "formula": rep_cost_cal},
    {"name": "rep_cost_minus", "formula": rep_cost_minus_cal},
    {"name": "rep_time", "formula": rep_time_cal},
    {"name": "rep_time_minus", "formula": rep_time_minus_cal},
    {"name": "cof_minus", "formula": cof_minus_cal},
    {"name": "cof", "formula": lambda row: 100 + row["cof_minus"]},
    {"name": "redundancy_minus", "formula": redundancy_minus_cal},
    {"name": "ato_minus", "formula": ato_minus_cal},
    {"name": "online_og_minus", "formula": online_og_minus_cal},
    {"name": "offline_safety_minus", "formula": offline_safety_minus_cal},
    {"name": "sec_minus", "formula": sec_minus_cal},
    {"name": "alarm_minus", "formula": alarm_minus_cal},
    {"name": "winding_minus", "formula": winding_minus_cal},
    {"name": "prod_life_minus", "formula": prod_life_minus_cal},
    {"name": "connect_part_minus", "formula": connect_part_minus_cal},
    {"name": "temp_inc_limit_minus", "formula": temp_inc_limit_minus_cal},
    {"name": "test_reliability_minus", "formula": test_reliability_minus_cal},
    {"name": "bushing_minus", "formula": bushing_minus_cal},
    {"name": "oltc2_minus", "formula": oltc2_minus_cal},
    {"name": "dof_minus", "formula": dof_minus_cal},
    {"name": "dof", "formula": lambda row: 100 + row["dof_minus"]},
    {"name": "total_score", "formula": lambda row: 0.5 * row["pof"] + 0.3 * row["cof"] + 0.2 * row["dof"]},
]


def calculate(input_row: dict, as_of: date | None = None) -> dict:
    """input_row(INPUT_COLUMNS 값들)를 받아 전체 계산 컬럼을 더한 dict를 반환한다.
    원본을 바꾸지 않도록 복사본에 계산한다. as_of는 계산 기준일(기본 오늘)."""
    # N/A(null) 입력을 읽는 공식은 감점 0 / 파생값 null — app/equipment_types/na.py (Stage 11)
    row = evaluate(input_row, CALCULATED_COLUMNS, as_of)
    return row


# ------------------------------------------------------------------
# 3. DB 적재 (EF1 전용 테이블)
# ------------------------------------------------------------------
async def ingest_domain(row: dict, equipment_id: int, session: AsyncSession) -> None:
    """calculate()가 만든 flat dict에서 EF1 전용 테이블들에 upsert한다. commit하지 않는다.
    공통 테이블(equipment/score_snapshot)은 app/services/ingest.py가 담당한다."""
    await session.merge(
        TransformerSpec(
            equipment_id=equipment_id,
            updated_at=row["today"],
            onan_val=row["ONAN_val"],
            onaf_val=row["ONAF_val"],
            oil_type=row["oil_type"],
        )
    )

    await session.merge(
        DgaReading(
            equipment_id=equipment_id,
            diag_time=row["dga_diag_time"],
            dga_h2=row["dga_h2"],
            dga_c2h2=row["dga_c2h2"],
            dga_c2h4=row["dga_c2h4"],
            dga_c2h6=row["dga_c2h6"],
            dga_ch4=row["dga_ch4"],
            dga_c3h8=row["dga_c3h8"],
            dga_co=row["dga_co"],
            dga_co2=row["dga_co2"],
        )
    )

    await session.merge(
        FuranReading(
            equipment_id=equipment_id,
            diag_time=row["furan_diag_time"],
            furan_5h2f=row["furan_5H2F"],
            furan_2fol=row["furan_2FOL"],
            furan_2fal=row["furan_2FAL"],
            furan_2acf=row["furan_2ACF"],
            furan_5m2f=row["furan_5M2F"],
        )
    )

    await session.merge(
        DielectricTest(
            equipment_id=equipment_id,
            measured_at=row["today"],
            diag_time=row["dielec_str_te_time"],
            dielec_str_te_avg=row["dielec_str_te_avg"],
        )
    )

    await session.merge(
        OilTest(
            equipment_id=equipment_id,
            measured_at=row["today"],
            acid_measure_time=row["acid_measure_time"],
            acid_measure_val=row["acid_measure_val"],
            moisture_diag_time=row["moisture_diag_time"],
            moisture_rslt=row["moisture_rslt"],
        )
    )

    await session.merge(
        LoadCondition(
            equipment_id=equipment_id,
            measured_at=row["today"],
            load_percent=row["load_percent"],
            coil_max_temp=row["coil_max_temp"],
        )
    )

    await session.merge(
        PeriodicInspection(
            equipment_id=equipment_id,
            measured_at=row["today"],
            part_discharge_diag=row["part_discharge_diag"],
            oltc_96t_diag=row["oltc_96T_diag"],
            oltc_rslt=row["oltc_rslt"],
            oltc_type=row["oltc_type"],
            thermal_img_temp=row["thermal_img_temp"],
            noise_diag=row["noise_diag"],
        )
    )

    await session.merge(
        DesignAttribute(
            equipment_id=equipment_id,
            updated_at=row["today"],
            fire_vul_type=row["fire_vul_type"],
            fire_spread_loc=row["fire_spread_loc"],
            emerge_response_1s=row["emerge_response_1s"],
            redundancy=row["redundancy"],
            ato=row["ato"],
            online_og_chk=row["online_og_chk"],
            offline_safety_chk=row["offline_safety_chk"],
            sec_num=row["sec_num"],
            alarm_num=row["alarm_num"],
            insul_1st_lvup=row["insul_1st_lvup"],
            high_insul_adt=row["high_insul_adt"],
            double_insul=row["double_insul"],
            install_55k=row["55k_install"],
            sfra_test=row["sfra_test"],
            rip_install=row["rip_install"],
            vacuum_set=row["vacuum_set"],
        )
    )

    await ingest_scores(row, equipment_id, session)


async def ingest_scores(row: dict, equipment_id: int, session: AsyncSession) -> None:
    """계산 결과 테이블만 upsert한다 — 점수 갱신(app/services/score_refresh_service.py)은 입력 테이블을 건드리지 않고
    이것만 부른다(2026-11-19, Stage 21-1). commit하지 않는다."""
    await session.merge(
        TransformerScoreDetail(
            equipment_id=equipment_id,
            today=row["today"],
            operation_year=row["operation_year"],
            age_minus=row["age_minus"],
            dga_tcg=row["dga_tcg"],
            dga_diag=row["dga_diag"],
            dga_minus=row["dga_minus"],
            load_minus=row["load_minus"],
            temp_minus=row["temp_minus"],
            dielec_str_te_diag=row["dielec_str_te_diag"],
            dielec_str_te_minus=row["dielec_str_te_minus"],
            acid_measure_desc=row["acid_measure_desc"],
            acid_measure_minus=row["acid_measure_minus"],
            moisture_desc=row["moisture_desc"],
            moisture_minus=row["moisture_minus"],
            furan_total=row["furan_total"],
            furan_diag_year=row["furan_diag_year"],
            furan_total_per_year=row["furan_total_per_year"],
            furan_desc=row["furan_desc"],
            furan_minus=row["furan_minus"],
            part_discharge_minus=row["part_discharge_minus"],
            oltc_96t_minus=row["oltc_96T_minus"],
            oltc_diag=row["oltc_diag"],
            oltc_minus=row["oltc_minus"],
            thermal_img_minus=row["thermal_img_minus"],
            noise_minus=row["noise_minus"],
            first_voltage=row["1st_voltage"],
            first_voltage_minus=row["1st_voltage_minus"],
            capa_times_load=row["capa_times_load"],
            productivity_minus=row["productivity_minus"],
            fire_minus=row["fire_minus"],
            fire_spread_minus=row["fire_spread_minus"],
            emerge_response_minus=row["emerge_response_minus"],
            rep_cost=row["rep_cost"],
            rep_cost_minus=row["rep_cost_minus"],
            rep_time=row["rep_time"],
            rep_time_minus=row["rep_time_minus"],
            redundancy_minus=row["redundancy_minus"],
            ato_minus=row["ato_minus"],
            online_og_minus=row["online_og_minus"],
            offline_safety_minus=row["offline_safety_minus"],
            sec_minus=row["sec_minus"],
            alarm_minus=row["alarm_minus"],
            winding_minus=row["winding_minus"],
            prod_life_minus=row["prod_life_minus"],
            connect_part_minus=row["connect_part_minus"],
            temp_inc_limit_minus=row["temp_inc_limit_minus"],
            test_reliability_minus=row["test_reliability_minus"],
            bushing_minus=row["bushing_minus"],
            oltc2_minus=row["oltc2_minus"],
        )
    )


# ------------------------------------------------------------------
# 4. 조회 (Stage 8-4)
# ------------------------------------------------------------------
# 감점 항목 메타데이터 — 화면의 감점 사유/가이드가 이걸 쓴다(기존 frontend scoreBreakdown.ts 라벨 그대로).
# dga_minus는 2026-12-07 개정부터 POF 합계에 더한다(이전엔 원본대로 summed=False).
BREAKDOWN = {
    "pof": [
        {"field": "age_minus", "label": "경과연수"},
        {"field": "dga_minus", "label": "DGA(유중가스)"},
        {"field": "load_minus", "label": "부하율"},
        {"field": "temp_minus", "label": "운전온도"},
        {"field": "dielec_str_te_minus", "label": "절연내력시험"},
        {"field": "acid_measure_minus", "label": "산가도시험"},
        {"field": "moisture_minus", "label": "수분시험"},
        {"field": "furan_minus", "label": "Furan"},
        {"field": "part_discharge_minus", "label": "부분방전"},
        {"field": "oltc_96t_minus", "label": "OLTC 96T 동작"},
        {"field": "oltc_minus", "label": "OLTC 동작진단"},
        {"field": "thermal_img_minus", "label": "열화상"},
        {"field": "noise_minus", "label": "이상소음"},
    ],
    "cof": [
        {"field": "first_voltage_minus", "label": "1차전압"},
        {"field": "productivity_minus", "label": "생산성 영향(용량×부하율)"},
        {"field": "fire_minus", "label": "화재취약성"},
        {"field": "fire_spread_minus", "label": "화재확산장소"},
        {"field": "emerge_response_minus", "label": "비상대응시간"},
        {"field": "rep_cost_minus", "label": "교체비용"},
        {"field": "rep_time_minus", "label": "교체기간"},
    ],
    "dof": [
        {"field": "redundancy_minus", "label": "예비화"},
        {"field": "ato_minus", "label": "계통자동전환"},
        {"field": "online_og_minus", "label": "온라인 유중가스"},
        {"field": "offline_safety_minus", "label": "안전공사 정밀점검"},
        {"field": "sec_minus", "label": "보호요소"},
        {"field": "alarm_minus", "label": "알람요소"},
        {"field": "winding_minus", "label": "권선(절연 1단계 상승)"},
        {"field": "prod_life_minus", "label": "수명향상(고밀도 절연지)"},
        {"field": "connect_part_minus", "label": "접속부(이중절연)"},
        {"field": "temp_inc_limit_minus", "label": "온도상승한도"},
        {"field": "test_reliability_minus", "label": "SFRA 시험"},
        {"field": "bushing_minus", "label": "부싱"},
        {"field": "oltc2_minus", "label": "OLTC(진공식)"},
    ],
}

# 지표설명 상세 페이지의 계산식(Stage 22-11) — 실제 계산과 같은지 tests/test_formula_docs.py가 확인한다.
# 감점 항목 이름과 계산 컬럼 이름이 다른 두 항목(equipment_service._CALC_NAME과 같음)
FORMULA_CALC_NAMES = {"oltc_96t_minus": "oltc_96T_minus", "first_voltage_minus": "1st_voltage_minus"}
_GAS0 = dict(oil_type="광유", dga_h2=0, dga_c2h2=0, dga_c2h4=0, dga_c2h6=0, dga_ch4=0, dga_c3h8=0, dga_co=100, dga_co2=1000)
_GAS_LABEL = {"dga_h2": "H₂", "dga_c2h2": "C₂H₂", "dga_c2h4": "C₂H₄", "dga_c2h6": "C₂H₆", "dga_ch4": "CH₄", "dga_c3h8": "C₃H₈",
              "dga_co": "CO", "dga_co2": "CO₂"}


def _dga_table() -> dict:
    """계산식 설명의 DGA 기준표 — DGA_LIMITS·DGA_CO2_CO_RATIO·TCG 기준에서 만든다(기준값을 두 번 적지 않음)."""
    grades = ["추적관리1", "추적관리2", "이상"]
    rows = []
    for gas in DGA_GASES:
        cells = {}
        for oil, steps in DGA_LIMITS.items():
            by = {grade: f"{limit:,} 초과" for name, limit, grade in steps if name == gas}
            cells[oil] = [by.get(g, "") for g in grades] if by else ["판정 안 함", "", ""]
        if len(set(map(tuple, cells.values()))) == 1:
            rows.append([_GAS_LABEL[gas], "·".join(DGA_LIMITS), *next(iter(cells.values()))])
        else:
            rows += [[_GAS_LABEL[gas], oil, *c] for oil, c in cells.items()]
    for oil, ratio in DGA_CO2_CO_RATIO.items():
        rows.append(["CO₂ ÷ CO", oil, f"{ratio} 미만" if ratio is not None else "판정 안 함", "", ""])
    rows.append(["TCG — 가스 판정 정상일 때", "공통", f"{DGA_TCG_WATCH1} 이상", f"{DGA_TCG_WATCH2} 이상", ""])
    rows.append(["TCG — 가스 판정 추적관리1·2일 때", "공통", "", "", f"{DGA_TCG_WATCH2} 이상"])
    return {"columns": ["가스(ppm)", "절연유", *grades], "rows": rows}
_GRADE_CASES = (
    r"\text{감점} = \begin{cases} 0 & \text{정상} \\ -12 & \text{추적관리1} \\ -24 & \text{추적관리2} \\ -36 & \text{이상} \end{cases}"
)
_APPLIED = [
    ("ato_minus", "ato", -36), ("online_og_minus", "online_og_chk", -30), ("offline_safety_minus", "offline_safety_chk", -25),
    ("winding_minus", "insul_1st_lvup", -16), ("prod_life_minus", "high_insul_adt", -6), ("connect_part_minus", "double_insul", -2),
    ("temp_inc_limit_minus", "55k_install", -9), ("test_reliability_minus", "sfra_test", -8), ("bushing_minus", "rip_install", -8),
    ("oltc2_minus", "vacuum_set", -8),
]
FORMULA_DOCS = [
    # POF
    fd.age_item(),
    fd.expr(
        "dga_minus", [_GRADE_CASES],
        inputs=["oil_type", "dga_h2", "dga_c2h2", "dga_c2h4", "dga_c2h6", "dga_ch4", "dga_c3h8", "dga_co", "dga_co2"],
        table=_dga_table(),
        examples=[
            fd.example("모든 가스 기준 이하 → 0", 0.0, **_GAS0),
            fd.example("광유 H₂ 450 → 추적관리2, TCG 450 → 이상 → −36", -36.0, **{**_GAS0, "dga_h2": 450}),
            fd.example("C₂H₂ 2 → 이상 → −36", -36.0, **{**_GAS0, "dga_c2h2": 2}),
            fd.example("광유 CO 1,000 → 추적관리1, TCG 0 → −12", -12.0, **{**_GAS0, "dga_co": 1000}),
            fd.example("가스 기준 이하, TCG 110(H₂ 60 · CH₄ 50) → 추적관리1 → −12", -12.0, **{**_GAS0, "dga_h2": 60, "dga_ch4": 50}),
            fd.example("가스 기준 이하, TCG 240(H₂ 150 · C₂H₄ 90) → 추적관리2 → −24", -24.0,
                       **{**_GAS0, "dga_h2": 150, "dga_c2h4": 90}),
            fd.example("식물유 C₂H₄ 60 → 추적관리1(광유면 정상), TCG 60 → −12", -12.0,
                       **{**_GAS0, "oil_type": "식물유", "dga_c2h4": 60}),
            fd.example("식물유 CO₂ 9,000 · CO 100 → CO₂·비 판정 없음 → 0", 0.0,
                       **{**_GAS0, "oil_type": "식물유", "dga_co2": 9000}),
            fd.example("광유 H₂ 450 · CO 빈 값(N/A) → 가스 판정 추적관리2, TCG 450 → 이상 → −36", -36.0,
                       **{**_GAS0, "dga_h2": 450, "dga_co": None}),
            fd.example("광유 CO 1,000 · H₂ 빈 값 → 가스 판정 추적관리1, TCG 빈 값이라 보정 없음 → −12", -12.0,
                       **{**_GAS0, "dga_co": 1000, "dga_h2": None}),
        ],
        note="① 가스별 기준(절연유별 — 절연유가 비었거나 모르는 값이면 광유 기준): 표의 위쪽 가스부터 차례로 보고 처음 기준을 넘는 "
             "가스의 등급(가장 나쁜 등급이 아님 — 원본 순서 그대로). 빈(N/A) 가스는 기준을 넘지 않은 것으로 보고, CO₂ ÷ CO는 둘 다 있고 "
             "CO가 0보다 클 때만 봅니다. ② TCG 보정(절연유 상관없이): 가스 판정이 정상이면 TCG 100 이상 추적관리1·200 이상 추적관리2, "
             "추적관리1·2면 TCG 200 이상 이상. TCG(H₂·C₂H₂·C₂H₄·C₂H₆·CH₄·C₃H₈ 합)가 비면(6종 중 하나라도 빔) 보정하지 않습니다. "
             "8종이 모두 비면 판정하지 않습니다(감점 0). 2026-12-07 개정부터 POF 합계에 더합니다.",
    ),
    fd.steps("load_minus", "load_percent", [(81, -20), (71, -15), (61, -10), (51, -5)], op="ge", var_label="부하율", unit="%"),
    fd.steps("temp_minus", "coil_max_temp", [(90, -36), (80, -24), (70, -12)], var_label="권선최고온도", unit="℃"),
    fd.steps(
        "dielec_str_te_minus", "dielec_str_te_avg", [(20, 0)], op="ge", otherwise=-8, var_label="절연내력 평균값",
        note="입력한 평균값 20 이상 적합, 미만 부적합.",
    ),
    fd.steps("acid_measure_minus", "acid_measure_val", [(0.4, -8), (0.2, -4)], op="ge", var_label="산가도 측정값",
             note="0.4 이상 부적합, 0.2 이상 요주의, 그 밖 적합."),
    fd.steps("moisture_minus", "moisture_rslt", [(50, -8, "gt"), (40, -4, "ge")], var_label="수분시험결과",
             note="50 초과 이상, 40 이상 요주의, 그 밖 정상."),
    fd.steps(
        "furan_minus", "furan_total_per_year", [(5, -24)], var_label="Furan 연평균",
        inputs=["furan_5H2F", "furan_2FOL", "furan_2FAL", "furan_2ACF", "furan_5M2F", "furan_diag_time", "operation_start_time"],
        tex=r"\text{연평균} = \dfrac{\text{5H2F} + \text{2FOL} + \text{2FAL} + \text{2ACF} + \text{5M2F}}{(\text{Furan진단일} - \text{가동년월}) \div 365}",
        note="진단 시점 사용년수로 나누므로 점수 기준일이 지나도 바뀌지 않습니다. 진단일이 가동년월보다 늦지 않으면 평가하지 않습니다(감점 0).",
    ),
    fd.mapping("part_discharge_minus", "part_discharge_diag", {"양호": 0, "이상": -20}, default=-20),
    fd.mapping("oltc_96t_minus", "oltc_96T_diag", {"정상": 0, "이상": -12}, default=-12),
    fd.expr(
        "oltc_minus", [r"\text{감점} = \begin{cases} -12 & \text{이상} \\ 0 & \text{정상} \end{cases}"],
        inputs=["oltc_type", "oltc_rslt"],
        table={"columns": ["탭절환회수타입", "이상 판정(탭절환회수)"], "rows": [["Oil", "50,000 이상"], ["Vacuum", "300,000 이상"]]},
        examples=[
            fd.example("Oil · 60,000회 → −12", -12.0, oltc_type="Oil", oltc_rslt=60000),
            fd.example("Oil · 40,000회 → 0", 0.0, oltc_type="Oil", oltc_rslt=40000),
            fd.example("Vacuum · 300,000회 → −12", -12.0, oltc_type="Vacuum", oltc_rslt=300000),
        ],
        note="타입 표기가 Oil·Vacuum과 정확히 같을 때만 판정하고, 다른 표기는 정상으로 봅니다.",
    ),
    fd.mapping("thermal_img_minus", "thermal_img_temp", {"정상": 0, "이상": -8}, default=-8),
    fd.mapping("noise_minus", "noise_diag", {"정상": 0, "이상": -2}, default=-2),
    # COF
    fd.steps("first_voltage_minus", "1st_voltage", [(154000, -24), (22900, -18), (6600, -12), (440, -6)],
             var_label="1차전압", unit="V", inputs=["voltage"]),
    fd.steps(
        "productivity_minus", "capa_times_load", [(100, -36), (50, -30), (20, -24), (10, -18), (5, -12), (1, -6)],
        var_label="용량 × 부하율", inputs=["ONAN_val", "load_percent"],
        tex=r"\text{용량} \times \text{부하율} = \dfrac{\text{자냉식용량} \times \text{부하율}}{100}",
    ),
    fd.mapping("fire_minus", "fire_vul_type", {"유입": -8, "몰드": 0}),
    fd.mapping("fire_spread_minus", "fire_spread_loc", {"옥외": -12, "미분리": -8, "미설치": -4, "옥내": 0}),
    fd.mapping("emerge_response_minus", "emerge_response_1s", {"불가": -6, "가능": 0}),
    fd.steps(
        "rep_cost_minus", "1st_voltage", [(154000, -6), (22900, -4), (11000, -2)], var_label="1차전압", unit="V", inputs=["voltage"],
        note="1차전압으로 교체비용 값(154kV 초과 30, 22.9kV 초과 20, 11kV 초과 8, 6.6kV 초과 1.5, 그 밖 1)을 정하고, "
             "그 값으로 감점합니다(50 초과 −8, 20 초과 −6, 10 초과 −4, 5 초과 −2). 표는 나올 수 있는 결과를 전압 구간으로 정리한 것입니다.",
    ),
    fd.steps(
        "rep_time_minus", "1st_voltage", [(22900, -8), (11000, -6), (6600, -2)], var_label="1차전압", unit="V", inputs=["voltage"],
        note="원본 수식대로 교체기간 감점도 교체비용 값으로 판정합니다(12 초과 −8, 6 초과 −6, 3 초과 −4, 1 초과 −2). "
             "교체기간 값(10·8·6·3년)은 계산되지만 감점에는 쓰이지 않습니다.",
    ),
    # DOF
    fd.mapping("redundancy_minus", "redundancy", {"N+N": 0, "N+1": -18, "N+0": -36}, default=-36),
    *(fd.mapping(field, var, {"미적용": minus, "적용": 0}) for field, var, minus in _APPLIED[:3]),
    fd.steps("sec_minus", "sec_num", [(3, 0), (2, -2)], op="ge", otherwise=-4, var_label="보호요소수량"),
    fd.steps("alarm_minus", "alarm_num", [(5, 0), (4, -1), (3, -2)], op="ge", otherwise=-3, var_label="알람요소수량"),
    *(fd.mapping(field, var, {"미적용": minus, "적용": 0}) for field, var, minus in _APPLIED[3:]),
]
FORMULA_NOTES = [
    "등급표에 '정상'·'양호'로 적힌 항목은 그 밖의 어떤 표기든 감점 쪽(표의 감점 값)으로 계산합니다.",
]

_GRADE_MINUS = {'정상': 0, '추적관리1': -12, '추적관리2': -24, '이상': -36, None: 0}
_TCG_NOTE = (f"TCG(H₂~C₃H₈ 6종 합)가 {DGA_TCG_WATCH1} 이상이면 정상 → 추적관리1, {DGA_TCG_WATCH2} 이상이면 정상 → 추적관리2·"
             f"추적관리1·2 → 이상")


def _dga_chart(gas: str) -> dict:
    """DGA 가스 그래프 기준선 — 절연유별(설비의 oil_type으로 고름, 없거나 모르는 값이면 광유)."""
    options = {
        oil: [{"value": limit, "op": "gt", "label": grade} for name, limit, grade in reversed(steps) if name == gas]
        for oil, steps in DGA_LIMITS.items()
    }
    note = _TCG_NOTE
    if gas in ("dga_co", "dga_co2"):
        ratios = [f"{oil} {r} 미만" for oil, r in DGA_CO2_CO_RATIO.items() if r is not None]
        none = [oil for oil, r in DGA_CO2_CO_RATIO.items() if r is None]
        note += f". CO₂/CO 비 {', '.join(ratios)}도 추적관리1" + (f"({'·'.join(none)}는 비 판정 없음)" if none else "")
    return {"limits_by": {"field": "oil_type", "default": DGA_DEFAULT_OIL, "options": options}, "note": note}


# 진단 이력(Stage 24-1, app/services/diagnosis_history.py) — 진단일이 있는 묶음은 진단일별로 쌓고 가장 최근 진단으로 점수를 낸다.
# DGA·Furan(2026-12-07) + 절연내력·산가도·수분시험(2026-12-08, 변압기 로직 개정으로 진단일이 생김).
DIAGNOSIS_GROUPS = [
    {"key": "dga", "label": "DGA(유중가스 분석)", "date": "dga_diag_time",
     "fields": ["dga_h2", "dga_c2h2", "dga_c2h4", "dga_c2h6", "dga_ch4", "dga_c3h8", "dga_co", "dga_co2"],
     "score_field": "dga_minus", "score_label": "DGA 감점",
     "missing_note": "빈 가스는 기준을 넘지 않은 것으로 보고 있는 가스로 판정(8종 모두 비면 감점 0, TCG가 비면 TCG 보정 없음)",
     # 이력 그래프 탭 = 판정에 쓰는 가스 전부. 기준선은 그 설비 절연유의 가스별 판정 단계(DGA_LIMITS에서 만듦, limits_by).
     # TCG 보정 때문에 기준선 하나만으로 최종 점수가 정해지지 않아, 기준선 테스트는 가스 판정(보정 전)으로 확인한다(chart_score).
     "charts": {gas: _dga_chart(gas) for gas in DGA_GASES},
     "chart_score": lambda row: _GRADE_MINUS[dga_gas_grade(row)],
     },
    {"key": "furan", "label": "Furan 분석", "date": "furan_diag_time",
     "fields": ["furan_5H2F", "furan_2FOL", "furan_2FAL", "furan_2ACF", "furan_5M2F"],
     "score_field": "furan_minus", "score_label": "Furan 감점",
     # Furan 감점은 5종 합계 ÷ 진단 시점 사용년수로 판정 — 칸마다 고정 기준선이 없어 추이만 그린다
     "charts": {"furan_2FAL": {}, "furan_5H2F": {}, "furan_2FOL": {}, "furan_2ACF": {}, "furan_5M2F": {}}},
    {"key": "dielectric", "label": "절연내력시험", "date": "dielec_str_te_time",
     "fields": ["dielec_str_te_avg"],
     "score_field": "dielec_str_te_minus", "score_label": "절연내력 감점",
     "charts": {"dielec_str_te_avg": {"limits": [{"value": 20, "op": "lt", "label": "부적합"}]}}},
    {"key": "acid", "label": "산가도시험", "date": "acid_measure_time",
     "fields": ["acid_measure_val"],
     "score_field": "acid_measure_minus", "score_label": "산가도 감점",
     "charts": {"acid_measure_val": {"limits": [{"value": 0.2, "op": "ge", "label": "요주의"},
                                                {"value": 0.4, "op": "ge", "label": "부적합"}]}}},
    {"key": "moisture", "label": "수분시험", "date": "moisture_diag_time",
     "fields": ["moisture_rslt"],
     "score_field": "moisture_minus", "score_label": "수분 감점",
     "charts": {"moisture_rslt": {"limits": [{"value": 40, "op": "ge", "label": "요주의"},
                                             {"value": 50, "op": "gt", "label": "이상"}]}}},
]

_DOMAIN_MODELS = (TransformerSpec, DgaReading, FuranReading, DielectricTest, OilTest, LoadCondition, PeriodicInspection, DesignAttribute, TransformerScoreDetail)


async def _load_rows(session: AsyncSession, equipment_id: int):
    rows = [await session.get(model, equipment_id) for model in _DOMAIN_MODELS]
    return None if any(r is None for r in rows) else rows


async def load_inputs(session: AsyncSession, equipment_id: int) -> tuple[dict, date] | None:
    """저장된 값으로 calculate() 입력 행을 복원하고, 저장된 점수의 계산 기준일과 함께 돌려준다.
    calculate(입력, as_of=기준일)은 저장된 점수와 같아야 한다(tests/test_type_queries.py)."""
    equipment = await session.get(Equipment, equipment_id)
    rows = await _load_rows(session, equipment_id)
    if equipment is None or rows is None:
        return None
    spec, dga, furan, dielectric, oil, load, inspection, design, detail = rows
    row = {
        "factory_code": equipment.factory_code,
        "EF_code": equipment.ef_code,
        "transformer_name": equipment.equipment_name,
        "voltage": equipment.voltage,
        "ONAN_val": spec.onan_val,
        "ONAF_val": spec.onaf_val,
        "oil_type": spec.oil_type,
        "operation_start_time": equipment.operation_start_time,
        "dga_diag_time": dga.diag_time,
        **{f"dga_{k}": getattr(dga, f"dga_{k}") for k in ("h2", "c2h2", "c2h4", "c2h6", "ch4", "c3h8", "co", "co2")},
        "load_percent": load.load_percent,
        "coil_max_temp": load.coil_max_temp,
        "dielec_str_te_time": dielectric.diag_time,
        "dielec_str_te_avg": dielectric.dielec_str_te_avg,
        "acid_measure_time": oil.acid_measure_time,
        "acid_measure_val": oil.acid_measure_val,
        "moisture_diag_time": oil.moisture_diag_time,
        "moisture_rslt": oil.moisture_rslt,
        "furan_diag_time": furan.diag_time,
        "furan_5H2F": furan.furan_5h2f,
        "furan_2FOL": furan.furan_2fol,
        "furan_2FAL": furan.furan_2fal,
        "furan_2ACF": furan.furan_2acf,
        "furan_5M2F": furan.furan_5m2f,
        "part_discharge_diag": inspection.part_discharge_diag,
        "oltc_96T_diag": inspection.oltc_96t_diag,
        "oltc_rslt": inspection.oltc_rslt,
        "oltc_type": inspection.oltc_type,
        "thermal_img_temp": inspection.thermal_img_temp,
        "noise_diag": inspection.noise_diag,
        **{
            k: getattr(design, k)
            for k in (
                "fire_vul_type", "fire_spread_loc", "emerge_response_1s", "redundancy", "ato", "online_og_chk",
                "offline_safety_chk", "sec_num", "alarm_num", "insul_1st_lvup", "high_insul_adt", "double_insul",
                "sfra_test", "rip_install", "vacuum_set",
            )
        },
        "55k_install": design.install_55k,
    }
    return row, detail.today


async def last_diag_dates(session: AsyncSession, equipment_ids: list[int]) -> dict[int, date]:
    """화면의 '최근 진단일' — EF1은 DGA 진단일."""
    if not equipment_ids:
        return {}
    stmt = select(DgaReading.equipment_id, DgaReading.diag_time).where(DgaReading.equipment_id.in_(equipment_ids))
    return dict((await session.execute(stmt)).all())


async def load_detail(session: AsyncSession, equipment_id: int) -> Ef1Detail | None:
    rows = await _load_rows(session, equipment_id)
    if rows is None:
        return None
    spec, dga, furan, dielectric, oil, load, inspection, design, detail = rows
    return Ef1Detail(
        spec=TransformerSpecOut.model_validate(spec),
        dga=DgaReadingOut.model_validate(dga),
        furan=FuranReadingOut.model_validate(furan),
        dielectric=DielectricTestOut.model_validate(dielectric),
        oil=OilTestOut.model_validate(oil),
        load=LoadConditionOut.model_validate(load),
        inspection=PeriodicInspectionOut.model_validate(inspection),
        design=DesignAttributeOut.model_validate(design),
        score_detail=TransformerScoreDetailOut.model_validate(detail),
    )
