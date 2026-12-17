"""Stage 32 — 수배전반 로직 개정(2026-12-16 사용자 수정본, 2026-12-17 결정) 중 기준 파일 대조로는 안 보이는 부분.

- 부품열화 4칸 종합: 값이 있는 칸 중 하나라도 불량이면 불량, 모두 N/A면 N/A(감점 0) — 사용자 결정 ①
- 판넬구분·부품단종여부구분·공급신뢰도 N/A → 등급·교체기간 N/A, 감점 0
- 옛 양식 칸(피해규모·복구시간·설비교체기간·상시가동·부품단종)은 사용 안 하는 컬럼으로 건너뛴다 — 사용자 결정 ④
- 마이그레이션: 부하율 ×100, 공급신뢰도 옛 O/X 지움, 칸 추가·삭제 왕복
경계값·기준 파일 대조는 tests/test_ef4_switchgear.py.
"""
import sqlite3
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.core.config import BACKEND_DIR, get_settings
from app.db.models import SwitchgearConsequenceAttribute, SwitchgearScoreDetail
from app.equipment_types import ef4_switchgear
from app.services.import_service import import_file

from tests.test_ef4_switchgear import _base_row

PARTS = ef4_switchgear.PART_THERMAL_FIELDS


@pytest.mark.parametrize(
    ("values", "total", "minus"),
    [
        (("양호", "양호", "양호", "양호"), "양호", 0),
        (("불량", None, None, None), "불량", -1),  # N/A가 섞여도 불량은 감점(공통 규칙이면 0이 됐다)
        ((None, None, "불량", "양호"), "불량", -1),
        ((None, "양호", None, None), "양호", 0),
        ((None, None, None, None), None, 0),  # 모두 N/A → 판정 없음
    ],
)
def test_part_thermal_total_with_na(values, total, minus):
    row = ef4_switchgear.calculate(_base_row(**dict(zip(PARTS, values))))
    assert (row["part_thermal_chk_total"], row["part_thermal_chk_minus"]) == (total, minus)


def test_na_panel_and_grades_score_zero():
    row = ef4_switchgear.calculate(_base_row(op_chk_type=None, part_shortage_type=None, reliability=None, cb_ctrl_chk=None))
    assert (row["op_chk"], row["op_chk_minus"], row["replace_time_chk"], row["replace_time_chk_minus"]) == (None, 0, None, 0)
    assert (row["part_shortage"], row["part_shortage_minus"]) == (None, 0)
    assert row["reliability_minus"] == 0 and row["cb_ctrl_chk_minus"] == 0
    assert row["cof"] == 100 and row["dof"] == 100


def test_panel_table():
    """판넬구분 7종 → 등급·감점·교체기간(개월)·교체기간 감점 — 수정본 표 그대로."""
    expected = {
        "K단 메인": ("A", -8, 6, -6), "K단 Feeder": ("B", -6, 6, -6), "Q단 메인": ("B", -6, 6, -6),
        "Q단 Feeder": ("C", -4, 4, -4), "ECB(ATO용)": ("D", -2, 6, -6), "ECB": ("E", 0, 6, -6), "DS": ("E", 0, 2, -2),
    }
    assert list(expected) == ef4_switchgear.PANEL_TYPES
    for panel, want in expected.items():
        row = ef4_switchgear.calculate(_base_row(op_chk_type=panel))
        assert (row["op_chk"], row["op_chk_minus"], row["replace_time_chk"], row["replace_time_chk_minus"]) == want, panel


def test_part_shortage_grade_by_panel_and_year():
    for panel in ef4_switchgear.PANEL_TYPES:
        for year in (1999, 2000, 2002, 2003):
            grade = ef4_switchgear.calculate(_base_row(part_shortage_type=panel, operation_start_time=date(year, 6, 1)))["part_shortage"]
            if panel == "DS" or (panel == "Q단 Feeder" and year >= 2003):
                assert grade == "A", (panel, year)
            elif panel == "Q단 Feeder":
                assert grade == "B", (panel, year)  # 2003년 이전 Q단 Feeder = B(사용자 확인)
            else:
                assert grade == ("C" if year < 2000 else "B"), (panel, year)


async def test_old_columns_are_skipped_on_import(session_factory, tmp_path):
    names = [c["name"] for c in ef4_switchgear.INPUT_COLUMNS]
    old = {"scale_dam_chk": "450", "recovery_time_chk": "0.5", "replace_time_chk": "28", "op_chk": "가동", "part_shortage": "공급가능"}
    row = _base_row(op_chk_type="Q단 Feeder")
    fmt = lambda v: v.isoformat() if isinstance(v, date) else str(v)  # noqa: E731
    path = tmp_path / "old.dat"
    path.write_text("\t".join(names + list(old)) + "\n" + "\t".join([fmt(row[n]) for n in names] + list(old.values())) + "\n",
                    encoding="utf-8")
    async with session_factory() as session:
        result = await import_file(str(path), "EF4", session)
        assert result.ok, (result.file_errors, result.row_errors)
        assert sorted(result.ignored_columns) == sorted(old) and not result.unknown_columns
        assert (await session.execute(select(SwitchgearConsequenceAttribute.op_chk_type))).scalar_one() == "Q단 Feeder"
        detail = (await session.execute(select(SwitchgearScoreDetail))).scalar_one()
        assert (detail.op_chk, detail.replace_time_chk, detail.op_chk_minus) == ("C", 4, -4)  # 옛 칸 값은 안 쓴다


def test_migration_converts_values_and_round_trips(tmp_path, monkeypatch):
    db_path = tmp_path / "ef4_1216.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def columns(table):
        with sqlite3.connect(db_path) as conn:
            return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}

    def one(sql):
        with sqlite3.connect(db_path) as conn:
            return conn.execute(sql).fetchall()

    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "a8d4e2f6c1b3")  # 개정 전 마지막 버전
        with sqlite3.connect(db_path) as conn:
            conn.execute("INSERT INTO switchgear_condition (equipment_id, measured_at, load_chk) VALUES (1, '2026-12-01', 0.62)")
            conn.execute("INSERT INTO switchgear_consequence_attribute (equipment_id, updated_at, scale_dam_chk, op_chk) "
                         "VALUES (1, '2026-12-01', 450, '가동')")
            conn.execute("INSERT INTO switchgear_design_attribute (equipment_id, updated_at, reliability, part_shortage) "
                         "VALUES (1, '2026-12-01', 'X', '공급가능')")
        command.upgrade(cfg, "head")
        assert {"part_thermal_chk2", "part_thermal_chk3", "part_thermal_chk4", "cb_ctrl_chk"} <= columns("switchgear_condition")
        assert columns("switchgear_consequence_attribute") >= {"op_chk_type"}
        assert not {"scale_dam_chk", "op_chk", "recovery_time_chk", "replace_time_chk"} & columns("switchgear_consequence_attribute")
        assert "part_shortage_type" in columns("switchgear_design_attribute") and "part_shortage" not in columns("switchgear_design_attribute")
        assert {"part_thermal_chk_total", "cb_ctrl_chk_minus", "op_chk", "replace_time_chk", "part_shortage",
                "spec_use2_minus"} <= columns("switchgear_score_detail")
        assert not {"scale_dam_chk_minus", "recovery_time_chk_minus"} & columns("switchgear_score_detail")
        assert one("SELECT load_chk FROM switchgear_condition") == [(pytest.approx(62.0),)]  # 비율 → 퍼센트
        assert one("SELECT reliability, part_shortage_type FROM switchgear_design_attribute") == [(None, None)]  # 옛 O/X 지움

        command.downgrade(cfg, "a8d4e2f6c1b3")
        assert {"scale_dam_chk", "op_chk", "recovery_time_chk", "replace_time_chk"} <= columns("switchgear_consequence_attribute")
        assert "part_thermal_chk2" not in columns("switchgear_condition")
        assert one("SELECT load_chk FROM switchgear_condition") == [(pytest.approx(0.62),)]
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()
