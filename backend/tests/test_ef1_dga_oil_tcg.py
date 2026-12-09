"""EF1 DGA 판정 — 절연유별 가스 기준 + TCG 보정(2026-12-08, ref_data_revised/schema_eflms.py 사용자 수정).

- 가스별 기준은 DGA_LIMITS(광유 = 이전 기준, 식물유 = 별도 기준·CO₂와 CO₂/CO 비 판정 없음), 절연유 N/A·모르는 값은 광유
- TCG 보정: 가스 판정 정상이면 TCG 100 이상 추적관리1·200 이상 추적관리2, 추적관리1·2면 200 이상 이상
- 빈 값: 빈 가스는 기준 안 넘음, TCG가 비면(6종 중 하나라도 빔) 보정 없음
"""
import importlib.util
import random
from pathlib import Path

import pytest

from app.equipment_types import ef1_transformer as m
from app.services import diagnosis_history

REF = Path(__file__).resolve().parents[2] / "ref_data_revised" / "schema_eflms.py"
GAS0 = dict(dga_h2=0, dga_c2h2=0, dga_c2h4=0, dga_c2h6=0, dga_ch4=0, dga_c3h8=0, dga_co=100, dga_co2=4000)


def _row(oil="광유", **gas):
    random.seed(7)
    row = m.generate_input_row()
    row.update(GAS0, oil_type=oil, **gas)
    return row


def diag(oil="광유", **gas):
    return m.calculate(_row(oil, **gas))["dga_diag"]


@pytest.mark.parametrize("gas, expected", [
    (dict(dga_h2=99), "정상"),
    (dict(dga_h2=100), "추적관리1"),                          # 정상 + TCG 100 이상
    (dict(dga_h2=100, dga_ch4=99), "추적관리1"),
    (dict(dga_h2=100, dga_ch4=100), "추적관리2"),             # 정상 + TCG 200 이상
    (dict(dga_h2=150, dga_co2=200), "추적관리1"),             # CO₂/CO 비 → 추적관리1, TCG 150은 그대로
    (dict(dga_h2=200, dga_co2=200), "이상"),                  # 추적관리1 + TCG 200
    (dict(dga_co=1201), "추적관리2"),                         # TCG 0
    (dict(dga_co=1201, dga_h2=200), "이상"),                  # 추적관리2 + TCG 200
    (dict(dga_c2h2=2), "이상"),
])
def test_tcg_adjustment_table(gas, expected):
    assert diag(**gas) == expected


def test_vegetable_oil_limits():
    assert [diag("식물유", dga_c2h4=v) for v in (50, 51, 101, 251)] == ["정상", "추적관리1", "추적관리2", "이상"]
    assert diag("광유", dga_c2h4=60) == "정상"  # 광유 기준이면 100 초과부터
    # C₂H₆ 400은 그 자체로 TCG 400 — 가스 판정(보정 전)으로 기준을 보고, 최종은 TCG로 한 단계 올라간다
    gas = lambda v: m.dga_gas_grade(_row("식물유", dga_c2h6=v))  # noqa: E731
    assert [gas(v) for v in (400, 401, 751)] == ["정상", "추적관리1", "이상"]
    assert [diag("식물유", dga_c2h6=v) for v in (400, 401)] == ["추적관리2", "이상"]
    assert diag("식물유", dga_co=5000) == "추적관리1"  # 식물유 CO는 추적관리1 단계뿐
    # CO₂ 기준·CO₂/CO 비 판정 없음 — CO 0이어도 오류 없이
    assert diag("식물유", dga_co2=99999) == "정상"
    assert diag("식물유", dga_co=0, dga_co2=99999) == "정상"
    assert diag("광유", dga_co2=200) == "추적관리1"


def test_unknown_or_missing_oil_uses_mineral_limits():
    for oil in (None, "모름"):
        assert diag(oil, dga_c2h4=60) == "정상" and diag(oil, dga_co2=200) == "추적관리1"


def test_missing_tcg_skips_adjustment():
    calc = m.calculate(_row(dga_h2=None, dga_co=1000, dga_ch4=150))
    assert calc["dga_tcg"] is None and calc["dga_diag"] == "추적관리1"  # TCG가 있으면 150 → 그대로, 비어도 보정 없음
    calc = m.calculate(_row(dga_c3h8=None, dga_h2=150, dga_ch4=60))
    assert calc["dga_tcg"] is None and calc["dga_diag"] == "정상"  # 합이 210이어도 TCG가 비면 보정 안 함
    every = m.calculate(_row(**{g: None for g in m.DGA_GASES}))
    assert every["dga_diag"] is None and every["dga_minus"] == 0


def _ref():
    spec = importlib.util.spec_from_file_location("ref_schema_eflms", REF)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_same_as_reference_file_on_wide_values():
    """기준 파일과 같은 판정 — 목업 생성기는 값이 낮아 TCG 보정이 드물어서, 넓은 범위의 가스로 따로 비교한다."""
    ref = _ref()
    assert ref.DGA_LIMITS == {k: list(v) for k, v in m.DGA_LIMITS.items()}
    assert ref.DGA_CO2_CO_RATIO == m.DGA_CO2_CO_RATIO
    assert (ref.DGA_TCG_WATCH1, ref.DGA_TCG_WATCH2) == (m.DGA_TCG_WATCH1, m.DGA_TCG_WATCH2)
    rnd = random.Random(3)
    for _ in range(3000):
        row = {g: rnd.choice([0, rnd.randint(0, 900)]) for g in ("dga_h2", "dga_c2h4", "dga_c2h6", "dga_ch4", "dga_c3h8")}
        row.update(dga_c2h2=rnd.choice([0, 0.5, 2]), dga_co=rnd.randint(1, 1500), dga_co2=rnd.randint(0, 9000),
                   oil_type=rnd.choice(["광유", "식물유"]))
        row["dga_tcg"] = ref.dga_tcg_cal(row)
        assert m.dga_diag_cal(row) == ref.dga_diag_cal(row), row


def test_chart_limits_follow_oil_type():
    group = next(g for g in diagnosis_history.groups(m) if g["key"] == "dga")
    pick = diagnosis_history._limits_for
    c2h4 = group["charts"]["dga_c2h4"]
    assert [l["value"] for l in pick(c2h4, {"oil_type": "식물유"})] == [50, 100, 250]
    assert [l["value"] for l in pick(c2h4, {"oil_type": "광유"})] == [100, 200, 500]
    assert pick(c2h4, {"oil_type": None}) == pick(c2h4, {"oil_type": "광유"})
    assert pick(group["charts"]["dga_co2"], {"oil_type": "식물유"}) == []
    assert "TCG" in c2h4["note"]


def test_formula_table_built_from_limits():
    rows = {(r[0], r[1]): r[2:] for r in m._dga_table()["rows"]}
    assert rows[("C₂H₄", "식물유")] == ["50 초과", "100 초과", "250 초과"]
    assert rows[("H₂", "광유·식물유")] == ["200 초과", "400 초과", "800 초과"]
    assert rows[("CO₂ ÷ CO", "식물유")][0] == "판정 안 함"
    assert rows[("TCG — 가스 판정 추적관리1·2일 때", "공통")] == ["", "", "200 이상"]
