"""EF4(수배전반) 설비유형 계산기 (Stage 10-2, 로직 개정 Stage 32 — 2026-12-16).

계산 기준은 `ref_data_revised/schema_eflms_subaejeon.py`(2026-12-16 사용자 개정본 — `ref_data/` EF4는 옛 양식)의
INPUT_COLUMNS/CALCULATED_COLUMNS 공식을 **그대로** 옮겼다. tests/test_ef4_switchgear.py가 같은 입력으로 그 파일과
결과를 대조한다.

2026-12-16 개정(Stage 32): 부품열화 4칸 → 종합결과(−1), 온도편차·CLIP온도·부하율(퍼센트) 구간, 차단기 고장확률 배율 3,
차단기장기미조작(A/B), 피해규모·복구시간 삭제, 계통내판넬구분 → 등급(A~E)·설비교체기간(개월), 공급신뢰도 A/B/C,
부품단종여부구분 + 가동년도 → 등급(A~C), 스펙강화를 장수명FAN·조명등 두 항목으로.

원본과 다른 점:
- 부품열화 종합결과: 값이 있는 칸 중 하나라도 불량이면 불량, 4칸이 모두 N/A면 N/A(감점 0) — 원본에 N/A 규칙이 없어
  공통 N/A 규칙(하나라도 N/A면 0)을 쓰면 불량이 빠질 수 있어서다(2026-12-17 사용자 결정). N/A가 없으면 원본과 같다.
- 판넬구분 → 등급·교체기간, 부품단종 등급: 원본은 표에 없는 값에 ""/"B"를 돌려주지만 시스템은 입력을 허용값으로만
  받는다(choices). 판넬구분이 N/A면 등급·교체기간 N/A, 감점 0(공통 N/A 규칙).
- **감점 소수 계산(2026-11-19, 사용자 결정)**: 원본이 감점을 정수로 만들던 floor()/round()/int()를 빼고 소수 그대로
  계산한다(경과연수 감점 = -운전년수 등). 감점 항목은 na.evaluate()가 float·소수 첫째 자리로 통일한다(rounding.py).
- 계산 기준일을 calculate(as_of=)로 받는다(기본 오늘 — 원본과 같은 결과). EF1~EF3과 같다.
- 원본에 전압 입력이 없어 calculate()가 voltage=0을 채운다 — 공통 equipment.voltage가 필수라서다.
  공통 화면은 전압을 표시하지 않는다(Stage 10-0). 원본·실데이터 파일에는 전압 컬럼이 필요 없다.
- 임포트 허용값(choices/min/required) 추가 — 원본은 모르는 문자열을 조용히 감점/무감점으로 처리하므로,
  오타가 점수에 섞이지 않게 원본 판정에 쓰이는 값만 받는다(2026-10-29 사용자 결정, 권장안).
  mock 생성기는 원본 그대로 쓰고, 생성값도 이 검증을 통과한다.
- 화면 라벨(BREAKDOWN): 원본 계산 라벨에서 "감점"만 뗀다. 그룹은 원본 소계(내구성·열적·물리적 /
  계통·비용·기간 / 계통·비용·복구시간)에서 접두어를 뗀 이름이다.

공개 인터페이스는 app/equipment_types/base.py의 EquipmentTypeModule.
"""
import itertools
import math
import random
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Equipment,
    SwitchgearCondition,
    SwitchgearConsequenceAttribute,
    SwitchgearDesignAttribute,
    SwitchgearScoreDetail,
    SwitchgearSpec,
)
from app.equipment_types import formula_docs as fd
from app.equipment_types.na import evaluate
from app.equipment_types.rounding import round1
from app.schemas.ef4 import (
    Ef4Detail,
    SwitchgearConditionOut,
    SwitchgearConsequenceAttributeOut,
    SwitchgearDesignAttributeOut,
    SwitchgearScoreDetailOut,
    SwitchgearSpecOut,
)

EF_CODE = "EF4"
EF_NAME = "수배전반"
# 설비 담당자가 설비코드로 검색하므로 eqp_id를 공통 설비명으로 쓴다(2026-10-29 사용자 결정).
NAME_FIELD = "eqp_id"
DOMAIN_TABLES = [
    SwitchgearScoreDetail,
    SwitchgearSpec,
    SwitchgearCondition,
    SwitchgearConsequenceAttribute,
    SwitchgearDesignAttribute,
]
# 계산 결과 테이블 — 점수 기준일(today)을 여기서 읽는다(Stage 21-1, 요약 API의 점수 기준일)
SCORE_DETAIL_MODEL = SwitchgearScoreDetail

# ------------------------------------------------------------------
# 1. INPUT COLUMNS
# ------------------------------------------------------------------
# 허용값(임포트 검증용, app/services/import_service.py):
#   choices  : 이 값 중 하나여야 함 / min, max : 수치 범위 / required : 빈 문자열 거부
_GOOD_BAD = ["양호", "불량"]
_INSTALL_BUILDINGS = ["FAB동", "UT동", "GCS동", "변전소", "그린동", "사무동", "기타"]
# 판넬 종류 — 계통내판넬구분(COF)·부품단종여부구분(DOF)이 같은 목록을 쓴다(입력은 따로, 2026-12-17 사용자 결정).
PANEL_TYPES = ["K단 메인", "K단 Feeder", "Q단 메인", "Q단 Feeder", "ECB(ATO용)", "ECB", "DS"]

_eqp_id_counters = {"eqp": itertools.count(1)}
_eqp_name_counters = {"tie": itertools.count(1), "hvcb": itertools.count(1)}


def _gen_eqp_id():
    """접두사별로 독립 증가하는 번호를 붙여 행마다 겹치지 않는 이름을 생성"""
    prefix = random.choice(["eqp"])
    return f"{prefix}{next(_eqp_id_counters[prefix])}"


def _gen_eqp_name():
    """접두사별로 독립 증가하는 번호를 붙여 행마다 겹치지 않는 이름을 생성"""
    prefix = random.choice(["tie", "hvcb"])
    return f"{prefix}{next(_eqp_name_counters[prefix])}"


INPUT_COLUMNS = [
    {"name": "factory_code", "label": "사업장명", "dtype": "str", "required": True,
     "generator": lambda: random.choice(["H1", "H2", "K1", "P1"])},
    {"name": "EF_code", "label": "전기설비코드", "dtype": "str", "choices": [EF_CODE],
     "generator": lambda: EF_CODE},
    {"name": "eqp_id", "label": "eqp_id", "dtype": "str", "required": True,
     "generator": _gen_eqp_id},
    {"name": "eqp_id_name", "label": "eqp_id_명", "dtype": "str", "required": True,
     "generator": _gen_eqp_name},
    # 실제 건물명(사업장마다 달라 허용값을 두지 않는다). 계산용 분류는 install_building.
    {"name": "eqp_building", "label": "eqp-설치건물", "dtype": "str", "required": True,
     "generator": lambda: random.choice(["화성UT1동", "화성그린1동"])},
    {"name": "operation_start_time", "label": "가동년월", "dtype": "date",
     "generator": lambda: date(2005, 1, 1) + timedelta(days=random.randint(0, 3650))},
    {"name": "part_thermal_chk", "label": "BUSBAR/고압케이블열화여부", "dtype": "str", "choices": _GOOD_BAD,
     "generator": lambda: random.choice(["양호"])},
    {"name": "part_thermal_chk2", "label": "CT/PT(GPT)열화여부", "dtype": "str", "choices": _GOOD_BAD,
     "generator": lambda: random.choice(["양호"])},
    {"name": "part_thermal_chk3", "label": "S.A열화여부", "dtype": "str", "choices": _GOOD_BAD,
     "generator": lambda: random.choice(["양호"])},
    {"name": "part_thermal_chk4", "label": "제어회로열화여부", "dtype": "str", "choices": _GOOD_BAD,
     "generator": lambda: random.choice(["양호"])},
    {"name": "elec_room_avg_temp", "label": "전기실평균온도", "dtype": "int",
     "generator": lambda: random.choice([25])},
    {"name": "temp_diff_chk", "label": "각상별온도편차점검결과", "dtype": "int", "min": 0,
     "generator": lambda: random.choice([0])},
    {"name": "max_temp_chk", "label": "차단기CLIP최고온도(DS접속부)", "dtype": "int",
     "generator": lambda: random.randint(20, 28)},
    # 부하율은 퍼센트(0~100, 판정 기준 50·70·90) — 2026-12-16 개정 전에는 0~1 비율이었다.
    {"name": "load_chk", "label": "부하율", "dtype": "float", "min": 0,
     "generator": lambda: random.randint(0, 80) / 1.0},
    {"name": "ex_box_chk", "label": "외함정상상태확인점검결과", "dtype": "str", "choices": _GOOD_BAD,
     "generator": lambda: random.choice(["양호"])},
    {"name": "noise_chk", "label": "차단기소음", "dtype": "str", "choices": _GOOD_BAD,
     "generator": lambda: random.choice(["양호"])},
    {"name": "bolt_chk", "label": "모선부(접촉부)BOLT풀림점검결과", "dtype": "str", "choices": _GOOD_BAD,
     "generator": lambda: random.choice(["양호"])},
    {"name": "cb_ctrl_chk", "label": "차단기장기미조작(3년이내)점검", "dtype": "str", "choices": ["A", "B"],
     "generator": lambda: random.choice(["A", "B"])},
    {"name": "eqp_disting", "label": "설비식별", "dtype": "str", "required": True,
     "generator": lambda: random.choice(["10U", "11U", "12U"])},
    {"name": "eqp_floor", "label": "층", "dtype": "str", "required": True,
     "generator": lambda: random.choice(["1F", "2F", "3F"])},
    {"name": "install_building", "label": "설치건물", "dtype": "str", "choices": _INSTALL_BUILDINGS,
     "generator": lambda: random.choice(["그린동", "UT동", "FAB동", "기타", "변전소"])},
    {"name": "sup_sys_chk", "label": "공급계통점검결과", "dtype": "str", "choices": ["일반", "비상"],
     "generator": lambda: random.choice(["일반", "비상"])},
    {"name": "prod_chk", "label": "생산비생산점검결과", "dtype": "str", "choices": ["생산", "비생산"],
     "generator": lambda: random.choice(["생산", "비생산"])},
    {"name": "op_chk_type", "label": "계통내판넬구분", "dtype": "str", "choices": PANEL_TYPES,
     "generator": lambda: random.choice(["Q단 Feeder", "ECB", "DS"])},
    {"name": "replace_chk", "label": "교체비용점검결과", "dtype": "float", "min": 0,
     "generator": lambda: random.choice([0, 0.3, 0.4, 0.8, 1.2])},
    # 공급신뢰도 A = N+N, B = N+1, C = 미적용(2026-12-17 사용자 설명)
    {"name": "reliability", "label": "공급신뢰도(이중화여부)", "dtype": "str", "choices": ["A", "B", "C"],
     "generator": lambda: random.choice(["A", "B", "C"])},
    {"name": "ato", "label": "ato구성여부", "dtype": "str", "choices": ["적용", "미적용"],
     "generator": lambda: random.choice(["적용", "미적용"])},
    {"name": "cb_inspect", "label": "차단기정밀점검", "dtype": "str", "choices": ["미실시", "실시"],
     "generator": lambda: random.choice(["미실시"])},
    {"name": "relay_chk", "label": "계전기점검", "dtype": "str", "choices": ["미실시", "실시"],
     "generator": lambda: random.choice(["미실시"])},
    {"name": "online_diag", "label": "온라인진단", "dtype": "str", "choices": ["미적용", "적용"],
     "generator": lambda: random.choice(["미적용"])},
    {"name": "part_shortage_type", "label": "부품단종여부구분", "dtype": "str", "choices": PANEL_TYPES,
     "generator": lambda: random.choice(["Q단 Feeder", "ECB", "DS"])},
]

# 2026-12-16 개정으로 없어진 입력 — 옛 양식 파일에 남아 있어도 저장하지 않고 건너뛴다(2026-12-17 사용자 결정).
# op_chk·replace_time_chk·part_shortage는 이제 계산 컬럼 이름이다(입력 칸으로 오면 무시).
IGNORED_COLUMNS = ("scale_dam_chk", "recovery_time_chk", "replace_time_chk", "op_chk", "part_shortage")


def generate_input_row() -> dict:
    return {col["name"]: col["generator"]() for col in INPUT_COLUMNS}


# ------------------------------------------------------------------
# 2. CALCULATED COLUMNS (원본 공식 그대로)
# ------------------------------------------------------------------
def _good_minus(field, minus):
    """'양호'면 0, 그 외 minus — 원본 *_chk_minus_cal의 공통 형태."""
    return lambda row: 0 if row[field] == "양호" else minus


def elec_room_avg_temp_minus_cal(row):
    s = row["elec_room_avg_temp"]
    if s > 30: return -(s - 30) * 2
    return 0


PART_THERMAL_FIELDS = ("part_thermal_chk", "part_thermal_chk2", "part_thermal_chk3", "part_thermal_chk4")


def part_thermal_chk_total_cal(row):
    """4칸 중 하나라도 불량이면 불량. N/A 칸은 빼고 보고, 모두 N/A면 None(감점 0) — row.get은 na.py의
    '읽으면 멈춤'을 거치지 않는다(EF1 DGA 판정과 같은 방식, 2026-12-17 사용자 결정)."""
    values = [row.get(f) for f in PART_THERMAL_FIELDS]
    if all(v is None for v in values):
        return None
    return "불량" if "불량" in values else "양호"


def temp_diff_chk_minus_cal(row):
    s = row["temp_diff_chk"]
    if s > 10: return -4
    if s > 5: return -2
    return 0


def max_temp_chk_minus_cal(row):
    s = row["max_temp_chk"]
    if s > 70: return -8
    if s > 50: return -4
    return 0


def load_minus_cal(row):
    s = row["load_chk"]
    if s > 90: return -6
    if s > 70: return -4
    if s > 50: return -2
    return 0


_CB_CTRL = {"A": 0, "B": -2}

# 계통내판넬구분 → 등급(COF 비용) · 설비교체기간(개월, COF 기간)
_PANEL_GRADE = {"K단 메인": "A", "K단 Feeder": "B", "Q단 메인": "B", "Q단 Feeder": "C", "ECB(ATO용)": "D", "ECB": "E", "DS": "E"}
_OP_CHK = {"A": -8, "B": -6, "C": -4, "D": -2, "E": 0}
_REPLACE_TIME = {"K단 메인": 6, "K단 Feeder": 6, "Q단 메인": 6, "Q단 Feeder": 4, "ECB(ATO용)": 6, "ECB": 6, "DS": 2}


def replace_time_chk_minus_cal(row):
    s = row["replace_time_chk"]
    if s <= 1: return 0
    if s <= 2: return -2
    if s <= 4: return -4
    return -6


_INSTALL_BUILDING = {"FAB동": -12, "UT동": -8, "GCS동": -8, "변전소": -8, "그린동": -4, "사무동": 0}


def replace_chk_minus_cal(row):
    s = row["replace_chk"]
    if s > 1: return -6
    if s > 0.5: return -2
    return 0


_RELIABILITY = {"A": 0, "B": -4, "C": -8}  # A = N+N, B = N+1, C = 미적용 — 원본은 그 밖의 값도 −8
_PART_SHORTAGE = {"A": 0, "B": -2, "C": -4}
_OLD_PANELS = ("K단 메인", "K단 Feeder", "Q단 메인", "ECB(ATO용)", "ECB")


def part_shortage_cal(row):
    """부품단종 등급 — DS·2003년 이후 Q단 Feeder는 A, 나머지 판넬은 2000년 이전 가동이면 C 아니면 B.
    2003년 이전 Q단 Feeder는 원본의 '그 밖' B(2026-12-17 사용자 확인 — 여기선 명시)."""
    a = row["part_shortage_type"]
    b = row["operation_start_year"]
    if a == "DS" or (a == "Q단 Feeder" and b >= 2003):
        return "A"
    if a == "Q단 Feeder":
        return "B"
    if a in _OLD_PANELS:
        return "C" if b < 2000 else "B"
    return None  # 허용값 밖(임포트가 막는다)


CALCULATED_COLUMNS = [
    # 계산 기준일은 calculate(as_of=)로 받는다(기본 오늘 — 원본과 같은 결과).
    {"name": "today", "formula": lambda row: row["_as_of"]},
    {"name": "operation_year", "formula": lambda row: round1((row["today"] - row["operation_start_time"]).days / 365)},
    {"name": "age_minus", "formula": lambda row: -row["operation_year"]},
    {"name": "cb_op_year", "formula": lambda row: round1((row["today"] - row["operation_start_time"]).days / 365)},
    {"name": "cb_stat", "formula": lambda row: math.e ** (-1 * ((row["cb_op_year"] / 39.24) ** 7.03))},
    {"name": "cb_stat_minus", "formula": lambda row: (row["cb_stat"] - 1) * 100 * 3},
    {"name": "durability_minus", "formula": lambda row: row["age_minus"] + row["cb_stat_minus"]},
    {"name": "part_thermal_chk_total", "formula": part_thermal_chk_total_cal},
    {"name": "part_thermal_chk_minus", "formula": _good_minus("part_thermal_chk_total", -1)},
    {"name": "elec_room_avg_temp_minus", "formula": elec_room_avg_temp_minus_cal},
    {"name": "temp_diff_chk_minus", "formula": temp_diff_chk_minus_cal},
    {"name": "max_temp_chk_minus", "formula": max_temp_chk_minus_cal},
    {"name": "load_minus", "formula": load_minus_cal},
    {"name": "thermal_minus", "formula": lambda row: row["part_thermal_chk_minus"] + row["elec_room_avg_temp_minus"]
                                                    + row["temp_diff_chk_minus"] + row["max_temp_chk_minus"]
                                                    + row["load_minus"]},
    {"name": "ex_box_chk_minus", "formula": _good_minus("ex_box_chk", -1)},
    {"name": "noise_chk_minus", "formula": _good_minus("noise_chk", -1)},
    {"name": "bolt_chk_minus", "formula": _good_minus("bolt_chk", -1)},
    {"name": "cb_ctrl_chk_minus", "formula": lambda row: _CB_CTRL.get(row["cb_ctrl_chk"], 0)},
    {"name": "phy_minus", "formula": lambda row: row["ex_box_chk_minus"] + row["noise_chk_minus"] + row["bolt_chk_minus"]
                                                + row["cb_ctrl_chk_minus"]},
    {"name": "pof_minus", "formula": lambda row: row["durability_minus"] + row["thermal_minus"] + row["phy_minus"]},
    {"name": "pof", "formula": lambda row: 100 + row["pof_minus"]},
    {"name": "install_building_minus", "formula": lambda row: _INSTALL_BUILDING.get(row["install_building"], 0)},
    {"name": "sup_sys_chk_minus", "formula": lambda row: -3 if row["sup_sys_chk"] == "비상" else 0},
    {"name": "cof_sys_minus", "formula": lambda row: row["install_building_minus"] + row["sup_sys_chk_minus"]},
    {"name": "prod_chk_minus", "formula": lambda row: -4 if row["prod_chk"] == "생산" else 0},
    {"name": "op_chk", "formula": lambda row: _PANEL_GRADE.get(row["op_chk_type"])},
    {"name": "op_chk_minus", "formula": lambda row: _OP_CHK.get(row["op_chk"], 0)},
    {"name": "replace_chk_minus", "formula": replace_chk_minus_cal},
    {"name": "cof_cost_minus", "formula": lambda row: row["prod_chk_minus"] + row["op_chk_minus"] + row["replace_chk_minus"]},
    {"name": "replace_time_chk", "formula": lambda row: _REPLACE_TIME.get(row["op_chk_type"])},
    {"name": "replace_time_chk_minus", "formula": replace_time_chk_minus_cal},
    {"name": "cof_recov_minus", "formula": lambda row: row["replace_time_chk_minus"]},
    {"name": "cof_minus", "formula": lambda row: row["cof_sys_minus"] + row["cof_cost_minus"] + row["cof_recov_minus"]},
    {"name": "cof", "formula": lambda row: 100 + row["cof_minus"]},
    {"name": "operation_start_year", "formula": lambda row: row["operation_start_time"].year},
    {"name": "reliability_minus", "formula": lambda row: _RELIABILITY.get(row["reliability"], -8)},
    {"name": "ato_minus", "formula": lambda row: 0 if row["ato"] == "적용" else -4},
    {"name": "dof_sys_minus", "formula": lambda row: row["reliability_minus"] + row["ato_minus"]},
    {"name": "cb_inspect_minus", "formula": lambda row: -2 if row["cb_inspect"] == "미실시" else 0},
    {"name": "relay_chk_minus", "formula": lambda row: -1 if row["relay_chk"] == "미실시" else 0},
    {"name": "online_diag_minus", "formula": lambda row: -2 if row["online_diag"] == "미적용" else 0},
    {"name": "dof_cost_minus", "formula": lambda row: row["cb_inspect_minus"] + row["relay_chk_minus"]
                                                     + row["online_diag_minus"]},
    {"name": "part_shortage", "formula": part_shortage_cal},
    {"name": "part_shortage_minus", "formula": lambda row: _PART_SHORTAGE.get(row["part_shortage"], 0)},
    {"name": "ct_use", "formula": lambda row: "미적용" if row["operation_start_year"] < 2010 else "적용"},
    {"name": "ct_use_minus", "formula": lambda row: -1 if row["ct_use"] == "미적용" else 0},
    {"name": "longlife_fan_use", "formula": lambda row: "미적용" if row["operation_start_year"] < 2015 else "적용"},
    {"name": "lighting_use", "formula": lambda row: "미적용" if row["operation_start_year"] < 2018 else "적용"},
    {"name": "spec_use_minus", "formula": lambda row: 0 if row["longlife_fan_use"] == "적용" else -1},
    {"name": "spec_use2_minus", "formula": lambda row: 0 if row["lighting_use"] == "적용" else -1},
    {"name": "dof_recov_minus", "formula": lambda row: row["part_shortage_minus"] + row["ct_use_minus"]
                                                      + row["spec_use_minus"] + row["spec_use2_minus"]},
    {"name": "dof_minus", "formula": lambda row: row["dof_sys_minus"] + row["dof_cost_minus"] + row["dof_recov_minus"]},
    {"name": "dof", "formula": lambda row: 100 + row["dof_minus"]},
    {"name": "total_score", "formula": lambda row: 0.5 * row["pof"] + 0.3 * row["cof"] + 0.2 * row["dof"]},
]


def calculate(input_row: dict, as_of: date | None = None) -> dict:
    """input_row(INPUT_COLUMNS 값들)를 받아 전체 계산 컬럼을 더한 dict를 반환한다.
    원본을 바꾸지 않도록 복사본에 계산한다. as_of는 계산 기준일(기본 오늘)."""
    # N/A(null) 입력을 읽는 공식은 감점 0 / 파생값 null — app/equipment_types/na.py (Stage 11)
    row = evaluate(input_row, CALCULATED_COLUMNS, as_of)
    # 원본에 전압 입력이 없다 — 공통 equipment.voltage(필수)에는 0을 넣는다(Stage 10-0, 화면 미표시).
    row["voltage"] = 0
    return row


# ------------------------------------------------------------------
# 3. DB 적재 (EF4 전용 테이블)
# ------------------------------------------------------------------
_SCORE_DETAIL_FIELDS = [
    c.name for c in SwitchgearScoreDetail.__table__.columns if c.name not in ("equipment_id", "computed_at")
]

# 입력 컬럼 이름 = 테이블 컬럼 이름(원본 → DB 그대로 저장). 시점 컬럼은 계산 기준일(today).
_INPUTS_BY_MODEL = {
    SwitchgearSpec: ("eqp_id_name", "eqp_building", "eqp_disting", "eqp_floor", "install_building"),
    SwitchgearCondition: (
        "part_thermal_chk", "part_thermal_chk2", "part_thermal_chk3", "part_thermal_chk4",
        "elec_room_avg_temp", "temp_diff_chk", "max_temp_chk", "load_chk",
        "ex_box_chk", "noise_chk", "bolt_chk", "cb_ctrl_chk",
    ),
    SwitchgearConsequenceAttribute: ("sup_sys_chk", "prod_chk", "op_chk_type", "replace_chk"),
    SwitchgearDesignAttribute: ("reliability", "ato", "cb_inspect", "relay_chk", "online_diag", "part_shortage_type"),
}
_TIME_COLUMN = {SwitchgearSpec: "updated_at", SwitchgearCondition: "measured_at",
                SwitchgearConsequenceAttribute: "updated_at", SwitchgearDesignAttribute: "updated_at"}


async def ingest_domain(row: dict, equipment_id: int, session: AsyncSession) -> None:
    """calculate()가 만든 flat dict에서 EF4 전용 테이블들에 upsert한다. commit하지 않는다."""
    for model, names in _INPUTS_BY_MODEL.items():
        await session.merge(
            model(equipment_id=equipment_id, **{_TIME_COLUMN[model]: row["today"]}, **{n: row[n] for n in names})
        )
    await ingest_scores(row, equipment_id, session)


async def ingest_scores(row: dict, equipment_id: int, session: AsyncSession) -> None:
    """계산 결과 테이블만 upsert한다 — 점수 갱신(app/services/score_refresh_service.py)은 입력 테이블을 건드리지 않고
    이것만 부른다(2026-11-19, Stage 21-1). commit하지 않는다."""
    # 계산 컬럼 이름 = 테이블 컬럼 이름이라 그대로 옮긴다.
    await session.merge(
        SwitchgearScoreDetail(equipment_id=equipment_id, **{name: row[name] for name in _SCORE_DETAIL_FIELDS})
    )


# ------------------------------------------------------------------
# 4. 조회
# ------------------------------------------------------------------
# 감점 항목 메타데이터 — 원본 계산 라벨에서 "감점"을 뗀 표현, 그룹은 원본 소계(접두어 제외).
BREAKDOWN = {
    "pof": [
        {"field": "age_minus", "label": "경과년수", "group": "내구성"},
        {"field": "cb_stat_minus", "label": "차단기고장확률", "group": "내구성"},
        {"field": "part_thermal_chk_minus", "label": "각종부품열화여부", "group": "열적"},
        {"field": "elec_room_avg_temp_minus", "label": "전기실온도", "group": "열적"},
        {"field": "temp_diff_chk_minus", "label": "각상별온도편차", "group": "열적"},
        {"field": "max_temp_chk_minus", "label": "차단기CLIP최고온도", "group": "열적"},
        {"field": "load_minus", "label": "부하율", "group": "열적"},
        {"field": "ex_box_chk_minus", "label": "외함정상상태확인", "group": "물리적"},
        {"field": "noise_chk_minus", "label": "차단기소음", "group": "물리적"},
        {"field": "bolt_chk_minus", "label": "모선부(접촉부)BOLT풀림", "group": "물리적"},
        {"field": "cb_ctrl_chk_minus", "label": "차단기장기미조작(3년이내)", "group": "물리적"},
    ],
    "cof": [
        {"field": "install_building_minus", "label": "설치건물", "group": "계통"},
        {"field": "sup_sys_chk_minus", "label": "공급계통", "group": "계통"},
        {"field": "prod_chk_minus", "label": "생산/비생산", "group": "비용"},
        {"field": "op_chk_minus", "label": "계통내판넬구분", "group": "비용"},
        {"field": "replace_chk_minus", "label": "교체비용", "group": "비용"},
        {"field": "replace_time_chk_minus", "label": "설비교체기간", "group": "기간"},
    ],
    "dof": [
        {"field": "reliability_minus", "label": "공급신뢰도(이중화여부)", "group": "계통"},
        {"field": "ato_minus", "label": "ATO구성여부", "group": "계통"},
        {"field": "cb_inspect_minus", "label": "차단기정밀점검", "group": "비용"},
        {"field": "relay_chk_minus", "label": "계전기점검", "group": "비용"},
        {"field": "online_diag_minus", "label": "온라인진단", "group": "비용"},
        {"field": "part_shortage_minus", "label": "부품단종여부", "group": "복구시간"},
        {"field": "ct_use_minus", "label": "관통형CT적용", "group": "복구시간"},
        {"field": "spec_use_minus", "label": "스펙강화(장수명FAN)", "group": "복구시간"},
        {"field": "spec_use2_minus", "label": "스펙강화(조명등)", "group": "복구시간"},
    ],
}

# 지표설명 상세 페이지의 계산식(Stage 22-11) — 실제 계산과 같은지 tests/test_formula_docs.py가 확인한다.
FORMULA_DOCS = [
    # POF — 내구성
    fd.age_item(),
    fd.expr(
        "cb_stat_minus", fd.weibull_tex("39.24", "7.03", "3"), inputs=["operation_start_time"],
        symbols=[{"sym": "t", "label": "사용년수"}, {"sym": "η, β", "label": "와이블 척도 39.24년 · 형상 7.03"}],
        examples=[fd.example(f"사용 {n}년 → {fd.signed(v)}", v, as_of=fd.EXAMPLE_AS_OF,
                             operation_start_time=date(fd.EXAMPLE_AS_OF.year - n, 1, 1))
                  for n, v in ((20, -2.6), (30, -42.2), (35, -108.3))],
        note="형상 계수가 커서 30년 무렵부터 감점이 빠르게 커집니다. 상한은 없습니다(최대 −300).",
    ),
    # POF — 열적
    {
        **fd.mapping("part_thermal_chk_minus", "part_thermal_chk_total", {"양호": 0, "불량": -1}, default=-1),
        "inputs": list(PART_THERMAL_FIELDS),
        "note": "BUSBAR/고압케이블·CT/PT(GPT)·S.A·제어회로 4칸 중 하나라도 불량이면 종합 불량입니다. "
                "N/A 칸은 빼고 판정하고, 4칸이 모두 N/A면 감점 0입니다.",
    },
    fd.expr(
        "elec_room_avg_temp_minus",
        [r"\text{감점} = \begin{cases} -(T - 30) \times 2 & T > 30 \\ 0 & T \le 30 \end{cases}"],
        inputs=["elec_room_avg_temp"], symbols=[{"sym": "T", "label": "전기실평균온도(℃)"}],
        examples=[fd.example("33℃ → −6", -6.0, elec_room_avg_temp=33), fd.example("25℃ → 0", 0.0, elec_room_avg_temp=25)],
    ),
    fd.steps("temp_diff_chk_minus", "temp_diff_chk", [(10, -4), (5, -2)], var_label="각상별온도편차", unit="℃"),
    fd.steps("max_temp_chk_minus", "max_temp_chk", [(70, -8), (50, -4)], var_label="차단기CLIP최고온도", unit="℃"),
    fd.steps("load_minus", "load_chk", [(90, -6), (70, -4), (50, -2)], var_label="부하율", unit="%"),
    # POF — 물리적
    fd.mapping("ex_box_chk_minus", "ex_box_chk", {"양호": 0, "불량": -1}, default=-1),
    fd.mapping("noise_chk_minus", "noise_chk", {"양호": 0, "불량": -1}, default=-1),
    fd.mapping("bolt_chk_minus", "bolt_chk", {"양호": 0, "불량": -1}, default=-1),
    fd.mapping("cb_ctrl_chk_minus", "cb_ctrl_chk", {"A": 0, "B": -2},
               note="A = 3년 이내 조작, B = 3년 넘게 조작하지 않음(장기미조작)."),
    # COF — 계통
    fd.mapping("install_building_minus", "install_building",
               {"FAB동": -12, "UT동": -8, "GCS동": -8, "변전소": -8, "그린동": -4, "사무동": 0, "기타": 0}),
    fd.mapping("sup_sys_chk_minus", "sup_sys_chk", {"비상": -3, "일반": 0}),
    # COF — 비용
    fd.mapping("prod_chk_minus", "prod_chk", {"생산": -4, "비생산": 0}),
    fd.mapping("op_chk_minus", "op_chk_type", {p: _OP_CHK[_PANEL_GRADE[p]] for p in PANEL_TYPES},
               note="판넬구분으로 등급을 정합니다 — K단 메인 A(−8) · K단 Feeder·Q단 메인 B(−6) · Q단 Feeder C(−4) · "
                    "ECB(ATO용) D(−2) · ECB·DS E(0)."),
    fd.steps("replace_chk_minus", "replace_chk", [(1, -6), (0.5, -2)], var_label="교체비용점검결과"),
    # COF — 기간
    fd.mapping("replace_time_chk_minus", "op_chk_type",
               {p: replace_time_chk_minus_cal({"replace_time_chk": _REPLACE_TIME[p]}) for p in PANEL_TYPES},
               note="판넬구분으로 설비교체기간을 정합니다 — DS 2개월 · Q단 Feeder 4개월 · 그 밖 6개월. "
                    "감점은 1개월 이하 0 · 2개월 이하 −2 · 4개월 이하 −4 · 그보다 길면 −6."),
    # DOF — 계통
    fd.mapping("reliability_minus", "reliability", {"A": 0, "B": -4, "C": -8}, default=-8,
               note="A = N+N, B = N+1, C = 미적용."),
    fd.mapping("ato_minus", "ato", {"미적용": -4, "적용": 0}, default=-4),
    # DOF — 비용
    fd.mapping("cb_inspect_minus", "cb_inspect", {"미실시": -2, "실시": 0}),
    fd.mapping("relay_chk_minus", "relay_chk", {"미실시": -1, "실시": 0}),
    fd.mapping("online_diag_minus", "online_diag", {"미적용": -2, "적용": 0}),
    # DOF — 복구시간
    fd.expr(
        "part_shortage_minus",
        [r"\text{등급} = \begin{cases} A & \text{DS, 또는 Q단 Feeder이고 가동 연도} \ge 2003 \\"
         r" C & \text{그 밖의 판넬이고 가동 연도} < 2000 \\ B & \text{그 밖} \end{cases}",
         r"\text{감점} = A\ 0,\quad B\ {-2},\quad C\ {-4}"],
        inputs=["part_shortage_type", "operation_start_time"],
        table={"columns": ["부품단종여부구분", "가동 연도", "등급", "감점"],
               "rows": [["DS", "상관없음", "A", "0"], ["Q단 Feeder", "2003년 이후", "A", "0"],
                        ["Q단 Feeder", "2003년 이전", "B", "−2"],
                        ["K단 메인·K단 Feeder·Q단 메인·ECB(ATO용)·ECB", "2000년 이후", "B", "−2"],
                        ["K단 메인·K단 Feeder·Q단 메인·ECB(ATO용)·ECB", "2000년 이전", "C", "−4"]]},
        examples=[fd.example("DS · 1995년 가동 → 0", 0.0, part_shortage_type="DS", operation_start_time=date(1995, 1, 1)),
                  fd.example("Q단 Feeder · 2003년 가동 → 0", 0.0, part_shortage_type="Q단 Feeder",
                             operation_start_time=date(2003, 1, 1)),
                  fd.example("Q단 Feeder · 2002년 가동 → −2", -2.0, part_shortage_type="Q단 Feeder",
                             operation_start_time=date(2002, 12, 1)),
                  fd.example("ECB · 2000년 가동 → −2", -2.0, part_shortage_type="ECB", operation_start_time=date(2000, 1, 1)),
                  fd.example("K단 메인 · 1999년 가동 → −4", -4.0, part_shortage_type="K단 메인",
                             operation_start_time=date(1999, 12, 1))],
    ),
    fd.expr(
        "ct_use_minus", [r"\text{감점} = \begin{cases} -1 & \text{가동 연도} < 2010 \\ 0 & \text{그 밖} \end{cases}"],
        inputs=["operation_start_time"],
        examples=[fd.example("2009년 가동 → −1", -1.0, operation_start_time=date(2009, 12, 1)),
                  fd.example("2010년 가동 → 0", 0.0, operation_start_time=date(2010, 1, 1))],
        note="관통형CT는 가동년월로 판정합니다(2010년 이전 설치 = 미적용).",
    ),
    fd.expr(
        "spec_use_minus", [r"\text{감점} = \begin{cases} -1 & \text{가동 연도} < 2015 \\ 0 & \text{그 밖} \end{cases}"],
        inputs=["operation_start_time"],
        examples=[fd.example("2014년 가동 → −1", -1.0, operation_start_time=date(2014, 12, 1)),
                  fd.example("2015년 가동 → 0", 0.0, operation_start_time=date(2015, 1, 1))],
        note="장수명 FAN은 가동년월로 판정합니다(2015년 이전 설치 = 미적용).",
    ),
    fd.expr(
        "spec_use2_minus", [r"\text{감점} = \begin{cases} -1 & \text{가동 연도} < 2018 \\ 0 & \text{그 밖} \end{cases}"],
        inputs=["operation_start_time"],
        examples=[fd.example("2017년 가동 → −1", -1.0, operation_start_time=date(2017, 12, 1)),
                  fd.example("2018년 가동 → 0", 0.0, operation_start_time=date(2018, 1, 1))],
        note="조명등은 가동년월로 판정합니다(2018년 이전 설치 = 미적용).",
    ),
]

_DOMAIN_MODELS = (
    SwitchgearSpec, SwitchgearCondition, SwitchgearConsequenceAttribute, SwitchgearDesignAttribute, SwitchgearScoreDetail,
)


async def _load_rows(session: AsyncSession, equipment_id: int):
    rows = [await session.get(model, equipment_id) for model in _DOMAIN_MODELS]
    return None if any(r is None for r in rows) else rows


async def load_inputs(session: AsyncSession, equipment_id: int) -> tuple[dict, date] | None:
    """저장된 값으로 calculate() 입력 행을 복원하고, 저장된 점수의 계산 기준일과 함께 돌려준다."""
    equipment = await session.get(Equipment, equipment_id)
    rows = await _load_rows(session, equipment_id)
    if equipment is None or rows is None:
        return None
    by_model = dict(zip(_DOMAIN_MODELS, rows))
    row = {
        "factory_code": equipment.factory_code,
        "EF_code": equipment.ef_code,
        "eqp_id": equipment.equipment_name,
        "operation_start_time": equipment.operation_start_time,
    }
    for model, names in _INPUTS_BY_MODEL.items():
        row.update({name: getattr(by_model[model], name) for name in names})
    return row, by_model[SwitchgearScoreDetail].today


async def last_diag_dates(session: AsyncSession, equipment_ids: list[int]) -> dict[int, date]:
    """화면의 '최근 진단일' — 원본에 진단일 입력이 없어 EF4는 점검결과 반영 기준일."""
    if not equipment_ids:
        return {}
    stmt = select(SwitchgearCondition.equipment_id, SwitchgearCondition.measured_at).where(
        SwitchgearCondition.equipment_id.in_(equipment_ids)
    )
    return dict((await session.execute(stmt)).all())


async def load_detail(session: AsyncSession, equipment_id: int) -> Ef4Detail | None:
    rows = await _load_rows(session, equipment_id)
    if rows is None:
        return None
    spec, condition, consequence, design, detail = rows
    return Ef4Detail(
        spec=SwitchgearSpecOut.model_validate(spec),
        condition=SwitchgearConditionOut.model_validate(condition),
        consequence=SwitchgearConsequenceAttributeOut.model_validate(consequence),
        design=SwitchgearDesignAttributeOut.model_validate(design),
        score_detail=SwitchgearScoreDetailOut.model_validate(detail),
    )
