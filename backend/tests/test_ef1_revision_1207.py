"""변압기 로직 개정(2026-12-07, ref_data_revised/schema_eflms.py) — 계산 규칙·옛 양식 파일·DB 마이그레이션.

- DGA 감점을 POF 합계에 더한다 / 보호요소 3개 이상 0 · 2개 −2 · 2개 미만 −4
- 절연내력은 평균값 입력 그대로 판정(20 이상 적합) / 절연유는 계산에 안 쓴다
- 옛 양식(O₂·N₂·변동·절연내력 측정값 6개)은 저장하지 않고 건너뛴다
- 마이그레이션: 기존 측정값 6개 → 평균값, 삭제 칸의 DGA 이력 값 정리, 되돌리기 왕복
"""
import json
import random
import sqlite3
from datetime import date

from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_DIR, get_settings
from app.equipment_types import ef1_transformer
from app.services.import_service import import_file


def _row(**overrides):
    random.seed(21)
    row = ef1_transformer.generate_input_row()
    row.update(dga_h2=0, dga_c2h2=0, dga_c2h4=0, dga_c2h6=0, dga_ch4=0, dga_c3h8=0, dga_co=100, dga_co2=4000)
    row.update(overrides)
    return row


def test_dga_deduction_is_summed_into_pof():
    clean = ef1_transformer.calculate(_row())
    bad = ef1_transformer.calculate(_row(dga_co=1300))  # CO 추적관리2 → −24 (TCG 0이라 보정 없음, 2026-12-08)
    assert clean["dga_minus"] == 0 and bad["dga_minus"] == -24
    assert bad["pof_minus"] == clean["pof_minus"] - 24
    assert bad["pof"] == clean["pof"] - 24


def test_protection_count_steps():
    minus = {n: ef1_transformer.calculate(_row(sec_num=n))["sec_minus"] for n in (1, 2, 3, 4)}
    assert minus == {1: -4, 2: -2, 3: 0, 4: 0}


def test_dielectric_average_is_input_and_oil_type_unused():
    assert ef1_transformer.calculate(_row(dielec_str_te_avg=20.0))["dielec_str_te_minus"] == 0
    assert ef1_transformer.calculate(_row(dielec_str_te_avg=19.9))["dielec_str_te_minus"] == -8
    a = ef1_transformer.calculate(_row(oil_type="광유"))
    b = ef1_transformer.calculate(_row(oil_type="식물유"))
    assert a["total_score"] == b["total_score"]


async def test_old_format_columns_are_ignored(session_factory, tmp_path):
    row = _row()
    names = [c["name"] for c in ef1_transformer.INPUT_COLUMNS] + list(ef1_transformer.IGNORED_COLUMNS)
    values = {**row, **{n: "1" for n in ef1_transformer.IGNORED_COLUMNS}}
    fmt = lambda v: "N/A" if v is None else (v.isoformat() if isinstance(v, date) else str(v))  # noqa: E731
    path = tmp_path / "old.dat"
    path.write_text("\t".join(names) + "\n" + "\t".join(fmt(values[n]) for n in names) + "\n", encoding="utf-8")
    async with session_factory() as session:
        result = await import_file(str(path), "EF1", session)
    assert result.ok, (result.file_errors, result.row_errors)
    assert result.ignored_columns == list(ef1_transformer.IGNORED_COLUMNS)
    assert result.unknown_columns == []


def test_migration_moves_dielectric_average_and_round_trips(tmp_path, monkeypatch):
    db_path = tmp_path / "ef1.db"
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
        command.upgrade(cfg, "d2f6a8c4e0b3")
        with sqlite3.connect(db_path) as conn:
            conn.execute("INSERT INTO equipment_type (ef_code, name) VALUES ('EF1', '변압기')")
            for eq_id, name in ((1, "TR1"), (2, "TR2")):
                conn.execute(
                    "INSERT INTO equipment (equipment_id, factory_code, ef_code, equipment_name, voltage, operation_start_time, created_at) "
                    "VALUES (?, 'H1', 'EF1', ?, 22900, '2015-01-01', '2026-12-01 00:00:00')", (eq_id, name))
            conn.execute("INSERT INTO dielectric_test VALUES (1, '2026-11-19', 30, 40, 50, 30, 40, 50)")
            conn.execute("INSERT INTO dielectric_test VALUES (2, '2026-11-19', 30, NULL, 50, 30, 40, 50)")
            conn.execute(
                "INSERT INTO diagnosis_history (equipment_id, group_key, diag_date, values_json, recorded_at) "
                "VALUES (1, 'dga', '2020-06-01', ?, '2026-12-01 00:00:00')",
                (json.dumps({"dga_h2": 0, "dga_o2": 9100, "dga_n2": 30000, "dga_fluc": 1}),))

        command.upgrade(cfg, "head")
        assert q("SELECT equipment_id, dielec_str_te_avg, diag_time FROM dielectric_test ORDER BY 1") == [(1, 40.0, None), (2, None, None)]
        assert not cols("dielectric_test") & {f"dielec_str_te_{i}" for i in range(1, 7)}
        assert not cols("dga_reading") & {"dga_o2", "dga_n2", "dga_fluc"}
        assert {"acid_measure_time", "moisture_diag_time"} <= cols("oil_test") and "oil_type" in cols("transformer_spec")
        assert "dielec_str_te_avg" not in cols("transformer_score_detail")
        assert json.loads(q("SELECT values_json FROM diagnosis_history")[0][0]) == {"dga_h2": 0}

        command.downgrade(cfg, "d2f6a8c4e0b3")
        assert q("SELECT dielec_str_te_1, dielec_str_te_6 FROM dielectric_test WHERE equipment_id = 1") == [(40.0, 40.0)]
        assert {"dga_o2", "dga_n2", "dga_fluc"} <= cols("dga_reading")
        command.upgrade(cfg, "head")
        assert q("SELECT dielec_str_te_avg FROM dielectric_test WHERE equipment_id = 1") == [(40.0,)]
    finally:
        get_settings.cache_clear()


async def test_sample_history_file_imports(session_factory):
    """sample_data/ef1/sample_history.dat — 125대 × 2021~2025년(매년 11-01) 진단 이력 연습 파일, 열화 설비 5대."""
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "sample_data" / "ef1" / "sample_history.dat"
    async with session_factory() as session:
        result = await import_file(str(path), "EF1", session, dry_run=True)
    assert result.ok, (result.file_errors, result.row_errors[:3])
    assert result.total_rows == 625 and not result.row_errors


# ------------------------------------------------------------------ 빈 진단 처리(2026-12-08)
def test_dga_judges_with_available_gases():
    """빈 가스는 기준을 넘지 않은 것으로 보고 있는 가스로 판정 — 하나 비었다고 감점이 사라지지 않는다."""
    calc = lambda **kw: ef1_transformer.calculate(_row(**kw))  # noqa: E731
    assert calc(dga_h2=450, dga_co=None)["dga_minus"] == -36  # 추적관리2 + TCG 450 → 이상(2026-12-08 TCG 보정)
    assert calc(dga_h2=None, dga_c2h2=2)["dga_minus"] == -36
    assert calc(dga_co2=None)["dga_minus"] == 0  # CO₂/CO 비는 둘 다 있을 때만
    assert calc(dga_co=0)["dga_minus"] == 0  # CO 0 — 이전엔 0으로 나눠 계산 실패
    assert calc(dga_co=1000, dga_co2=None)["dga_minus"] == -12  # 있는 CO 기준은 그대로
    every = calc(**{g: None for g in ef1_transformer.DGA_GASES})
    assert every["dga_diag"] is None and every["dga_minus"] == 0


def _dat(tmp_path, rows, name="h.dat"):
    names = [c["name"] for c in ef1_transformer.INPUT_COLUMNS]
    fmt = lambda v: "N/A" if v is None else (v.isoformat() if isinstance(v, date) else str(v))  # noqa: E731
    path = tmp_path / name
    path.write_text("\n".join(["\t".join(names)] + ["\t".join(fmt(r[n]) for n in names) for r in rows]) + "\n", encoding="utf-8")
    return str(path)


def _year(y, **kw):
    d = date(y, 11, 1)
    # 목업 설비명은 부를 때마다 번호가 늘어 같은 설비가 되도록 고정한다
    return _row(**{"transformer_name": "TRH", "dga_diag_time": d, "dielec_str_te_time": d, "acid_measure_time": d,
                   "moisture_diag_time": d, **kw})


async def test_multi_row_na_date_skips_that_diagnosis(session_factory, tmp_path):
    """2025년 줄에 산가도 진단이 없음(진단일 N/A) — 오류 없이 받고, 산가도는 2023년 진단으로 점수를 낸다."""
    from sqlalchemy import select

    from app.db.models import DiagnosisHistory, OilTest

    rows = [_year(2023, acid_measure_val=0.45), _year(2025, acid_measure_time=None, acid_measure_val=None)]
    async with session_factory() as session:
        result = await import_file(_dat(tmp_path, rows), "EF1", session)
        assert result.ok, result.row_errors
        oil = (await session.execute(select(OilTest))).scalar_one()
        assert (oil.acid_measure_time, oil.acid_measure_val) == (date(2023, 11, 1), 0.45)
        acid = (await session.execute(select(DiagnosisHistory.diag_date).where(DiagnosisHistory.group_key == "acid"))).scalars().all()
        assert acid == [date(2023, 11, 1)]
        dga = (await session.execute(select(DiagnosisHistory.diag_date).where(DiagnosisHistory.group_key == "dga")
                                     .order_by(DiagnosisHistory.diag_date))).scalars().all()
        assert dga == [date(2023, 11, 1), date(2025, 11, 1)]


async def test_na_date_with_values_is_noted_and_row_without_dates_is_error(session_factory, tmp_path):
    rows = [_year(2023), _year(2025, acid_measure_time=None, acid_measure_val=0.3)]
    async with session_factory() as session:
        result = await import_file(_dat(tmp_path, rows), "EF1", session, dry_run=True)
        assert result.ok
        assert any("3행 산가도시험: 진단일이 N/A라 이 줄의 값(acid_measure_val)은 이력에 넣지 않음" in n for n in result.history_notes)

        no_dates = _row(transformer_name="TRH", dga_diag_time=None, dielec_str_te_time=None, acid_measure_time=None, moisture_diag_time=None,
                        furan_diag_time=None)
        result = await import_file(_dat(tmp_path, [_year(2023), no_dates], "b.dat"), "EF1", session, dry_run=True)
        assert [(e.row_number, e.column) for e in result.row_errors] == [(3, "dga_diag_time")]
        assert "줄마다 진단일이 하나는 있어야" in result.row_errors[0].reason


async def test_warning_when_latest_diagnosis_has_blank_values(session_factory, tmp_path):
    rows = [_year(2025, dga_co=None, moisture_rslt=None)]
    async with session_factory() as session:
        result = await import_file(_dat(tmp_path, rows), "EF1", session, dry_run=True)
    dga = next(w for w in result.warnings if w.startswith("DGA(유중가스 분석) 최근 진단에 빈 값 1대"))
    assert "(2025-11-01: dga_co)" in dga and "있는 가스로 판정" in dga
    moist = next(w for w in result.warnings if w.startswith("수분시험 최근 진단에 빈 값 1대"))
    assert moist.endswith("그 칸을 읽는 판정은 하지 않음(감점 0)")


def test_missing_warning_lists_ten_then_counts():
    from app.services import diagnosis_history

    rows = [{**_year(2025, dga_co=None), "transformer_name": f"TR{i}"} for i in range(12)]
    [w] = [w for w in diagnosis_history.missing_value_warnings(ef1_transformer, rows) if w.startswith("DGA")]
    assert "빈 값 12대" in w and "TR9(" in w and "TR10(" not in w and "외 2대" in w
