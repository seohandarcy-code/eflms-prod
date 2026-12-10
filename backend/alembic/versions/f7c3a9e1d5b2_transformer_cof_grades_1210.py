"""변압기 COF 등급 입력 (2026-12-10, Stage 31 — 사용자 수정본 schema_eflms_revised_1210.py)

- 비상대응시간 design_attribute.emerge_response_1s: 가능/불가 → 등급 A~G. 옛 값은 새 등급과 맞지 않아 지운다(N/A — 감점 0,
  다음 변압기 파일 임포트 때 채운다, 2026-12-10 사용자 결정).
- 교체비용·교체시간: 1차전압으로 계산하던 값(transformer_score_detail.rep_cost·rep_time)을 없애고 등급 입력
  design_attribute.rep_cost(A~E)·rep_time(A~D)을 새로 둔다(기존 행 N/A). 감점 칸(rep_cost_minus·rep_time_minus)은 그대로.
- 적용 뒤 python -m app.db.recalculate --ef-code EF1 로 점수를 다시 계산한다.
- downgrade: 등급 칸을 지우고 계산값 칸을 0으로 되살린다(비상대응시간 등급은 옛 값으로 못 돌리므로 N/A). 되돌린 뒤 옛 코드로 재계산.

Revision ID: f7c3a9e1d5b2
Revises: e5a2c8f4b6d1
Create Date: 2026-12-10 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f7c3a9e1d5b2'
down_revision: Union[str, Sequence[str], None] = 'e5a2c8f4b6d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('design_attribute') as batch_op:
        batch_op.add_column(sa.Column('rep_cost', sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column('rep_time', sa.String(length=10), nullable=True))
    op.execute("UPDATE design_attribute SET emerge_response_1s = NULL")
    with op.batch_alter_table('transformer_score_detail') as batch_op:
        batch_op.drop_column('rep_cost')
        batch_op.drop_column('rep_time')


def downgrade() -> None:
    with op.batch_alter_table('transformer_score_detail') as batch_op:
        batch_op.add_column(sa.Column('rep_cost', sa.Float(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('rep_time', sa.Integer(), nullable=False, server_default='0'))
    with op.batch_alter_table('transformer_score_detail') as batch_op:
        batch_op.alter_column('rep_cost', existing_type=sa.Float(), existing_nullable=False, server_default=None)
        batch_op.alter_column('rep_time', existing_type=sa.Integer(), existing_nullable=False, server_default=None)
    op.execute("UPDATE design_attribute SET emerge_response_1s = NULL")
    with op.batch_alter_table('design_attribute') as batch_op:
        batch_op.drop_column('rep_time')
        batch_op.drop_column('rep_cost')
