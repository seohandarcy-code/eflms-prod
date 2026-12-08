"""GIS 로직 개정 (2026-12-07)

사용자 수정본(ref_data_revised/schema_eflms_gis.py)에 맞춰 EF2 전용 테이블만 바꾼다(공통·다른 유형 테이블은 그대로).
- 차단기동작횟수 삭제: gis_operation.cb_op_num, gis_score_detail.cb_op_num_minus (저장된 값은 없어진다 — 작업 전 DB 백업)
- 새 입력 3개(값 없음 = N/A, 감점 0 — 다음 GIS 파일 임포트 때 채워진다):
  gis_diagnosis.bush_cor_diag(옥외부싱 자외선코로나진단), gis_design_attribute.cb_op_type(차단기조작방식)·oring_str(O-Ring 재질강화)
- 새 감점 3개: gis_score_detail.bush_cor_diag_minus·cb_op_type_minus·oring_str_minus — 기존 행은 0으로 채운 뒤
  점수 재계산(python -m app.db.recalculate --ef-code EF2)으로 다시 계산한다. 다른 계산 컬럼처럼 기본값은 남기지 않는다.

SQLite는 컬럼 추가·삭제를 batch_alter_table(테이블 재생성)로 한다 — PostgreSQL에서는 일반 ALTER.
downgrade는 차단기동작횟수 칸을 값 없이(N/A) 되살리고 감점은 0으로 채운다.

Revision ID: b8d4f2a6c9e1
Revises: a3d9e5f7c1b8
Create Date: 2026-12-07 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8d4f2a6c9e1'
down_revision: Union[str, Sequence[str], None] = 'a3d9e5f7c1b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_MINUS = ('bush_cor_diag_minus', 'cb_op_type_minus', 'oring_str_minus')


def upgrade() -> None:
    with op.batch_alter_table('gis_operation') as batch_op:
        batch_op.drop_column('cb_op_num')
    with op.batch_alter_table('gis_diagnosis') as batch_op:
        batch_op.add_column(sa.Column('bush_cor_diag', sa.String(length=10), nullable=True))
    with op.batch_alter_table('gis_design_attribute') as batch_op:
        batch_op.add_column(sa.Column('cb_op_type', sa.String(length=10), nullable=True))
        batch_op.add_column(sa.Column('oring_str', sa.String(length=10), nullable=True))
    with op.batch_alter_table('gis_score_detail') as batch_op:
        batch_op.drop_column('cb_op_num_minus')
        for name in _NEW_MINUS:
            batch_op.add_column(sa.Column(name, sa.Float(), nullable=False, server_default='0'))
    # 기존 행을 채운 뒤 기본값은 지운다(모델과 같게 — 계산 컬럼은 항상 계산값으로 쓴다)
    with op.batch_alter_table('gis_score_detail') as batch_op:
        for name in _NEW_MINUS:
            batch_op.alter_column(name, existing_type=sa.Float(), existing_nullable=False, server_default=None)


def downgrade() -> None:
    with op.batch_alter_table('gis_score_detail') as batch_op:
        for name in _NEW_MINUS:
            batch_op.drop_column(name)
        batch_op.add_column(sa.Column('cb_op_num_minus', sa.Float(), nullable=False, server_default='0'))
    with op.batch_alter_table('gis_score_detail') as batch_op:
        batch_op.alter_column('cb_op_num_minus', existing_type=sa.Float(), existing_nullable=False, server_default=None)
    with op.batch_alter_table('gis_design_attribute') as batch_op:
        batch_op.drop_column('oring_str')
        batch_op.drop_column('cb_op_type')
    with op.batch_alter_table('gis_diagnosis') as batch_op:
        batch_op.drop_column('bush_cor_diag')
    with op.batch_alter_table('gis_operation') as batch_op:
        batch_op.add_column(sa.Column('cb_op_num', sa.Integer(), nullable=True))
