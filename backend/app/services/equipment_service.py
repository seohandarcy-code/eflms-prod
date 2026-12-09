"""라우터는 이 모듈을 통해서만 DB에 접근한다 (직접 쿼리 금지 — 루트 CLAUDE.md 규칙).

공통 테이블(equipment/score_snapshot)만 직접 읽고, 유형별 정보(최근 진단일, 상세, 점수 예측용
입력 복원)는 레지스트리의 설비유형 모듈에 맡긴다(Stage 8-4).
"""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_kst
from app.core.config import get_settings
from app.db.models import DataChange, Equipment, ScoreHistory, ScoreRefreshRun, ScoreSnapshot
from app.services import diagnosis_history
from app.services.job_lock import factory_for
from app.equipment_types.base import EquipmentTypeModule
from app.equipment_types.formula_docs import build_payload as build_formula_payload
from app.equipment_types.rounding import round1
from app.equipment_types.registry import UnknownEquipmentTypeError, all_modules, get_module
from app.services.reference_data import calc_options
from app.schemas.equipment import (
    BreakdownItem,
    EquipmentDetail,
    EquipmentStatus,
    EquipmentSummary,
    EquipmentTypeOut,
    FormulaDocsOut,
    ProjectionChange,
    ProjectionSummary,
    ProjectionSummaryItem,
    ScoreHistoryPoint,
    ProjectionPoint,
    ScoreSnapshotOut,
    SummaryKPI,
    TypeKPI,
)

PROJECTION_YEARS = 5


def classify_status(pof: float, cof: float, dof: float) -> EquipmentStatus:
    """정상/교체검토/즉시교체 3단계 판정.

    COF·DOF가 둘 다 60 초과면 완화된 POF 기준(정상 >50 / 교체검토 30~50 / 즉시교체 <30)을,
    그렇지 않으면 엄격한 POF 기준(정상 >60 / 교체검토 40~60 / 즉시교체 <40)을 적용한다.
    모든 설비유형에 같은 기준을 쓴다(EF2 도입 시 확인, docs/DATA_DICTIONARY.md).
    """
    if cof > 60 and dof > 60:
        normal_bar, replace_bar = 50, 30
    else:
        normal_bar, replace_bar = 60, 40

    if pof > normal_bar:
        return "normal"
    if pof >= replace_bar:
        return "review"
    return "replace"


async def list_equipment(
    session: AsyncSession, factory_code: str | None = None, ef_code: str | None = None
) -> list[EquipmentSummary]:
    stmt = select(Equipment, ScoreSnapshot).join(ScoreSnapshot, ScoreSnapshot.equipment_id == Equipment.equipment_id)
    if factory_code:
        stmt = stmt.where(Equipment.factory_code == factory_code)
    if ef_code:
        stmt = stmt.where(Equipment.ef_code == ef_code)
    rows = (await session.execute(stmt)).all()

    # 최근 진단일은 유형마다 기준 측정이 달라(EF1 DGA, EF2 SF6) 유형별로 한 번씩 모아서 조회한다.
    ids_by_type: dict[str, list[int]] = defaultdict(list)
    for equipment, _ in rows:
        ids_by_type[equipment.ef_code].append(equipment.equipment_id)
    diag_dates: dict[int, date] = {}
    for code, ids in ids_by_type.items():
        try:
            diag_dates.update(await get_module(code).last_diag_dates(session, ids))
        except UnknownEquipmentTypeError:
            continue  # 레지스트리에서 빠진 유형의 잔여 데이터 — 진단일 없이 표시

    summaries = [
        EquipmentSummary(
            equipment_id=equipment.equipment_id,
            factory_code=equipment.factory_code,
            ef_code=equipment.ef_code,
            equipment_name=equipment.equipment_name,
            voltage=equipment.voltage,
            operation_start_time=equipment.operation_start_time,
            pof=score.pof,
            cof=score.cof,
            dof=score.dof,
            total_score=score.total_score,
            status=classify_status(score.pof, score.cof, score.dof),
            last_diag_date=diag_dates.get(equipment.equipment_id),
        )
        for equipment, score in rows
    ]
    summaries.sort(key=lambda item: item.total_score)
    return summaries


# BREAKDOWN 필드 이름이 계산 결과 이름과 다른 경우(EF1 — DB 컬럼은 소문자·숫자 시작 불가)
_CALC_NAME = {"oltc_96t_minus": "oltc_96T_minus", "first_voltage_minus": "1st_voltage_minus"}


async def _projection(
    session: AsyncSession, module: EquipmentTypeModule, equipment_id: int, options: dict | None = None
) -> list[ProjectionPoint]:
    """저장된 입력으로 기준일만 N년씩 늦춰 같은 공식으로 재계산한다 — 0년차는 저장된 점수와 같다.
    해마다 판정과, 직전 해보다 값이 바뀐 POF 감점 항목(pof_changes)을 함께 준다(Stage 21-2).
    options: 참고표 계산 인자 — 여러 설비를 한 번에 계산할 때(projection_summary) 유형마다 한 번만 읽어 넘긴다."""
    loaded = await module.load_inputs(session, equipment_id)
    if loaded is None:
        return []
    input_row, base_date = loaded
    if options is None:
        options = await calc_options(session, module)  # 참고표가 있는 유형(EF7~)만 — Stage 15-0
    items = [(i["field"], _CALC_NAME.get(i["field"], i["field"]), i["label"]) for i in module.BREAKDOWN["pof"]]
    points: list[ProjectionPoint] = []
    previous: dict | None = None
    for years in range(PROJECTION_YEARS + 1):
        # 공식이 경과일수/365로 연수를 계산하므로 365일 단위로 늘려야 정확히 +N년이 된다.
        as_of = base_date + timedelta(days=365 * years)
        calc = module.calculate(input_row, as_of=as_of, **options)
        changes = []
        if previous is not None:
            for field, name, label in items:
                now, before = calc.get(name), previous.get(name)
                if isinstance(now, (int, float)) and isinstance(before, (int, float)) and now != before:
                    changes.append(ProjectionChange(field=field, label=label, value=now, delta=round1(now - before)))
        points.append(
            ProjectionPoint(
                years_ahead=years,
                as_of=as_of,
                pof=calc["pof"],
                cof=calc["cof"],
                dof=calc["dof"],
                total_score=calc["total_score"],
                status=classify_status(calc["pof"], calc["cof"], calc["dof"]),
                pof_changes=changes,
            )
        )
        previous = calc
    return points


_STATUS_RANK = {"normal": 0, "review": 1, "replace": 2}


# 전체 예측 요약은 305대 기준 1.6초가 걸려(2026-12-08 측정) 결과를 한 벌 저장해 두고 다시 쓴다(프로세스마다).
# 점수가 다시 계산되면(입력 반영·점수 갱신·참고표 변경·되돌리기) 점수 이력의 기록 시각이 바뀌므로 그 값과 오늘 날짜,
# 설비 수, 마지막 변경 이력 번호가 같을 때만 쓴다.
_summary_cache: tuple[tuple, ProjectionSummary] | None = None


async def _summary_key(session: AsyncSession) -> tuple:
    recorded = (await session.execute(select(func.max(ScoreHistory.recorded_at)))).scalar()
    count = (await session.execute(select(func.count()).select_from(ScoreSnapshot))).scalar()
    change = (await session.execute(select(func.max(DataChange.change_id)))).scalar()
    return (str(session.bind.url), today_kst(), recorded, count, change)


async def projection_summary(session: AsyncSession) -> ProjectionSummary:
    """전체 설비의 5개년 POF 예측 요약(Stage 26-2, 대시보드 '5개년 POF 예측 분포') — 설비별 예측(_projection)과 같은 계산.
    설비마다 연도별 판정·POF, 처음 상태가 바뀌는 해와 그 해 바뀐 감점 항목, 악화/개선 구분. 사업장·설비유형 필터는 화면이 건다."""
    global _summary_cache
    key = await _summary_key(session)
    if _summary_cache is not None and _summary_cache[0] == key:
        return _summary_cache[1]
    result = await _build_projection_summary(session)
    _summary_cache = (key, result)
    return result


async def _build_projection_summary(session: AsyncSession) -> ProjectionSummary:
    rows = (await session.execute(
        select(Equipment).join(ScoreSnapshot, ScoreSnapshot.equipment_id == Equipment.equipment_id)
        .order_by(Equipment.ef_code, Equipment.factory_code, Equipment.equipment_name)
    )).scalars().all()
    options_of: dict[str, dict] = {}
    items: list[ProjectionSummaryItem] = []
    base_dates: list[date] = []
    for equipment in rows:
        try:
            module = get_module(equipment.ef_code)
        except UnknownEquipmentTypeError:
            continue
        if equipment.ef_code not in options_of:
            options_of[equipment.ef_code] = await calc_options(session, module)
        points = await _projection(session, module, equipment.equipment_id, options_of[equipment.ef_code])
        if not points:
            continue
        base_dates.append(points[0].as_of)
        statuses = [p.status for p in points]
        first = next((i for i in range(1, len(points)) if statuses[i] != statuses[i - 1]), None)
        ranks = [_STATUS_RANK[s] for s in statuses]
        worse = any(b > a for a, b in zip(ranks, ranks[1:]))
        better = any(b < a for a, b in zip(ranks, ranks[1:]))
        items.append(ProjectionSummaryItem(
            equipment_id=equipment.equipment_id,
            factory_code=equipment.factory_code,
            ef_code=equipment.ef_code,
            ef_name=module.EF_NAME,
            equipment_name=equipment.equipment_name,
            statuses=statuses,
            pof=[p.pof for p in points],
            first_change=first,
            change_labels=[c.label for c in points[first].pof_changes] if first is not None else [],
            trend="mixed" if worse and better else "worse" if worse else "better" if better else "same",
        ))
    return ProjectionSummary(base_date=max(base_dates) if base_dates else None, years=PROJECTION_YEARS, items=items)


async def get_equipment_detail(session: AsyncSession, equipment_id: int) -> EquipmentDetail | None:
    equipment = await session.get(Equipment, equipment_id)
    score = await session.get(ScoreSnapshot, equipment_id)
    if equipment is None or score is None:
        return None
    try:
        module = get_module(equipment.ef_code)
    except UnknownEquipmentTypeError:
        return None
    type_detail = await module.load_detail(session, equipment_id)
    if type_detail is None:
        return None

    return EquipmentDetail(
        equipment_id=equipment.equipment_id,
        factory_code=equipment.factory_code,
        ef_code=equipment.ef_code,
        ef_name=module.EF_NAME,
        equipment_name=equipment.equipment_name,
        voltage=equipment.voltage,
        operation_start_time=equipment.operation_start_time,
        status=classify_status(score.pof, score.cof, score.dof),
        score=ScoreSnapshotOut.model_validate(score),
        type_detail=type_detail,
        projection=await _projection(session, module, equipment_id),
        diagnosis_history=await diagnosis_history.detail(session, module, equipment_id),
    )


async def get_summary(session: AsyncSession, ef_code: str | None = None) -> SummaryKPI:
    stmt = select(
        Equipment.ef_code, ScoreSnapshot.pof, ScoreSnapshot.cof, ScoreSnapshot.dof, ScoreSnapshot.computed_at
    ).join(Equipment, Equipment.equipment_id == ScoreSnapshot.equipment_id)
    if ef_code:
        stmt = stmt.where(Equipment.ef_code == ef_code)
    rows = (await session.execute(stmt)).all()

    statuses_by_type: dict[str, list[EquipmentStatus]] = defaultdict(list)
    for code, pof, cof, dof, _ in rows:
        statuses_by_type[code].append(classify_status(pof, cof, dof))

    names = {module.EF_CODE: module.EF_NAME for module in all_modules()}
    by_type = [
        TypeKPI(
            ef_code=code,
            ef_name=names.get(code, code),
            total_equipment=len(statuses),
            review_count=statuses.count("review"),
            replace_count=statuses.count("replace"),
        )
        for code, statuses in sorted(statuses_by_type.items())
    ]
    score_dates, diag_dates = await _summary_dates(session, list(statuses_by_type))
    last_run = await _last_refresh(session)
    return SummaryKPI(
        total_equipment=len(rows),
        review_count=sum(t.review_count for t in by_type),
        replace_count=sum(t.replace_count for t in by_type),
        last_updated=max((computed_at for *_, computed_at in rows), default=None),
        score_as_of=min(score_dates, default=None),
        score_as_of_latest=max(score_dates, default=None),
        data_updated_on=max(diag_dates, default=None),
        score_refreshed_at=last_run[0] if last_run else None,
        score_refresh_trigger=last_run[1] if last_run else None,
        score_refresh_auto=get_settings().score_refresh_auto,
        by_type=by_type,
    )


async def _last_refresh(session: AsyncSession) -> tuple | None:
    """마지막 점수 갱신(성공·일부 실패)의 (종료 시각, 구분). 마이그레이션 전 DB(테이블 없음)면 None —
    요청 세션의 트랜잭션을 더럽히지 않게 별도 세션으로 읽는다(Stage 21-1c)."""
    try:
        async with factory_for(session)() as other:
            stmt = (
                select(ScoreRefreshRun.finished_at, ScoreRefreshRun.trigger)
                .where(ScoreRefreshRun.status.in_(("success", "partial")))
                .order_by(ScoreRefreshRun.run_id.desc())
                .limit(1)
            )
            return (await other.execute(stmt)).first()
    except DBAPIError:
        return None


async def _summary_dates(session: AsyncSession, ef_codes: list[str]) -> tuple[list[date], list[date]]:
    """유형별 계산 결과 테이블의 점수 기준일(today)과 최근 진단일(입력 테이블 날짜)을 모은다(Stage 21-1)."""
    score_dates: list[date] = []
    diag_dates: list[date] = []
    for code in ef_codes:
        try:
            module = get_module(code)
        except UnknownEquipmentTypeError:
            continue
        model = module.SCORE_DETAIL_MODEL
        score_dates += [d for d in (await session.execute(select(model.today))).scalars() if d is not None]
        ids = (await session.execute(select(Equipment.equipment_id).where(Equipment.ef_code == code))).scalars().all()
        diag_dates += [d for d in (await module.last_diag_dates(session, list(ids))).values() if d is not None]
    return score_dates, diag_dates


def formula_docs(ef_code: str) -> FormulaDocsOut | None:
    """유형의 감점 항목 계산식 설명(지표설명 상세 페이지, Stage 22-11). 없는 유형이면 None."""
    try:
        module = get_module(ef_code)
    except UnknownEquipmentTypeError:
        return None
    return FormulaDocsOut(**build_formula_payload(module))


async def list_equipment_types(session: AsyncSession) -> list[EquipmentTypeOut]:
    counts = dict((await session.execute(select(Equipment.ef_code, func.count()).group_by(Equipment.ef_code))).all())
    return [
        EquipmentTypeOut(
            ef_code=module.EF_CODE,
            ef_name=module.EF_NAME,
            equipment_count=counts.get(module.EF_CODE, 0),
            breakdown={axis: [BreakdownItem(**item) for item in items] for axis, items in module.BREAKDOWN.items()},
        )
        for module in all_modules()
    ]


async def get_score_history(session: AsyncSession, equipment_id: int, limit: int = 3650) -> list[ScoreHistoryPoint] | None:
    """설비의 점수 이력(점수 기준일 오름차순, Stage 21-3). 설비가 없으면 None.
    이력은 유형·사업장·설비명으로 묶여 있어 교체 임포트로 equipment_id가 바뀌어도 이어진다."""
    equipment = await session.get(Equipment, equipment_id)
    if equipment is None:
        return None
    stmt = (
        select(ScoreHistory)
        .where(
            ScoreHistory.ef_code == equipment.ef_code,
            ScoreHistory.factory_code == equipment.factory_code,
            ScoreHistory.equipment_name == equipment.equipment_name,
        )
        .order_by(ScoreHistory.as_of.desc())
        .limit(limit)
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        ScoreHistoryPoint(as_of=r.as_of, pof=r.pof, cof=r.cof, dof=r.dof, total_score=r.total_score, status=r.status)
        for r in reversed(rows)
    ]
