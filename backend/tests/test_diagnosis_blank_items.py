"""Stage 30 — 빈 진단 항목(2026-12-10 사용자 결정, app/services/diagnosis_history.py `resolve`).

- 진단 묶음 값 칸의 빈 칸·N/A = 그 진단일엔 그 항목 진단 없음(빈 칸도 행 오류 없이 받는다)
- 계산은 묶음의 가장 최근 진단, 빈 항목만 그 항목 값이 있는 가장 최근 진단에서 채운다(어디에도 없으면 감점 0)
- EF1 Furan(`fallback: "group"`)은 항목을 섞지 않고 값이 모두 있는 가장 최근 진단 전체
- 진단일은 있는데 값이 모두 빈 묶음은 이력에 넣지 않는다
- 상세 이력 표의 날짜별 감점도 같은 규칙, 현재값의 출처 날짜(`carried`), 내려받기·다시 넣기는 변경 없음
"""
from datetime import date

from sqlalchemy import select

from app.db.models import Equipment, FuranReading, GisSf6Reading, ScoreSnapshot
from app.equipment_types import ef1_transformer, ef2_gis
from app.services import data_admin_service, diagnosis_history
from app.services.import_service import import_file

from tests.test_diagnosis_history import _history, _sf6
from tests.test_ef1_revision_1207 import _year

BLANK = object()  # 파일에 빈 칸으로 쓴다


def _fmt(v):
    if v is BLANK:
        return ""
    if v is None:
        return "N/A"
    return v.isoformat() if isinstance(v, date) else str(v)


def _write(tmp_path, module, rows, name="in.dat"):
    names = [c["name"] for c in module.INPUT_COLUMNS]
    lines = ["\t".join(names)] + ["\t".join(_fmt(r[n]) for n in names) for r in rows]
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def test_resolve_item_and_group_fallback():
    g = {"fields": ["a", "b"]}
    by_date = {date(2023, 1, 1): {"a": 1, "b": 2}, date(2024, 1, 1): {"a": None, "b": 5}, date(2025, 1, 1): {"a": None, "b": None}}
    assert diagnosis_history.resolve(g, by_date) == (date(2025, 1, 1), {"a": 1, "b": 5}, {"a": date(2023, 1, 1), "b": date(2024, 1, 1)})
    # 그날까지의 이력만(이력 표의 날짜별 감점)
    assert diagnosis_history.resolve(g, by_date, upto=date(2024, 1, 1)) == (date(2024, 1, 1), {"a": 1, "b": 5}, {"a": date(2023, 1, 1)})
    # 어디에도 없는 항목은 비운 채로
    assert diagnosis_history.resolve(g, {date(2025, 1, 1): {"a": None, "b": 3}}) == (date(2025, 1, 1), {"a": None, "b": 3}, {})
    # 묶음 전체: 값이 모두 있는 가장 최근 진단, 없으면 가장 최근 진단 그대로
    group = {"fields": ["a", "b"], "fallback": "group"}
    assert diagnosis_history.resolve(group, by_date) == (date(2023, 1, 1), {"a": 1, "b": 2}, {})
    assert diagnosis_history.resolve(group, {date(2025, 1, 1): {"a": None, "b": 3}}) == (date(2025, 1, 1), {"a": None, "b": 3}, {})
    assert diagnosis_history.resolve(group, {}) is None


async def test_blank_item_uses_previous_diagnosis(session_factory, tmp_path):
    """2025년 SF6 수분이 빈 칸 — 받고, 수분은 2024년 값(200 → −10)으로 계산, 이력의 2025년 수분은 비어 있다."""
    rows = [_sf6(date(2024, 11, 1), h2o=200.0), _sf6(date(2025, 11, 1), h2o=BLANK, sf6_purity=99.5)]
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef2_gis, rows), "EF2", session)
        assert result.ok, (result.file_errors, result.row_errors)
        assert result.na_values == {"sf6_h2o": 1} and not [w for w in result.warnings if "SF6" in w]
        assert any("이전 진단 값으로 계산" in n and "2024-11-01" in n for n in result.history_notes)
        reading = (await session.execute(select(GisSf6Reading))).scalar_one()
        assert (reading.diag_time, reading.sf6_h2o, reading.sf6_purity) == (date(2025, 11, 1), 200.0, 99.5)
        history = await _history(session)
        assert history[-1][1] == date(2025, 11, 1) and history[-1][2]["sf6_h2o"] is None

        # 상세: 현재값 출처, 날짜별 감점도 같은 규칙, 2025년이 지금 점수에 쓰는 진단
        eq_id = (await session.execute(select(Equipment.equipment_id))).scalar_one()
        [sf6] = await diagnosis_history.detail(session, ef2_gis, eq_id)
        assert sf6["carried"] == {"sf6_h2o": "2024-11-01"}
        assert [(e["diag_date"], e["score"], e["current"]) for e in sf6["entries"]] == [
            (date(2025, 11, 1), -10.0, True), (date(2024, 11, 1), -10.0, False)]

        # 내려받은 파일은 2025년 수분을 N/A로 — 다시 넣어도 변경 없음(이전 값이 그날 측정값이 되지 않는다)
        text, _ = await data_admin_service.export_equipment(session, "EF2")
        header = text.lstrip("﻿").splitlines()[1].split("\t")
        cells = text.lstrip("﻿").splitlines()[2].split("\t")
        assert cells[header.index("sf6_h2o")] == "N/A"
        path = tmp_path / "again.dat"
        path.write_text(text, encoding="utf-8")
        again = await import_file(str(path), "EF2", session, dry_run=True)
        assert again.ok and again.unchanged_rows == 1


async def test_item_missing_everywhere_scores_zero_with_warning(session_factory, tmp_path):
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2025, 11, 1), h2o=BLANK)]), "EF2", session)
        assert result.ok
        assert any(w.startswith("SF6 가스 분석 최근 진단에 빈 값 1대(이전 진단에도 값 없음)") for w in result.warnings)
        assert (await session.execute(select(GisSf6Reading.sf6_h2o))).scalar_one() is None


async def test_all_blank_group_is_not_a_diagnosis(session_factory, tmp_path):
    """2025년 줄에 SF6 진단일은 있는데 값이 모두 비어 있음 — 이력에 넣지 않고 2024년 진단을 쓴다."""
    empty = dict(sf6_so2=BLANK, sf6_leak=BLANK, sf6_purity=BLANK)
    rows = [_sf6(date(2024, 11, 1), h2o=200.0, load_percent=10.0), _sf6(date(2025, 11, 1), h2o=BLANK, load_percent=20.0, **empty)]
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef2_gis, rows), "EF2", session)
        assert result.ok, (result.file_errors, result.row_errors)
        assert [d for _, d, _ in await _history(session)] == [date(2024, 11, 1)]
        reading = (await session.execute(select(GisSf6Reading))).scalar_one()
        assert (reading.diag_time, reading.sf6_h2o) == (date(2024, 11, 1), 200.0)


async def test_furan_uses_latest_complete_diagnosis(session_factory, tmp_path):
    """Furan은 성분을 섞지 않는다 — 2025년에 2FAL이 비면 2024년 진단 전체(진단일 포함)로 계산."""
    full = dict(furan_5H2F=10, furan_2FOL=1.0, furan_2FAL=300, furan_2ACF=5, furan_5M2F=2)
    rows = [
        _year(2024, operation_start_time=date(2010, 1, 1), furan_diag_time=date(2024, 6, 1), **full),
        _year(2025, operation_start_time=date(2010, 1, 1), furan_diag_time=date(2025, 6, 1), **{**full, "furan_2FAL": BLANK, "furan_5H2F": 99}),
    ]
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef1_transformer, rows), "EF1", session)
        assert result.ok, (result.file_errors, result.row_errors)
        furan = (await session.execute(select(FuranReading))).scalar_one()
        assert (furan.diag_time, furan.furan_5h2f, furan.furan_2fal) == (date(2024, 6, 1), 10, 300)
        assert not any("Furan" in n and "이전 진단 값으로" in n for n in result.history_notes)
        # 이력에는 2025년 진단도 그대로(2FAL 빈 값)
        furan_hist = [(d, v) for k, d, v in await _history(session, "EF1") if k == "furan"]
        assert [d for d, _ in furan_hist] == [date(2024, 6, 1), date(2025, 6, 1)] and furan_hist[1][1]["furan_2FAL"] is None
        assert (await session.execute(select(ScoreSnapshot))).scalar_one() is not None
