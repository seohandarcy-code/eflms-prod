"""GIS 조작방식(op_type) 삭제 (2026-12-10, Stage 29)

계산에 쓰지 않던 정보 칸 gis_operation.op_type이 사내 실파일에서 빠져 입력 항목·DB에서 없앤다(점수 영향 없음).
저장된 값은 없어진다 — 작업 전 DB 백업. downgrade는 칸을 빈 값(N/A)으로 되살린다.

Revision ID: e5a2c8f4b6d1
Revises: d9e3b7f1a5c2
Create Date: 2026-12-10 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5a2c8f4b6d1'
down_revision: Union[str, Sequence[str], None] = 'd9e3b7f1a5c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('gis_operation') as batch_op:
        batch_op.drop_column('op_type')


def downgrade() -> None:
    with op.batch_alter_table('gis_operation') as batch_op:
        batch_op.add_column(sa.Column('op_type', sa.String(length=20), nullable=True))
