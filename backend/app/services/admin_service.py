"""관리자 전용 조회 로직 — 화이트리스트에 있는 테이블만 페이지네이션 조회를 허용한다
(임의 테이블명 노출·SQL 인젝션 방지). 편집 기능은 없음(조회 전용).
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models  # noqa: F401  (Base.metadata에 전체 테이블 등록)
from app.db.base import Base

ALLOWED_TABLES: list[str] = [
    "equipment_type",
    "equipment",
    "score_snapshot",
    "transformer_score_detail",
    "transformer_spec",
    "dga_reading",
    "furan_reading",
    "dielectric_test",
    "oil_test",
    "load_condition",
    "periodic_inspection",
    "design_attribute",
    "gis_score_detail",
    "gis_operation",
    "gis_diagnosis",
    "gis_sf6_reading",
    "gis_consequence_attribute",
    "gis_design_attribute",
    "cable_score_detail",
    "cable_spec",
    "cable_condition",
    "cable_consequence_attribute",
    "cable_design_attribute",
    "switchgear_score_detail",
    "switchgear_spec",
    "switchgear_condition",
    "switchgear_consequence_attribute",
    "switchgear_design_attribute",
    "ups_score_detail",
    "ups_spec",
    "ups_condition",
    "ups_consequence_attribute",
    "ups_design_attribute",
    "vdp_score_detail",
    "vdp_spec",
    "vdp_condition",
    "vdp_consequence_attribute",
    "vdp_design_attribute",
    "battery_score_detail",
    "battery_spec",
    "battery_condition",
    "battery_consequence_attribute",
    "battery_design_attribute",
    "battery_discharge_history",
    "battery_temp_decay_coef",
    "equipment_extra_attribute",
    "score_refresh_run",  # 점수 갱신 실행 기록(Stage 21-1) — 잠금 테이블(data_job_lock)은 내부용이라 제외
    "score_history",  # 점수 이력(Stage 21-3)
    "data_change",  # 입력 변경 이력(Stage 21-4)
    "data_change_row",
    "diagnosis_history",  # 진단 이력(Stage 24-1)
]


def list_table_names() -> list[str]:
    return list(ALLOWED_TABLES)


async def get_table_page(
    session: AsyncSession, table_name: str, page: int, page_size: int
) -> dict[str, Any] | None:
    if table_name not in ALLOWED_TABLES:
        return None

    table = Base.metadata.tables[table_name]
    total = await session.scalar(select(func.count()).select_from(table))

    page = max(1, page)
    page_size = max(1, min(page_size, 200))
    offset = (page - 1) * page_size

    result = await session.execute(select(table).offset(offset).limit(page_size))
    rows = [dict(row._mapping) for row in result]

    return {
        "table_name": table_name,
        "columns": [c.name for c in table.columns],
        "rows": rows,
        "total": total or 0,
        "page": page,
        "page_size": page_size,
    }
