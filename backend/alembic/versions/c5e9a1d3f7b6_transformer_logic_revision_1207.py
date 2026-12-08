"""변압기 로직 개정 (2026-12-07, 사용자 수정본 → ref_data_revised/schema_eflms.py)

EF1 전용 테이블만 바꾼다(공통·다른 유형 테이블은 그대로, diagnosis_history는 값 정리만).
- 절연내력: dielectric_test.dielec_str_te_1~6 삭제 → diag_time(진단일)·dielec_str_te_avg(평균값 입력) 추가.
  기존 행은 6개 값의 평균을 dielec_str_te_avg로 옮긴다(6개 중 하나라도 비어 있으면 이전 계산처럼 N/A). 진단일은 N/A.
  계산 칸이던 transformer_score_detail.dielec_str_te_avg는 삭제(이제 입력값).
- DGA: dga_reading.dga_o2·dga_n2·dga_fluc 삭제(계산에 안 쓰였음 — 작업 전 DB 백업). 이미 쌓인 DGA 진단 이력에서도 이 세 값을 뺀다.
- 새 입력(값 없음 = N/A, 다음 EF1 임포트 때 채워진다): transformer_spec.oil_type(절연유),
  oil_test.acid_measure_time(산가도 진단일)·moisture_diag_time(수분시험 진단일).
- DGA 감점 POF 합산·보호요소 구간은 계산 규칙이라 DB와 무관 — 적용 뒤 python -m app.db.recalculate --ef-code EF1.

SQLite는 컬럼 추가·삭제를 batch_alter_table(테이블 재생성)로 한다 — PostgreSQL에서는 일반 ALTER.
downgrade는 절연내력 측정값 6칸을 평균값으로 채워 되살리고(평균은 같다), O₂·N₂·변동은 값 없이(N/A) 되살린다.

Revision ID: c5e9a1d3f7b6
Revises: d2f6a8c4e0b3
Create Date: 2026-12-08 10:00:00.000000

"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c5e9a1d3f7b6'
down_revision: Union[str, Sequence[str], None] = 'd2f6a8c4e0b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DIELEC = [f'dielec_str_te_{i}' for i in range(1, 7)]
_DGA_DROPPED = ('dga_o2', 'dga_n2', 'dga_fluc')


def upgrade() -> None:
    with op.batch_alter_table('dielectric_test') as batch_op:
        batch_op.add_column(sa.Column('diag_time', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('dielec_str_te_avg', sa.Float(), nullable=True))
    # 기존 측정값 6개의 평균을 새 칸으로(하나라도 NULL이면 합계가 NULL → 평균도 NULL, 이전 계산과 같다)
    op.execute(
        "UPDATE dielectric_test SET dielec_str_te_avg = (" + " + ".join(_DIELEC) + ") / 6.0"
    )
    with op.batch_alter_table('dielectric_test') as batch_op:
        for name in _DIELEC:
            batch_op.drop_column(name)

    with op.batch_alter_table('dga_reading') as batch_op:
        for name in _DGA_DROPPED:
            batch_op.drop_column(name)
    _strip_dga_history()

    with op.batch_alter_table('transformer_spec') as batch_op:
        batch_op.add_column(sa.Column('oil_type', sa.String(length=20), nullable=True))
    with op.batch_alter_table('oil_test') as batch_op:
        batch_op.add_column(sa.Column('acid_measure_time', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('moisture_diag_time', sa.Date(), nullable=True))
    with op.batch_alter_table('transformer_score_detail') as batch_op:
        batch_op.drop_column('dielec_str_te_avg')


def _strip_dga_history() -> None:
    """DGA 진단 이력(values_json)에서 삭제한 세 값을 뺀다 — 이력 표가 지금 입력 칸과 같게."""
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, values_json FROM diagnosis_history WHERE group_key = 'dga'")).all()
    for row_id, raw in rows:
        values = json.loads(raw)
        if any(k in values for k in _DGA_DROPPED):
            for k in _DGA_DROPPED:
                values.pop(k, None)
            bind.execute(sa.text("UPDATE diagnosis_history SET values_json = :v WHERE id = :id"),
                         {"v": json.dumps(values, ensure_ascii=False), "id": row_id})


def downgrade() -> None:
    with op.batch_alter_table('transformer_score_detail') as batch_op:
        batch_op.add_column(sa.Column('dielec_str_te_avg', sa.Float(), nullable=True))
    op.execute(
        "UPDATE transformer_score_detail SET dielec_str_te_avg = "
        "(SELECT d.dielec_str_te_avg FROM dielectric_test d WHERE d.equipment_id = transformer_score_detail.equipment_id)"
    )
    with op.batch_alter_table('oil_test') as batch_op:
        batch_op.drop_column('moisture_diag_time')
        batch_op.drop_column('acid_measure_time')
    with op.batch_alter_table('transformer_spec') as batch_op:
        batch_op.drop_column('oil_type')
    with op.batch_alter_table('dga_reading') as batch_op:
        for name in _DGA_DROPPED:
            batch_op.add_column(sa.Column(name, sa.Integer(), nullable=True))
    with op.batch_alter_table('dielectric_test') as batch_op:
        for name in _DIELEC:
            batch_op.add_column(sa.Column(name, sa.Float(), nullable=True))
    op.execute("UPDATE dielectric_test SET " + ", ".join(f"{n} = dielec_str_te_avg" for n in _DIELEC))
    with op.batch_alter_table('dielectric_test') as batch_op:
        batch_op.drop_column('dielec_str_te_avg')
        batch_op.drop_column('diag_time')
