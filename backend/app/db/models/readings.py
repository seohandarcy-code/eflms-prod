"""EF1(변압기) 전용 입력 도메인 테이블.

스냅샷 구조(설비당 1행)로 시작하되, 이력 전환을 대비해 각 테이블에
시점 컬럼(measured_at/updated_at)을 둔다. 이력 구조로 갈 때는
equipment_id를 PK에서 일반 FK+색인으로 바꾸기만 하면 된다.
"""
from datetime import date

from sqlalchemy import Date, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TransformerSpec(Base):
    """EF1 정격용량 — Stage 8-1에서 공통 equipment 테이블에서 분리(원본 ONAN_val/ONAF_val)."""

    __tablename__ = "transformer_spec"

    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_id"), primary_key=True)
    updated_at: Mapped[date] = mapped_column(Date)
    onan_val: Mapped[int | None] = mapped_column(Integer)
    onaf_val: Mapped[float | None] = mapped_column(Float)
    oil_type: Mapped[str | None] = mapped_column(String(20))  # 절연유(광유/식물유, 2026-12-07 — 계산에 안 씀)


class DgaReading(Base):
    __tablename__ = "dga_reading"

    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_id"), primary_key=True)
    diag_time: Mapped[date | None] = mapped_column(Date)
    dga_h2: Mapped[float | None] = mapped_column(Float)
    dga_c2h2: Mapped[float | None] = mapped_column(Float)
    dga_c2h4: Mapped[float | None] = mapped_column(Float)
    dga_c2h6: Mapped[float | None] = mapped_column(Float)
    dga_ch4: Mapped[float | None] = mapped_column(Float)
    dga_c3h8: Mapped[float | None] = mapped_column(Float)
    dga_co: Mapped[float | None] = mapped_column(Float)
    dga_co2: Mapped[float | None] = mapped_column(Float)


class FuranReading(Base):
    __tablename__ = "furan_reading"

    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_id"), primary_key=True)
    diag_time: Mapped[date | None] = mapped_column(Date)
    furan_5h2f: Mapped[float | None] = mapped_column(Float)
    furan_2fol: Mapped[float | None] = mapped_column(Float)
    furan_2fal: Mapped[float | None] = mapped_column(Float)
    furan_2acf: Mapped[float | None] = mapped_column(Float)
    furan_5m2f: Mapped[float | None] = mapped_column(Float)


class DielectricTest(Base):
    __tablename__ = "dielectric_test"

    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_id"), primary_key=True)
    measured_at: Mapped[date] = mapped_column(Date)  # 반영일(점수 기준일)
    # 2026-12-07 개정: 측정값 6개 → 진단일 + 평균값 입력(입력 dielec_str_te_time → diag_time)
    diag_time: Mapped[date | None] = mapped_column(Date)
    dielec_str_te_avg: Mapped[float | None] = mapped_column(Float)


class OilTest(Base):
    __tablename__ = "oil_test"

    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_id"), primary_key=True)
    measured_at: Mapped[date] = mapped_column(Date)  # 반영일(점수 기준일)
    acid_measure_time: Mapped[date | None] = mapped_column(Date)  # 산가도 진단일(2026-12-07)
    acid_measure_val: Mapped[float | None] = mapped_column(Float)
    moisture_diag_time: Mapped[date | None] = mapped_column(Date)  # 수분시험 진단일(2026-12-07)
    moisture_rslt: Mapped[float | None] = mapped_column(Float)


class LoadCondition(Base):
    __tablename__ = "load_condition"

    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_id"), primary_key=True)
    measured_at: Mapped[date] = mapped_column(Date)
    load_percent: Mapped[float | None] = mapped_column(Float)
    coil_max_temp: Mapped[float | None] = mapped_column(Float)


class PeriodicInspection(Base):
    __tablename__ = "periodic_inspection"

    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_id"), primary_key=True)
    measured_at: Mapped[date] = mapped_column(Date)
    part_discharge_diag: Mapped[str | None] = mapped_column(String(20))
    oltc_96t_diag: Mapped[str | None] = mapped_column(String(20))
    oltc_rslt: Mapped[int | None] = mapped_column(Integer)
    oltc_type: Mapped[str | None] = mapped_column(String(20))
    thermal_img_temp: Mapped[str | None] = mapped_column(String(20))
    noise_diag: Mapped[str | None] = mapped_column(String(20))


class DesignAttribute(Base):
    __tablename__ = "design_attribute"

    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.equipment_id"), primary_key=True)
    updated_at: Mapped[date] = mapped_column(Date)
    fire_vul_type: Mapped[str | None] = mapped_column(String(20))
    fire_spread_loc: Mapped[str | None] = mapped_column(String(20))
    emerge_response_1s: Mapped[str | None] = mapped_column(String(20))  # 등급 A~G(2026-12-10)
    rep_cost: Mapped[str | None] = mapped_column(String(10))  # 교체비용 등급 A~E(2026-12-10)
    rep_time: Mapped[str | None] = mapped_column(String(10))  # 교체시간 등급 A~D(2026-12-10)
    redundancy: Mapped[str | None] = mapped_column(String(20))
    ato: Mapped[str | None] = mapped_column(String(20))
    online_og_chk: Mapped[str | None] = mapped_column(String(20))
    offline_safety_chk: Mapped[str | None] = mapped_column(String(20))
    sec_num: Mapped[int | None] = mapped_column(Integer)
    alarm_num: Mapped[int | None] = mapped_column(Integer)
    insul_1st_lvup: Mapped[str | None] = mapped_column(String(20))
    high_insul_adt: Mapped[str | None] = mapped_column(String(20))
    double_insul: Mapped[str | None] = mapped_column(String(20))
    install_55k: Mapped[str | None] = mapped_column(String(20))
    sfra_test: Mapped[str | None] = mapped_column(String(20))
    rip_install: Mapped[str | None] = mapped_column(String(20))
    vacuum_set: Mapped[str | None] = mapped_column(String(20))
