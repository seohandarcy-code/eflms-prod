"""diagnosis_history (Stage 24-1, 2026-12-07)

진단일이 있는 입력 묶음(유형 모듈의 DIAGNOSIS_GROUPS — EF1 DGA·Furan, EF2 SF6, EF3 설비상태)을 진단일별로 쌓는 공통 표.
점수는 가장 최근 진단일 값으로 계산한다. 지금 저장된 진단값은 옮기지 않는다 — 앱이 유형 입력 테이블의 현재값을
"그 진단일의 이력 1건"으로 함께 보고, 다음 반영 때 이 표에 적는다(app/services/diagnosis_history.py).

Revision ID: d2f6a8c4e0b3
Revises: b8d4f2a6c9e1
Create Date: 2026-12-07 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd2f6a8c4e0b3'
down_revision: Union[str, Sequence[str], None] = 'b8d4f2a6c9e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'diagnosis_history',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('equipment_id', sa.Integer(), sa.ForeignKey('equipment.equipment_id'), nullable=False),
        sa.Column('group_key', sa.String(length=32), nullable=False),
        sa.Column('diag_date', sa.Date(), nullable=False),
        sa.Column('values_json', sa.Text(), nullable=False),
        sa.Column('recorded_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('equipment_id', 'group_key', 'diag_date', name='uq_diagnosis_history_date'),
    )
    op.create_index('ix_diagnosis_history_equipment_id', 'diagnosis_history', ['equipment_id'])


def downgrade() -> None:
    op.drop_index('ix_diagnosis_history_equipment_id', table_name='diagnosis_history')
    op.drop_table('diagnosis_history')
