"""케이블 로직 개정 (2026-12-08, Stage 27)

사용자 수정본(ref_data_revised/schema_eflms_cable.py — 1202 수정본을 옮김)에 맞춰 EF3 전용 테이블만 바꾼다.
- 새 입력 3개(값 없음 = N/A, 감점 0 — 다음 케이블 파일 임포트 때 채워진다):
  cable_condition.load_break_num(GIS부하차단동작횟수)·pd_alarm_num(부분방전알람횟수)·pd_event_num(부분방전이벤트횟수)
- 새 감점 3개: cable_score_detail.load_break_num_minus·pd_alarm_num_minus·pd_event_num_minus — 기존 행은 0으로 채운 뒤
  점수 재계산(python -m app.db.recalculate --ef-code EF3)으로 다시 계산한다. 기본값은 남기지 않는다.
- 진단 이력: 세 입력은 설비상태 진단 묶음(condition)에 들어간다. 기존 이력에는 값이 없으므로(N/A) 그대로 둔다.
  downgrade는 이력 값에서 세 칸을 지운다.

Revision ID: d9e3b7f1a5c2
Revises: c5e9a1d3f7b6
Create Date: 2026-12-08 17:00:00.000000

"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd9e3b7f1a5c2'
down_revision: Union[str, Sequence[str], None] = 'c5e9a1d3f7b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW_INPUTS = ('load_break_num', 'pd_alarm_num', 'pd_event_num')
_NEW_MINUS = tuple(f'{n}_minus' for n in _NEW_INPUTS)


def upgrade() -> None:
    with op.batch_alter_table('cable_condition') as batch_op:
        for name in _NEW_INPUTS:
            batch_op.add_column(sa.Column(name, sa.Integer(), nullable=True))
    with op.batch_alter_table('cable_score_detail') as batch_op:
        for name in _NEW_MINUS:
            batch_op.add_column(sa.Column(name, sa.Float(), nullable=False, server_default='0'))
    with op.batch_alter_table('cable_score_detail') as batch_op:
        for name in _NEW_MINUS:
            batch_op.alter_column(name, existing_type=sa.Float(), existing_nullable=False, server_default=None)


def downgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, values_json FROM diagnosis_history WHERE group_key = 'condition'")).fetchall()
    for row_id, text in rows:
        values = json.loads(text)
        if any(k in values for k in _NEW_INPUTS):
            for k in _NEW_INPUTS:
                values.pop(k, None)
            conn.execute(sa.text("UPDATE diagnosis_history SET values_json = :v WHERE id = :i"),
                         {"v": json.dumps(values, ensure_ascii=False), "i": row_id})
    with op.batch_alter_table('cable_score_detail') as batch_op:
        for name in _NEW_MINUS:
            batch_op.drop_column(name)
    with op.batch_alter_table('cable_condition') as batch_op:
        for name in _NEW_INPUTS:
            batch_op.drop_column(name)
