"""케이블 로직 개정(2026-12-08, Stage 27) — 횟수 3개 입력·감점, 같은 진단일 이력 묶음, 옛 양식 파일, 마이그레이션 왕복."""
import json
import sqlite3
from datetime import date

from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_DIR, get_settings
from app.equipment_types import ef3_cable
from app.services import diagnosis_history
from app.services.import_service import import_file
from tests.test_ef3_cable import _base_row

NEW = ("load_break_num", "pd_alarm_num", "pd_event_num")


def test_counts_are_summed_into_pof_and_na_is_zero():
    base = ef3_cable.calculate(_base_row())
    row = ef3_cable.calculate(_base_row(load_break_num=10, pd_alarm_num=3, pd_event_num=2))
    assert (row["load_break_num_minus"], row["pd_alarm_num_minus"], row["pd_event_num_minus"]) == (-12, -3, -10)
    assert row["pof"] == round(base["pof"] - 25, 1)
    blank = ef3_cable.calculate(_base_row(load_break_num=None, pd_alarm_num=None, pd_event_num=None))
    assert (blank["load_break_num_minus"], blank["pd_alarm_num_minus"], blank["pd_event_num_minus"]) == (0, 0, 0)
    assert blank["pof"] == base["pof"]


def test_counts_belong_to_condition_history_group():
    [group] = diagnosis_history.groups(ef3_cable)
    assert group["date"] == "recent_diag_date" and set(NEW) <= set(group["fields"])


async def test_old_format_file_without_counts_is_rejected(session_factory, tmp_path):
    names = [c["name"] for c in ef3_cable.INPUT_COLUMNS if c["name"] not in NEW]
    row = _base_row()
    fmt = lambda v: v.isoformat() if isinstance(v, date) else str(v)  # noqa: E731
    path = tmp_path / "old.dat"
    path.write_text("\t".join(names) + "\n" + "\t".join(fmt(row[n]) for n in names) + "\n", encoding="utf-8")
    async with session_factory() as session:
        result = await import_file(str(path), "EF3", session, dry_run=True)
    assert result.file_errors == ["필수 컬럼 없음: load_break_num, pd_alarm_num, pd_event_num"]


def test_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "ef3.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()
    cfg = Config()
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))

    def q(sql, params=()):
        with sqlite3.connect(db_path) as conn:
            return conn.execute(sql, params).fetchall()

    def cols(table):
        return {r[1] for r in q(f"PRAGMA table_info({table})")}

    try:
        command.upgrade(cfg, "c5e9a1d3f7b6")
        command.upgrade(cfg, "head")
        assert set(NEW) <= cols("cable_condition")
        assert {f"{n}_minus" for n in NEW} <= cols("cable_score_detail")
        with sqlite3.connect(db_path) as conn:
            conn.execute("INSERT INTO equipment_type (ef_code, name) VALUES ('EF3', '초고압케이블')")
            conn.execute(
                "INSERT INTO equipment (equipment_id, factory_code, ef_code, equipment_name, voltage, operation_start_time, created_at) "
                "VALUES (1, 'H1', 'EF3', 'tl1', 154000, '2015-01-01', '2026-12-01 00:00:00')")
            conn.execute(
                "INSERT INTO diagnosis_history (equipment_id, group_key, diag_date, values_json, recorded_at) "
                "VALUES (1, 'condition', '2025-11-01', ?, '2026-12-01 00:00:00')",
                (json.dumps({"max_load": 300.0, "load_break_num": 6, "pd_alarm_num": 1, "pd_event_num": 0}),))
        command.downgrade(cfg, "c5e9a1d3f7b6")
        assert not set(NEW) & cols("cable_condition")
        assert json.loads(q("SELECT values_json FROM diagnosis_history")[0][0]) == {"max_load": 300.0}
        command.upgrade(cfg, "head")
        assert set(NEW) <= cols("cable_condition")
    finally:
        get_settings.cache_clear()
