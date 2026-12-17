"""Stage 10 — EF4(수배전반) 계산기·적재·임포트 검증 (Stage 32 — 2026-12-16 로직 개정 반영).

- 기준 파일(ref_data_revised/schema_eflms_subaejeon.py — 2026-12-16 사용자 개정본)과 같은 입력 → 모든 계산 컬럼이 같은지
  (ref_data/ 원본 EF4는 옛 양식이라 더는 대조하지 않는다)
- 감점 분기별 정답값(mock 범위에선 안 나오는 분기 포함)
- mock 생성값이 임포트 허용값을 통과하는지, 허용값 밖은 거부되는지
- 전압 컬럼 없는 파일 → 공통 equipment.voltage = 0
- EF1~EF3과 공존(EF4만 교체해도 다른 유형 불변), 마이그레이션 왕복
개정 항목 자체(부품열화 N/A·판넬구분·부품단종·옛 칸 건너뛰기·마이그레이션 값 변환)는 tests/test_ef4_revision_1216.py.
"""
import importlib.util
import random
import sqlite3
import sys
from datetime import date, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from app.core.config import BACKEND_DIR, get_settings
from app.db.models import (
    Equipment,
    ScoreSnapshot,
    SwitchgearCondition,
    SwitchgearConsequenceAttribute,
    SwitchgearDesignAttribute,
    SwitchgearScoreDetail,
    SwitchgearSpec,
)
from app.equipment_types import ef3_cable, ef4_switchgear
from app.services.dataset_service import count_type
from app.services.import_service import _check_allowed, import_file
from app.services.ingest import ingest_row

REF_PATH = BACKEND_DIR.parent / "ref_data_revised" / "schema_eflms_subaejeon.py"
CALC_NAMES = [c["name"] for c in ef4_switchgear.CALCULATED_COLUMNS]


@pytest.fixture(scope="module")
def ref():
    """기준 파일을 import만 한다 — __pycache__도 만들지 않는다."""
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("revised_schema_eflms_subaejeon", REF_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = prev
    return module


def _years_ago(years):
    return date.today() - timedelta(days=int(years * 365))


def _base_row(**overrides):
    """감점이 0인 기준 입력(오늘 가동 → 관통형CT·장수명FAN·조명등 모두 적용, 전부 최상) + 덮어쓸 값.
    판넬구분 DS는 등급 E(0)지만 설비교체기간 2개월(−2) — 교체기간 감점 0인 판넬은 없다."""
    row = {
        "factory_code": "H1", "EF_code": "EF4", "eqp_id": "eqp1", "eqp_id_name": "hvcb1",
        "eqp_building": "화성UT1동", "operation_start_time": date.today(),
        "part_thermal_chk": "양호", "part_thermal_chk2": "양호", "part_thermal_chk3": "양호", "part_thermal_chk4": "양호",
        "elec_room_avg_temp": 25, "temp_diff_chk": 0, "max_temp_chk": 20,
        "load_chk": 0.0, "ex_box_chk": "양호", "noise_chk": "양호", "bolt_chk": "양호", "cb_ctrl_chk": "A",
        "eqp_disting": "10U", "eqp_floor": "1F", "install_building": "사무동",
        "sup_sys_chk": "일반", "prod_chk": "비생산", "op_chk_type": "DS", "replace_chk": 0.0,
        "reliability": "A", "ato": "적용", "cb_inspect": "실시", "relay_chk": "실시", "online_diag": "적용",
        "part_shortage_type": "DS",
    }
    row.update(overrides)
    return row


# (덮어쓸 입력, 확인할 계산 컬럼, 기대값) — mock 범위에서 한 번도 안 나오는 분기(*)도 전부 포함
BRANCHES = [
    ({"operation_start_time": _years_ago(12.5)}, "age_minus", -12.5),  # 소수 그대로(2026-11-19, 원본은 floor → -12)
    ({"operation_start_time": _years_ago(12.5)}, "cb_stat_minus", -0.1),
    ({"operation_start_time": _years_ago(20)}, "cb_stat_minus", -2.6),  # 배율 3(2026-12-16, 이전 4.5 → -3.9)
    ({"operation_start_time": _years_ago(30)}, "cb_stat_minus", -42.2),  # *
    ({"part_thermal_chk": "불량"}, "part_thermal_chk_minus", -1),  # *
    ({"part_thermal_chk3": "불량"}, "part_thermal_chk_minus", -1),  # *
    ({"part_thermal_chk4": "불량"}, "part_thermal_chk_total", "불량"),  # *
    ({"elec_room_avg_temp": 30}, "elec_room_avg_temp_minus", 0), ({"elec_room_avg_temp": 31}, "elec_room_avg_temp_minus", -2),  # *
    ({"elec_room_avg_temp": 35}, "elec_room_avg_temp_minus", -10),  # *
    ({"temp_diff_chk": 5}, "temp_diff_chk_minus", 0), ({"temp_diff_chk": 6}, "temp_diff_chk_minus", -2),  # *
    ({"temp_diff_chk": 10}, "temp_diff_chk_minus", -2), ({"temp_diff_chk": 11}, "temp_diff_chk_minus", -4),  # *
    ({"max_temp_chk": 50}, "max_temp_chk_minus", 0), ({"max_temp_chk": 51}, "max_temp_chk_minus", -4),  # *
    ({"max_temp_chk": 70}, "max_temp_chk_minus", -4), ({"max_temp_chk": 71}, "max_temp_chk_minus", -8),  # *
    ({"load_chk": 50.0}, "load_minus", 0), ({"load_chk": 50.5}, "load_minus", -2),
    ({"load_chk": 70.0}, "load_minus", -2), ({"load_chk": 71.0}, "load_minus", -4),
    ({"load_chk": 90.0}, "load_minus", -4), ({"load_chk": 90.1}, "load_minus", -6),  # *
    ({"ex_box_chk": "불량"}, "ex_box_chk_minus", -1), ({"noise_chk": "불량"}, "noise_chk_minus", -1),  # *
    ({"bolt_chk": "불량"}, "bolt_chk_minus", -1),  # *
    ({"cb_ctrl_chk": "B"}, "cb_ctrl_chk_minus", -2),
    ({"install_building": "FAB동"}, "install_building_minus", -12), ({"install_building": "UT동"}, "install_building_minus", -8),
    ({"install_building": "GCS동"}, "install_building_minus", -8),  # *
    ({"install_building": "변전소"}, "install_building_minus", -8), ({"install_building": "그린동"}, "install_building_minus", -4),
    ({"install_building": "기타"}, "install_building_minus", 0),
    ({"sup_sys_chk": "비상"}, "sup_sys_chk_minus", -3), ({"prod_chk": "생산"}, "prod_chk_minus", -4),
    ({"op_chk_type": "K단 메인"}, "op_chk_minus", -8), ({"op_chk_type": "K단 Feeder"}, "op_chk_minus", -6),  # *
    ({"op_chk_type": "Q단 메인"}, "op_chk_minus", -6), ({"op_chk_type": "Q단 Feeder"}, "op_chk_minus", -4),  # *
    ({"op_chk_type": "ECB(ATO용)"}, "op_chk_minus", -2), ({"op_chk_type": "ECB"}, "op_chk_minus", 0),  # *
    ({"op_chk_type": "DS"}, "replace_time_chk_minus", -2), ({"op_chk_type": "Q단 Feeder"}, "replace_time_chk_minus", -4),
    ({"op_chk_type": "ECB"}, "replace_time_chk_minus", -6), ({"op_chk_type": "K단 메인"}, "replace_time_chk", 6),  # *
    ({"replace_chk": 0.5}, "replace_chk_minus", 0), ({"replace_chk": 0.8}, "replace_chk_minus", -2),
    ({"replace_chk": 1.2}, "replace_chk_minus", -6),
    ({"reliability": "B"}, "reliability_minus", -4), ({"reliability": "C"}, "reliability_minus", -8),
    ({"ato": "미적용"}, "ato_minus", -4),
    ({"cb_inspect": "미실시"}, "cb_inspect_minus", -2), ({"relay_chk": "미실시"}, "relay_chk_minus", -1),
    ({"online_diag": "미적용"}, "online_diag_minus", -2),
    ({"part_shortage_type": "ECB"}, "part_shortage_minus", -2),
    ({"part_shortage_type": "Q단 Feeder", "operation_start_time": date(2002, 12, 31)}, "part_shortage_minus", -2),  # *
    ({"part_shortage_type": "Q단 Feeder", "operation_start_time": date(2003, 1, 1)}, "part_shortage_minus", 0),  # *
    ({"part_shortage_type": "K단 메인", "operation_start_time": date(1999, 12, 31)}, "part_shortage_minus", -4),  # *
    ({"part_shortage_type": "ECB(ATO용)", "operation_start_time": date(2000, 1, 1)}, "part_shortage_minus", -2),  # *
    ({"part_shortage_type": "DS", "operation_start_time": date(1990, 1, 1)}, "part_shortage_minus", 0),  # *
    ({"operation_start_time": date(2009, 12, 31)}, "ct_use_minus", -1),
    ({"operation_start_time": date(2010, 1, 1)}, "ct_use_minus", 0),
    ({"operation_start_time": date(2014, 12, 31)}, "spec_use_minus", -1),  # 장수명FAN 미적용
    ({"operation_start_time": date(2015, 1, 1)}, "spec_use_minus", 0),
    ({"operation_start_time": date(2017, 12, 31)}, "spec_use2_minus", -1),  # *  조명등 미적용
    ({"operation_start_time": date(2018, 1, 1)}, "spec_use2_minus", 0),  # *
]


@pytest.mark.parametrize(("overrides", "column", "expected"), BRANCHES)
def test_deduction_branches(overrides, column, expected):
    assert ef4_switchgear.calculate(_base_row(**overrides))[column] == expected


def test_base_row_totals_and_subtotals():
    base = ef4_switchgear.calculate(_base_row(op_chk_type="ECB"))
    # 판넬 ECB: 등급 E(0) · 교체기간 6개월(−6) → COF 94, 나머지는 0
    assert (base["pof"], base["cof"], base["dof"]) == (100, 94, 100)
    aged = ef4_switchgear.calculate(_base_row(operation_start_time=_years_ago(20), load_chk=60.0))
    # 내구성 = 경과년수 + 차단기고장확률, 열적 = 부하율 등 — 원본 소계 그대로 PoF에 합산
    assert aged["durability_minus"] == -22.6 and aged["thermal_minus"] == -2  # 경과년수 -20 + 차단기 -2.6
    assert aged["pof"] == 75.4  # 100 - 22.6 - 2


def test_worst_case_scores_can_go_negative_and_are_kept():
    worst = _base_row(operation_start_time=_years_ago(38), elec_room_avg_temp=40)
    assert ef4_switchgear.calculate(worst)["pof"] < 0  # 원본대로 음수 저장(분포도에서만 0~100으로 자름)


def test_voltage_is_filled_with_zero():
    """원본에 전압 입력이 없다 — 공통 equipment.voltage(필수)에 0을 넣는다(Stage 10-0)."""
    assert "voltage" not in {c["name"] for c in ef4_switchgear.INPUT_COLUMNS}
    assert ef4_switchgear.calculate(_base_row())["voltage"] == 0


def test_matches_reference_formulas(ref):
    random.seed(20261216)
    rows = [ef4_switchgear.generate_input_row() for _ in range(300)]
    rows += [_base_row(**overrides) for overrides, _, _ in BRANCHES]
    rows += [_base_row(op_chk_type=p, part_shortage_type=p, operation_start_time=date(y, 6, 1))
             for p in ef4_switchgear.PANEL_TYPES for y in (1998, 2001, 2010)]
    for row in rows:
        ours = ef4_switchgear.calculate(row)
        theirs = dict(row)
        for col in ref.CALCULATED_COLUMNS:
            theirs[col["name"]] = col["formula"](theirs)
        for name in CALC_NAMES:
            assert ours[name] == theirs[name], (name, row)


def test_columns_match_reference_names(ref):
    assert [c["name"] for c in ef4_switchgear.INPUT_COLUMNS] == [c["name"] for c in ref.INPUT_COLUMNS]
    assert CALC_NAMES == [c["name"] for c in ref.CALCULATED_COLUMNS]


def test_breakdown_covers_every_summed_deduction_and_groups_match_subtotals():
    """메타데이터 항목 = 원본 합계식에 들어가는 감점 전부, 그룹 합 = 원본 소계."""
    bd = ef4_switchgear.BREAKDOWN
    assert (len(bd["pof"]), len(bd["cof"]), len(bd["dof"])) == (11, 6, 9)
    row = ef4_switchgear.calculate(_base_row(
        operation_start_time=date(2008, 5, 1), load_chk=90.5, bolt_chk="불량", cb_ctrl_chk="B", part_thermal_chk2="불량",
        install_building="FAB동", prod_chk="생산", op_chk_type="Q단 Feeder", reliability="B", cb_inspect="미실시",
        part_shortage_type="ECB",
    ))
    for axis in ("pof", "cof", "dof"):
        assert round(sum(row[i["field"]] for i in bd[axis]), 1) == row[f"{axis}_minus"], axis
    subtotal = {
        ("pof", "내구성"): "durability_minus", ("pof", "열적"): "thermal_minus", ("pof", "물리적"): "phy_minus",
        ("cof", "계통"): "cof_sys_minus", ("cof", "비용"): "cof_cost_minus", ("cof", "기간"): "cof_recov_minus",
        ("dof", "계통"): "dof_sys_minus", ("dof", "비용"): "dof_cost_minus", ("dof", "복구시간"): "dof_recov_minus",
    }
    for (axis, group), field in subtotal.items():
        assert round(sum(row[i["field"]] for i in bd[axis] if i["group"] == group), 1) == row[field], (axis, group)


def test_mock_rows_pass_import_validation_and_calculate():
    random.seed(7)
    for _ in range(1000):
        row = ef4_switchgear.generate_input_row()
        for col in ef4_switchgear.INPUT_COLUMNS:
            assert _check_allowed(row[col["name"]], col) is None, (col["name"], row[col["name"]])
        calc = ef4_switchgear.calculate(row)
        assert 0 <= calc["pof"] <= 100 and 0 <= calc["cof"] <= 100 and 0 <= calc["dof"] <= 100


# ------------------------------------------------------------------ 임포트
def _fmt(v):
    return v.isoformat() if isinstance(v, date) else str(v)


def _write_ef4_dat(tmp_path, rows, name="ef4.dat"):
    names = [c["name"] for c in ef4_switchgear.INPUT_COLUMNS]
    lines = ["\t".join(names)] + ["\t".join(_fmt(r[n]) for n in names) for r in rows]
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


async def test_import_valid_ef4_file_fills_all_switchgear_tables(session_factory, tmp_path):
    rows = [ef4_switchgear.generate_input_row() for _ in range(4)]
    async with session_factory() as session:
        result = await import_file(_write_ef4_dat(tmp_path, rows), "EF4", session)
        assert result.ok, (result.file_errors, result.row_errors)
        assert result.imported_rows == 4
        for model in (SwitchgearSpec, SwitchgearCondition, SwitchgearConsequenceAttribute,
                      SwitchgearDesignAttribute, SwitchgearScoreDetail):
            assert await session.scalar(select(func.count()).select_from(model)) == 4, model.__tablename__
        stored = (await session.execute(select(Equipment).where(Equipment.ef_code == "EF4"))).scalars().all()
        assert sorted(e.equipment_name for e in stored) == sorted(r["eqp_id"] for r in rows)  # 설비코드 = 설비명
        assert {e.voltage for e in stored} == {0}  # 파일에 전압 컬럼이 없다
        names = (await session.execute(select(SwitchgearSpec.eqp_id_name))).scalars().all()
        assert sorted(names) == sorted(r["eqp_id_name"] for r in rows)


@pytest.mark.parametrize(
    ("column", "bad_value", "reason_part"),
    [
        ("part_thermal_chk", "이상", "허용값 아님"),   # 원본은 '양호' 외 전부 감점 → 오타도 감점됨
        ("part_thermal_chk3", "이상", "허용값 아님"),
        ("install_building", "UT 동", "허용값 아님"),  # 원본은 모르는 건물을 조용히 0점
        ("reliability", "O", "허용값 아님"),           # 옛 O/X(2026-12-16부터 A/B/C)
        ("cb_ctrl_chk", "a", "허용값 아님"),           # 소문자
        ("op_chk_type", "Q단Feeder", "허용값 아님"),   # 원본은 모르는 판넬을 등급 ""로
        ("part_shortage_type", "공급가능", "허용값 아님"),  # 옛 값
        ("cb_inspect", "실시함", "허용값 아님"),
        ("load_chk", -0.1, "미만"),
        ("eqp_building", "", "빈 값"),
        ("eqp_id", "", "빈 값"),
    ],
)
async def test_import_rejects_out_of_range_values(session_factory, tmp_path, column, bad_value, reason_part):
    rows = [ef4_switchgear.generate_input_row() for _ in range(3)]
    rows[1][column] = bad_value
    async with session_factory() as session:
        result = await import_file(_write_ef4_dat(tmp_path, rows), "EF4", session)
        assert not result.ok
        assert [(e.row_number, e.column) for e in result.row_errors] == [(3, column)]
        assert reason_part in result.row_errors[0].reason
        assert await count_type(session, "EF4") == 0


async def test_import_rejects_decimal_temperature_as_int_column(session_factory, tmp_path):
    """온도는 원본 양식대로 int(2026-10-29 결정) — 소수는 줄 번호와 함께 거부된다."""
    rows = [ef4_switchgear.generate_input_row() for _ in range(2)]
    rows[0]["max_temp_chk"] = 25.5
    async with session_factory() as session:
        result = await import_file(_write_ef4_dat(tmp_path, rows), "EF4", session)
        assert not result.ok
        assert [(e.row_number, e.column) for e in result.row_errors] == [(2, "max_temp_chk")]


# ------------------------------------------------------------------ 다른 유형과 공존
async def _others_fingerprint(session):
    rows = (
        await session.execute(
            select(Equipment.equipment_id, Equipment.ef_code, Equipment.equipment_name, ScoreSnapshot.total_score)
            .join(ScoreSnapshot, ScoreSnapshot.equipment_id == Equipment.equipment_id)
            .where(Equipment.ef_code != "EF4")
            .order_by(Equipment.equipment_id)
        )
    ).all()
    return rows


async def test_ef4_replace_import_keeps_other_types_intact(client, session_factory, tmp_path):
    async with session_factory() as session:
        for _ in range(2):
            await ingest_row(ef3_cable.calculate(ef3_cable.generate_input_row()), session)
        for _ in range(5):
            await ingest_row(ef4_switchgear.calculate(ef4_switchgear.generate_input_row()), session)
        await session.commit()
        before = await _others_fingerprint(session)
        assert {r.ef_code for r in before} == {"EF1", "EF3"} and await count_type(session, "EF4") == 5

        real_rows = [ef4_switchgear.generate_input_row() for _ in range(2)]
        result = await import_file(_write_ef4_dat(tmp_path, real_rows), "EF4", session, replace=True)

        assert result.ok and result.replaced_rows == 5 and result.imported_rows == 2
        assert await count_type(session, "EF4") == 2
        assert await session.scalar(select(func.count()).select_from(SwitchgearScoreDetail)) == 2
        assert await _others_fingerprint(session) == before


async def test_ef4_detail_and_metadata_api(client, session_factory):
    async with session_factory() as session:
        eq_id = await ingest_row(ef4_switchgear.calculate(ef4_switchgear.generate_input_row()), session)
        await session.commit()

    body = (await client.get(f"/api/equipment/{eq_id}")).json()
    assert body["ef_code"] == "EF4" and body["ef_name"] == "수배전반"
    td = body["type_detail"]
    assert td["ef_code"] == "EF4"
    assert {"spec", "condition", "consequence", "design", "score_detail"} <= td.keys()
    assert {"eqp_id_name", "eqp_building", "eqp_floor", "eqp_disting"} <= td["spec"].keys()
    assert len(body["projection"]) > 1  # 저장값으로 복원한 입력으로 5년 예측이 계산된다

    items = (await client.get("/api/equipment", params={"ef_code": "EF4"})).json()
    assert [i["ef_code"] for i in items] == ["EF4"]
    assert items[0]["last_diag_date"] == date.today().isoformat()  # 점검결과 반영 기준일
    types = {t["ef_code"]: t for t in (await client.get("/api/equipment-types")).json()}
    assert types["EF4"]["equipment_count"] == 1
    assert types["EF4"]["breakdown"]["pof"][0] == {"field": "age_minus", "label": "경과년수", "group": "내구성", "summed": True}


# ------------------------------------------------------------------ 마이그레이션
def test_switchgear_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "switchgear_migrate.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def tables():
        with sqlite3.connect(db_path) as conn:
            return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        switchgear_tables = {m.__tablename__ for m in ef4_switchgear.DOMAIN_TABLES}

        command.upgrade(cfg, "head")
        assert switchgear_tables <= tables()

        command.downgrade(cfg, "90a898f21182")
        assert not switchgear_tables & tables()
        assert {"cable_spec", "gis_operation", "transformer_spec", "equipment"} <= tables()

        command.upgrade(cfg, "head")
        assert switchgear_tables <= tables()
    finally:
        get_settings.cache_clear()
