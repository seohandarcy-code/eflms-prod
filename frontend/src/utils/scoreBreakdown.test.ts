import { describe, expect, it } from "vitest";
import { getEvidence, getReasonsByAxis } from "./scoreBreakdown";
import type { Axis, BreakdownItem, Ef3TypeDetail, EquipmentDetail, ScoreDetail } from "../types/equipment";

// 백엔드 /api/equipment-types의 breakdown 모양(일부만). 라벨은 메타데이터가 단일 원본이다.
const item = (field: string, label: string, group: string | null = null): BreakdownItem => ({ field, label, group, summed: true });
const EF1_BREAKDOWN: Record<Axis, BreakdownItem[]> = {
  pof: [item("age_minus", "경과연수"), item("dga_minus", "DGA(유중가스)"), item("load_minus", "부하율"), item("temp_minus", "운전온도")],
  cof: [item("fire_minus", "화재취약성")],
  dof: [item("redundancy_minus", "예비화"), item("ato_minus", "계통자동전환"), item("online_og_minus", "온라인 유중가스"), item("offline_safety_minus", "안전공사 정밀점검")],
};
const EF2_BREAKDOWN: Record<Axis, BreakdownItem[]> = {
  pof: [item("cb_stat_minus", "차단기 고장확률", "기계적"), item("sf6_minus", "SF6 가스", "화학적")],
  cof: [item("in_vol_minus", "인입전압")],
  dof: [item("ato_minus", "ATO 구성")],
};

function makeScoreDetail(overrides: Partial<ScoreDetail> = {}): ScoreDetail {
  return {
    today: "2026-09-12",
    operation_year: 5,
    age_minus: 0,
    dga_tcg: 0,
    dga_diag: "정상",
    dga_minus: 0,
    load_minus: 0,
    temp_minus: 0,
    dielec_str_te_diag: "적합",
    dielec_str_te_minus: 0,
    acid_measure_desc: "적합",
    acid_measure_minus: 0,
    moisture_desc: "정상",
    moisture_minus: 0,
    furan_total: 0,
    furan_diag_year: 5,
    furan_total_per_year: 0,
    furan_desc: "정상",
    furan_minus: 0,
    part_discharge_minus: 0,
    oltc_96t_minus: 0,
    oltc_diag: "정상",
    oltc_minus: 0,
    thermal_img_minus: 0,
    noise_minus: 0,
    first_voltage: 22900,
    first_voltage_minus: 0,
    capa_times_load: 10,
    productivity_minus: 0,
    fire_minus: 0,
    fire_spread_minus: 0,
    emerge_response_minus: 0,
    rep_cost_minus: 0,
    rep_time_minus: 0,
    redundancy_minus: 0,
    ato_minus: 0,
    online_og_minus: 0,
    offline_safety_minus: 0,
    sec_minus: 0,
    alarm_minus: 0,
    winding_minus: 0,
    prod_life_minus: 0,
    connect_part_minus: 0,
    temp_inc_limit_minus: 0,
    test_reliability_minus: 0,
    bushing_minus: 0,
    oltc2_minus: 0,
    ...overrides,
  };
}

describe("getReasonsByAxis", () => {
  it("sorts each axis's reasons by largest deduction first and excludes zero-value fields", () => {
    const detail = makeScoreDetail({ dga_minus: -12, load_minus: -5, temp_minus: 0 });
    const { pof } = getReasonsByAxis(detail, EF1_BREAKDOWN);

    expect(pof.map((r) => r.value)).toEqual([-12, -5]);
    expect(pof[0].label).toBe("DGA(유중가스)");
  });

  it("routes fields to the correct axis (pof/cof/dof never mix)", () => {
    const detail = makeScoreDetail({
      dga_minus: -12, // pof
      fire_minus: -8, // cof
      redundancy_minus: -36, // dof
    });
    const { pof, cof, dof } = getReasonsByAxis(detail, EF1_BREAKDOWN);

    expect(pof.map((r) => r.label)).toEqual(["DGA(유중가스)"]);
    expect(cof.map((r) => r.label)).toEqual(["화재취약성"]);
    expect(dof.map((r) => r.label)).toEqual(["예비화"]);
  });

  it("returns empty arrays for axes with nothing deducted", () => {
    const { pof, cof, dof } = getReasonsByAxis(makeScoreDetail(), EF1_BREAKDOWN);
    expect(pof).toEqual([]);
    expect(cof).toEqual([]);
    expect(dof).toEqual([]);
  });

  it("includes every nonzero reason for an axis, not just the top few", () => {
    const detail = makeScoreDetail({
      redundancy_minus: -36,
      ato_minus: -36,
      online_og_minus: -30,
      offline_safety_minus: -25,
    });
    expect(getReasonsByAxis(detail, EF1_BREAKDOWN).dof).toHaveLength(4);
  });

  it("lists DGA as a PoF reason (summed into PoF since the 2026-12-07 transformer revision)", () => {
    const { pof } = getReasonsByAxis(makeScoreDetail({ dga_minus: -24 }), EF1_BREAKDOWN);
    expect(pof.map((r) => r.label)).toEqual(["DGA(유중가스)"]);
  });

  it("works for EF2 score details with that type's own metadata", () => {
    const ef2Detail = { cb_stat_minus: -6, sf6_minus: -15, in_vol_minus: -16, ato_minus: 0, age_minus: -20 };
    const { pof, cof, dof } = getReasonsByAxis(ef2Detail, EF2_BREAKDOWN);
    expect(pof.map((r) => [r.label, r.value])).toEqual([["SF6 가스", -15], ["차단기 고장확률", -6]]);
    expect(cof.map((r) => r.value)).toEqual([-16]);
    expect(dof).toEqual([]); // age_minus처럼 메타데이터에 없는 필드는 사유로 안 나온다
  });
});

describe("getEvidence", () => {
  it("describes EF1 DGA with the oil type that picked the gas limits (2026-12-08)", () => {
    const detail = {
      type_detail: { ef_code: "EF1", spec: { oil_type: "식물유" }, score_detail: { dga_tcg: 240, dga_diag: "이상" } },
    } as unknown as EquipmentDetail;
    expect(getEvidence("dga_minus", detail)).toBe("절연유 식물유 · TCG 240ppm · 판정 이상");
    (detail.type_detail as unknown as { spec: { oil_type: string | null } }).spec.oil_type = null;
    expect(getEvidence("dga_minus", detail)).toBe("절연유 N/A(광유 기준) · TCG 240ppm · 판정 이상");
  });

  it("describes EF1 COF grades — 비상대응시간·교체비용·교체시간 등급(2026-12-10)", () => {
    const detail = {
      type_detail: { ef_code: "EF1", design: { emerge_response_1s: "B", rep_cost: "C", rep_time: null }, score_detail: {} },
    } as unknown as EquipmentDetail;
    expect(getEvidence("emerge_response_minus", detail)).toBe("비상대응시간 등급 B");
    expect(getEvidence("rep_cost_minus", detail)).toBe("교체비용 등급 C");
    expect(getEvidence("rep_time_minus", detail)).toBe("교체시간 등급 N/A");
    (detail.type_detail as unknown as { design: Record<string, string> }).design.high_insul_adt = "TKP";
    expect(getEvidence("prod_life_minus", detail)).toBe("고밀도 절연지 TKP");
  });

  it("describes EF2 SF6 deductions from the GIS detail", () => {
    const detail = {
      type_detail: {
        ef_code: "EF2",
        sf6: { diag_time: "2024-11-01", sf6_so2: 0, sf6_leak: "없음", sf6_h2o: 320, sf6_purity: 96 },
      },
    } as unknown as EquipmentDetail;
    expect(getEvidence("sf6_minus", detail)).toBe("SO2 0 · 누기 없음 · 수분 320 · 순도 96%");
    expect(getEvidence("unknown_minus", detail)).toBe("");
  });

  it("describes EF3 cable deductions from the cable detail", () => {
    const detail = {
      type_detail: {
        ef_code: "EF3",
        spec: { cable_mva: 414, end_joint: "단독EBA", end_joint2: "WEBG", tl_apply: "공동", tl_num: 2 },
        condition: {
          max_load: 380, max_temp: 25.3, diff_temp: 2.1, pd_diag_rslt: "요주의", la_leak_curr_diag: null,
          load_break_num: 6, pd_alarm_num: 2, pd_event_num: null,
        },
        consequence: { rep_cost: "A" },
        design: { reliability: "N+1" },
        score_detail: { load_percent: 91.78743961352657, failure_rate: 0.0035262, operation_year: 15.2 },
      },
    } as unknown as EquipmentDetail;
    expect(getEvidence("load_minus", detail)).toBe("부하율 91.8% (최대부하 380 / 용량 414)");
    expect(getEvidence("end_joint_minus", detail)).toBe("종단접속함 단독EBA / WEBG 중 나쁜 값");
    // 빈칸(구간 없음)은 N/A와 따로 표시(Stage 22-8)
    const blank = JSON.parse(JSON.stringify(detail)) as EquipmentDetail;
    Object.assign((blank.type_detail as Ef3TypeDetail).spec, { end_joint: "", end_joint2: "WEBG" });
    expect(getEvidence("end_joint_minus", blank)).toBe("종단접속함 (빈칸) / WEBG 중 나쁜 값");
    expect(getEvidence("rep_cost_minus", detail)).toBe("사고복구비용 등급 A");
    expect(getEvidence("tl_minus", detail)).toBe("타T/L 공동포설 2회선 (공동)");
    expect(getEvidence("pd_minus", detail)).toBe("PD진단결과 요주의");
    // Stage 27(2026-12-08) — 횟수 3개
    expect(getEvidence("load_break_num_minus", detail)).toBe("GIS부하차단동작 6회 (5회 이상 -6 · 10회 이상 -12)");
    expect(getEvidence("pd_alarm_num_minus", detail)).toBe("부분방전 알람 2회 × -1");
    expect(getEvidence("pd_event_num_minus", detail)).toBe("부분방전 이벤트 N/A × -5");
    expect(getEvidence("la_leak_curr_minus", detail)).toBe("피뢰기누설전류 진단결과 N/A");
    expect(getEvidence("reliability_minus", detail)).toBe("공급신뢰도 N+1");
    expect(getEvidence("failure_rate_minus", detail)).toBe("온도기반손상률 0.00353 (최고온도 25.3℃ · 상간온도차 2.1℃ · 사용 15.2년)");
  });

  it("describes EF4 switchgear deductions from the switchgear detail", () => {
    const detail = {
      type_detail: {
        ef_code: "EF4",
        spec: { install_building: "FAB동" },
        condition: {
          load_chk: 62, max_temp_chk: 33, cb_ctrl_chk: "B",
          part_thermal_chk: "양호", part_thermal_chk2: "불량", part_thermal_chk3: null, part_thermal_chk4: "불량",
        },
        consequence: { op_chk_type: "Q단 Feeder" },
        design: { reliability: "B", part_shortage_type: "ECB" },
        score_detail: {
          ct_use: "미적용", operation_start_year: 2008, longlife_fan_use: "미적용", lighting_use: "미적용",
          part_thermal_chk_total: "불량", op_chk: "C", replace_time_chk: 4, part_shortage: "B",
        },
      },
    } as unknown as EquipmentDetail;
    expect(getEvidence("load_minus", detail)).toBe("부하율 62%"); // Stage 32부터 퍼센트 입력
    expect(getEvidence("install_building_minus", detail)).toBe("설치건물 FAB동");
    expect(getEvidence("max_temp_chk_minus", detail)).toBe("차단기CLIP최고온도 33℃");
    expect(getEvidence("ct_use_minus", detail)).toBe("관통형CT 미적용 (2008년 설치)");
    // Stage 32(2026-12-16 수배전반 개정)
    expect(getEvidence("part_thermal_chk_minus", detail)).toBe("부품열화 종합 불량 (CT/PT(GPT)·제어회로 불량)");
    expect(getEvidence("cb_ctrl_chk_minus", detail)).toBe("차단기장기미조작 등급 B");
    expect(getEvidence("op_chk_minus", detail)).toBe("계통내판넬구분 Q단 Feeder (등급 C)");
    expect(getEvidence("replace_time_chk_minus", detail)).toBe("설비교체기간 4개월 (Q단 Feeder)");
    expect(getEvidence("reliability_minus", detail)).toBe("공급신뢰도 N+1 (B)");
    expect(getEvidence("part_shortage_minus", detail)).toBe("부품단종 ECB · 2008년 가동 (등급 B)");
    expect(getEvidence("spec_use_minus", detail)).toBe("장수명FAN 미적용 (2008년 설치)");
    expect(getEvidence("spec_use2_minus", detail)).toBe("조명등 미적용 (2008년 설치)");
  });
});
