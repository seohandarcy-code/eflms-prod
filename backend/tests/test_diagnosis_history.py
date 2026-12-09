"""Stage 24-1 — 진단 이력(app/services/diagnosis_history.py, 2026-12-07 사용자 결정).

- 진단일 묶음이 있는 유형(EF1 DGA·Furan, EF2 SF6, EF3 설비상태)은 같은 설비를 진단일만 다르게 여러 줄 넣을 수 있다
- 점수·현재값 = 묶음마다 가장 최근 진단(DB 이력까지 합쳐서), 진단이 아닌 항목 = 진단일이 가장 최근인 줄
- 옛 진단을 나중에 넣으면 이력에만 더해진다 / 여러 줄인데 진단일 N/A면 행 오류 / 같은 진단일 다른 값은 행 오류
- 이 기능 전에 저장된 현재값은 그 진단일의 이력 1건으로 본다 / 같은 내용 다시 넣으면 반영 안 함
- 되돌리기·교체·상세 화면, 묶음이 없는 유형(EF4)은 지금처럼 중복 거부
"""
import json
import random
import sqlite3
from datetime import date

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from app.core.config import BACKEND_DIR, get_settings
from app.db.models import DiagnosisHistory, Equipment, GisOperation, GisSf6Reading, ScoreSnapshot
from app.equipment_types import ef1_transformer, ef2_gis, ef3_cable, ef4_switchgear
from app.services import change_service, diagnosis_history
from app.services.import_service import import_file
from app.services.ingest import ingest_row

from tests.test_ef2_gis import _base_row


def _fmt(v):
    if v is None:
        return "N/A"
    return v.isoformat() if isinstance(v, date) else str(v)


def _write(tmp_path, module, rows, name="in.dat"):
    names = [c["name"] for c in module.INPUT_COLUMNS]
    lines = ["\t".join(names)] + ["\t".join(_fmt(r[n]) for n in names) for r in rows]
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def _sf6(d, h2o=100.0, **overrides):
    """cb1 한 줄 — SF6 진단일·수분만 바꾼다(수분 200이면 SF6 -10)."""
    return _base_row(sf6_diag_time=d, sf6_h2o=h2o, **overrides)


async def _history(session, ef_code="EF2"):
    rows = (await session.execute(
        select(DiagnosisHistory.group_key, DiagnosisHistory.diag_date, DiagnosisHistory.values_json)
        .join(Equipment, Equipment.equipment_id == DiagnosisHistory.equipment_id)
        .where(Equipment.ef_code == ef_code)
        .order_by(DiagnosisHistory.group_key, DiagnosisHistory.diag_date)
    )).all()
    return [(k, d, json.loads(v)) for k, d, v in rows]


async def _current_sf6(session):
    reading = (await session.execute(select(GisSf6Reading))).scalar_one()
    return reading.diag_time, reading.sf6_h2o


# ------------------------------------------------------------------ 여러 줄 입력
async def test_multiple_rows_keep_history_and_score_latest(session_factory, tmp_path):
    rows = [
        _sf6(date(2026, 5, 1), h2o=200.0, load_percent=75.0),   # 최신 진단 — 부하율도 이 줄 값
        _sf6(date(2024, 11, 1), h2o=100.0, load_percent=10.0),
        _sf6(date(2025, 6, 1), h2o=120.0, load_percent=20.0),
    ]
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef2_gis, rows), "EF2", session)
        assert result.ok, (result.file_errors, result.row_errors)
        assert result.total_rows == 3 and result.imported_rows == 1  # 설비 한 대
        assert await session.scalar(select(func.count()).select_from(Equipment)) == 1
        assert await _current_sf6(session) == (date(2026, 5, 1), 200.0)
        operation = (await session.execute(select(GisOperation))).scalar_one()
        assert operation.load_percent == 75.0
        history = await _history(session)
        assert [(k, d) for k, d, _ in history] == [("sf6", date(2024, 11, 1)), ("sf6", date(2025, 6, 1)), ("sf6", date(2026, 5, 1))]
        assert history[0][2] == {"sf6_so2": 0.0, "sf6_leak": "없음", "sf6_h2o": 100.0, "sf6_purity": 99.9}
        snapshot = (await session.execute(select(ScoreSnapshot))).scalar_one()
        assert snapshot.pof == ef2_gis.calculate(rows[0])["pof"]  # 최신 진단(수분 200 → SF6 -10)으로 계산
        assert any("파일 3건" in note and "2026-05-01" in note for note in result.history_notes)


async def test_older_diagnosis_later_goes_to_history_only(session_factory, tmp_path):
    async with session_factory() as session:
        assert (await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2026, 5, 1), h2o=200.0)], "a.dat"), "EF2", session)).ok
        result = await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2024, 1, 1), h2o=100.0)], "b.dat"), "EF2", session)
        assert result.ok and result.imported_rows == 1
        assert await _current_sf6(session) == (date(2026, 5, 1), 200.0)  # 점수는 그대로 최신 진단
        assert [d for _, d, _ in await _history(session)] == [date(2024, 1, 1), date(2026, 5, 1)]
        assert any("이력에만" in note for note in result.history_notes)

        # 같은 날짜를 다시 넣으면 그 날짜 값을 바꾼다(최신이면 점수도)
        result = await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2026, 5, 1), h2o=120.0)], "c.dat"), "EF2", session)
        assert result.ok
        assert await _current_sf6(session) == (date(2026, 5, 1), 120.0)
        assert len(await _history(session)) == 2


async def test_same_content_again_is_unchanged(session_factory, tmp_path):
    rows = [_sf6(date(2026, 5, 1), h2o=200.0), _sf6(date(2024, 11, 1))]
    async with session_factory() as session:
        first = await import_file(_write(tmp_path, ef2_gis, rows, "a.dat"), "EF2", session)
        again = await import_file(_write(tmp_path, ef2_gis, rows, "b.dat"), "EF2", session)
        assert first.change_id is not None and again.change_id is None
        assert again.unchanged_rows == 1 and again.unchanged_row_numbers == [2, 3]  # 그 설비의 모든 줄
        # 옛 진단 하나만 새로 더해도 바뀐 것으로 본다(현재값은 같아도)
        more = await import_file(_write(tmp_path, ef2_gis, [*rows, _sf6(date(2023, 1, 1))], "c.dat"), "EF2", session)
        assert more.unchanged_rows == 0 and more.change_id is not None
        assert len(await _history(session)) == 3


async def test_row_errors_for_na_date_and_conflicting_values(session_factory, tmp_path):
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2026, 5, 1)), _sf6(None)]), "EF2", session)
        assert [(e.row_number, e.column) for e in result.row_errors] == [(3, "sf6_diag_time")]
        # 묶음이 하나(SF6)뿐인 유형은 진단일 N/A 줄 = 진단일이 하나도 없는 줄 → 지금도 오류(2026-12-08 규칙)
        assert "줄마다 진단일이 하나는 있어야" in result.row_errors[0].reason

        # 진단일이 모두 같은 두 줄은 다른 진단이 아니라 같은 설비 중복 — 값이 같아도 달라도 거부(지금처럼)
        for name, conflict in (("b.dat", [_sf6(date(2026, 5, 1), h2o=100.0), _sf6(date(2026, 5, 1), h2o=300.0)]),
                               ("c.dat", [_sf6(date(2026, 5, 1)), _sf6(date(2026, 5, 1))])):
            result = await import_file(_write(tmp_path, ef2_gis, conflict, name), "EF2", session)
            assert [(e.row_number, e.column) for e in result.row_errors] == [(3, "gis_name")]
            assert "2행과 같은 설비·같은 진단일 중복" in result.row_errors[0].reason
        assert await _history(session) == []


async def test_ef1_same_dga_date_with_different_values_is_rejected(session_factory, tmp_path):
    """묶음이 둘(DGA·Furan)이면 Furan 진단일만 다른 줄은 받는다 — 단 같은 DGA 진단일의 값이 다르면 오류, 같으면 한 건."""
    random.seed(5)
    base = ef1_transformer.generate_input_row()
    a = {**base, "dga_diag_time": date(2026, 3, 1), "dga_co": 600, "furan_diag_time": date(2024, 1, 1)}
    b = {**base, "dga_diag_time": date(2026, 3, 1), "dga_co": 100, "furan_diag_time": date(2026, 6, 1)}
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef1_transformer, [a, b]), "EF1", session)
        assert [(e.row_number, e.column) for e in result.row_errors] == [(3, "dga_diag_time")]
        assert "2행과 DGA(유중가스 분석) 진단일이 같은데 값이 다름" in result.row_errors[0].reason

        result = await import_file(_write(tmp_path, ef1_transformer, [a, {**b, "dga_co": 600}], "b.dat"), "EF1", session)
        assert result.ok, result.row_errors
        assert [(k, d) for k, d, _ in await _history(session, "EF1") if k in ("dga", "furan")] == [
            ("dga", date(2026, 3, 1)), ("furan", date(2024, 1, 1)), ("furan", date(2026, 6, 1)),
        ]


async def test_single_row_with_na_date_keeps_current_only(session_factory, tmp_path):
    async with session_factory() as session:
        assert (await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2026, 5, 1))], "a.dat"), "EF2", session)).ok
        result = await import_file(_write(tmp_path, ef2_gis, [_sf6(None, h2o=200.0)], "b.dat"), "EF2", session)
        assert result.ok
        assert await _current_sf6(session) == (None, 200.0)  # 지금처럼 현재값으로만
        assert [d for _, d, _ in await _history(session)] == [date(2026, 5, 1)]  # 이전 진단은 이력에 남는다


async def test_values_saved_before_feature_count_as_history(session_factory, tmp_path):
    """이 기능 전에 저장된 설비(이력 표가 비어 있음) — 현재값을 그 진단일의 이력 1건으로 보고 합친다."""
    async with session_factory() as session:
        await ingest_row(ef2_gis.calculate(_sf6(date(2026, 5, 1), h2o=200.0)), session)
        await session.commit()
        assert await _history(session) == []
        result = await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2024, 1, 1))]), "EF2", session)
        assert result.ok
        assert await _current_sf6(session) == (date(2026, 5, 1), 200.0)
        assert [d for _, d, _ in await _history(session)] == [date(2024, 1, 1), date(2026, 5, 1)]


# ------------------------------------------------------------------ 되돌리기·교체·상세
async def test_undo_restores_history(session_factory, tmp_path):
    async with session_factory() as session:
        assert (await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2026, 5, 1), h2o=200.0)], "a.dat"), "EF2", session)).ok
        result = await import_file(
            _write(tmp_path, ef2_gis, [_sf6(date(2026, 8, 1)), _sf6(date(2025, 1, 1))], "b.dat"), "EF2", session
        )
        assert result.ok and await _current_sf6(session) == (date(2026, 8, 1), 100.0)
        detail = await change_service.change_detail(session, result.change_id)
        assert [h["date"] for h in detail["rows"][0]["after"]["_history"]["sf6"]] == ["2025-01-01", "2026-05-01", "2026-08-01"]

        await change_service.undo_change(session, result.change_id, actor="admin")
        await session.commit()
        assert await _current_sf6(session) == (date(2026, 5, 1), 200.0)
        assert [d for _, d, _ in await _history(session)] == [date(2026, 5, 1)]


async def test_replace_keeps_only_file_history(session_factory, tmp_path):
    async with session_factory() as session:
        rows = [_sf6(date(2026, 5, 1)), _sf6(date(2024, 1, 1))]
        assert (await import_file(_write(tmp_path, ef2_gis, rows, "a.dat"), "EF2", session)).ok
        result = await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2025, 3, 1))], "b.dat"), "EF2", session, replace=True)
        assert result.ok and result.replaced_rows == 1
        assert [d for _, d, _ in await _history(session)] == [date(2025, 3, 1)]
        assert await _current_sf6(session) == (date(2025, 3, 1), 100.0)


async def test_detail_api_lists_history_newest_first(client, session_factory, tmp_path):
    async with session_factory() as session:
        rows = [_sf6(date(2026, 5, 1), h2o=200.0), _sf6(date(2024, 11, 1))]
        assert (await import_file(_write(tmp_path, ef2_gis, rows), "EF2", session)).ok
        eq_id = await session.scalar(select(Equipment.equipment_id).where(Equipment.ef_code == "EF2"))
    body = (await client.get(f"/api/equipment/{eq_id}")).json()
    [group] = body["diagnosis_history"]
    assert (group["key"], group["label"], group["date_label"], group["score_label"]) == ("sf6", "SF6 가스 분석", "진단일", "SF6 감점")
    assert [c["name"] for c in group["columns"]] == ["sf6_so2", "sf6_leak", "sf6_h2o", "sf6_purity"]
    assert [(e["diag_date"], e["score"], e["current"]) for e in group["entries"]] == [
        ("2026-05-01", -10.0, True), ("2024-11-01", 0.0, False),
    ]
    ef1_id = await _first_id(session_factory, "EF1")
    assert [g["key"] for g in (await client.get(f"/api/equipment/{ef1_id}")).json()["diagnosis_history"]] == [
        "dga", "furan", "dielectric", "acid", "moisture",
    ]


async def _first_id(session_factory, ef_code):
    async with session_factory() as session:
        return await session.scalar(select(Equipment.equipment_id).where(Equipment.ef_code == ef_code).limit(1))


# ------------------------------------------------------------------ 다른 유형
async def test_ef1_groups_pick_latest_independently(session_factory, tmp_path):
    """DGA는 A줄이, Furan은 B줄이 최신 — 묶음마다 따로 고르고, 진단이 아닌 항목은 진단일이 가장 늦은 줄(B)."""
    random.seed(3)
    base = ef1_transformer.generate_input_row()
    a = {**base, "dga_diag_time": date(2026, 3, 1), "dga_co": 600, "furan_diag_time": date(2024, 1, 1),
         "furan_2FAL": 1, "load_percent": 30.0}
    b = {**base, "dga_diag_time": date(2025, 1, 1), "dga_co": 100, "furan_diag_time": date(2026, 6, 1),
         "furan_2FAL": 9, "load_percent": 60.0}
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef1_transformer, [a, b]), "EF1", session)
        assert result.ok, (result.file_errors, result.row_errors)
        eq_id = await session.scalar(select(Equipment.equipment_id))
        row, _ = await ef1_transformer.load_inputs(session, eq_id)
        assert (row["dga_diag_time"], row["dga_co"]) == (date(2026, 3, 1), 600)
        assert (row["furan_diag_time"], row["furan_2FAL"]) == (date(2026, 6, 1), 9)
        assert row["load_percent"] == 60.0
        assert [(k, d) for k, d, _ in await _history(session, "EF1") if k in ("dga", "furan")] == [
            ("dga", date(2025, 1, 1)), ("dga", date(2026, 3, 1)), ("furan", date(2024, 1, 1)), ("furan", date(2026, 6, 1)),
        ]


async def test_ef3_condition_group_takes_latest_diagnosis(session_factory, tmp_path):
    from tests.test_ef3_cable import _base_row as cable_row

    old = cable_row(recent_diag_date=date(2024, 1, 1), max_temp_diag="이상", diff_temp=9.0)
    new = cable_row(recent_diag_date=date(2026, 1, 1))
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef3_cable, [new, old]), "EF3", session)
        assert result.ok, (result.file_errors, result.row_errors)
        eq_id = await session.scalar(select(Equipment.equipment_id))
        row, _ = await ef3_cable.load_inputs(session, eq_id)
        assert (row["recent_diag_date"], row["max_temp_diag"], row["diff_temp"]) == (date(2026, 1, 1), "양호", 0.0)
        assert len(await _history(session, "EF3")) == 2


async def test_types_without_groups_still_reject_duplicates(session_factory, tmp_path):
    assert not diagnosis_history.groups(ef4_switchgear)
    row = ef4_switchgear.generate_input_row()
    async with session_factory() as session:
        result = await import_file(_write(tmp_path, ef4_switchgear, [row, dict(row)]), "EF4", session)
        assert [e.column for e in result.row_errors] == [ef4_switchgear.NAME_FIELD]
        assert "중복" in result.row_errors[0].reason


def test_groups_reference_real_columns():
    for module in (ef1_transformer, ef2_gis, ef3_cable):
        inputs = {c["name"] for c in module.INPUT_COLUMNS}
        calcs = {c["name"] for c in module.CALCULATED_COLUMNS}
        fields = []
        for g in diagnosis_history.groups(module):
            assert g["date"] in inputs and set(g["fields"]) <= inputs and g["score_field"] in calcs, g["key"]
            fields += g["fields"]
        assert len(fields) == len(set(fields))  # 한 칸은 한 묶음에만


# ------------------------------------------------------------------ 마이그레이션
def test_diagnosis_history_migration_round_trip(tmp_path, monkeypatch):
    db_path = tmp_path / "diag.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()

    def tables():
        with sqlite3.connect(db_path) as conn:
            return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    try:
        cfg = Config()
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        command.upgrade(cfg, "head")
        assert "diagnosis_history" in tables()
        command.downgrade(cfg, "b8d4f2a6c9e1")
        assert "diagnosis_history" not in tables()
        command.upgrade(cfg, "head")
        assert "diagnosis_history" in tables()
    finally:
        get_settings.cache_clear()


# ------------------------------------------------------------------ 이력 그래프 기준(charts)
def _clean_ef1_row():
    """DGA 판정이 '정상'인 EF1 입력 — 가스 0, CO 100·CO₂ 4000(CO₂/CO 비 40, 기준선 확인 중에도 3 이상)."""
    random.seed(11)
    row = ef1_transformer.generate_input_row()
    row.update(dga_h2=0, dga_c2h2=0, dga_c2h4=0, dga_c2h6=0, dga_ch4=0, dga_c3h8=0, dga_co=100, dga_co2=4000)
    return row


def _clean_rows():
    from tests.test_ef3_cable import _base_row as cable_row

    return {ef1_transformer: _clean_ef1_row(), ef2_gis: _base_row(), ef3_cable: cable_row()}


def test_chart_limits_and_bad_values_match_calculation():
    """그래프 기준선 바로 위·아래(초과 gt·이상 ge·이하 le·미만 lt)와 '감점이 붙는 값'을 실제 계산에 넣으면 감점이 달라진다."""
    for module, base in _clean_rows().items():
        dtypes = {c["name"]: c["dtype"] for c in module.INPUT_COLUMNS}
        choices = {c["name"]: c.get("choices") for c in module.INPUT_COLUMNS}
        for g in diagnosis_history.groups(module):
            # chart_score: 기준선 하나로 최종 감점이 정해지지 않는 묶음(EF1 DGA — TCG 보정)은 그 묶음이 준 점수로 확인
            if "chart_score" in g:
                score = lambda **kw: g["chart_score"]({**base, **kw})  # noqa: E731
            else:
                score = lambda **kw: module.calculate({**base, **kw})[g["score_field"]]  # noqa: E731
            for field, spec in g["charts"].items():
                assert field in g["fields"], (g["key"], field)
                given = spec.get("given", {})
                step = 1 if dtypes[field] == "int" else 0.01
                # limits_by(설비 입력값별 기준)는 값마다 그 값을 넣고 확인한다
                cases = ([({by["field"]: value}, limits) for value, limits in by["options"].items()]
                         if (by := spec.get("limits_by")) else [({}, spec.get("limits", []))])
                for when, limits in cases:
                    for limit in limits:
                        v = limit["value"]
                        ok, bad = {"gt": (v, v + step), "ge": (v - step, v), "le": (v + step, v), "lt": (v, v - step)}[limit["op"]]
                        assert score(**when, **given, **{field: bad}) < score(**when, **given, **{field: ok}), (g["key"], field, when, limit)
                if spec.get("bad"):
                    good = next(c for c in choices[field] if c not in spec["bad"])
                    for value in spec["bad"]:
                        assert score(**{field: value}) < score(**{field: good}), (g["key"], field, value)


async def test_detail_api_includes_chart_tabs(client, session_factory, tmp_path):
    async with session_factory() as session:
        assert (await import_file(_write(tmp_path, ef2_gis, [_sf6(date(2026, 5, 1))]), "EF2", session)).ok
        eq_id = await session.scalar(select(Equipment.equipment_id).where(Equipment.ef_code == "EF2"))
    [group] = (await client.get(f"/api/equipment/{eq_id}")).json()["diagnosis_history"]
    assert [(c["name"], c["dtype"]) for c in group["columns"]] == [
        ("sf6_so2", "float"), ("sf6_leak", "str"), ("sf6_h2o", "float"), ("sf6_purity", "float"),
    ]
    charts = {c["field"]: c for c in group["charts"]}
    assert list(charts) == ["sf6_h2o", "sf6_purity", "sf6_so2", "sf6_leak"]
    assert charts["sf6_h2o"]["kind"] == "number" and [l["value"] for l in charts["sf6_h2o"]["limits"]] == [150, 300]
    assert charts["sf6_leak"] == {"field": "sf6_leak", "label": "sf6_누기", "kind": "category", "limits": [], "bad": ["있음"], "note": None}
    assert charts["sf6_purity"]["note"] == "수분 150 초과일 때만 판정"
