"""전체 설비 5개년 예측 요약(Stage 26-2) — 설비별 예측과 같은 값, 0년차 = 저장된 점수, 처음 바뀌는 해·악화 구분, 저장해 둔 결과."""
import random

from sqlalchemy import select

from app.db.models import ScoreSnapshot
from app.equipment_types import ef1_transformer, ef4_switchgear
from app.services import equipment_service
from app.services.equipment_service import _projection, projection_summary
from app.services.ingest import ingest_row


async def _seed(session, module, n, seed):
    random.seed(seed)
    for _ in range(n):
        await ingest_row(module.calculate(module.generate_input_row()), session)
    await session.commit()


async def test_summary_matches_per_equipment_projection(session_factory):
    async with session_factory() as session:
        await _seed(session, ef1_transformer, 4, 3)
        await _seed(session, ef4_switchgear, 3, 4)
        summary = await projection_summary(session)
        assert summary.years == 5 and len(summary.items) == 7
        snaps = {s.equipment_id: s for s in (await session.execute(select(ScoreSnapshot))).scalars()}
        for item in summary.items:
            module = ef1_transformer if item.ef_code == "EF1" else ef4_switchgear
            points = await _projection(session, module, item.equipment_id)
            assert item.statuses == [p.status for p in points]
            assert item.pof == [p.pof for p in points]
            assert item.pof[0] == snaps[item.equipment_id].pof  # 0년차 = 저장된 점수
            assert len(item.statuses) == 6
            if item.first_change is None:
                assert len(set(item.statuses)) == 1 and item.trend == "same" and item.change_labels == []
            else:
                k = item.first_change
                assert item.statuses[k] != item.statuses[k - 1] and len(set(item.statuses[:k])) == 1
                assert item.change_labels == [c.label for c in points[k].pof_changes]


async def test_trend_classification(session_factory, monkeypatch):
    async with session_factory() as session:
        await _seed(session, ef4_switchgear, 1, 5)
        orig = equipment_service._projection

        async def fake(session, module, eq_id, options=None):
            pts = await orig(session, module, eq_id, options)
            for p, st in zip(pts, ["normal", "review", "review", "normal", "normal", "replace"]):
                p.status = st
            return pts

        monkeypatch.setattr(equipment_service, "_projection", fake)
        equipment_service._summary_cache = None
        [item] = (await projection_summary(session)).items
        assert item.trend == "mixed" and item.first_change == 1


async def test_summary_is_reused_until_scores_change(session_factory, monkeypatch):
    async with session_factory() as session:
        await _seed(session, ef4_switchgear, 2, 6)
        equipment_service._summary_cache = None
        first = await projection_summary(session)
        calls = []
        orig = equipment_service._build_projection_summary

        async def counting(session):
            calls.append(1)
            return await orig(session)

        monkeypatch.setattr(equipment_service, "_build_projection_summary", counting)
        assert await projection_summary(session) is first and calls == []
        await _seed(session, ef4_switchgear, 1, 7)  # 새 설비 → 점수 이력 기록 시각·설비 수가 바뀐다
        again = await projection_summary(session)
        assert calls == [1] and len(again.items) == 3


async def test_api_route(client):
    resp = await client.get("/api/equipment/projection-summary")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["items"]) == 3 and body["years"] == 5
    assert set(body["items"][0]) >= {"equipment_id", "statuses", "pof", "first_change", "change_labels", "trend", "ef_name"}
