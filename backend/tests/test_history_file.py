"""진단 이력 전용 파일(Stage 24-2) — 묶음 하나의 값만 담은 파일 넣기·내려받기·되돌리기·관리자 API."""
import random
from datetime import date

from sqlalchemy import select, update

from app.db.models import DgaReading, DiagnosisHistory, LoadCondition, ScoreSnapshot
from app.equipment_types import ef1_transformer
from app.services import change_service, data_admin_service, history_file_service
from app.services.import_service import import_file

HEADER = "factory_code\ttransformer_name\tdga_diag_time\tdga_h2\tdga_c2h2\tdga_c2h4\tdga_c2h6\tdga_ch4\tdga_c3h8\tdga_co\tdga_co2"
CLEAN = "0\t0\t0\t0\t0\t0\t100\t4000"


def _equipment_row():
    random.seed(24)
    row = ef1_transformer.generate_input_row()
    row.update(factory_code="H1", transformer_name="TRH", dga_diag_time=date(2024, 11, 1),
               dga_h2=0, dga_c2h2=0, dga_c2h4=0, dga_c2h6=0, dga_ch4=0, dga_c3h8=0, dga_co=100, dga_co2=4000)
    return row


async def _seed(session, tmp_path):
    row = _equipment_row()
    names = [c["name"] for c in ef1_transformer.INPUT_COLUMNS]
    fmt = lambda v: "N/A" if v is None else (v.isoformat() if isinstance(v, date) else str(v))  # noqa: E731
    path = tmp_path / "eq.dat"
    path.write_text("\t".join(names) + "\n" + "\t".join(fmt(row[n]) for n in names) + "\n", encoding="utf-8")
    result = await import_file(str(path), "EF1", session)
    assert result.ok, result.row_errors


def _text(*lines):
    return "\n".join([HEADER, *lines]) + "\n"


async def _dga_dates(session):
    return (await session.execute(
        select(DiagnosisHistory.diag_date).where(DiagnosisHistory.group_key == "dga").order_by(DiagnosisHistory.diag_date)
    )).scalars().all()


async def _pof(session):
    return (await session.execute(select(ScoreSnapshot.pof))).scalar_one()


async def test_old_diagnosis_goes_to_history_only(session_factory, tmp_path):
    async with session_factory() as session:
        await _seed(session, tmp_path)
        pof = await _pof(session)
        result = await history_file_service.import_history_text(
            session, _text(f"H1\tTRH\t2022-11-01\t450\t0\t0\t0\t0\t0\t100\t4000", f"H1\tTRH\t2023.11.01\t{CLEAN.replace('0', '1', 1)}"),
            "EF1", "dga")
        assert result.ok, (result.file_errors, result.row_errors)
        assert (result.inserted_entries, result.score_changed, result.equipment_count) == (2, 0, 1)
        assert [a["action"] for a in result.row_actions] == ["추가", "추가"] and not any(a["current"] for a in result.row_actions)
        assert "점수에 쓰는 진단은 그대로" in result.history_notes[0]
        assert await _dga_dates(session) == [date(2022, 11, 1), date(2023, 11, 1), date(2024, 11, 1)]
        assert (await session.execute(select(DgaReading.diag_time))).scalar_one() == date(2024, 11, 1)
        assert await _pof(session) == pof


async def test_newer_diagnosis_updates_current_and_score_but_not_other_dates(session_factory, tmp_path):
    async with session_factory() as session:
        await _seed(session, tmp_path)
        await session.execute(update(LoadCondition).values(measured_at=date(2025, 1, 2)))
        await session.commit()
        pof = await _pof(session)
        result = await history_file_service.import_history_text(
            session, _text("H1\tTRH\t2025-11-01\t450\t0\t0\t0\t0\t0\t100\t4000"), "EF1", "dga")
        assert result.ok and result.score_changed == 1 and result.row_actions[0]["current"]
        dga = (await session.execute(select(DgaReading))).scalar_one()
        assert (dga.diag_time, dga.dga_h2) == (date(2025, 11, 1), 450)
        assert await _pof(session) == round(pof - 36, 1)  # H₂ 450 추적관리2 + TCG 450 → 이상 −36(2026-12-08 TCG 보정), POF 합산
        # DGA 값이 없는 입력 테이블의 반영일은 그대로
        assert (await session.execute(select(LoadCondition.measured_at))).scalar_one() == date(2025, 1, 2)


async def test_row_errors_and_file_errors(session_factory, tmp_path):
    async with session_factory() as session:
        await _seed(session, tmp_path)
        result = await history_file_service.import_history_text(session, _text(
            f"H1\tNOPE\t2023-11-01\t{CLEAN}",
            f"H1\tTRH\tN/A\t{CLEAN}",
            f"H1\tTRH\t2023-11-01\t{CLEAN}",
            f"H1\tTRH\t2023-11-01\t{CLEAN}",
            f"H1\tTRH\t2023-11-02\tabc\t0\t0\t0\t0\t0\t100\t4000",
        ), "EF1", "dga", dry_run=True)
        reasons = [(e.row_number, e.reason) for e in result.row_errors]
        assert reasons[0] == (2, "등록되지 않은 설비(이력 파일로는 설비를 만들지 않음)")
        assert reasons[1] == (3, "N/A 불가(설비·진단일)")
        assert reasons[2][0] == 5 and "4행과 같은 설비·같은 진단일 중복" in reasons[2][1]
        assert reasons[3] == (6, "float 형식이 아님")  # DGA 가스는 소수 입력(2026-12-10)

        missing = await history_file_service.import_history_text(session, "factory_code\ttransformer_name\tdga_diag_time\n", "EF1", "dga")
        assert missing.file_errors and missing.file_errors[0].startswith("필수 컬럼 없음: dga_h2")
        wrong = await history_file_service.import_history_text(session, _text(), "EF1", "nope")
        assert wrong.file_errors == ["EF1에 없는 진단 묶음: nope (있는 묶음: dga, furan, dielectric, acid, moisture)"]
        assert await _dga_dates(session) == [date(2024, 11, 1)]


async def test_same_values_are_not_applied(session_factory, tmp_path):
    async with session_factory() as session:
        await _seed(session, tmp_path)
        result = await history_file_service.import_history_text(session, _text(f"H1\tTRH\t2024-11-01\t{CLEAN}"), "EF1", "dga")
        assert result.ok and result.unchanged_rows == 1 and result.change_id is None
        assert result.row_actions[0]["action"] == "변경 없음"


async def test_undo_restores_history_and_current_values(session_factory, tmp_path):
    async with session_factory() as session:
        await _seed(session, tmp_path)
        pof = await _pof(session)
        result = await history_file_service.import_history_text(
            session, _text(f"H1\tTRH\t2021-11-01\t{CLEAN}", "H1\tTRH\t2025-11-01\t450\t0\t0\t0\t0\t0\t100\t4000"), "EF1", "dga",
            actor="admin")
        assert result.change_id
        detail = await change_service.change_detail(session, result.change_id)
        assert detail["kind_label"] == "진단 이력 넣기" and detail["undo_check"]["possible"]
        await change_service.undo_change(session, result.change_id, actor="admin")
        await session.commit()
        assert await _dga_dates(session) == [date(2024, 11, 1)]
        assert (await session.execute(select(DgaReading.dga_h2))).scalar_one() == 0
        assert await _pof(session) == pof


async def test_export_round_trip_and_missing_value_warning(session_factory, tmp_path):
    async with session_factory() as session:
        await _seed(session, tmp_path)
        await history_file_service.import_history_text(session, _text(f"H1\tTRH\t2022-11-01\t{CLEAN}"), "EF1", "dga")
        text, count = await data_admin_service.export_history(session, "EF1", "dga")
        assert count == 2 and text.splitlines()[1] == HEADER  # 1행 한글 항목명
        again = await history_file_service.import_history_text(session, text, "EF1", "dga", dry_run=True)
        assert again.ok and again.unchanged_rows == 2 and again.equipment_count == 0

        # 빈 항목(N/A·빈 칸)은 그 항목 값이 있는 이전 진단으로 채워 계산 — 경고가 아니라 안내(Stage 30)
        for cell in ("N/A", ""):
            blank = await history_file_service.import_history_text(
                session, _text(f"H1\tTRH\t2025-11-01\t0\t0\t0\t0\t0\t0\t{cell}\t4000"), "EF1", "dga", dry_run=True)
            assert blank.ok and blank.na_values == {"dga_co": 1} and blank.warnings == []
            assert any("이전 진단 값으로 계산" in n and "2024-11-01" in n for n in blank.history_notes)


# ------------------------------------------------------------------ 관리자 API
async def test_admin_api_targets_template_import_export(client, session_factory, tmp_path, monkeypatch):
    from app.auth.state import AdminAuthStore, get_auth_store
    from app.core.config import get_settings
    from app.main import app

    monkeypatch.setenv("AUTH_MODE", "local")
    get_settings.cache_clear()
    store = AdminAuthStore()
    app.dependency_overrides[get_auth_store] = lambda: store
    headers = {"Authorization": f"Bearer {store.issue_session('admin')[0]}"}
    try:
        async with session_factory() as session:
            await _seed(session, tmp_path)
        targets = {t["ef_code"]: t for t in (await client.get("/api/admin/data/targets", headers=headers)).json()}
        assert [g["key"] for g in targets["EF1"]["history_groups"]] == ["dga", "furan", "dielectric", "acid", "moisture"]
        assert targets["EF7"]["history_groups"] == []

        tpl = (await client.get("/api/admin/data/template", params={"ef_code": "EF1", "history": "dga"}, headers=headers)).json()
        assert tpl["header"] == HEADER and tpl["key"] == ["factory_code", "transformer_name", "dga_diag_time"]
        assert {c["name"]: c["na_allowed"] for c in tpl["columns"]}["dga_co"] is True

        body = {"ef_code": "EF1", "history": "dga", "text": _text(f"H1\tTRH\t2022-11-01\t{CLEAN}"), "check": True}
        checked = (await client.post("/api/admin/data/import", json=body, headers=headers)).json()
        assert checked["kind"] == "history" and checked["ok"] and checked["row_actions"][0]["action"] == "추가"
        applied = (await client.post("/api/admin/data/import", json={**body, "check": False}, headers=headers)).json()
        assert applied["ok"] and applied["imported_rows"] == 1 and applied["change_id"]
        bad = await client.post("/api/admin/data/import", json={**body, "replace": True}, headers=headers)
        assert bad.status_code == 400

        resp = await client.get("/api/admin/data/export", params={"ef_code": "EF1", "history": "dga"}, headers=headers)
        assert resp.status_code == 200 and resp.headers["x-row-count"] == "5"  # conftest 3대 + TRH 2건
        assert "EF1_history_dga_" in resp.headers["content-disposition"]
        assert (await client.get("/api/admin/data/export", params={"ef_code": "EF7", "history": "x"}, headers=headers)).status_code == 404
    finally:
        app.dependency_overrides.pop(get_auth_store, None)
        get_settings.cache_clear()


async def test_sample_history_files_match_their_equipment_files(session_factory):
    """sample_data/ef{1,2,3}/sample_history_<묶음>.dat — 짝인 설비 파일(EF1 sample_history, EF2·EF3 sample_valid)을 넣은
    DB에 그대로 다시 넣으면 바뀌는 것이 없다(내려받기와 같은 형식, 만든 방법: 설비 파일을 넣고 묶음별로 내려받기)."""
    from pathlib import Path

    from app.equipment_types.registry import get_module
    from app.services import diagnosis_history

    root = Path(__file__).resolve().parent.parent / "sample_data"
    async with session_factory() as session:
        for ef, source in (("EF1", "sample_history.dat"), ("EF2", "sample_valid.dat"), ("EF3", "sample_valid.dat")):
            folder = root / ef.lower()
            assert (await import_file(str(folder / source), ef, session)).ok
            for g in diagnosis_history.groups(get_module(ef)):
                result = await history_file_service.import_history_file(
                    session, str(folder / f"sample_history_{g['key']}.dat"), ef, g["key"], dry_run=True)
                assert result.ok, (ef, g["key"], result.file_errors, result.row_errors[:3])
                assert result.total_rows > 0 and result.unchanged_rows == result.total_rows, (ef, g["key"])
