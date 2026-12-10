"""Stage 31 — 변압기 COF 등급 입력(2026-12-10, 사용자 수정본 ref_data_revised/schema_eflms.py ← schema_eflms_revised_1210.py).

- 비상대응시간 A~G(−6~0), 교체비용 A~E(−8~0), 교체시간 A~D(−6~0) — 1차전압으로 계산하던 교체비용·교체기간 값은 없앰
- 옛 값(가능/불가)·허용값 밖은 행 오류
- 마이그레이션: 등급 칸 추가, 옛 비상대응시간 값은 지움(N/A), 계산값 칸 삭제 — 되돌리면 계산값 칸이 0으로
"""
import sqlite3

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_DIR, get_settings
from app.equipment_types import ef1_transformer
from app.services.import_service import import_file

from tests.test_ef1_revision_1207 import _dat, _row


@pytest.mark.parametrize(("field", "table"), [
    ("emerge_response_1s", {"A": -6, "B": -5, "C": -4, "D": -3, "E": -2, "F": -1, "G": 0}),
    ("rep_cost", {"A": -8, "B": -6, "C": -4, "D": -2, "E": 0}),
    ("rep_time", {"A": -6, "B": -4, "C": -2, "D": 0}),
])
def test_grade_deductions(field, table):
    minus = {"emerge_response_1s": "emerge_response_minus", "rep_cost": "rep_cost_minus", "rep_time": "rep_time_minus"}[field]
    base = _row(emerge_response_1s="G", rep_cost="E", rep_time="D")
    for grade, expect in table.items():
        assert ef1_transformer.calculate({**base, field: grade})[minus] == expect
    # 교체시간 감점은 교체시간 값으로 판정(원본은 교체비용 값을 읽던 오타)
    assert ef1_transformer.calculate({**base, "rep_cost": "A", "rep_time": "D"})["rep_time_minus"] == 0
    # N/A면 감점 0, 계산값 칸(rep_cost·rep_time)은 더 이상 없다
    calc = ef1_transformer.calculate({**base, field: None})
    assert calc[minus] == 0
    assert {"rep_cost", "rep_time"} <= {c["name"] for c in ef1_transformer.INPUT_COLUMNS}
    assert not {"rep_cost", "rep_time"} & {c["name"] for c in ef1_transformer.CALCULATED_COLUMNS}


async def test_old_values_are_rejected(session_factory, tmp_path):
    async with session_factory() as session:
        result = await import_file(_dat(tmp_path, [_row(emerge_response_1s="불가", rep_cost="F", rep_time="E")]), "EF1", session,
                                   dry_run=True)
    assert {e.column for e in result.row_errors} == {"emerge_response_1s", "rep_cost", "rep_time"}


def test_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "ef1_cof.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def columns(table):
        with sqlite3.connect(db_path) as conn:
            return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}

    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "e5a2c8f4b6d1")  # 계산값 칸이 있던 마지막 버전
        with sqlite3.connect(db_path) as conn:
            conn.execute("INSERT INTO design_attribute (equipment_id, updated_at, emerge_response_1s) VALUES (1, '2026-12-01', '불가')")
        assert {"rep_cost", "rep_time"} <= columns("transformer_score_detail")
        command.upgrade(cfg, "head")
        assert {"rep_cost", "rep_time"} <= columns("design_attribute")
        assert not {"rep_cost", "rep_time"} & columns("transformer_score_detail")
        with sqlite3.connect(db_path) as conn:  # 옛 값은 새 등급과 맞지 않아 지운다
            assert conn.execute("SELECT emerge_response_1s, rep_cost, rep_time FROM design_attribute").fetchall() == [(None, None, None)]
        command.downgrade(cfg, "e5a2c8f4b6d1")
        assert {"rep_cost", "rep_time"} <= columns("transformer_score_detail")
        assert not {"rep_cost", "rep_time"} & columns("design_attribute")
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()


# ------------------------------------------------------------------ 덧붙임: 소수 입력·고밀도절연지 종류
FLOAT_INPUTS = ("dga_h2", "dga_c2h4", "dga_c2h6", "dga_ch4", "dga_c3h8", "dga_co", "dga_co2",
                "furan_5H2F", "furan_2FAL", "furan_2ACF", "furan_5M2F", "coil_max_temp")


def test_float_inputs_and_insulation_grade():
    dtypes = {c["name"]: c["dtype"] for c in ef1_transformer.INPUT_COLUMNS}
    assert all(dtypes[f] == "float" for f in FLOAT_INPUTS)
    base = _row(high_insul_adt="HDC", coil_max_temp=70.0)
    assert ef1_transformer.calculate(base)["temp_minus"] == 0
    assert ef1_transformer.calculate({**base, "coil_max_temp": 70.5})["temp_minus"] == -12  # 70 초과
    for grade, expect in {"KP": -12, "TKP": -6, "HDC": 0}.items():
        assert ef1_transformer.calculate({**base, "high_insul_adt": grade})["prod_life_minus"] == expect


async def test_float_values_import_and_old_insulation_rejected(session_factory, tmp_path):
    async with session_factory() as session:
        ok = await import_file(_dat(tmp_path, [_row(dga_h2=12.5, furan_2FAL=3.5, coil_max_temp=72.5, high_insul_adt="KP")]), "EF1",
                               session, dry_run=True)
        assert ok.ok, ok.row_errors
        bad = await import_file(_dat(tmp_path, [_row(high_insul_adt="적용")], name="bad.dat"), "EF1", session, dry_run=True)
    assert [e.column for e in bad.row_errors] == ["high_insul_adt"]


def test_float_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "ef1_float.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def col_type(table, name):
        with sqlite3.connect(db_path) as conn:
            return {r[1]: r[2] for r in conn.execute(f"PRAGMA table_info({table})")}[name]

    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "f7c3a9e1d5b2")
        with sqlite3.connect(db_path) as conn:
            conn.execute("INSERT INTO design_attribute (equipment_id, updated_at, high_insul_adt) VALUES (1, '2026-12-01', '적용')")
            conn.execute("INSERT INTO load_condition (equipment_id, measured_at, coil_max_temp) VALUES (1, '2026-12-01', 72)")
        assert col_type("dga_reading", "dga_h2") == "INTEGER"
        command.upgrade(cfg, "head")
        assert col_type("dga_reading", "dga_h2") == col_type("furan_reading", "furan_2fal") == col_type("load_condition", "coil_max_temp") == "FLOAT"
        with sqlite3.connect(db_path) as conn:
            assert conn.execute("SELECT high_insul_adt FROM design_attribute").fetchall() == [(None,)]
            assert conn.execute("SELECT coil_max_temp FROM load_condition").fetchall() == [(72.0,)]
        command.downgrade(cfg, "f7c3a9e1d5b2")
        assert col_type("load_condition", "coil_max_temp") == "INTEGER"
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()
