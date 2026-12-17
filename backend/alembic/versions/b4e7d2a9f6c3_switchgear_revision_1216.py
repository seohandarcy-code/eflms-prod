"""수배전반 로직 개정 (2026-12-16, Stage 32 — 사용자 수정본 schema_eflms_subaejeon_revised_1216.py)

입력:
- switchgear_condition: 부품열화 3칸(part_thermal_chk2~4)·차단기장기미조작(cb_ctrl_chk) 추가.
  부하율 load_chk는 0~1 비율 → 퍼센트(×100).
- switchgear_consequence_attribute: 피해규모(scale_dam_chk)·상시가동(op_chk)·복구시간(recovery_time_chk)·
  설비교체기간 입력(replace_time_chk) 삭제, 계통내판넬구분(op_chk_type) 추가.
- switchgear_design_attribute: 부품단종(part_shortage 공급가능/단종) 삭제, 부품단종여부구분(part_shortage_type) 추가.
  공급신뢰도 reliability는 O/X → A/B/C라 옛 값은 지운다(N/A, 2026-12-17 사용자 결정).
계산(switchgear_score_detail): part_thermal_chk_total·cb_ctrl_chk_minus·op_chk·replace_time_chk·part_shortage·
spec_use2_minus 추가, scale_dam_chk_minus·recovery_time_chk_minus 삭제.

새 입력은 기존 설비에서 N/A로 시작한다(다음 수배전반 파일 임포트 때 채움). 지운 칸의 값은 없어진다 — 작업 전 DB 백업.
적용 뒤 python -m app.db.recalculate --ef-code EF4.
downgrade: 지운 칸은 빈 값(N/A)으로 되살리고 부하율은 ÷100, 공급신뢰도는 옛 값으로 못 돌리므로 N/A.

Revision ID: b4e7d2a9f6c3
Revises: a8d4e2f6c1b3
Create Date: 2026-12-17 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4e7d2a9f6c3'
down_revision: Union[str, Sequence[str], None] = 'a8d4e2f6c1b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_ZERO_DEDUCTIONS = ('cb_ctrl_chk_minus', 'spec_use2_minus')


def upgrade() -> None:
    with op.batch_alter_table('switchgear_condition') as batch_op:
        for col in ('part_thermal_chk2', 'part_thermal_chk3', 'part_thermal_chk4', 'cb_ctrl_chk'):
            batch_op.add_column(sa.Column(col, sa.String(length=10), nullable=True))
    op.execute("UPDATE switchgear_condition SET load_chk = load_chk * 100 WHERE load_chk IS NOT NULL")

    with op.batch_alter_table('switchgear_consequence_attribute') as batch_op:
        batch_op.add_column(sa.Column('op_chk_type', sa.String(length=20), nullable=True))
        for col in ('scale_dam_chk', 'op_chk', 'recovery_time_chk', 'replace_time_chk'):
            batch_op.drop_column(col)

    op.execute("UPDATE switchgear_design_attribute SET reliability = NULL")
    with op.batch_alter_table('switchgear_design_attribute') as batch_op:
        batch_op.add_column(sa.Column('part_shortage_type', sa.String(length=20), nullable=True))
        batch_op.drop_column('part_shortage')

    with op.batch_alter_table('switchgear_score_detail') as batch_op:
        batch_op.add_column(sa.Column('part_thermal_chk_total', sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column('op_chk', sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column('replace_time_chk', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('part_shortage', sa.String(length=10), nullable=True))
        for col in _NEW_ZERO_DEDUCTIONS:
            batch_op.add_column(sa.Column(col, sa.Float(), nullable=False, server_default='0'))
        batch_op.drop_column('scale_dam_chk_minus')
        batch_op.drop_column('recovery_time_chk_minus')
    with op.batch_alter_table('switchgear_score_detail') as batch_op:
        for col in _NEW_ZERO_DEDUCTIONS:
            batch_op.alter_column(col, existing_type=sa.Float(), existing_nullable=False, server_default=None)


def downgrade() -> None:
    with op.batch_alter_table('switchgear_score_detail') as batch_op:
        batch_op.add_column(sa.Column('scale_dam_chk_minus', sa.Float(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('recovery_time_chk_minus', sa.Float(), nullable=False, server_default='0'))
        for col in ('part_thermal_chk_total', 'op_chk', 'replace_time_chk', 'part_shortage', *_NEW_ZERO_DEDUCTIONS):
            batch_op.drop_column(col)
    with op.batch_alter_table('switchgear_score_detail') as batch_op:
        for col in ('scale_dam_chk_minus', 'recovery_time_chk_minus'):
            batch_op.alter_column(col, existing_type=sa.Float(), existing_nullable=False, server_default=None)

    op.execute("UPDATE switchgear_design_attribute SET reliability = NULL")
    with op.batch_alter_table('switchgear_design_attribute') as batch_op:
        batch_op.add_column(sa.Column('part_shortage', sa.String(length=10), nullable=True))
        batch_op.drop_column('part_shortage_type')

    with op.batch_alter_table('switchgear_consequence_attribute') as batch_op:
        batch_op.add_column(sa.Column('scale_dam_chk', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('op_chk', sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column('recovery_time_chk', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('replace_time_chk', sa.Integer(), nullable=True))
        batch_op.drop_column('op_chk_type')

    op.execute("UPDATE switchgear_condition SET load_chk = load_chk / 100 WHERE load_chk IS NOT NULL")
    with op.batch_alter_table('switchgear_condition') as batch_op:
        for col in ('cb_ctrl_chk', 'part_thermal_chk4', 'part_thermal_chk3', 'part_thermal_chk2'):
            batch_op.drop_column(col)
