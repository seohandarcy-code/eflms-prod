"""변압기 소수 입력·고밀도절연지 종류 (2026-12-10, Stage 31 덧붙임 — 사용자 수정본 schema_eflms_revised_1210.py)

- 정수 → 소수: dga_reading 7칸(H2·C2H4·C2H6·CH4·C3H8·CO·CO2), furan_reading 4칸(5H2F·2FAL·2ACF·5M2F),
  load_condition.coil_max_temp(권선최고온도). 기존 값은 그대로(점수 영향 없음).
- 고밀도절연지 design_attribute.high_insul_adt: 적용/미적용 → 종류 KP/TKP/HDC. 옛 값은 지운다(N/A, 2026-12-10 사용자 결정 —
  다음 변압기 파일 임포트 때 채운다). 적용 뒤 python -m app.db.recalculate --ef-code EF1.
- downgrade: 소수 칸을 정수로(소수점 아래는 잘린다), 고밀도절연지 종류는 옛 값으로 못 돌리므로 N/A.

Revision ID: a8d4e2f6c1b3
Revises: f7c3a9e1d5b2
Create Date: 2026-12-10 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a8d4e2f6c1b3'
down_revision: Union[str, Sequence[str], None] = 'f7c3a9e1d5b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_FLOATS = {
    'dga_reading': ('dga_h2', 'dga_c2h4', 'dga_c2h6', 'dga_ch4', 'dga_c3h8', 'dga_co', 'dga_co2'),
    'furan_reading': ('furan_5h2f', 'furan_2fal', 'furan_2acf', 'furan_5m2f'),
    'load_condition': ('coil_max_temp',),
}


def upgrade() -> None:
    for table, cols in _FLOATS.items():
        with op.batch_alter_table(table) as batch_op:
            for col in cols:
                batch_op.alter_column(col, existing_type=sa.Integer(), type_=sa.Float(), existing_nullable=True)
    op.execute("UPDATE design_attribute SET high_insul_adt = NULL")


def downgrade() -> None:
    op.execute("UPDATE design_attribute SET high_insul_adt = NULL")
    for table, cols in _FLOATS.items():
        with op.batch_alter_table(table) as batch_op:
            for col in cols:
                batch_op.alter_column(col, existing_type=sa.Float(), type_=sa.Integer(), existing_nullable=True)
