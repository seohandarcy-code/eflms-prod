"""Stage 8-3 — EF2(GIS) 계산기·적재·임포트 검증.

- 기준 파일(ref_data_revised/schema_eflms_gis.py — 2026-12-07 사용자 GIS 로직 개정본)과 같은 입력 → 모든 계산
  컬럼이 같은지. 개정으로 ref_data/ 원본 EF2는 옛 양식이 되어 더는 대조하지 않는다(EF3 Stage 22와 같은 방식).
  기준 파일에는 시스템 결정(감점 소수 계산, `cb_op_char_over` 미사용, 경과연수 전기적 합산)이 이미 들어 있다.
- 감점 분기별 정답값(mock 범위에선 안 나오는 분기 포함)
- mock 생성값이 임포트 허용값을 통과하는지, 허용값 밖은 거부되는지
- EF1과 공존(EF2만 교체해도 EF1 불변), 8-4 전 조회 API 안전장치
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
    EquipmentExtraAttribute,
    GisConsequenceAttribute,
    GisDesignAttribute,
    GisDiagnosis,
    GisOperation,
    GisScoreDetail,
    GisSf6Reading,
    ScoreSnapshot,
    TransformerSpec,
)
from app.equipment_types import ef2_gis
from app.equipment_types.rounding import round1
from app.services.dataset_service import count_type
from app.services.import_service import _check_allowed, import_file
from app.services.ingest import ingest_row

REF_PATH = BACKEND_DIR.parent / "ref_data_revised" / "schema_eflms_gis.py"
CALC_NAMES = [c["name"] for c in ef2_gis.CALCULATED_COLUMNS]
# 쓰지 않기로 해서 뺀 원본 입력 — 옛 양식 파일에 있으면 임포트가 건너뛴다(2026-10-19, 2026-12-07)
REMOVED_INPUTS = ("cb_op_char_over", "cb_op_num")


@pytest.fixture(scope="module")
def ref():
    """기준 파일을 import만 한다 — __pycache__도 만들지 않는다."""
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("revised_schema_eflms_gis", REF_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = prev
    return module


def _ref_calculate(ref, row):
    row = dict(row)
    for col in ref.CALCULATED_COLUMNS:
        row[col["name"]] = col["formula"](row)
    return row


def _base_row(**overrides):
    """감점이 하나도 없는 기준 입력(오늘 가동 = 경과연수 0, 수분 ≤150, 전부 최상 등급) + 덮어쓸 값."""
    row = {
        "factory_code": "H1", "EF_code": "EF2", "gis_name": "cb1", "voltage": 154000,
        "operation_start_time": date.today(),
        "rated_trip_count": 0, "cum_trip_current": 0, "load_percent": 0.0,
        "leakage_curr": 0.0, "bush_cor_diag": "C", "part_dischar_pat": "N", "sf6_diag_time": date(2024, 11, 1), "sf6_so2": 0.0,
        "sf6_leak": "없음", "sf6_h2o": 100.0, "sf6_purity": 99.9, "elec_room_max_temp": 25,
        "in_vol": "C", "capa_times_load": "E", "fire_spread": "C", "env_loc": "C", "emerge_resp_pat": "E",
        "rep_cost": "E", "rep_time": "E", "cb_op_type": "C", "in_line_num": "C", "ato": "Y", "reliability": "B",
        "online_diag": "D", "offline_diag": "Y", "tbm": "Y", "conn_rev": "Y", "leak_str": "Y",
        "oring_str": "B", "insul_str": "Y", "vt_la_str": "Y",
    }
    row.update(overrides)
    return row


# (덮어쓸 입력, 확인할 계산 컬럼, 기대값) — mock 범위에서 한 번도 안 나오는 분기(*)도 전부 포함
BRANCHES = [
    ({"rated_trip_count": 4}, "rated_trip_count_minus", 0), ({"rated_trip_count": 5}, "rated_trip_count_minus", -6),
    ({"rated_trip_count": 10}, "rated_trip_count_minus", -12),
    ({"cum_trip_current": 24}, "cum_trip_current_minus", 0), ({"cum_trip_current": 25}, "cum_trip_current_minus", -8),
    ({"cum_trip_current": 101}, "cum_trip_current_minus", -8), ({"cum_trip_current": 102}, "cum_trip_current_minus", -12),
    ({"cum_trip_current": 501}, "cum_trip_current_minus", -16),
    # 소수값(2026-10-19 float 전환)
    ({"cum_trip_current": 24.9}, "cum_trip_current_minus", 0), ({"cum_trip_current": 25.0}, "cum_trip_current_minus", -8),
    ({"cum_trip_current": 101.5}, "cum_trip_current_minus", -12),
    ({"operation_start_time": date.today() - timedelta(days=int(12.5 * 365))}, "age_minus", -12.5),  # 소수 그대로(2026-11-19, 원본은 floor → -12)
    ({"operation_start_time": date.today() - timedelta(days=12 * 365)}, "gis_elec_minus", -12),
    ({"load_percent": 70.0}, "load_minus", 0), ({"load_percent": 70.1}, "load_minus", -10),
    ({"load_percent": 80.1}, "load_minus", -20), ({"load_percent": 90.1}, "load_minus", -30),
    ({"leakage_curr": 0.53}, "leakage_curr_minus", 0), ({"leakage_curr": 0.54}, "leakage_curr_minus", -6),  # *
    ({"voltage": 345000, "leakage_curr": 1.19}, "leakage_curr_minus", 0),
    ({"voltage": 345000, "leakage_curr": 1.2}, "leakage_curr_minus", -6),  # *
    # 옥외부싱 코로나진단(2026-12-07) — 전기적 감점에 합산
    ({"bush_cor_diag": "A"}, "bush_cor_diag_minus", -6), ({"bush_cor_diag": "B"}, "bush_cor_diag_minus", -3),
    ({"bush_cor_diag": "A"}, "gis_elec_minus", -6),
    ({"part_dischar_pat": "Y"}, "part_dischar_minus", -15),
    # SF6 (*) — 수분 ≤150이면 순도 무시(원본대로), so2·누기는 별도 합산
    ({"sf6_h2o": 150.0, "sf6_purity": 90.0}, "sf6_minus", 0),
    ({"sf6_h2o": 151.0, "sf6_purity": 99.0}, "sf6_minus", -10),
    ({"sf6_h2o": 151.0, "sf6_purity": 95.0}, "sf6_minus", -15),
    ({"sf6_h2o": 301.0, "sf6_purity": 99.0}, "sf6_minus", -15),
    ({"sf6_so2": 1.0}, "sf6_minus", -20), ({"sf6_leak": "있음"}, "sf6_minus", -12),
    ({"sf6_so2": 1.0, "sf6_leak": "있음", "sf6_h2o": 400.0}, "sf6_minus", -47),
    ({"elec_room_max_temp": 29}, "elec_room_minus", 0), ({"elec_room_max_temp": 30}, "elec_room_minus", -4),  # *
    ({"in_vol": "A"}, "in_vol_minus", -16), ({"in_vol": "B"}, "in_vol_minus", -8),
    ({"capa_times_load": "A"}, "productivity_minus", -16), ({"capa_times_load": "D"}, "productivity_minus", -4),
    ({"fire_spread": "A"}, "fire_spread_minus", -6), ({"fire_spread": "B"}, "fire_spread_minus", -3),  # B는 2026-12-07부터 -3
    ({"env_loc": "A"}, "env_minus", -6), ({"env_loc": "B"}, "env_minus", -3),
    ({"emerge_resp_pat": "A"}, "emerge_resp_minus", -6), ({"emerge_resp_pat": "D"}, "emerge_resp_minus", -1),
    ({"rep_cost": "A"}, "rep_cost_minus", -8), ({"rep_cost": "D"}, "rep_cost_minus", -2),
    ({"rep_time": "A"}, "rep_time_minus", -4), ({"rep_time": "D"}, "rep_time_minus", -1),
    ({"cb_op_type": "A"}, "cb_op_type_minus", -8), ({"cb_op_type": "B"}, "cb_op_type_minus", -4),  # 2026-12-07
    ({"in_line_num": "A"}, "in_line_minus", -30), ({"in_line_num": "B"}, "in_line_minus", -15),  # *
    ({"ato": "N"}, "ato_minus", -30),  # *
    ({"reliability": "A"}, "reliability_minus", -16),
    ({"online_diag": "A"}, "online_diag_minus", -15), ({"online_diag": "C"}, "online_diag_minus", -5),
    ({"offline_diag": "N"}, "offline_diag_minus", -15), ({"tbm": "N"}, "tbm_minus", -12),  # *(tbm)
    ({"conn_rev": "N"}, "conn_rev_minus", -4), ({"leak_str": "N"}, "leak_str_minus", -4),
    ({"oring_str": "A"}, "oring_str_minus", -4), ({"oring_str": "A"}, "dof_minus", -4),  # 2026-12-07
    ({"insul_str": "N"}, "insul_str_minus", -4), ({"vt_la_str": "N"}, "vt_la_minus", -3),
]


@pytest.mark.parametrize(("overrides", "column", "expected"), BRANCHES)
def test_deduction_branches(overrides, column, expected):
    assert ef2_gis.calculate(_base_row(**overrides))[column] == expected


def test_aging_and_totals_at_30_years():
    row = ef2_gis.calculate(_base_row(operation_start_time=date.today() - timedelta(days=30 * 365)))
    assert row["operation_year"] == 30.0
    assert row["age_minus"] == -30
    assert row["cb_stat_minus"] == -5.8     # e^-((30/72)^3.21) = 0.9416 → -5.84(소수 그대로, 2026-11-19)
    assert row["insul_stat_minus"] == -4.9  # e^-((30/4199)^0.75) = 0.9757, ×2 → -4.85
    assert row["gis_mech_minus"] == -10.7
    # age_minus는 전기적 감점에 합산한다(2026-10-19, 원본은 미합산) — 고장확률 감점과 함께 깎인다
    assert row["gis_elec_minus"] == -30
    assert row["pof"] == 59.3  # 100 - 10.7 - 30
    assert row["cof"] == 100 and row["dof"] == 100
    assert row["total_score"] == 79.7  # 0.5 × 59.3 + 30 + 20 = 79.65 → 엑셀식 반올림


def test_worst_case_scores_can_go_negative_and_are_kept():
    worst = _base_row(
        cb_op_type="A", in_line_num="A", ato="N", reliability="A", online_diag="A", offline_diag="N", tbm="N",
        conn_rev="N", leak_str="N", oring_str="A", insul_str="N", vt_la_str="N",
    )
    assert ef2_gis.calculate(worst)["dof"] == 100 - 145  # 원본대로 음수 그대로 저장(차트만 클램프)


def test_matches_reference_formulas(ref):
    random.seed(20261016)
    rows = [ef2_gis.generate_input_row() for _ in range(300)]
    rows += [_base_row(**overrides) for overrides, _, _ in BRANCHES]
    rows.append(_base_row(operation_start_time=date.today() - timedelta(days=45 * 365)))
    for row in rows:
        ours = ef2_gis.calculate(row)
        theirs = _ref_calculate(ref, row)
        for name in CALC_NAMES:
            assert ours[name] == theirs[name], (name, row)


def test_age_minus_is_added_to_electrical():
    """ref_data/ 원본은 age_minus를 계산만 하고 더하지 않았다 — 우리는 전기적 감점에 더해 PoF·전체 점수가 그만큼 내려간다."""
    row = _base_row(operation_start_time=date.today() - timedelta(days=20 * 365))
    ours = ef2_gis.calculate(row)
    assert ours["age_minus"] == -20 and ours["gis_elec_minus"] == -20
    # 원본 PoF엔 경과연수가 없다 — 우리 PoF = 100 + 기계적 + (경과연수 -20) + 화학적
    assert ours["pof"] == round1(100 + ours["gis_mech_minus"] - 20 + ours["gis_chem_minus"])
    assert {"field": "age_minus", "label": "경과연수", "group": "전기적"} in ef2_gis.BREAKDOWN["pof"]


def test_input_columns_match_reference_names(ref):
    """입력·계산 컬럼 이름과 순서가 기준 파일 그대로, 라벨도 같다(leak_str = 연간누기음강화)."""
    assert [c["name"] for c in ef2_gis.INPUT_COLUMNS] == [c["name"] for c in ref.INPUT_COLUMNS]
    assert {c["name"]: c["label"] for c in ef2_gis.INPUT_COLUMNS} == {c["name"]: c["label"] for c in ref.INPUT_COLUMNS}
    assert CALC_NAMES == [c["name"] for c in ref.CALCULATED_COLUMNS]
    assert ef2_gis.IGNORED_COLUMNS == REMOVED_INPUTS


def test_removed_inputs_no_longer_affect_score():
    """CB 동작특성(옛 원본 Y면 -9)·차단기동작횟수(옛 원본 2000회 이상 -8)는 값이 있어도 무시한다."""
    ours = ef2_gis.calculate(_base_row(cb_op_char_over="Y", cb_op_num=5000))
    assert "cb_op_char_over_minus" not in ours and "cb_op_num_minus" not in ours
    assert ours["gis_mech_minus"] == ours["gis_elec_minus"] == 0 and ours["pof"] == 100
    fields = {item["field"] for items in ef2_gis.BREAKDOWN.values() for item in items}
    assert not fields & {"cb_op_char_over_minus", "cb_op_num_minus"}
    assert {"bush_cor_diag_minus", "cb_op_type_minus", "oring_str_minus"} <= fields


def test_mock_rows_pass_import_validation_and_calculate():
    random.seed(7)
    for _ in range(1000):
        row = ef2_gis.generate_input_row()
        for col in ef2_gis.INPUT_COLUMNS:
            assert _check_allowed(row[col["name"]], col) is None, (col["name"], row[col["name"]])
        calc = ef2_gis.calculate(row)
        assert 0 <= calc["pof"] <= 100 and 0 <= calc["cof"] <= 100 and 0 <= calc["dof"] <= 100
        # mock은 화학적 감점(부분방전·전기실 온도·SF6)이 나오지 않게 생성한다(2026-10-19)
        assert calc["part_dischar_minus"] == calc["elec_room_minus"] == calc["gis_chem_minus"] == 0


# ------------------------------------------------------------------ 임포트
def _fmt(v):
    return v.isoformat() if isinstance(v, date) else str(v)


def _write_ef2_dat(tmp_path, rows, name="ef2.dat"):
    names = [c["name"] for c in ef2_gis.INPUT_COLUMNS]
    lines = ["\t".join(names)] + ["\t".join(_fmt(r[n]) for n in names) for r in rows]
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


async def test_import_valid_ef2_file_fills_all_gis_tables(session_factory, tmp_path):
    rows = [ef2_gis.generate_input_row() for _ in range(4)]
    async with session_factory() as session:
        result = await import_file(_write_ef2_dat(tmp_path, rows), "EF2", session)
        assert result.ok, (result.file_errors, result.row_errors)
        assert result.imported_rows == 4
        for model in (GisOperation, GisDiagnosis, GisSf6Reading, GisConsequenceAttribute, GisDesignAttribute, GisScoreDetail):
            assert await session.scalar(select(func.count()).select_from(model)) == 4, model.__tablename__
        names = (await session.execute(select(Equipment.equipment_name).where(Equipment.ef_code == "EF2"))).scalars().all()
        assert sorted(names) == sorted(r["gis_name"] for r in rows)


@pytest.mark.parametrize(
    ("column", "bad_value", "reason_part"),
    [
        ("in_vol", "c", "허용값 아님"),          # 소문자 오기
        ("voltage", 220000, "허용값 아님"),      # 154k/345k만
        ("sf6_purity", 100.5, "초과"),
        ("load_percent", -1.0, "미만"),
        ("sf6_leak", "모름", "허용값 아님"),
        ("gis_name", "", "빈 값"),
    ],
)
async def test_import_rejects_out_of_range_values(session_factory, tmp_path, column, bad_value, reason_part):
    rows = [ef2_gis.generate_input_row() for _ in range(3)]
    rows[1][column] = bad_value
    async with session_factory() as session:
        result = await import_file(_write_ef2_dat(tmp_path, rows), "EF2", session)
        assert not result.ok
        assert [(e.row_number, e.column) for e in result.row_errors] == [(3, column)]
        assert reason_part in result.row_errors[0].reason
        assert await count_type(session, "EF2") == 0


async def test_import_skips_ignored_column_from_reference_style_file(session_factory, tmp_path):
    """옛 양식 파일에는 cb_op_char_over·cb_op_num이 들어 있다 — 저장하지 않고 건너뛴다(값이 이상해도)."""
    rows = [ef2_gis.generate_input_row() for _ in range(3)]
    names = [c["name"] for c in ef2_gis.INPUT_COLUMNS]
    pos = names.index("cum_trip_current") + 1  # 원본 순서 위치
    header = ["cb_op_num"] + names[:pos] + ["cb_op_char_over"] + names[pos:]
    lines = ["\t".join(header)]
    for r, flag in zip(rows, ["Y", "N", "아무값"]):
        cells = [_fmt(r[n]) for n in names]
        lines.append("\t".join(["12"] + cells[:pos] + [flag] + cells[pos:]))
    path = tmp_path / "ref_style.dat"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    async with session_factory() as session:
        result = await import_file(str(path), "EF2", session)
        assert result.ok, (result.file_errors, result.row_errors)
        assert result.ignored_columns == ["cb_op_num", "cb_op_char_over"]
        assert result.unknown_columns == []
        assert await session.scalar(select(func.count()).select_from(EquipmentExtraAttribute)) == 0
        assert await count_type(session, "EF2") == 3


# ------------------------------------------------------------------ EF1과 공존
async def _ef1_fingerprint(session):
    rows = (
        await session.execute(
            select(Equipment.equipment_id, Equipment.equipment_name, ScoreSnapshot.total_score)
            .join(ScoreSnapshot, ScoreSnapshot.equipment_id == Equipment.equipment_id)
            .where(Equipment.ef_code == "EF1")
            .order_by(Equipment.equipment_id)
        )
    ).all()
    return rows, await session.scalar(select(func.count()).select_from(TransformerSpec))


async def test_ef2_replace_import_keeps_ef1_intact(client, session_factory, tmp_path):
    async with session_factory() as session:
        for _ in range(5):  # EF2 mock
            await ingest_row(ef2_gis.calculate(ef2_gis.generate_input_row()), session)
        await session.commit()
        before = await _ef1_fingerprint(session)
        assert len(before[0]) == 3 and await count_type(session, "EF2") == 5

        real_rows = [ef2_gis.generate_input_row() for _ in range(2)]
        result = await import_file(_write_ef2_dat(tmp_path, real_rows), "EF2", session, replace=True)

        assert result.ok and result.replaced_rows == 5 and result.imported_rows == 2
        assert await count_type(session, "EF2") == 2
        assert await session.scalar(select(func.count()).select_from(GisScoreDetail)) == 2
        assert await _ef1_fingerprint(session) == before


async def test_read_apis_filter_by_type(client, session_factory):
    """Stage 8-4에 8-3 임시 안전장치(EF1만 조회)를 걷어냈다 — 유형 필터로 각각/전체를 고른다."""
    async with session_factory() as session:
        eq_id = await ingest_row(ef2_gis.calculate(ef2_gis.generate_input_row()), session)
        await session.commit()

    assert {i["ef_code"] for i in (await client.get("/api/equipment")).json()} == {"EF1", "EF2"}
    assert {i["ef_code"] for i in (await client.get("/api/equipment", params={"ef_code": "EF1"})).json()} == {"EF1"}
    assert (await client.get("/api/summary", params={"ef_code": "EF1"})).json()["total_equipment"] == 3
    assert (await client.get("/api/summary")).json()["total_equipment"] == 4
    assert (await client.get(f"/api/equipment/{eq_id}")).json()["type_detail"]["ef_code"] == "EF2"


# ------------------------------------------------------------------ 마이그레이션
def test_gis_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "gis_migrate.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()
    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        gis_tables = {m.__tablename__ for m in ef2_gis.DOMAIN_TABLES}

        command.upgrade(cfg, "b3f7d2a8c615")
        with sqlite3.connect(db_path) as conn:
            assert gis_tables <= {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}

        command.downgrade(cfg, "8a1c4e2f9b70")
        with sqlite3.connect(db_path) as conn:
            assert not gis_tables & {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        get_settings.cache_clear()


def test_drop_cb_op_char_over_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "gis_drop.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def columns(table):
        with sqlite3.connect(db_path) as conn:
            return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}

    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "a3d9e5f7c1b8")  # cb_op_num이 있던 마지막 버전(2026-12-07 전)
        assert "cb_op_char_over" not in columns("gis_operation")
        assert "cb_op_char_over_minus" not in columns("gis_score_detail")
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                "INSERT INTO gis_operation (equipment_id, measured_at, op_type, cb_op_num, rated_trip_count,"
                " cum_trip_current, load_percent, leakage_curr) VALUES (1, '2026-10-19', '공압식', 1, 1, 1, 1.0, 0.0)"
            )

        command.downgrade(cfg, "b3f7d2a8c615")  # 기존 행엔 감점 없는 값으로 되살아난다
        with sqlite3.connect(db_path) as conn:
            assert conn.execute("SELECT cb_op_char_over FROM gis_operation").fetchall() == [("N",)]
        assert "cb_op_char_over_minus" in columns("gis_score_detail")

        command.upgrade(cfg, "head")
        assert not {"cb_op_char_over", "cb_op_num"} & columns("gis_operation")
        with sqlite3.connect(db_path) as conn:
            assert conn.execute("SELECT count(*) FROM gis_operation").fetchone() == (1,)
    finally:
        get_settings.cache_clear()


def test_cum_trip_current_float_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "gis_float.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def col_type():
        with sqlite3.connect(db_path) as conn:
            return {r[1]: r[2] for r in conn.execute("PRAGMA table_info(gis_operation)")}["cum_trip_current"]

    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "a3d9e5f7c1b8")  # cb_op_num이 있던 마지막 버전(2026-12-07 전)
        assert col_type() == "FLOAT"
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                "INSERT INTO gis_operation (equipment_id, measured_at, op_type, cb_op_num, rated_trip_count,"
                " cum_trip_current, load_percent, leakage_curr) VALUES (1, '2026-10-19', '공압식', 1, 1, 12.6, 1.0, 0.0)"
            )

        command.downgrade(cfg, "c4e9a1d7b2f3")  # 소수값은 반올림해 정수로
        assert col_type() == "INTEGER"
        with sqlite3.connect(db_path) as conn:
            assert conn.execute("SELECT cum_trip_current FROM gis_operation").fetchall() == [(13,)]

        command.upgrade(cfg, "head")
        assert col_type() == "FLOAT"
    finally:
        get_settings.cache_clear()


async def test_import_accepts_decimal_cum_trip_current(session_factory, tmp_path):
    rows = [ef2_gis.generate_input_row() for _ in range(2)]
    rows[0]["cum_trip_current"], rows[1]["cum_trip_current"] = 24.9, 102.5
    async with session_factory() as session:
        result = await import_file(_write_ef2_dat(tmp_path, rows), "EF2", session)
        assert result.ok, (result.file_errors, result.row_errors)
        stored = (await session.execute(
            select(GisOperation.cum_trip_current, GisScoreDetail.cum_trip_current_minus)
            .join(GisScoreDetail, GisScoreDetail.equipment_id == GisOperation.equipment_id)
            .order_by(GisOperation.cum_trip_current)
        )).all()
        assert [tuple(r) for r in stored] == [(24.9, 0), (102.5, -12)]


def test_gis_logic_revision_migration_round_trip(tmp_path, monkeypatch):
    """2026-12-07 개정: 차단기동작횟수 삭제, 새 입력 3개는 기존 행에 값 없음(N/A), 새 감점 3개는 0으로 채운다."""
    db_path = tmp_path / "gis_1207.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def columns(table):
        with sqlite3.connect(db_path) as conn:
            return {r[1]: r for r in conn.execute(f"PRAGMA table_info({table})")}

    detail_cols = [c.name for c in GisScoreDetail.__table__.columns if c.name not in ("equipment_id", "computed_at", "today")]
    old_detail_cols = [c for c in detail_cols if c not in ("bush_cor_diag_minus", "cb_op_type_minus", "oring_str_minus")]
    old_detail_cols.append("cb_op_num_minus")
    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "a3d9e5f7c1b8")
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                "INSERT INTO gis_operation (equipment_id, measured_at, op_type, cb_op_num, rated_trip_count,"
                " cum_trip_current, load_percent, leakage_curr) VALUES (1, '2026-12-01', '공압식', 300, 1, 1.0, 1.0, 0.0)"
            )
            conn.execute("INSERT INTO gis_diagnosis (equipment_id, measured_at, part_dischar_pat, elec_room_max_temp)"
                         " VALUES (1, '2026-12-01', 'N', 25)")
            conn.execute(
                f"INSERT INTO gis_score_detail (equipment_id, today, {', '.join(old_detail_cols)})"
                f" VALUES (1, '2026-12-01', {', '.join('-1' for _ in old_detail_cols)})"
            )

        command.upgrade(cfg, "head")
        assert "cb_op_num" not in columns("gis_operation") and "cb_op_num_minus" not in columns("gis_score_detail")
        assert {"cb_op_type", "oring_str"} <= set(columns("gis_design_attribute"))
        detail = columns("gis_score_detail")
        for name in ("bush_cor_diag_minus", "cb_op_type_minus", "oring_str_minus"):
            assert detail[name][3] == 1 and detail[name][4] is None  # NOT NULL, 기본값은 남기지 않음
        with sqlite3.connect(db_path) as conn:
            assert conn.execute("SELECT bush_cor_diag FROM gis_diagnosis").fetchall() == [(None,)]
            assert conn.execute(
                "SELECT bush_cor_diag_minus, cb_op_type_minus, oring_str_minus, load_minus FROM gis_score_detail"
            ).fetchall() == [(0.0, 0.0, 0.0, -1.0)]

        command.downgrade(cfg, "a3d9e5f7c1b8")  # 차단기동작횟수는 값 없이(N/A) 되살아난다
        assert "bush_cor_diag" not in columns("gis_diagnosis")
        with sqlite3.connect(db_path) as conn:
            assert conn.execute("SELECT cb_op_num FROM gis_operation").fetchall() == [(None,)]
            assert conn.execute("SELECT cb_op_num_minus FROM gis_score_detail").fetchall() == [(0.0,)]

        command.upgrade(cfg, "head")
        assert "cb_op_num" not in columns("gis_operation")
    finally:
        get_settings.cache_clear()


def test_op_type_removed_everywhere():
    """조작방식 op_type 삭제(2026-12-10, Stage 29) — 입력·DB 모델·관리자 양식 어디에도 없다. 옛 파일 건너뛰기 대상도 아니다."""
    from app.db.models import GisOperation
    from app.services.data_admin_service import template

    assert "op_type" not in [c["name"] for c in ef2_gis.INPUT_COLUMNS]
    assert "op_type" not in GisOperation.__table__.columns
    assert "op_type" not in ef2_gis.IGNORED_COLUMNS
    assert "op_type" not in [c["name"] for c in template("EF2", None)["columns"]]


def test_drop_op_type_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "gis_op_type.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def columns():
        with sqlite3.connect(db_path) as conn:
            return {r[1] for r in conn.execute("PRAGMA table_info(gis_operation)")}

    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "d9e3b7f1a5c2")  # op_type이 있던 마지막 버전
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                "INSERT INTO gis_operation (equipment_id, measured_at, op_type, rated_trip_count, cum_trip_current,"
                " load_percent, leakage_curr) VALUES (1, '2026-12-01', '공압식', 1, 1.0, 1.0, 0.0)"
            )
        command.upgrade(cfg, "head")
        assert "op_type" not in columns()
        with sqlite3.connect(db_path) as conn:  # 다른 값은 그대로
            assert conn.execute("SELECT rated_trip_count, cum_trip_current FROM gis_operation").fetchall() == [(1, 1.0)]
        command.downgrade(cfg, "d9e3b7f1a5c2")  # 칸은 값 없이(N/A) 되살아난다
        with sqlite3.connect(db_path) as conn:
            assert conn.execute("SELECT op_type FROM gis_operation").fetchall() == [(None,)]
        command.upgrade(cfg, "head")
        assert "op_type" not in columns()
    finally:
        get_settings.cache_clear()
