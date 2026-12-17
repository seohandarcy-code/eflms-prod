export type EquipmentStatus = "normal" | "review" | "replace";

export interface EquipmentSummary {
  equipment_id: number;
  factory_code: string;
  ef_code: string;
  equipment_name: string;
  voltage: number;
  operation_start_time: string;
  pof: number;
  cof: number;
  dof: number;
  total_score: number;
  status: EquipmentStatus;
  last_diag_date: string | null;
}

export interface TypeKPI {
  ef_code: string;
  ef_name: string;
  total_equipment: number;
  review_count: number;
  replace_count: number;
}

export interface SummaryKPI {
  total_equipment: number;
  review_count: number;
  replace_count: number;
  last_updated: string | null;
  // 점수 기준일(설비마다 다를 수 있어 가장 이른 날·가장 늦은 날)과 진단 데이터 반영일(Stage 21-1)
  score_as_of: string | null;
  score_as_of_latest: string | null;
  data_updated_on: string | null;
  // 마지막 점수 갱신 시각(한국 시간)·구분(startup/daily/schedule = 자동, admin/cli = 수동)·서버 자동 갱신 켜짐(Stage 21-1c)
  score_refreshed_at: string | null;
  score_refresh_trigger: string | null;
  score_refresh_auto: boolean;
  by_type: TypeKPI[];
}

export interface ScoreDetail {
  today: string;
  operation_year: number;
  age_minus: number;
  dga_tcg: number | null;
  dga_diag: string | null;
  dga_minus: number;
  load_minus: number;
  temp_minus: number;
  dielec_str_te_diag: string | null;
  dielec_str_te_minus: number;
  acid_measure_desc: string | null;
  acid_measure_minus: number;
  moisture_desc: string | null;
  moisture_minus: number;
  furan_total: number | null;
  furan_diag_year: number | null; // Furan 진단 시점 사용년수(진단일 - 가동년월) — null이면 평가 불가
  furan_total_per_year: number | null;
  furan_desc: string | null;
  furan_minus: number;
  part_discharge_minus: number;
  oltc_96t_minus: number;
  oltc_diag: string | null;
  oltc_minus: number;
  thermal_img_minus: number;
  noise_minus: number;
  first_voltage: number;
  first_voltage_minus: number;
  capa_times_load: number | null;
  productivity_minus: number;
  fire_minus: number;
  fire_spread_minus: number;
  emerge_response_minus: number;
  rep_cost_minus: number;
  rep_time_minus: number;
  redundancy_minus: number;
  ato_minus: number;
  online_og_minus: number;
  offline_safety_minus: number;
  sec_minus: number;
  alarm_minus: number;
  winding_minus: number;
  prod_life_minus: number;
  connect_part_minus: number;
  temp_inc_limit_minus: number;
  test_reliability_minus: number;
  bushing_minus: number;
  oltc2_minus: number;
}

/** EF1(변압기) 전용 상세 — EquipmentDetail.type_detail (Stage 8-4) */
export interface Ef1TypeDetail {
  ef_code: "EF1";
  spec: { updated_at: string; onan_val: number | null; onaf_val: number | null; oil_type: string | null };
  dga: {
    diag_time: string | null;
    dga_h2: number | null;
    dga_c2h2: number | null;
    dga_c2h4: number | null;
    dga_c2h6: number | null;
    dga_ch4: number | null;
    dga_c3h8: number | null;
    dga_co: number | null;
    dga_co2: number | null;
  };
  furan: {
    diag_time: string | null;
    furan_5h2f: number | null;
    furan_2fol: number | null;
    furan_2fal: number | null;
    furan_2acf: number | null;
    furan_5m2f: number | null;
  };
  dielectric: {
    measured_at: string;
    diag_time: string | null; // 절연내력 진단일(2026-12-07)
    dielec_str_te_avg: number | null; // 평균값 입력(이전엔 측정값 6개의 계산값)
  };
  oil: {
    measured_at: string;
    acid_measure_time: string | null;
    acid_measure_val: number | null;
    moisture_diag_time: string | null;
    moisture_rslt: number | null;
  };
  load: { measured_at: string; load_percent: number | null; coil_max_temp: number | null };
  inspection: {
    measured_at: string;
    part_discharge_diag: string | null;
    oltc_96t_diag: string | null;
    oltc_rslt: number | null;
    oltc_type: string | null;
    thermal_img_temp: string | null;
    noise_diag: string | null;
  };
  design: {
    updated_at: string;
    fire_vul_type: string | null;
    fire_spread_loc: string | null;
    emerge_response_1s: string | null;
    rep_cost: string | null; // 교체비용 등급 A~E(2026-12-10)
    rep_time: string | null; // 교체시간 등급 A~D(2026-12-10)
    redundancy: string | null;
    ato: string | null;
    online_og_chk: string | null;
    offline_safety_chk: string | null;
    sec_num: number | null;
    alarm_num: number | null;
    insul_1st_lvup: string | null;
    high_insul_adt: string | null;
    double_insul: string | null;
    install_55k: string | null;
    sfra_test: string | null;
    rip_install: string | null;
    vacuum_set: string | null;
  };
  score_detail: ScoreDetail;
}

/** EF2(GIS) 전용 상세 — EquipmentDetail.type_detail (Stage 8-5). 필드는 backend app/schemas/ef2.py와 1:1 */
export interface Ef2ScoreDetail {
  computed_at: string;
  today: string;
  operation_year: number;
  age_minus: number;
  cb_op_year: number;
  cb_stat: number;
  cb_stat_minus: number;
  insul_year: number;
  insul_stat: number;
  insul_stat_minus: number;
  gis_mech_minus: number;
  rated_trip_count_minus: number;
  cum_trip_current_minus: number;
  load_minus: number;
  leakage_curr_minus: number;
  bush_cor_diag_minus: number;
  gis_elec_minus: number;
  part_dischar_minus: number;
  sf6_minus: number;
  elec_room_minus: number;
  gis_chem_minus: number;
  in_vol_minus: number;
  productivity_minus: number;
  fire_spread_minus: number;
  env_minus: number;
  emerge_resp_minus: number;
  rep_cost_minus: number;
  rep_time_minus: number;
  cb_op_type_minus: number;
  in_line_minus: number;
  ato_minus: number;
  reliability_minus: number;
  online_diag_minus: number;
  offline_diag_minus: number;
  tbm_minus: number;
  conn_rev_minus: number;
  leak_str_minus: number;
  oring_str_minus: number;
  insul_str_minus: number;
  vt_la_minus: number;
}

export interface Ef2TypeDetail {
  ef_code: "EF2";
  operation: {
    measured_at: string;
    rated_trip_count: number | null;
    cum_trip_current: number | null;
    load_percent: number | null;
    leakage_curr: number | null;
  };
  diagnosis: {
    measured_at: string;
    part_dischar_pat: string | null;
    elec_room_max_temp: number | null;
    bush_cor_diag: string | null;
  };
  sf6: {
    diag_time: string | null;
    sf6_so2: number | null;
    sf6_leak: string | null;
    sf6_h2o: number | null;
    sf6_purity: number | null;
  };
  consequence: {
    updated_at: string;
    in_vol: string | null;
    capa_times_load: string | null;
    fire_spread: string | null;
    env_loc: string | null;
    emerge_resp_pat: string | null;
    rep_cost: string | null;
    rep_time: string | null;
  };
  design: {
    updated_at: string;
    in_line_num: string | null;
    ato: string | null;
    reliability: string | null;
    online_diag: string | null;
    offline_diag: string | null;
    tbm: string | null;
    conn_rev: string | null;
    leak_str: string | null;
    insul_str: string | null;
    vt_la_str: string | null;
    cb_op_type: string | null;
    oring_str: string | null;
  };
  score_detail: Ef2ScoreDetail;
}

/** EF3(초고압케이블) 전용 상세 — EquipmentDetail.type_detail (Stage 9-4). 필드는 backend app/schemas/ef3.py와 1:1 */
export interface Ef3ScoreDetail {
  computed_at: string;
  today: string;
  operation_year: number;
  age_minus: number;
  load_percent: number | null;
  load_minus: number;
  temp_minus: number;
  diff_temp_minus: number;
  failure_rate: number | null;
  failure_rate_minus: number;
  load_break_num_minus: number; // Stage 27(2026-12-08)
  pd_alarm_num_minus: number;
  pd_event_num_minus: number;
  pd_minus: number;
  sys_cycle_curr_minus: number;
  svl_leak_curr_minus: number;
  la_leak_curr_minus: number;
  joint_ex_damage_minus: number;
  cable_move_minus: number;
  risk_mva: number | null;
  risk_mva_minus: number;
  tl_minus: number;
  laying_type_minus: number;
  mid_joint_minus: number;
  end_joint_minus: number;
  emerge_resp_minus: number;
  rep_cost_minus: number;
  rep_time_minus: number;
  reliability_minus: number;
  temp_diag_minus: number;
  pd_diag_minus: number;
  live_line_diag_minus: number;
  cable_move_diag_minus: number;
  offline_diag_minus: number;
  longlife_insul_minus: number;
}

export interface Ef3TypeDetail {
  ef_code: "EF3";
  spec: {
    updated_at: string;
    cable_sq: number | null;
    cable_per_phase: number | null;
    cable_mva: number | null;
    tl_apply: string | null;
    tl_num: number | null;
    laying_type: string | null;
    laying_type2: string | null;
    mid_joint: number | null;
    end_joint: string | null;
    end_joint2: string | null;
  };
  condition: {
    measured_at: string;
    recent_diag_date: string | null;
    max_load: number | null;
    max_temp: number | null;
    max_temp_diag: string | null;
    diff_temp: number | null;
    diff_temp_diag: string | null;
    load_break_num: number | null; // Stage 27 — GIS부하차단동작횟수·부분방전 알람·이벤트 횟수
    pd_alarm_num: number | null;
    pd_event_num: number | null;
    pd_signal_3Mhz: number | null;
    pd_signal_6Mhz: number | null;
    pd_signal_10Mhz: number | null;
    pd_diag_rslt: string | null;
    pd_num: number | null;
    sys_cycle_theo_curr: number | null;
    sys_cycle_curr: number | null;
    sys_cycle_curr_diag: string | null;
    svl_leak_curr: number | null;
    svl_leak_curr_diag: string | null;
    basic_leak_curr: number | null;
    /** 입력 이름 3rd_har_leak_curr */
    third_har_leak_curr: number | null;
    la_leak_curr_diag: string | null;
    joint_ex_damage: string | null;
    cable_move: number | null;
  };
  consequence: {
    updated_at: string;
    emerge_resp: string | null;
    rep_cost: string | null;
    rep_time: string | null;
  };
  design: {
    updated_at: string;
    reliability: string | null;
    temp_diag: string | null;
    pd_diag: string | null;
    live_line_diag: string | null;
    cable_move_diag: string | null;
    offline_diag: string | null;
    longlife_insul: string | null;
  };
  score_detail: Ef3ScoreDetail;
}

/** EF4(수배전반) 전용 상세 — EquipmentDetail.type_detail (Stage 10-4). 필드는 backend app/schemas/ef4.py와 1:1 */
export interface Ef4ScoreDetail {
  computed_at: string;
  today: string;
  operation_year: number;
  age_minus: number;
  cb_op_year: number;
  cb_stat: number;
  cb_stat_minus: number;
  durability_minus: number;
  /** 부품열화 4칸 종합(양호/불량, 4칸 모두 N/A면 null) — Stage 32 */
  part_thermal_chk_total: string | null;
  part_thermal_chk_minus: number;
  elec_room_avg_temp_minus: number;
  temp_diff_chk_minus: number;
  max_temp_chk_minus: number;
  load_minus: number;
  thermal_minus: number;
  ex_box_chk_minus: number;
  noise_chk_minus: number;
  bolt_chk_minus: number;
  cb_ctrl_chk_minus: number;
  phy_minus: number;
  install_building_minus: number;
  sup_sys_chk_minus: number;
  cof_sys_minus: number;
  prod_chk_minus: number;
  /** 계통내판넬구분 등급 A~E */
  op_chk: string | null;
  op_chk_minus: number;
  replace_chk_minus: number;
  cof_cost_minus: number;
  /** 설비교체기간(개월, 판넬구분에서 계산) */
  replace_time_chk: number | null;
  replace_time_chk_minus: number;
  cof_recov_minus: number;
  operation_start_year: number;
  reliability_minus: number;
  ato_minus: number;
  dof_sys_minus: number;
  cb_inspect_minus: number;
  relay_chk_minus: number;
  online_diag_minus: number;
  dof_cost_minus: number;
  /** 부품단종 등급 A~C(부품단종여부구분 + 가동년도) */
  part_shortage: string | null;
  part_shortage_minus: number;
  ct_use: string;
  ct_use_minus: number;
  longlife_fan_use: string;
  lighting_use: string;
  spec_use_minus: number;
  spec_use2_minus: number;
  dof_recov_minus: number;
}

export interface Ef4TypeDetail {
  ef_code: "EF4";
  spec: {
    updated_at: string;
    eqp_id_name: string | null;
    eqp_building: string | null;
    eqp_disting: string | null;
    eqp_floor: string | null;
    install_building: string | null;
  };
  condition: {
    measured_at: string;
    part_thermal_chk: string | null;
    part_thermal_chk2: string | null;
    part_thermal_chk3: string | null;
    part_thermal_chk4: string | null;
    elec_room_avg_temp: number | null;
    temp_diff_chk: number | null;
    max_temp_chk: number | null;
    /** 부하율(%) — Stage 32부터 퍼센트(이전 0~1 비율) */
    load_chk: number | null;
    ex_box_chk: string | null;
    noise_chk: string | null;
    bolt_chk: string | null;
    cb_ctrl_chk: string | null;
  };
  consequence: {
    updated_at: string;
    sup_sys_chk: string | null;
    prod_chk: string | null;
    op_chk_type: string | null;
    replace_chk: number | null;
  };
  design: {
    updated_at: string;
    reliability: string | null;
    ato: string | null;
    cb_inspect: string | null;
    relay_chk: string | null;
    online_diag: string | null;
    part_shortage_type: string | null;
  };
  score_detail: Ef4ScoreDetail;
}

/** EF5(UPS) 전용 상세 — EquipmentDetail.type_detail (Stage 13-2). 필드는 backend app/schemas/ef5.py와 1:1 */
export interface Ef5ScoreDetail {
  computed_at: string;
  today: string;
  operation_year: number;
  age_minus: number;
  cb_replace_no: number;
  cb_life_year: number;
  cb_stat: number | null;
  cb_stat_minus: number;
  cap_life_year: number;
  cap_stat: number | null;
  cap_stat_minus: number;
  fan_life_year: number | null;
  fan_stat: number | null;
  fan_stat_minus: number;
  igbt_life_year: number;
  igbt_stat: number | null;
  igbt_stat_minus: number;
  board_life_year: number;
  board_stat: number | null;
  board_stat_minus: number;
  elec_room_max_temp_minus: number;
  load_minus: number;
  mod_cir_curr_minus: number;
  mod_vol_diff_minus: number;
  noise_minus: number;
  thermal_img_chk_minus: number;
  ex_box_chk_minus: number;
  capa_times_load: number | null;
  capa_times_load_minus: number;
  ins_build_rank_minus: number;
  fire_spread_rank_minus: number;
  emerge_resp_minus: number;
  rep_time_minus: number;
  rep_cost_minus: number;
  sys_rel_minus: number;
  emerge_sys_minus: number;
  fac_rel_minus: number;
  part_shortage_minus: number;
  model_type_minus: number;
  switching_type_minus: number;
  igbt_rev_minus: number;
  online_diag_minus: number;
}

export interface Ef5TypeDetail {
  ef_code: "EF5";
  spec: {
    updated_at: string;
    line_no: string | null;
    manufacturer: string | null;
    model_name: string | null;
    capa: number | null;
  };
  condition: {
    measured_at: string;
    fan_replace_no: number | null;
    elec_room_max_temp: number | null;
    load: number | null;
    mod_cir_curr: number | null;
    mod_vol_diff: number | null;
    noise: number | null;
    thermal_img_chk: string | null;
    ex_box_chk: string | null;
  };
  consequence: {
    updated_at: string;
    ins_build_rank: string | null;
    fire_spread_rank: string | null;
    emerge_resp: string | null;
    rep_time: string | null;
    rep_cost: string | null;
  };
  design: {
    updated_at: string;
    sys_rel: string | null;
    emerge_sys: string | null;
    fac_rel: string | null;
    part_shortage: string | null;
    model_type: string | null;
    switching_type: string | null;
    igbt_rev: string | null;
    online_diag: string | null;
  };
  score_detail: Ef5ScoreDetail;
}

/** EF6(VDP) 전용 상세 — EquipmentDetail.type_detail (Stage 14-2). 필드는 backend app/schemas/ef6.py와 1:1 */
export interface Ef6ScoreDetail {
  computed_at: string;
  today: string;
  operation_year: number;
  age_minus: number;
  cb_replace_no: number;
  cb_life_year: number;
  cb_stat: number | null;
  cb_stat_minus: number;
  cap_life_year: number;
  cap_stat: number | null;
  cap_stat_minus: number;
  fan_life_year: number | null;
  fan_stat: number | null;
  fan_stat_minus: number;
  igbt_life_year: number;
  igbt_stat: number | null;
  igbt_stat_minus: number;
  board_life_year: number;
  board_stat: number | null;
  board_stat_minus: number;
  elec_room_max_temp_minus: number;
  load_minus: number;
  mod_cir_curr_minus: number;
  mod_vol_diff_minus: number;
  noise_minus: number;
  thermal_img_chk_minus: number;
  ex_box_chk_minus: number;
  capa_times_load: number | null;
  capa_times_load_minus: number;
  ins_build_rank_minus: number;
  fire_spread_rank_minus: number;
  emerge_resp_minus: number;
  rep_time_minus: number;
  rep_cost_minus: number;
  sys_rel_minus: number;
  emerge_sys_minus: number;
  fac_rel_minus: number;
  part_shortage_minus: number;
  model_type_minus: number;
  switching_type_minus: number;
  igbt_rev_minus: number;
  online_diag_minus: number;
}

export interface Ef6TypeDetail {
  ef_code: "EF6";
  spec: {
    updated_at: string;
    line_no: string | null;
    manufacturer: string | null;
    model_name: string | null;
    capa: number | null;
  };
  condition: {
    measured_at: string;
    fan_replace_no: number | null;
    elec_room_max_temp: number | null;
    load: number | null;
    mod_cir_curr: number | null;
    mod_vol_diff: number | null;
    noise: number | null;
    thermal_img_chk: string | null;
    ex_box_chk: string | null;
  };
  consequence: {
    updated_at: string;
    ins_build_rank: string | null;
    fire_spread_rank: string | null;
    emerge_resp: string | null;
    rep_time: string | null;
    rep_cost: string | null;
  };
  design: {
    updated_at: string;
    sys_rel: string | null;
    emerge_sys: string | null;
    fac_rel: string | null;
    part_shortage: string | null;
    model_type: string | null;
    switching_type: string | null;
    igbt_rev: string | null;
    online_diag: string | null;
  };
  score_detail: Ef6ScoreDetail;
}

/** EF7(배터리) 전용 상세 — EquipmentDetail.type_detail (Stage 15-2). 필드는 backend app/schemas/ef7.py와 1:1.
 *  방전인덱스합·온도감소계수는 계산 당시 참고표(방전이력·온도감소계수)로 낸 값이다. */
export interface Ef7ScoreDetail {
  computed_at: string;
  today: string;
  operation_year: number;
  age_minus: number;
  disch_index: number;
  disch_dec_coef: number;
  temp_dec_coef: number | null;
  soh_minus: number;
  bms_life: number;
  bms_stat: number | null;
  bms_minus: number;
  vol_diff_minus: number;
  temp_diff_minus: number;
  temp_range_over_minus: number;
  bat_room_temp_minus: number;
  bat_room_humid_minus: number;
  capa_times_load: number | null;
  capa_times_load_minus: number;
  con_rank_minus: number;
  ins_build_rank_minus: number;
  fire_spread_rank_minus: number;
  emerge_resp_minus: number;
  rep_time_minus: number;
  rep_cost_minus: number;
  model_gen_minus: number;
  fire_resist_minus: number;
  ul_auth_minus: number;
  fac_rel_minus: number;
  part_stat_diag_minus: number;
  bat_server_minus: number;
  bat_room_fire_resist_minus: number;
}

export interface Ef7TypeDetail {
  ef_code: "EF7";
  spec: {
    updated_at: string;
    line_no: string | null;
    manufacturer: string | null;
    model_name: string | null;
    capa: number | null;
  };
  condition: {
    measured_at: string;
    vol_diff: number | null;
    temp_diff: number | null;
    temp_range_over: number | null;
    bat_room_temp: number | null;
    bat_room_humid: number | null;
    load: number | null;
  };
  consequence: {
    updated_at: string;
    con_rank: string | null;
    ins_build_rank: string | null;
    fire_spread_rank: string | null;
    emerge_resp: string | null;
    rep_time: string | null;
    rep_cost: string | null;
  };
  design: {
    updated_at: string;
    model_gen: number | null;
    fire_resist: string | null;
    ul_auth: string | null;
    fac_rel: number | null;
    part_stat_diag: string | null;
    bat_server: string | null;
    bat_room_fire_resist: string | null;
  };
  score_detail: Ef7ScoreDetail;
}

export type TypeDetail = Ef1TypeDetail | Ef2TypeDetail | Ef3TypeDetail | Ef4TypeDetail | Ef5TypeDetail | Ef6TypeDetail | Ef7TypeDetail;

// 예측 한 해에서 값이 바뀐 POF 감점 항목(직전 해 대비) — Stage 21-2
export interface ProjectionChange {
  field: string;
  label: string;
  value: number;
  delta: number;
}

export interface ProjectionPoint {
  years_ahead: number;
  as_of: string;
  pof: number;
  cof: number;
  dof: number;
  total_score: number;
  status: EquipmentStatus;
  pof_changes: ProjectionChange[];
}

export interface EquipmentDetail {
  equipment_id: number;
  factory_code: string;
  ef_code: string;
  ef_name: string;
  equipment_name: string;
  voltage: number;
  operation_start_time: string;
  status: EquipmentStatus;
  score: {
    pof_minus: number;
    pof: number;
    cof_minus: number;
    cof: number;
    dof_minus: number;
    dof: number;
    total_score: number;
    computed_at: string;
  };
  type_detail: TypeDetail;
  projection: ProjectionPoint[];
  diagnosis_history?: DiagnosisGroup[]; // 진단 이력(Stage 24-1) — 묶음이 없는 유형은 빈 목록
}

/** 진단 이력 표 하나(Stage 24-1) — backend app/schemas/equipment.py DiagnosisGroup, 최근 진단일부터 */
export interface DiagnosisGroup {
  key: string;
  label: string;
  date_label: string;
  score_label: string;
  columns: { name: string; label: string; dtype: string }[];
  entries: DiagnosisEntry[];
  charts: DiagnosisChart[]; // 그래프 탭(순서대로) — 감점 기준선·감점 값은 백엔드가 실제 계산과 대조해 내려준다
  carried?: Record<string, string>; // 현재값 중 이전 진단에서 채운 항목 → 그 진단일(Stage 30)
}

export interface DiagnosisEntry {
  diag_date: string;
  values: Record<string, unknown>;
  score: number | null;
  current: boolean;
}

export interface DiagnosisLimit {
  value: number;
  op: "gt" | "ge" | "le" | "lt"; // 초과 / 이상 / 이하 / 미만이면 감점
  label: string;
}

export interface DiagnosisChart {
  field: string;
  label: string;
  kind: "number" | "category";
  limits: DiagnosisLimit[];
  bad: string[];
  note: string | null;
}

/** /api/equipment-types — 설비유형과 감점 항목 메타데이터(화면 라벨의 단일 원본, Stage 8-5) */
export interface BreakdownItem {
  field: string;
  label: string;
  group: string | null;
  summed: boolean;
}

export type Axis = "pof" | "cof" | "dof";

export interface EquipmentTypeInfo {
  ef_code: string;
  ef_name: string;
  equipment_count: number;
  breakdown: Record<Axis, BreakdownItem[]>;
}

// --- 지표설명 상세 페이지 계산식(Stage 22-11, GET /api/equipment-types/{ef}/formulas) ---
// 형식 원본은 backend app/equipment_types/formula_docs.py — 설명이 실제 계산과 같은지는 백엔드 테스트가 확인한다.
export interface FormulaInput {
  name: string;
  label: string;
}

interface FormulaItemBase {
  field: string;
  label: string;
  group: string | null;
  summed: boolean;
  inputs: FormulaInput[];
  note: string | null;
}

export interface FormulaStepsItem extends FormulaItemBase {
  kind: "steps";
  var: string;
  var_label: string;
  unit: string;
  /** 큰 기준부터. op: gt = 초과, ge = 이상 */
  bands: { value: number; op: "gt" | "ge"; minus: number }[];
  otherwise: number;
  tex: string | null;
}

export interface FormulaMapItem extends FormulaItemBase {
  kind: "map" | "worse";
  table: { value: string; minus: number }[];
  default: number;
  default_label?: string | null;
}

export interface FormulaExprItem extends FormulaItemBase {
  kind: "expr";
  tex: string[];
  symbols: { sym: string; label: string }[];
  examples: { text: string; expect: number }[];
  /** 판정 기준표(예: EF1 DGA 가스별 기준) — 없으면 null */
  table: { columns: string[]; rows: string[][] } | null;
}

export type FormulaItem = FormulaStepsItem | FormulaMapItem | FormulaExprItem;

export interface FormulaDocs {
  ef_code: string;
  ef_name: string;
  documented: boolean;
  total_tex: string;
  axes: { axis: Axis; label: string; items: FormulaItem[] }[];
  common_rules: string[];
}

/** 전체 설비 5개년 POF 예측 요약(Stage 26-2) — statuses·pof는 0년차(저장된 점수)부터 years년차까지. */
export interface ProjectionSummaryItem {
  equipment_id: number;
  factory_code: string;
  ef_code: string;
  ef_name: string;
  equipment_name: string;
  statuses: EquipmentStatus[];
  pof: number[];
  first_change: number | null;
  change_labels: string[];
  trend: "worse" | "better" | "mixed" | "same";
}

export interface ProjectionSummary {
  base_date: string | null;
  years: number;
  items: ProjectionSummaryItem[];
}
