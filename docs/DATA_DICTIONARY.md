# 데이터 사전 (EF1 변압기 · EF2 GIS · EF3 초고압케이블 · EF4 수배전반)

설비유형별 출처(INPUT_COLUMNS / CALCULATED_COLUMNS) — 컬럼 상세는 원본 파일의 `label`/`dtype`을 그대로 따른다. 아래는 각 컬럼이 어느 도메인 테이블로 들어가는지의 매핑이다.

| 설비유형 | 원본(참고자료, 수정 금지) | 시스템 계산기 |
|---|---|---|
| EF1 변압기 | `ref_data/schema_eflms.py` | `backend/app/equipment_types/ef1_transformer.py` |
| EF2 GIS | `ref_data/schema_eflms_gis.py` (2026-12-07부터 기준은 `ref_data_revised/schema_eflms_gis.py`) | `backend/app/equipment_types/ef2_gis.py` |
| EF3 초고압케이블 | `ref_data/schema_eflms_cable.py` | `backend/app/equipment_types/ef3_cable.py` |
| EF4 수배전반 | `ref_data_revised/schema_eflms_subaejeon.py`(2026-12-16 개정본, `ref_data/`는 옛 양식) | `backend/app/equipment_types/ef4_switchgear.py` |

## 공통 테이블

| 테이블 | 컬럼 |
|---|---|
| `equipment_type` | `ef_code`(PK), `name`, `description` |
| `equipment` | `equipment_id`(PK), `factory_code`, `ef_code`(FK), `equipment_name`, `voltage`, `operation_start_time`, `created_at` — `UNIQUE(factory_code, ef_code, equipment_name)`. `equipment_name`에는 설비유형 원본의 이름 컬럼이 들어간다(EF1 `transformer_name`, EF2 `gis_name`, EF3 `tl_name`, EF4~EF7 `eqp_id`). `voltage`는 원본에 전압이 없는 유형(EF4~EF7)에선 0 |
| `score_snapshot` | `equipment_id`(FK), `pof_minus`, `pof`, `cof_minus`, `cof`, `dof_minus`, `dof`, `total_score`, `computed_at` — 점수 컬럼은 모두 FLOAT, 소수 첫째 자리(Stage 13-0) |

> **Stage 8-1(2026-10-16, 마이그레이션 `8a1c4e2f9b70`)**: `equipment`에서 변압기 전용 요소를 걷어냈다 — `transformer_name` → `equipment_name`, `onan_val`/`onaf_val`은 EF1 전용 `transformer_spec`으로 값 이관. 사내 EF1 입력파일 헤더는 그대로 `transformer_name`/`ONAN_val`/`ONAF_val`이다(적재 시 매핑). 이 1회성 예외 이후로는 공통 레이어를 바꾸지 않는다.

> **Stage 10-0(2026-10-29, 사용자 결정)**: 공통 화면(점검필요 순위, 상세 패널 헤더, 설비목록 카드·리스트)에서 전압 표시를 빼고 가동년월(`operation_start_time`)을 보여준다 — 앞으로 추가될 모든 유형에 공통으로 있는 값이어야 해서다. 테이블은 그대로이고, 목록 API(`GET /api/equipment`)에 `operation_start_time` 필드만 **추가**했다(`voltage`도 응답에 남김 — 옛 화면과 호환).

## EF1 입력 도메인 테이블

> **변압기 로직 개정(2026-12-07, 사용자 수정본 → `ref_data_revised/schema_eflms.py`, 마이그레이션 `c5e9a1d3f7b6`)**: DGA 감점을 POF 합계에 더한다(원본은 합산 줄이 주석 처리돼 감점 사유에만 보였다). 절연내력은 측정값 6개 대신 평균값 `dielec_str_te_avg`를 직접 입력(20 이상 적합 그대로, 계산 칸 평균 삭제 — 기존 행은 6개 값의 평균을 옮김). 진단일 3개(`dielec_str_te_time`·`acid_measure_time`·`moisture_diag_time`)와 절연유 `oil_type`(광유/식물유 — 2026-12-08부터 DGA 판정 기준을 고름) 추가 — 기존 행은 N/A. DGA `dga_o2`·`dga_n2`·`dga_fluc`와 절연내력 측정값 6개는 삭제(옛 양식 파일은 `IGNORED_COLUMNS`로 건너뜀). 보호요소 `sec_num` 3개 이상 0 / 2개 −2 / 2개 미만 −4(이전 4개 이상 0 / 3개 −2). 사용자 파일의 산가도 진단일 `acid_mesure_time`은 `acid_measure_time`으로 철자를 맞췄다(실파일 헤더가 다르면 이 이름을 바꾼다). 적용 뒤 `python -m app.db.recalculate --ef-code EF1`.

> **DGA 판정 — 절연유별 기준 + TCG 보정(2026-12-08, 사용자 수정 `ref_data_revised/schema_eflms.py`, 마이그레이션 없음)**: `dga_diag`는 두 단계다. ① 가스 판정 `dga_gas_grade` — 절연유별 표 `DGA_LIMITS`를 위에서부터 보고 처음 기준을 **초과**하는 가스의 등급(광유 = 이전 기준 그대로, 식물유 = C₂H₄ 50·100·250 / C₂H₆ 400(추적관리1)·750 / CH₄·C₃H₈ 75·125·375 / CO 800(추적관리1)만, H₂·C₂H₂는 광유와 같음, **CO₂ 기준·CO₂/CO 비 판정 없음**), 그다음 CO₂/CO 비(`DGA_CO2_CO_RATIO` 광유 3 미만 → 추적관리1). 절연유가 N/A·모르는 값이면 광유 기준. ② TCG 보정(절연유 상관없이, 기준 **이상**) — 가스 판정 정상이면 `dga_tcg` 100 이상 추적관리1·200 이상 추적관리2, 추적관리1·2면 200 이상 이상, 이상은 그대로. 단일 가스가 200을 넘는 단계에 걸리면 TCG도 200 이상이라 사실상 '이상'이 된다. 빈 값: 빈 가스는 기준 안 넘음(아래 N/A 예외), **TCG가 N/A(6종 중 하나라도 빔)면 보정 없이 가스 판정만**. 감점은 그대로(정상 0 / 추적관리1 −12 / 추적관리2 −24 / 이상 −36). 이력 그래프 기준선은 그 설비 절연유의 가스 기준(`limits_by`), 계산식 설명 표도 `DGA_LIMITS`에서 만든다. 목업 가스 값은 TCG 판정에 맞게 낮췄다(H₂ 0~40, C₂H₄·C₂H₆·CH₄ 0~30, C₃H₈ 0~20 — 개발 DB DGA 이력은 진단 이력 파일로 반영, 변경 이력 #4). 개발 DB 분포: 정상 25 · 요주의 44 · 교체 56 → 정상 37 · 요주의 54 · 교체 34.

| 테이블 | INPUT_COLUMNS 매핑 | 시점 컬럼 |
|---|---|---|
| `transformer_spec` | `ONAN_val` → `onan_val`, `ONAF_val` → `onaf_val` (Stage 8-1에 `equipment`에서 분리), `oil_type`(2026-12-07) | `updated_at` |
| `dga_reading` | `dga_h2`, `dga_c2h2`, `dga_c2h4`, `dga_c2h6`, `dga_ch4`, `dga_c3h8`, `dga_co`, `dga_co2` | `diag_time` (= `dga_diag_time`) |
| `furan_reading` | `furan_5H2F`, `furan_2FOL`, `furan_2FAL`, `furan_2ACF`, `furan_5M2F` | `diag_time` (= `furan_diag_time`) |
| `dielectric_test` | `dielec_str_te_avg`(2026-12-07 — 이전 `dielec_str_te_1`~`6`) | `diag_time` (= `dielec_str_te_time`), `measured_at`(반영일) |
| `oil_test` | `acid_measure_val`, `moisture_rslt` | `acid_measure_time`·`moisture_diag_time`(진단일, 2026-12-07), `measured_at`(반영일) |
| `load_condition` | `load_percent`, `coil_max_temp` | `measured_at` (신규) |
| `periodic_inspection` | `part_discharge_diag`, `oltc_96T_diag`, `oltc_rslt`, `oltc_type`, `thermal_img_temp`, `noise_diag` | `measured_at` (신규) |
| `design_attribute` | `fire_vul_type`, `fire_spread_loc`, `emerge_response_1s`, `rep_cost`·`rep_time`(2026-12-10), `redundancy`, `ato`, `online_og_chk`, `offline_safety_chk`, `sec_num`, `alarm_num`, `insul_1st_lvup`, `high_insul_adt`, `double_insul`, `55k_install`, `sfra_test`, `rip_install`, `vacuum_set` | `updated_at` |

EF1 COF 등급 입력(2026-12-10, Stage 31 — `ref_data_revised/schema_eflms.py`): 비상대응시간 `emerge_response_1s` A~G(A −6 · B −5 · C −4 · D −3 · E −2 · F −1 · G 0, 전에는 가능/불가), 교체비용 `rep_cost` A~E(−8 · −6 · −4 · −2 · 0), 교체시간 `rep_time` A~D(−6 · −4 · −2 · 0). 전에는 교체비용·교체기간을 1차전압으로 계산했다(`transformer_score_detail.rep_cost`·`rep_time` 칸 삭제). 허용값 밖(옛 가능/불가 포함)은 행 오류, N/A는 감점 0. 마이그레이션 `f7c3a9e1d5b2`는 옛 비상대응시간 값을 지우고(N/A) 새 두 칸을 N/A로 추가한다 — 다음 파일 임포트 때 채운다. 덧붙임(같은 날, 마이그레이션 `a8d4e2f6c1b3`): DGA 7종(`dga_h2`·`dga_c2h4`·`dga_c2h6`·`dga_ch4`·`dga_c3h8`·`dga_co`·`dga_co2`)·Furan 4종(`furan_5H2F`·`furan_2FAL`·`furan_2ACF`·`furan_5M2F`)·권선최고온도 `coil_max_temp`는 소수 입력(float, 기존 정수 값 그대로). 고밀도절연지 `high_insul_adt`는 종류 KP −12 / TKP −6 / HDC 0(전에는 적용/미적용, 옛 값은 지워 N/A, 허용값 밖은 행 오류).

## EF1 계산 도메인 테이블 — `transformer_score_detail`

`score_snapshot`(공통)에 들어가는 `pof_minus/pof/cof_minus/cof/dof_minus/dof/total_score`를 제외한 나머지 CALCULATED_COLUMNS 전부:

`today`, `operation_year`, `age_minus`, `dga_tcg`, `dga_diag`, `dga_minus`, `load_minus`, `temp_minus`, `dielec_str_te_diag`, `dielec_str_te_minus`, `acid_measure_desc`, `acid_measure_minus`, `moisture_desc`, `moisture_minus`, `furan_total`, `furan_total_per_year`, `furan_desc`, `furan_minus`, `part_discharge_minus`, `oltc_96T_minus`, `oltc_diag`, `oltc_minus`, `thermal_img_minus`, `noise_minus`, `1st_voltage`, `1st_voltage_minus`, `capa_times_load`, `productivity_minus`, `fire_minus`, `fire_spread_minus`, `emerge_response_minus`, `rep_cost_minus`, `rep_time_minus`, `redundancy_minus`, `ato_minus`, `online_og_minus`, `offline_safety_minus`, `sec_minus`, `alarm_minus`, `winding_minus`, `prod_life_minus`, `connect_part_minus`, `temp_inc_limit_minus`, `test_reliability_minus`, `bushing_minus`, `oltc2_minus`

## 산출 파이프라인 요약

1. 경과연수: `today` → `operation_year` → `age_minus`
2. PoF 구성요소(DGA — 2026-12-07부터 합산/부하·온도/절연내력/산가도/수분/Furan/부분방전·OLTC·열화상·소음) → `pof_minus` → `pof = 100 + pof_minus`
3. CoF 구성요소(1차전압/생산성/화재/비상대응/교체비용·기간) → `cof_minus` → `cof = 100 + cof_minus`
4. DoF 구성요소(예비화/자동전환/보호·알람/설계보강 항목들) → `dof_minus` → `dof = 100 + dof_minus`
5. `total_score = 0.5*pof + 0.3*cof + 0.2*dof`

## EF2(GIS) — Stage 8-3 구현(2026-10-16, 마이그레이션 `b3f7d2a8c615`), GIS 로직 개정(2026-12-07, 마이그레이션 `b8d4f2a6c9e1`)

출처: **`ref_data_revised/schema_eflms_gis.py`**(2026-12-07 사용자 GIS 로직 개정본 — 처음 구현은 `ref_data/schema_eflms_gis.py` 2026-10-16 수정본이었고, 개정 뒤 원본은 옛 양식이다). 시스템 계산기(`ef2_gis.py`)는 **기준 파일 공식을 그대로** 옮겼다(아래 "원본 그대로 유지하는 판단" 참고) — `backend/tests/test_ef2_gis.py`(경계값)·`test_reference_revised.py`(무작위 300건)가 전 계산 컬럼을 대조한다. 원본에 섞여 있는 `dtype: "string"`은 `str`로 통일했다. 예외: `cb_op_char_over` 미사용, `age_minus` 전기적 감점 합산, `cum_trip_current` 소수 허용(아래 "원본과 다르게 바꾼 것").

### 공통 테이블 매핑

| 원본 컬럼 | 들어가는 곳 |
|---|---|
| `factory_code`, `EF_code`, `voltage`, `operation_start_time` | `equipment` (공통) |
| `gis_name`(차단기명) | `equipment.equipment_name` |
| `pof_minus`, `pof`, `cof_minus`, `cof`, `dof_minus`, `dof`, `total_score` | `score_snapshot` (공통) |

### EF2 입력 도메인 테이블

| 테이블 | INPUT_COLUMNS 매핑 | 시점 컬럼 | 축 |
|---|---|---|---|
| `gis_operation` | `rated_trip_count`, `cum_trip_current`, `load_percent`, `leakage_curr` | `measured_at` (신규 — 원본 mock엔 날짜 없음) | PoF 기계·전기 |
| `gis_diagnosis` | `part_dischar_pat`, `elec_room_max_temp`, `bush_cor_diag`(2026-12-07) | `measured_at` (신규) | PoF 화학(코로나진단은 전기적) |
| `gis_sf6_reading` | `sf6_so2`, `sf6_leak`, `sf6_h2o`, `sf6_purity` | `diag_time` (= `sf6_diag_time`) | PoF 화학 |
| `gis_consequence_attribute` | `in_vol`, `capa_times_load`, `fire_spread`, `env_loc`, `emerge_resp_pat`, `rep_cost`, `rep_time` | `updated_at` | CoF |
| `gis_design_attribute` | `in_line_num`, `ato`, `reliability`, `online_diag`, `offline_diag`, `tbm`, `conn_rev`, `leak_str`, `insul_str`, `vt_la_str`, `cb_op_type`·`oring_str`(2026-12-07) | `updated_at` | DoF |

화면의 "최근 진단일"은 EF2에서 `gis_sf6_reading.diag_time`을 쓴다(EF1은 `dga_reading.diag_time`).

### 입력 허용값 (임포트 검증 — 범위 밖이면 행 오류로 파일 전체 반영 안 함)

`ef2_gis.INPUT_COLUMNS`의 `choices`/`min`/`max`/`required`로 선언돼 있고, `app/services/import_service.py`의 `_check_allowed`가 검사한다(허용값을 선언하지 않은 EF1은 검사 대상 아님).

허용값은 mock 생성 범위가 아니라 **공식에 정의된 값 전체**다. mock 생성기는 원본 generator 범위(일부러 좁혀둔 범위)를 그대로 쓰되, 생성값도 이 검증을 통과해야 한다.

| 컬럼 | 라벨 | 허용값 |
|---|---|---|
| `voltage` | 전압 | `154000`, `345000` (누설전류 감점 기준이 이 두 전압만 정의돼 있어 제한) |
| `in_vol`, `env_loc`, `in_line_num`, `fire_spread`, `bush_cor_diag`, `cb_op_type` | 인입전압 / 환경_위치 / 인입선로 / 화재확산 / 옥외부싱자외선코로나진단 / 차단기조작방식 | `A`, `B`, `C` (화재확산은 2026-12-07부터 C 추가) |
| `capa_times_load`, `emerge_resp_pat`, `rep_cost`, `rep_time` | 생산영향성 / 비상대응시간 / 사고복구비용 / 정상화기간 | `A`~`E` |
| `reliability`, `oring_str` | 공급신뢰도 / O-Ring재질강화여부 | `A`, `B` |
| `online_diag` | 온라인진단 | `A`~`D` |
| `part_dischar_pat`, `ato`, `offline_diag`, `tbm`, `conn_rev`, `leak_str`, `insul_str`, `vt_la_str` | 부분방전 이상 패턴 / ATO 구성 / 오프라인진단 / TBM 실시 / 도체접속구조개선 / 연간누기음강화 / 절연스펙강화 / 부품신뢰성강화 | `Y`, `N` |
| `sf6_leak` | SF6 누기 | `있음`, `없음` |
| `rated_trip_count`, `cum_trip_current`, `load_percent`, `leakage_curr`, `sf6_so2`, `sf6_h2o` | (수치) | 0 이상 (`cum_trip_current`는 소수 허용) |
| `sf6_purity` | SF6 순도 | 0~100 |
| `elec_room_max_temp` | 전기실 최대온도 | 정수(범위 제한 없음) |
| `factory_code`, `gis_name` | 사업장명 / 차단기명 | 빈 값만 거부 |

조작방식 `op_type`은 2026-12-10(Stage 29) 삭제 — 계산에 쓰지 않던 정보 칸이 실파일에서 빠져 입력·DB(`gis_operation.op_type`)·관리자 양식·내보내기·화면에서 모두 없앴다. 옛 파일에 있으면 미등록 컬럼으로 보관된다(`IGNORED_COLUMNS` 아님). 계산에 쓰는 조작방식은 `cb_op_type`(차단기조작방식 A/B/C, DOF).

### EF2 계산 도메인 테이블 — `gis_score_detail`

`score_snapshot`(공통)에 들어가는 7개를 제외한 나머지 CALCULATED_COLUMNS 전부:

`today`, `operation_year`, `age_minus`, `cb_op_year`, `cb_stat`, `cb_stat_minus`, `insul_year`, `insul_stat`, `insul_stat_minus`, `gis_mech_minus`, `rated_trip_count_minus`, `cum_trip_current_minus`, `load_minus`, `leakage_curr_minus`, `bush_cor_diag_minus`, `gis_elec_minus`, `part_dischar_minus`, `sf6_minus`, `elec_room_minus`, `gis_chem_minus`, `in_vol_minus`, `productivity_minus`, `fire_spread_minus`, `env_minus`, `emerge_resp_minus`, `rep_cost_minus`, `rep_time_minus`, `cb_op_type_minus`, `in_line_minus`, `ato_minus`, `reliability_minus`, `online_diag_minus`, `offline_diag_minus`, `tbm_minus`, `conn_rev_minus`, `leak_str_minus`, `oring_str_minus`, `insul_str_minus`, `vt_la_minus`

### EF2 산출 파이프라인 요약

1. 경과연수: `today` → `operation_year`(일수/365, 소수 1자리) → `age_minus`(전기적 감점에 합산, 원본은 미합산)
2. 노화(차단기·절연물 상태점수): `cb_stat = e^-((operation_year/72)^3.21)` → `cb_stat_minus = round((cb_stat-1)×100×1)`, `insul_stat = e^-((operation_year/4199)^0.75)` → `insul_stat_minus = round((insul_stat-1)×100×2)`
3. PoF = 100 + 기계적(`cb_stat` + `insul_stat` 감점) + 전기적(정격차단횟수·누적차단전류·부하율·누설전류·옥외부싱 코로나진단·경과연수) + 화학적(부분방전·SF6·전기실온도)
4. CoF = 100 + (인입전압·생산영향성·화재확산·환경_위치·비상대응·사고복구비용·정상화기간)
5. DoF = 100 + (차단기조작방식·인입선로·ATO·공급신뢰도·온라인/오프라인진단·TBM·도체접속·연간누기음강화·O-Ring 재질강화·절연스펙·부품신뢰성)
6. `total_score = 0.5*pof + 0.3*cof + 0.2*dof` (EF1과 동일 가중치 — 전체 보기에서 유형 간 통합 정렬 가능, 2026-10-16 승인)

### 원본 그대로 유지하는 판단 (2026-10-16 확정)

| 항목 | 원본 동작 | 처리 |
|---|---|---|
| SF6 감점 | 수분 ≤150이면 순도(≤95/≤97)를 보지 않음 | 원본대로 |
| 누적차단전류 | 중간 구간 기준이 `> 101` | 원본대로 |
| 음수 점수 | 실데이터에선 PoF 약 -67(여기에 경과연수 감점만큼 더), DoF -45까지 이론상 가능(2026-12-07 개정 전 -33)(mock 범위에선 2026-10 기준 PoF 약 15~91, CoF 40~99, DoF 39~100 — 경과연수 때문에 해마다 1점씩 내려감) | 계산값은 원본대로 저장(엑셀과 일치), 차트 표시만 0~100으로 클램프. 상태 판정엔 영향 없음 |
| 상태 판정 | — | EF1과 같은 `classify_status` 기준 |

mock 범위에선 감점이 한 번도 발생하지 않는 분기가 7개 있다(`leakage_curr`, `part_dischar`(2026-10-19부터 mock은 `N`만), `sf6`, `elec_room`, `in_line`, `ato`, `tbm`) — 이 분기들은 입력값을 직접 지정하는 정답값 단위테스트(`test_ef2_gis.py`의 `BRANCHES`)로 검증한다.

### 원본과 다르게 바꾼 것

| 날짜 | 항목 | 원본 | 시스템 |
|---|---|---|---|
| 2026-10-19 | `cb_op_char_over`(CB 동작특성 기준치 초과) — 사용자 결정으로 미사용 | 입력 Y면 `cb_op_char_over_minus = -9`, `gis_elec_minus`에 합산 | 입력 컬럼·감점 컬럼·DB 컬럼(마이그레이션 `c4e9a1d7b2f3`)·화면에서 제거. `gis_elec_minus`는 나머지 4항목 합. 결과는 원본에 `"N"`을 넣은 것과 같다(테스트가 그렇게 대조). 실제 파일에 이 컬럼이 있으면 `ef2_gis.IGNORED_COLUMNS`로 임포트가 건너뛴다(저장 안 함, 결과에 "사용 안 하는 컬럼"으로 표시) |
| 2026-10-19 | `age_minus`(경과연수) — 사용자 결정으로 전기적 감점에 합산 | 계산만 하고 어디에도 합산하지 않음 | `gis_elec_minus`에 더해 PoF·`total_score`에 반영(사용 1년당 -1). 노화는 차단기·절연물 고장확률 감점(기계적)에도 반영돼 함께 깎인다. 감점 사유 메타데이터에 "경과연수"(전기적) 추가. 테스트는 원본 결과에 `age_minus`를 더한 값과 대조 |
| 2026-10-19 | `cum_trip_current`(누적 차단 전류) — 실데이터에 소수값 | `dtype: "int"` | `float`(DB 컬럼 마이그레이션 `d7a2c5e8f1b4`). 감점 기준(25 이상·101 초과·500 초과)은 같다. mock 생성 범위는 그대로 |
| 2026-12-07 | **GIS 로직 개정(사용자 수정본 → `ref_data_revised/schema_eflms_gis.py`, 마이그레이션 `b8d4f2a6c9e1`)** | 차단기동작횟수 `cb_op_num`(300회 이상 -2 ~ 2,000회 이상 -8, 기계적), 화재확산 A -6/B 0, `leak_str` 라벨 "가스기밀강화" | `cb_op_num` 입력·감점·DB 컬럼 삭제(옛 양식 파일에 있으면 `IGNORED_COLUMNS`로 건너뜀). 새 입력: 옥외부싱 자외선코로나진단 `bush_cor_diag`(A -6/B -3/C 0, 전기적), 차단기조작방식 `cb_op_type`(A -8/B -4/C 0, DoF), O-Ring 재질강화 여부 `oring_str`(A -4/B 0, DoF). 화재확산 A -6/**B -3**/C 0(기존 데이터 B는 -3이 됨). `leak_str` 라벨 "연간누기음강화". 새 입력은 기존 설비에 값 없음(N/A, 감점 0)으로 두고 다음 임포트 때 채운다. 새 입력 3개가 없는 옛 양식 파일은 "필수 컬럼 없음"으로 거부된다 |

## EF3(초고압케이블) — Stage 9 구현(2026-10-20, 마이그레이션 `90a898f21182`), Stage 22 횡전개 개정(2026-11-20, 마이그레이션 `f1a7c3e9b5d4`), 22-8 입력 보완(2026-11-23, 마이그레이션 `a3d9e5f7c1b8`)

출처: **`ref_data_revised/schema_eflms_cable.py`**(2026-11-20 사용자가 준 횡전개 수정본 — `ref_data/schema_eflms_cable.py` 원본은 옛 양식이라 EF3 기준이 아니다). 시스템 계산기(`ef3_cable.py`)는 그 공식을 그대로 옮겼다 — `backend/tests/test_ef3_cable.py`(경계값)·`test_reference_revised.py`(무작위 300건)가 전 계산 컬럼을 대조한다. 시스템 공통 규칙(감점 소수 계산·소수 첫째 자리, 계산 기준일 `as_of`, 입력 허용값, N/A)만 다르다.

> **케이블 로직 개정(2026-12-08, Stage 27, 사용자 수정본 → `ref_data_revised/schema_eflms_cable.py`, 마이그레이션 `d9e3b7f1a5c2`)**: 입력 3개를 열화상진단결과 다음에 추가 — `load_break_num` GIS부하차단동작횟수, `pd_alarm_num` 부분방전알람횟수, `pd_event_num` 부분방전이벤트횟수(정수, 0 이상, `cable_condition`). 감점 3개(`cable_score_detail`, POF 합산): 부하차단 10회 이상 −12 / 5회 이상 −6 / 그 밖 0, 알람 횟수 × −1, 이벤트 횟수 × −5(상한 없음). 세 입력은 **설비상태 진단 묶음(`recent_diag_date`)의 진단 이력**에 같이 쌓인다(사용자 결정). 기존 설비는 N/A(감점 0, 다음 임포트 때 채움) — 실파일에 세 칸이 없으면 "필수 컬럼 없음"으로 받지 않는다. 개발 DB는 최근 진단에만 목업 값을 넣었다(진단 이력 파일, 변경 이력 #5). 적용 뒤 `python -m app.db.recalculate --ef-code EF3`.

### Stage 22 개정 요약 (옛 양식 → 횡전개)

| 구분 | 옛 양식 | 횡전개(지금) |
|---|---|---|
| 온도기반손상률 | 입력값 × −1000 | **계산값**: `(운전년수/40) × (1 + 0.005×상간온도차²) ÷ exp((1.2/0.00008617)×(1/(최고온도+293.15) − 1/363.15))`, 감점 = × −1000. 운전년수 비례라 기준일이 지나면 커진다(매일 갱신·5개년 예측) |
| 부분방전·시스순환전류·SVL | 측정값 구간 | 진단결과 등급(`pd_diag_rslt`·`sys_cycle_curr_diag`·`svl_leak_curr_diag`) 이상 -8 / 요주의 -4 |
| 피뢰기누설전류 | — | **새 감점** `la_leak_curr_minus`(진단결과 이상 -8 / 요주의 -4, POF 합산). 수정본 계산 목록에 빠져 있던 것을 채움(2026-11-20) |
| 부하율 | -20/-10/-5 | -36/-24/-12(80·90·100% 초과) |
| 접속함외관 · 케이블이동량 | -5 · >10 -20/>5 -15/>3 -10/>1 -5 | -1 · >5 -8/>3 -5/>1 -3 |
| 공동포설 | — | **새 감점** `tl_minus` = -5 × 타T/L회선수(COF) |
| 포설방법 · 종단접속함 | 1개(-30~0 · WEBG -30/`DEBG, EBA` -5) | **1·2 중 나쁜 값**(철탑 -24/공동구 -16/관로구 -8/전력구 0 · WEBG -24/철탑EBA -12/단독EBA -6/DEBG 0) |
| 비상대응시간 · 사고복구비용 · 정상화기간 | 시간 표기 · 케이블길이×0.0135 구간(-12~-2) · 3개월 기준 | 등급 A~G(-6~0) · A~E(-8~0) · A~D(-6~0). 케이블길이 입력 삭제 |
| 공급신뢰도 · 오프라인진단 | 회선수(3·4 → 0, 그 외 -20) · 미실시/3년/1년 | `N+0` -24 / `N+1` -12 / `N+N` 0 · O/X(X -10) |
| 최근 진단일 | 측정값 반영일 | `recent_diag_date`(안전공사최근진단일), N/A면 반영일 |

- 계산에 안 쓰지만 저장·표시하는 새 입력: 온도·열화상 진단결과, PD신호크기 3종, 시스순환전류 이론치, 기본파·3고조파 누설전류, 타T/L공동포설여부. `pd_num`·`sys_cycle_curr`·`svl_leak_curr`는 남았지만 계산에서 빠졌다.
- `3rd_har_leak_curr`는 숫자로 시작해 DB 컬럼은 `third_har_leak_curr`(입력 파일·내보내기·변경 이력은 원래 이름, `ef3_cable._DB_COLUMN`).
- 포설방법·종단접속함 1·2 중 한쪽이라도 N/A면 공통 N/A 규칙대로 그 감점은 0.
- 기존 데이터: 값의 형식이 바뀌어 옮길 수 없다 — 마이그레이션 뒤 새 입력은 null·새 감점 0으로 남으므로 목업은 `python -m app.db.seed --ef-code EF3 --rows 30 --reset`, 실데이터는 새 양식 파일로 교체 임포트. 개정 전 EF3 변경 기록은 되돌릴 수 없다(입력 항목 구성이 다르면 `change_service.undo_blockers`가 막음). 점수 이력은 옛 규칙 점수 그대로 남는다.

### 공통 테이블 매핑

| 원본 컬럼 | 들어가는 곳 |
|---|---|
| `factory_code`, `EF_code`, `voltage`, `operation_start_time` | `equipment` (공통) |
| `tl_name`(T/L명) | `equipment.equipment_name` |
| `pof_minus`, `pof`, `cof_minus`, `cof`, `dof_minus`, `dof`, `total_score` | `score_snapshot` (공통) |

### EF3 입력 도메인 테이블

| 테이블 | INPUT_COLUMNS 매핑 | 시점 컬럼 | 축 |
|---|---|---|---|
| `cable_spec` | `cable_sq`, `cable_per_phase`, `cable_mva`, `tl_apply`, `tl_num`, `laying_type`, `laying_type2`, `mid_joint`, `end_joint`, `end_joint2` | `updated_at` | 부하율 분모·CoF |
| `cable_condition` | `recent_diag_date`, `max_load`, `max_temp`, `max_temp_diag`, `diff_temp`, `diff_temp_diag`, `pd_signal_3Mhz`·`6Mhz`·`10Mhz`, `pd_diag_rslt`, `pd_num`, `sys_cycle_theo_curr`, `sys_cycle_curr`, `sys_cycle_curr_diag`, `svl_leak_curr`, `svl_leak_curr_diag`, `basic_leak_curr`, `3rd_har_leak_curr`(→`third_har_leak_curr`), `la_leak_curr_diag`, `joint_ex_damage`, `cable_move`, `load_break_num`·`pd_alarm_num`·`pd_event_num`(Stage 27) | `measured_at` | PoF |
| `cable_consequence_attribute` | `emerge_resp`, `rep_cost`, `rep_time` | `updated_at` | CoF |
| `cable_design_attribute` | `reliability`(문자), `temp_diag`, `pd_diag`, `live_line_diag`, `cable_move_diag`, `offline_diag`, `longlife_insul` | `updated_at` | DoF |

시점 컬럼은 모두 진단 데이터 반영일(입력 때 계산 기준일)이 들어간다. 화면의 "최근 진단일"은 `recent_diag_date`, 비어 있으면 `measured_at`. `cable_sq`·`cable_per_phase`·`voltage`는 계산에 쓰이지 않고 저장·표시만 한다.

### 입력 허용값 (임포트 검증)

원본은 모르는 문자열을 조용히 감점 0으로 처리하므로, 판정에 쓰이는 값만 받는다(오타가 0점으로 섞이지 않게).

| 컬럼 | 라벨 | 허용값 |
|---|---|---|
| `pd_diag_rslt`, `sys_cycle_curr_diag`, `max_temp_diag`, `diff_temp_diag` | PD·시스순환전류·온도·열화상 진단결과 | `양호`, `요주의`, `이상` |
| `svl_leak_curr_diag`, `la_leak_curr_diag` | SVL·피뢰기 누설전류 진단결과 | `정상`, `요주의`, `이상`(수정본 표기 그대로 — `양호`는 거부) |
| `laying_type`, `laying_type2` | 포설방법1·2 | `철탑`, `공동구`, `관로구`, `전력구`, **빈칸**(Stage 22-8) |
| `end_joint`, `end_joint2` | 종단접속함종류1·2 | `WEBG`, `철탑EBA`, `단독EBA`, `DEBG`, **빈칸**(Stage 22-8) |
| `emerge_resp` / `rep_cost` / `rep_time` | 비상대응시간 / 사고복구비용 / 정상화기간 | `A`~`G` / `A`~`E` / `A`~`D` |
| `reliability` | 공급신뢰도회선수 | `N+0`, `N+1`, `N+N` |
| `temp_diag`, `pd_diag`, `live_line_diag`, `cable_move_diag`, `offline_diag`, `longlife_insul` | 진단·측정·적용 여부 | `O`, `X` |
| `joint_ex_damage` | 접속함외관손상여부 | `양호`, `이상` |
| `tl_apply` | 타T/L공동포설여부 | 제한 없음(계산에 회선수만 씀, 표기 미정) |
| `cable_mva` | 회선별용량 | 1 이상(부하율 분모) |
| `voltage`, `cable_sq`, `cable_per_phase` | 전압 / 굵기 / phase당케이블 | 1 이상(전압은 계산에 안 쓰여 값 제한 없음, 2026-10-20 결정) |
| `max_load`, `diff_temp`, `tl_num`, `mid_joint`, `cable_move`, PD신호·전류값, `pd_num` | (수치) | 0 이상(`max_load`는 소수 허용 — FLOAT, Stage 22-8) |
| `max_temp` | 최고온도 | -50 이상(온도가속계수 exp 계산이 넘치지 않게, Stage 22) |
| `factory_code`, `tl_name` | 사업장명 / T/L명 | 빈 값만 거부 |

**포설·종단 빈칸과 N/A(Stage 22-8, 2026-11-23)** — 빈칸을 받는 칸은 이 네 칸뿐이다(컬럼 정의 `allow_blank`, 공통 검사 `import_service._check_allowed` — 업로드·행 편집·시뮬레이터 공통, 다른 칸·다른 유형은 지금처럼 빈칸 거부). 빈칸은 "구간 없음"이라 빈 문자열로 저장하고, N/A는 "값 모름"이라 null로 저장한다.

| 1 | 2 | 감점 |
|---|---|---|
| 빈칸 | 빈칸 | 0 |
| 값 | 빈칸 (또는 반대) | 값 있는 쪽 감점 — 기준 파일이 목록에 없는 값을 0으로 보고 `min`을 취하는 것과 같다 |
| N/A | 아무 값 (또는 반대) | 0 — 공통 N/A 규칙 |

화면은 빈칸을 `(빈칸)`, null을 `N/A`로 따로 보여준다(`formatValue.naOrBlank`).

### EF3 계산 도메인 테이블 — `cable_score_detail`

`score_snapshot`(공통)에 들어가는 7개를 제외한 나머지 CALCULATED_COLUMNS 전부(31개):

`today`, `operation_year`, `age_minus`, `load_percent`, `load_minus`, `temp_minus`, `diff_temp_minus`, `failure_rate`, `failure_rate_minus`, `load_break_num_minus`, `pd_alarm_num_minus`, `pd_event_num_minus`(Stage 27), `pd_minus`, `sys_cycle_curr_minus`, `svl_leak_curr_minus`, `la_leak_curr_minus`, `joint_ex_damage_minus`, `cable_move_minus`, `risk_mva`, `risk_mva_minus`, `tl_minus`, `laying_type_minus`, `mid_joint_minus`, `end_joint_minus`, `emerge_resp_minus`, `rep_cost_minus`, `rep_time_minus`, `reliability_minus`, `temp_diag_minus`, `pd_diag_minus`, `live_line_diag_minus`, `cable_move_diag_minus`, `offline_diag_minus`, `longlife_insul_minus`

### EF3 산출 파이프라인 요약

1. 경과연수: `today` → `operation_year` → `age_minus`(= −운전년수, **PoF에 합산**)
2. 부하율: `load_percent = max_load / cable_mva × 100`
3. PoF = 100 + 경과연수·부하율·최고온도·상간온도차(라벨 "열화상")·온도기반손상률(계산값 × −1000)·PD·시스순환전류·SVL·피뢰기 진단결과·접속함외관·케이블이동량. 그룹 구분은 없다
4. CoF = 100 + 사고영향성(용량 `cable_mva × −0.01`, 공동포설 `−5 × tl_num`)·포설방법(1·2 중 나쁜 값, 빈칸은 0으로 비교)·중간접속함(−개수)·종단접속함(1·2 중 나쁜 값, 빈칸은 0으로 비교)·비상대응시간·사고복구비용·정상화기간 등급
5. DoF = 100 + 공급신뢰도(N+0 -24/N+1 -12/N+N 0)·열화상/PD/활선/오프라인 진단·케이블이동량여부·장수명절연물(각 X -10)
6. `total_score = 0.5*pof + 0.3*cof + 0.2*dof` (EF1·EF2와 동일)

### 원본 그대로 유지하는 판단

| 항목 | 원본 동작 | 처리 |
|---|---|---|
| 사고영향성 | 회선별용량에 비례(414 → -4.1, 984 → -9.8) — 감점 0인 케이블이 없음 | 원본대로 |
| 온도가속계수 | `최고온도 + 293.15`(= 최고온도 + 20℃의 켈빈)를 수정본 그대로 — 2026-11-24 사용자 수정(이전 `+ 298.15`). 같은 입력에서 손상률 감점이 약 절반(15년·상간온도차 2℃: 25℃ −3.3 → −1.7, 40℃ −22.5 → −12.1) | 원본대로(2026-11-20, 2026-11-24 수정) |
| 음수 점수 | 실데이터에선 이론상 가능. 목업(2026-11-20, 30대) PoF 36.8~74.8, CoF 22.2~53.9, DoF 70(목업 진단 여부 고정) | 계산값 그대로 저장, 차트만 0~100 클램프 |
| 상태 판정 | — | EF1과 같은 `classify_status` 기준 |

## EF4(수배전반) — Stage 10 구현(2026-10-29, 마이그레이션 `6e6b51952ee7`)

출처: `ref_data/schema_eflms_subaejeon.py`(2026-10-29 수정본 — 첫 검토에서 찾은 실행 오류 3건, 로직 의심 3건, 라벨 오기를 원본 작성자가 고친 뒤 확정). **2026-12-16부터 계산 기준은 `ref_data_revised/schema_eflms_subaejeon.py`(사용자 개정본, Stage 32 — 아래 "2026-12-16 로직 개정")**이고 `ref_data/` EF4는 옛 양식이다. 시스템 계산기(`ef4_switchgear.py`)는 기준 파일 공식을 그대로 옮겼다 — `backend/tests/test_ef4_switchgear.py`가 같은 입력으로 기준 파일과 전 계산 컬럼을 대조한다. 기준 파일과 다른 점은 계산 기준일(`as_of`), 입력 허용값, 전압 0 채움, 부품열화 종합의 N/A 처리뿐이다.

### 2026-12-16 로직 개정 (Stage 32, 마이그레이션 `b4e7d2a9f6c3` — 2026-12-17 사용자 결정 반영)

| 축 | 항목 | 이전 | 개정 |
|---|---|---|---|
| POF 내구성 | 차단기고장확률 `cb_stat_minus` | (R − 1) × 100 × 4.5 | × **3** (30년 −63.2 → −42.2) |
| POF 열적 | 각종부품열화 | `part_thermal_chk` 1칸, 불량 −4 | 4칸 `part_thermal_chk`(BUSBAR/고압케이블)·`part_thermal_chk2`(CT/PT(GPT))·`part_thermal_chk3`(S.A)·`part_thermal_chk4`(제어회로) → 종합 `part_thermal_chk_total`, 불량이면 **−1**. 값이 있는 칸 중 하나라도 불량이면 불량, 4칸 모두 N/A면 종합 N/A·감점 0(사용자 결정 — 공통 N/A 규칙이면 불량이 빠질 수 있어서) |
| POF 열적 | 각상별온도편차 | 3 초과 −4, 5 초과 −8 | 5 초과 −2, 10 초과 −4 |
| POF 열적 | 차단기CLIP최고온도 | 30 초과 −4, 40 초과 −8 | 50 초과 −4, 70 초과 −8 |
| POF 열적 | 부하율 `load_chk` | 0~1 비율, 0.5 초과 −4, 0.8 초과 −8 | **퍼센트**(0~100), 50 초과 −2, 70 초과 −4, 90 초과 −6 |
| POF 물리적 | 차단기장기미조작(3년이내) `cb_ctrl_chk` | — | 입력 A/B, B −2 |
| COF 계통 | 피해규모 `scale_dam_chk` | 입력 + 감점 | **삭제** |
| COF 비용 | 상시가동 `op_chk`(가동/비가동, 가동 −3) | 입력 | 입력 **계통내판넬구분 `op_chk_type`**(K단 메인·K단 Feeder·Q단 메인·Q단 Feeder·ECB(ATO용)·ECB·DS) → 계산값 등급 `op_chk` A~E: K단 메인 A −8 · K단 Feeder·Q단 메인 B −6 · Q단 Feeder C −4 · ECB(ATO용) D −2 · ECB·DS E 0 |
| COF 기간 | 복구시부하정상동작시간 `recovery_time_chk` | 입력 + 감점 | **삭제** |
| COF 기간 | 설비교체기간 `replace_time_chk` | 입력(1·10·30 초과 −2/−4/−6) | 계산값(**개월**, 판넬구분: DS 2 · Q단 Feeder 4 · 그 밖 6) → 1 이하 0 · 2 이하 −2 · 4 이하 −4 · 그보다 길면 −6 |
| DOF 계통 | 공급신뢰도 `reliability` | O/X, X −4 | A(N+N) 0 · B(N+1) −4 · C(미적용) −8 |
| DOF 복구시간 | 부품단종 | `part_shortage` 공급가능/단종, 단종 −1 | 입력 **부품단종여부구분 `part_shortage_type`**(판넬 7종 — 판넬구분과 따로 받는다, 사용자 결정) + 가동년도 → 계산값 등급 `part_shortage`: DS·2003년 이후 Q단 Feeder A 0 · 2003년 이전 Q단 Feeder B −2 · 그 밖 판넬은 2000년 이전 C −4, 아니면 B −2 |
| DOF 복구시간 | 스펙강화 | 장수명FAN·조명등 둘 다 적용이어야 0, 아니면 −1 | 장수명FAN `spec_use_minus`(2015년 이전 −1)과 조명등 `spec_use2_minus`(2018년 이전 −1) 따로 |

- 판넬구분·부품단종여부구분·공급신뢰도·장기미조작은 허용값으로만 받는다(기준 파일의 "표에 없는 값" 처리 — 등급 `""`·B·−8 — 는 쓰이지 않음). N/A면 등급·교체기간 N/A, 감점 0.
- 옛 양식 칸 `scale_dam_chk`·`recovery_time_chk`·`replace_time_chk`·`op_chk`·`part_shortage`는 `IGNORED_COLUMNS` — 옛 파일에 있어도 저장하지 않고 "사용 안 하는 컬럼"으로 표시(사용자 결정).
- 마이그레이션 `b4e7d2a9f6c3`: 새 입력 칸 추가(기존 설비 N/A), 지운 칸 삭제, 기존 부하율 ×100, 공급신뢰도 옛 O/X는 지움(N/A — 사용자 결정). 적용 뒤 `python -m app.db.recalculate --ef-code EF4`. downgrade는 지운 칸을 빈 값으로 되살리고 부하율 ÷100.
- 목업 생성 규칙: 부품열화 4칸 양호, 부하율 0~80(%), 장기미조작 A/B, 판넬구분·부품단종여부구분 Q단 Feeder/ECB/DS, 공급신뢰도 A/B/C. 개정 경계값·N/A·마이그레이션 테스트는 `backend/tests/test_ef4_revision_1216.py`.

### 공통 테이블 매핑

| 원본 컬럼 | 들어가는 곳 |
|---|---|
| `factory_code`, `EF_code`, `operation_start_time` | `equipment` (공통) |
| `eqp_id`(설비코드) | `equipment.equipment_name` — 설비 담당자가 설비코드로 검색하므로 코드를 설비명으로 쓴다(2026-10-29 결정) |
| (없음) | `equipment.voltage` = **0** — 원본에 전압 입력이 없고 공통 컬럼은 필수라 계산기가 0을 채운다. 공통 화면은 전압을 표시하지 않는다(Stage 10-0) |
| `pof_minus`, `pof`, `cof_minus`, `cof`, `dof_minus`, `dof`, `total_score` | `score_snapshot` (공통) |

### EF4 입력 도메인 테이블

| 테이블 | INPUT_COLUMNS 매핑 | 시점 컬럼 | 축 |
|---|---|---|---|
| `switchgear_spec` | `eqp_id_name`, `eqp_building`, `eqp_disting`, `eqp_floor`, `install_building` | `updated_at` | 식별·위치, CoF(설치건물) |
| `switchgear_condition` | `part_thermal_chk`~`part_thermal_chk4`, `elec_room_avg_temp`, `temp_diff_chk`, `max_temp_chk`, `load_chk`(%), `ex_box_chk`, `noise_chk`, `bolt_chk`, `cb_ctrl_chk` | `measured_at` (신규 — 원본엔 날짜 없음) | PoF |
| `switchgear_consequence_attribute` | `sup_sys_chk`, `prod_chk`, `op_chk_type`, `replace_chk` | `updated_at` | CoF |
| `switchgear_design_attribute` | `reliability`, `ato`, `cb_inspect`, `relay_chk`, `online_diag`, `part_shortage_type` | `updated_at` | DoF |

시점 컬럼은 모두 계산 기준일(`today`)이 들어간다. 원본에 진단일 입력이 없어서 화면의 "최근 진단일"은 EF4에서 `switchgear_condition.measured_at`(반영 기준일)을 쓴다. `eqp_id_name`·`eqp_building`(실제 건물명)·`eqp_disting`·`eqp_floor`는 계산에 쓰이지 않고 저장·표시만 한다 — 계산용 건물 분류는 `install_building`이다.

### 입력 허용값 (임포트 검증)

원본은 모르는 문자열을 조용히 감점(`양호` 외 전부 감점)하거나 무감점(모르는 건물 0점) 처리하므로, 판정에 쓰이는 값만 받는다(2026-10-29 결정 — 원본 mock이 한 값만 만드는 컬럼의 반대값은 추정값).

| 컬럼 | 라벨 | 허용값 |
|---|---|---|
| `part_thermal_chk`~`part_thermal_chk4`, `ex_box_chk`, `noise_chk`, `bolt_chk` | 부품열화 4칸 / 외함 / 차단기소음 / BOLT풀림 | `양호`, `불량` |
| `cb_ctrl_chk` | 차단기장기미조작(3년이내) | `A`, `B` |
| `install_building` | 설치건물 | `FAB동`, `UT동`, `GCS동`, `변전소`, `그린동`, `사무동`, `기타` (감점식에 있는 값 전부) |
| `sup_sys_chk` / `prod_chk` | 공급계통 / 생산비생산 | `일반`·`비상` / `생산`·`비생산` |
| `op_chk_type`, `part_shortage_type` | 계통내판넬구분 / 부품단종여부구분 | `K단 메인`, `K단 Feeder`, `Q단 메인`, `Q단 Feeder`, `ECB(ATO용)`, `ECB`, `DS` |
| `reliability` | 공급신뢰도(이중화여부) | `A`(N+N), `B`(N+1), `C`(미적용) |
| `ato` / `online_diag` | ATO구성 / 온라인진단 | `적용`, `미적용` |
| `cb_inspect`, `relay_chk` | 차단기정밀점검 / 계전기점검 | `미실시`, `실시` |
| `temp_diff_chk`, `load_chk`, `replace_chk` | (수치) | 0 이상. `load_chk`는 퍼센트(판정 기준 50·70·90, 2026-12-16 전에는 0~1 비율) |
| `elec_room_avg_temp`, `max_temp_chk` | 전기실평균온도 / 차단기CLIP최고온도 | 정수(범위 제한 없음) |
| `factory_code`, `eqp_id`, `eqp_id_name`, `eqp_building`, `eqp_disting`, `eqp_floor` | 사업장명 / 설비코드 / 설비명 / 설치건물명 / 설비식별 / 층 | 빈 값만 거부 |

온도 3개(`elec_room_avg_temp`, `temp_diff_chk`, `max_temp_chk`)는 원본 양식대로 **int**다(2026-10-29 결정) — 실데이터에 소수가 있으면 `--check`가 줄 번호와 함께 거부한다. 소수 허용이 필요해지면 EF2 `cum_trip_current`처럼 마이그레이션으로 float 전환.

### EF4 계산 도메인 테이블 — `switchgear_score_detail`

`score_snapshot`(공통)에 들어가는 7개를 제외한 나머지 CALCULATED_COLUMNS 전부(47개, 소계·판정값 포함 — 2026-12-16 개정 반영):

`today`, `operation_year`, `age_minus`, `cb_op_year`, `cb_stat`, `cb_stat_minus`, `durability_minus`, `part_thermal_chk_total`, `part_thermal_chk_minus`, `elec_room_avg_temp_minus`, `temp_diff_chk_minus`, `max_temp_chk_minus`, `load_minus`, `thermal_minus`, `ex_box_chk_minus`, `noise_chk_minus`, `bolt_chk_minus`, `cb_ctrl_chk_minus`, `phy_minus`, `install_building_minus`, `sup_sys_chk_minus`, `cof_sys_minus`, `prod_chk_minus`, `op_chk`, `op_chk_minus`, `replace_chk_minus`, `cof_cost_minus`, `replace_time_chk`, `replace_time_chk_minus`, `cof_recov_minus`, `operation_start_year`, `reliability_minus`, `ato_minus`, `dof_sys_minus`, `cb_inspect_minus`, `relay_chk_minus`, `online_diag_minus`, `dof_cost_minus`, `part_shortage`, `part_shortage_minus`, `ct_use`, `ct_use_minus`, `longlife_fan_use`, `lighting_use`, `spec_use_minus`, `spec_use2_minus`, `dof_recov_minus`

등급·종합값 `part_thermal_chk_total`·`op_chk`·`part_shortage`(글자)와 `replace_time_chk`(개월)는 입력이 N/A면 null.

### EF4 산출 파이프라인 요약

1. PoF = 100 + 내구성 + 열적 + 물리적
   - 내구성(`durability_minus`) = 경과년수(사용 1년당 -1) + 차단기고장확률(`cb_stat = e^(−(사용연수/39.24)^7.03)`, 감점 `(cb_stat − 1) × 100 × 3` — 2026-12-16 전 4.5)
   - 열적(`thermal_minus`) = 부품열화 종합(-1) + 전기실온도(30℃ 초과 1℃당 -2) + 각상별온도편차(-2/-4) + 차단기CLIP최고온도(-4/-8) + 부하율(-2/-4/-6)
   - 물리적(`phy_minus`) = 외함·소음·BOLT(`양호` 아니면 각 -1) + 차단기장기미조작(B -2)
2. CoF = 100 + 계통(설치건물, 공급계통) + 비용(생산, 계통내판넬구분 등급, 교체비용) + 기간(설비교체기간 — 판넬구분에서 개월)
3. DoF = 100 + 계통(공급신뢰도 A/B/C, ATO) + 비용(차단기정밀점검, 계전기점검, 온라인진단) + 복구시간(부품단종 등급, 관통형CT — 2010년 이전 설치면 미적용 -1, 장수명FAN — 2015년 이전 -1, 조명등 — 2018년 이전 -1)
4. `total_score = 0.5*pof + 0.3*cof + 0.2*dof` (EF1~EF3과 동일)

### 원본 그대로 유지하는 판단 (2026-10-29 확정)

| 항목 | 원본 동작 | 처리 |
|---|---|---|
| 관통형CT 감점 | 미적용 -1 | 원본대로(원본 작성자 확인) |
| 피해규모 반올림 | Python `round` — .5는 짝수 쪽(750 → -4.5 → -4, 엑셀 ROUND는 -5) | 2026-11-19부터 소수 그대로, 2026-12-16 개정으로 항목 삭제 |
| 차단기고장확률 | ×4.5 배율이라 노후 설비에서 급증(20년 -4, 25년 -19, 30년 -63, 35년 -162) | 원본대로. 2026-12-16 개정으로 ×3(20년 -2.6, 30년 -42.2, 35년 -108.3) |
| 음수 점수 | 실데이터에선 30년 넘은 설비부터 PoF 음수 가능 | 계산값 그대로 저장, 차트만 0~100 클램프 |
| 상태 판정 | — | EF1과 같은 `classify_status` 기준 |

mock에선 감점이 한 번도 발생하지 않는 항목이 있다(부품열화·전기실온도·온도편차·CLIP최고온도·외함·소음·BOLT, 부하율 −6, 부품단종 C) — mock 생성기가 해당 입력을 항상 최상 값으로 만들거나(가동 2005~2015년) 범위가 좁기 때문이다. 반대로 차단기정밀점검·계전기점검·온라인진단은 항상 감점(합계 -5)이다. 이 분기들은 정답값 단위테스트(`test_ef4_switchgear.py`의 `BRANCHES`)로 검증한다.

### 화면 라벨

감점 항목 라벨은 원본 계산 라벨에서 "감점"만 뗀다(`age_minus` → 원본 그대로 "경과년수"). 그룹은 원본 소계 라벨에서 접두어를 뗀 이름이다 — PoF 내구성·열적·물리적, CoF 계통·비용·기간, DoF 계통·비용·복구시간(2026-10-29 결정). 상세 패널 부제는 `eqp_id_name · eqp_building eqp_floor · eqp_disting`(예: `hvcb3 · 화성UT1동 2F · 11U`).

## EF5(UPS) — Stage 13 구현(2026-11-06, 마이그레이션 `7edeafa442e4`)

출처: `ref_data/schema_eflms_ups.py`(2026-11-06 수정본 — 첫 검토에서 찾은 문법 오류, 온도 보정 와이블식 오기(`(η×2)^((25−T)/10)` → `η × 2^((25−T)/10)`), 팬 사용수명 음수 시 계산 오류를 원본 작성자가 고친 뒤 확정. 차단기 형상계수 8.55는 작성자 확인). 시스템 계산기(`ef5_ups.py`)는 **원본 공식을 그대로** 옮기고, 소수 감점만 소수 첫째 자리로 반올림한다 — `backend/tests/test_ef5_ups.py`가 같은 입력으로 원본과 대조한다.

### 공통 테이블 매핑

| 원본 컬럼 | 들어가는 곳 |
|---|---|
| `factory_code`, `EF_code`, `operation_start_time`(설치년월) | `equipment` (공통) |
| `eqp_id`(설비코드) | `equipment.equipment_name` — EF4와 같이 설비코드를 설비명으로 쓴다 |
| (없음) | `equipment.voltage` = **0** — 원본에 전압 입력이 없어 계산기가 채운다(EF4와 같음) |
| `pof_minus`, `pof`, `cof_minus`, `cof`, `dof_minus`, `dof`, `total_score` | `score_snapshot` (공통, 소수 첫째 자리) |

### EF5 입력 도메인 테이블

| 테이블 | INPUT_COLUMNS 매핑 | 시점 컬럼 | 축 |
|---|---|---|---|
| `ups_spec` | `line_no`, `manufacturer`, `model_name`, `capa` | `updated_at` | 설비정보(계산 미사용), CoF(정격용량) |
| `ups_condition` | `fan_replace_no`, `elec_room_max_temp`, `load`, `mod_cir_curr`, `mod_vol_diff`, `noise`, `thermal_img_chk`, `ex_box_chk` | `measured_at` (신규 — 원본엔 날짜 없음) | PoF(부하율은 CoF 부하량에도 쓰임) |
| `ups_consequence_attribute` | `ins_build_rank`, `fire_spread_rank`, `emerge_resp`, `rep_time`, `rep_cost` | `updated_at` | CoF |
| `ups_design_attribute` | `sys_rel`, `emerge_sys`, `fac_rel`, `part_shortage`, `model_type`, `switching_type`, `igbt_rev`, `online_diag` | `updated_at` | DoF |

시점 컬럼은 모두 계산 기준일(`today`)이 들어간다. 화면의 "최근 진단일"은 `ups_condition.measured_at`(반영 기준일, EF4와 같음). 입력 컬럼은 처음부터 null 허용(N/A).

### 입력 허용값 (임포트 검증, 2026-11-06 결정 — 권장안)

| 컬럼 | 라벨 | 허용값 |
|---|---|---|
| `thermal_img_chk`, `ex_box_chk` | 열화상 / 외함점검 | `정상`, `이상` |
| `ins_build_rank`, `fire_spread_rank`, `emerge_resp`, `rep_time`, `rep_cost` | 설치건물 / 화재확산 / 전력재공급시간 / 정상화기간 / 사고복구비용 등급 | `A`, `B`, `C` |
| `sys_rel` | 계통신뢰도등급 | `N`, `N+1`, `N+N` |
| `emerge_sys` | 비상계통전력공급등급 | `불가`, `EMG`, `타설비` |
| `fac_rel` | 설비신뢰도등급 | `N`, `N+1` |
| `part_shortage` | 설비모델단종여부등급 | `공급가능`, `단종` |
| `model_type` | 모델type등급 | `변압기`, `무변압기` |
| `switching_type` | 스위칭동작등급 | `2레벨PWM`, `3레벨PWM` |
| `igbt_rev` | igbt개선등급 | `600V`, `1200V` |
| `online_diag` | 온라인진단등급 | `미적용`, `적용` |
| `elec_room_max_temp`, `load` | 전기실최대온도 / 부하율(%) | 소수, 0 이상 |
| `fan_replace_no`, `mod_cir_curr`, `mod_vol_diff`, `noise`, `capa` | 팬교체횟수 / 모듈간순환전류 / 모듈간출력전압차이 / 소음 / 정격용량 | 정수(원본 샘플대로), 0 이상 |
| `factory_code`, `eqp_id`, `line_no`, `manufacturer`, `model_name` | 사업장명 / 설비코드 / 라인 / 제작사 / 모델명 | 빈 값만 거부 |

### EF5 계산 도메인 테이블 — `ups_score_detail`

`score_snapshot`(공통)에 들어가는 7개를 제외한 나머지 CALCULATED_COLUMNS 전부(41개). 감점 컬럼은 FLOAT(소수 첫째 자리). null 가능: 전기실최대온도가 N/A면 부품 5종 상태점수(`cb_stat` 등), 팬교체횟수가 N/A면 `fan_life_year`, 부하율·정격용량이 N/A면 `capa_times_load`.

### EF5 산출 파이프라인 요약

1. PoF = 100 + 감점 합계(원본에 소계 없음)
   - 경과년수(사용 1년당 -1)
   - 부품 5종 고장확률: `R = e^(−(t / (η × 2^((25 − T)/10)))^β)`, 감점 `round((R − 1) × 100 × 3)` — T는 전기실최대온도(10℃ 낮을 때마다 수명 2배). η/β: 차단기 37.44/8.55, 커패시터 25.67/7.21, fan 20.22/7.9, IGBT 311205.69/0.45, 보드 283.18/0.7
   - 사용수명 t: 차단기 `사용년수 − 7.5 × 교체횟수`(교체횟수 = 7.5년 이상이면 1, 최대 1 — 원본 규칙), fan `max(0, 사용년수 − 7.5 × 팬교체횟수)`, 나머지는 사용년수
   - 전기실최고온도 `round((25 − T) × 1.5)` — **25℃ 미만이면 가점**(원본대로, 2026-11-06 확인), 부하율 `int((95 − 부하율) × 0.75)`(95 초과일 때), 모듈간 순환전류·전압차 `int((5 − 값) × 0.5)`, 소음 `int((80 − 값) × 0.25)`
   - 열화상 `이상` -0.5, 외함점검 `이상` **-0.3**(원본 -0.25 → 소수 첫째 자리)
2. CoF = 100 + 사고영향성(`round1(−9 × 부하량 ÷ 500)`, 부하량 = 부하율 × 정격용량 ÷ 100) + 설치건물(A -6, B -3) + 화재확산(A -3) + 전력재공급시간·정상화기간·사고복구비용(A -2, B -1)
3. DoF = 100 + 계통신뢰도(N -4, N+1 -2) + 비상계통(불가 -4, EMG -2) + 설비신뢰도 N -9 + 단종 -9 + 모델type 변압기 -2 + 스위칭 2레벨PWM -1 + IGBT 600V -1 + 온라인진단 미적용 -9
4. `total_score = 0.5*pof + 0.3*cof + 0.2*dof` — 축 점수는 100 + (소수 첫째 자리로 반올림한 감점)

### 원본 그대로 유지하는 판단 / 소수 처리 (2026-11-06 확정)

| 항목 | 원본 동작 | 처리 |
|---|---|---|
| 소수 감점(사고영향성·열화상·외함) | 반올림 없음(-24.75, -0.25) | 소수 첫째 자리, 엑셀 ROUND식(-24.8, -0.3) — 사용자 결정 |
| 원본 안의 정수 반올림 | 고장확률 `round()`, 부하율·소음 등 `int()`, 온도 `round()`(Python, .5는 짝수 쪽) | 원본대로((가) 방식) |
| 전기실 온도 가점 | 25℃ 미만이면 + | 원본대로(사용자 확인) |
| 음수 점수 | 노후·고온이면 부품 고장확률이 각각 최대 -300까지 | 계산값 그대로 저장, 차트만 0~100 클램프 |
| 상태 판정 | — | 공통 `classify_status` 기준(소수 점수 그대로 비교) |

**mock 범위 주의**: 원본 mock은 팬교체횟수가 항상 0이고 설치가 2005~2015년이라, 사용 16년 이상 설비(약 60%)는 fan 고장확률이 -300이 되어 PoF가 크게 음수다(5,000건 중 PoF -500~62, 음수 약 62%; 사용 14년 미만만 보면 PoF -46~62). 원본 공식 그대로의 결과이며, 실데이터에서는 팬교체 이력이 반영된다. mock에선 감점이 한 번도 발생하지 않는 항목이 11개 있다(차단기고장확률·부하율·모듈간순환전류·모듈간전압차이·소음·열화상·외함·사고복구비용·설비신뢰도·모델타입·IGBT개선) — 분기 정답은 테스트(`BRANCHES`)로 확인한다.

### 화면 라벨

감점 항목 라벨은 원본 계산 라벨에서 "감점"만 뗀다(예: "fan고장확률감점" → "fan고장확률"). 원본에 소계가 없어 그룹 없이 나열한다(EF3과 같음). 원본 데이터 보기는 POF 구성(설비정보 → 부품 고장확률 → 운전·점검 소그룹) · COF 구성 · DOF 구성.

## EF6(VDP) — Stage 14 구현(2026-11-06, 마이그레이션 `95615a3edbeb`)

출처: `ref_data/schema_eflms_vdp.py`(2026-11-06 작성본 — 첫 검토에서 `EF_code`가 UPS와 같은 `EF5`였던 것을 작성자가 `EF6`으로 수정). 지금은 EF5(UPS)와 공식이 같고 다른 점은 **모델type 감점(콘덴서 -2 / 공용배터리 0)**과 mock 생성값(라인·제작사·모델명)뿐이다. 앞으로 달라질 수 있어 **UPS와 완전히 분리해** 계산기(`ef6_vdp.py`)·테이블·화면을 따로 두었다(사용자 결정 — 실데이터도 UPS와 다르게 운영). 시스템 계산기는 원본 공식을 그대로 옮기고, 소수 감점만 소수 첫째 자리로 반올림한다 — `backend/tests/test_ef6_vdp.py`가 원본과 대조한다.

### 공통 테이블 매핑

UPS와 같다: `factory_code`·`EF_code`·`operation_start_time` → `equipment`, `eqp_id` → `equipment.equipment_name`, `equipment.voltage` = 0, 점수 → `score_snapshot`(소수 첫째 자리).

### EF6 입력 도메인 테이블

| 테이블 | INPUT_COLUMNS 매핑 | 시점 컬럼 | 축 |
|---|---|---|---|
| `vdp_spec` | `line_no`, `manufacturer`, `model_name`, `capa` | `updated_at` | 설비정보(계산 미사용), CoF(정격용량) |
| `vdp_condition` | `fan_replace_no`, `elec_room_max_temp`, `load`, `mod_cir_curr`, `mod_vol_diff`, `noise`, `thermal_img_chk`, `ex_box_chk` | `measured_at` (신규 — 원본엔 날짜 없음) | PoF(부하율은 CoF 부하량에도 쓰임) |
| `vdp_consequence_attribute` | `ins_build_rank`, `fire_spread_rank`, `emerge_resp`, `rep_time`, `rep_cost` | `updated_at` | CoF |
| `vdp_design_attribute` | `sys_rel`, `emerge_sys`, `fac_rel`, `part_shortage`, `model_type`, `switching_type`, `igbt_rev`, `online_diag` | `updated_at` | DoF |

계산 테이블 `vdp_score_detail`은 `score_snapshot` 7개를 뺀 계산 컬럼 41개(감점 FLOAT, null 가능 컬럼은 UPS와 같음). 화면의 "최근 진단일"은 `vdp_condition.measured_at`.

### 입력 허용값 (2026-11-06 결정 — 권장안)

UPS 절의 표와 같고 **`model_type`만 `콘덴서`, `공용배터리`**다(UPS 값 `변압기`/`무변압기`는 거부). 전기실최대온도·부하율은 소수, 팬교체횟수·순환전류·전압차·소음·정격용량은 정수, 숫자는 0 이상, 라인·제작사·모델명은 빈 값만 거부.

### 산출 파이프라인 / 원본 그대로 유지하는 판단

UPS 절과 같다(온도 보정 와이블 5종, 차단기 7.5년 1회 교체, fan 사용수명 max(0, …), 25℃ 미만 가점, 사고영향성·열화상·외함 소수 첫째 자리, 축 점수 = 100 + 반올림된 감점). DoF의 모델type만 `콘덴서` -2. 공식이 바뀌면 이 절에 VDP 쪽 차이를 따로 적는다.

**mock 범위**: UPS와 같은 생성 규칙이라(팬교체 0, 2005~2015년 설치) 사용 16년 이상이면 fan 고장확률 -300 → PoF 음수가 많다. mock 모델type은 전부 `콘덴서`(-2). 실데이터는 UPS와 따로 운영한다.

### 화면 라벨

UPS와 같다 — 원본 라벨에서 "감점"만 떼고 그룹 없이 나열, 원본 데이터 보기는 POF 구성(설비정보 → 부품 고장확률 → 운전·점검) · COF 구성 · DOF 구성.

## EF7(배터리) — Stage 15 구현(2026-11-16, 마이그레이션 `9df1f3504cfe`)

출처: `ref_data/schema_eflms_battery.py`(2026-11-16 작성본 — 검토에서 입력/계산 이름 불일치 3곳(`con_rank`·`ul_auth`·`bat_room_fire_resist_minus`), 온도감소계수식(1~n년 합·온도 배율 `e^d`)을 작성자가 수정). 시스템 계산기는 원본 공식을 그대로 옮기고, 소수 감점만 소수 첫째 자리로 반올림한다 — `backend/tests/test_ef7_battery.py`가 원본과 대조한다.

**다른 유형과 다른 점 — 참고표**: 배터리는 설비 입력 말고도 계산에 쓰는 표가 두 개 있다(방전이력·온도감소계수). 원본 파일에는 하드코딩돼 있지만, 시스템에서는 **설비에 딸리지 않는 별도 테이블**로 두고 설비 파일처럼 dat로 넣기·교체·검증·리셋한다(2026-11-16 사용자 결정, 아래 "참고표" 절). 계산에는 DB에 지금 들어 있는 참고표를 쓴다.

### 공통 테이블 매핑

EF4~EF6과 같다: `factory_code`·`EF_code`·`operation_start_time` → `equipment`, `eqp_id` → `equipment.equipment_name`, `equipment.voltage` = 0, 점수 → `score_snapshot`(소수 첫째 자리).

### EF7 입력 도메인 테이블

| 테이블 | INPUT_COLUMNS 매핑 | 시점 컬럼 | 축 |
|---|---|---|---|
| `battery_spec` | `line_no`, `manufacturer`, `model_name`, `capa` | `updated_at` | 설비정보(계산 미사용), CoF(정격용량) |
| `battery_condition` | `vol_diff`, `temp_diff`, `temp_range_over`, `bat_room_temp`, `bat_room_humid`, `load` | `measured_at` (신규 — 원본엔 날짜 없음) | PoF(부하율은 CoF 부하량에만 쓰임) |
| `battery_consequence_attribute` | `con_rank`, `ins_build_rank`, `fire_spread_rank`, `emerge_resp`, `rep_time`, `rep_cost` | `updated_at` | CoF |
| `battery_design_attribute` | `model_gen`, `fire_resist`, `ul_auth`, `fac_rel`, `part_stat_diag`, `bat_server`, `bat_room_fire_resist` | `updated_at` | DoF |

계산 테이블 `battery_score_detail`은 `score_snapshot` 7개를 뺀 계산 컬럼 31개(감점 FLOAT). 방전인덱스합(`disch_index`)·방전감소계수·온도감소계수는 **계산 당시 참고표로 낸 값**이라 그 점수의 근거가 남는다. null 가능: 배터리실온도 N/A → `temp_dec_coef`·`bms_stat`, 부하율·정격용량 N/A → `capa_times_load`. 화면의 "최근 진단일"은 `battery_condition.measured_at`.

### 참고표 (Stage 15-0)

| 테이블 | 컬럼 | 같은 행 판정(넣기 = 갱신/추가) | 검증 |
|---|---|---|---|
| `battery_discharge_history` 방전이력 | `id`(PK), `disch_date`, `factory_code`, `volt_change`(전압변동 %, 11.6% → 11.6), `disch_index` | `factory_code` + `disch_date`(UNIQUE) | 일자 형식, 사업장 필수, 전압변동 0~100, 방전인덱스 0 이상 |
| `battery_temp_decay_coef` 온도감소계수 | `year`(PK, 사용 년차), `gamma_y` | `year` | year 정수 1 이상, gamma_y 0 초과 |

- dat 형식: 탭 구분, 헤더 = 위 컬럼명(`id` 제외). 설비 임포트와 같은 표기(BOM·CP949·따옴표·날짜 4가지)를 받는다. 참고표 값은 모두 필수라 N/A·빈 칸은 오류, 파일 안 같은 행 중복도 오류. 오류가 한 행이라도 있으면 파일 전체 미반영. 모르는 컬럼은 저장하지 않고 표시만 한다.
- 넣기(기본)는 같은 행 갱신·새 행 추가, `--replace`는 표를 비우고 교체, `--check`는 검증만. 리셋은 표를 비운다(`app.db.reset_reference`).
- **참고표가 바뀌면**(넣기·교체·리셋) 같은 트랜잭션에서 배터리 설비 점수를 전부 다시 계산한다 — 계산 기준일은 저장된 그대로, 참고표 변화만 반영.
- **빈 표**: 원본 수식이 합계 방식이라 오류가 아니라 0으로 계산된다(방전인덱스합 0, 온도감소계수 0). 설비 임포트·참고표 작업 결과에 "참고표 비어 있음" 경고를 낸다.
- 목업: 원본 파일의 두 표(방전이력 40행, 온도감소계수 20행)가 `ef7_battery.MOCK_*`에 그대로 있고, 시드는 **비어 있는 참고표에만** 넣는다(실데이터가 있는 표는 그대로). 설비 리셋(`app.db.reset --ef-code EF7`)은 참고표를 지우지 않는다.

### 입력 허용값 (2026-11-16 — 권장안)

| 컬럼 | 허용값 |
|---|---|
| `con_rank` | `단독`, `공용` |
| `ins_build_rank`, `emerge_resp`, `rep_time`, `rep_cost` | `A`, `B`, `C` |
| `fire_spread_rank` | `A`, `B` (원본 판정이 A·B뿐) |
| `model_gen` | 정수 `2`, `3`, `4` |
| `fire_resist` | `O`, `X` |
| `ul_auth` | `취득`, `미취득` |
| `part_stat_diag`, `bat_server` | `적용`, `미적용` |
| `bat_room_fire_resist` | `가스계`, `수계` |
| `fac_rel` | 정수 0 이상 |
| `vol_diff`, `temp_diff`, `temp_range_over`, `capa`, `load` | 소수, 0 이상 |
| `bat_room_humid` | 소수, 0~100 |
| `bat_room_temp` | 소수(범위 제한 없음) |
| `line_no`, `manufacturer`, `model_name` | 빈 값만 거부 |

### 산출 파이프라인 / 원본 그대로 유지하는 판단

- 방전인덱스합 = 같은 사업장 방전이력 중 **방전일 ≥ 설치일**의 방전인덱스 합(`round(…, 3)`, 원본 코드대로 날짜 비교 — 원본 주석의 "설치된 해" 기준이 아님). 방전감소계수 = 방전인덱스합 × 0.000579.
- 온도감소계수 = (γ₁ + … + γₙ + 소수부분 × γₙ₊₁) × e^(1823 × (1/298.15 − 1/(배터리실온도 + 273.15)))를 `round(…, 1)`. n = 사용년수 정수부분. 표에 없는 년차는 0(20년 초과면 표 끝까지 합). 25℃에서 배율 1, 낮으면 1 미만.
- SOH 감점 = −2 × (방전감소계수 + 온도감소계수). BMS = 온도 보정 와이블(η 7,637,042,774,839, β 0.1525) × 300.
- 셀간전압편차 0.25 초과분 × 120, 셀간온도편차 5 초과분 × 2.4, 셀온도범위초과이력 × −1.5, 배터리실온도 18℃ 이하·28℃ 이상 −3(경계 포함), 배터리실습도 80 이상 −3.
- 사고영향성 = −6 × 부하량 / 500. DoF: 모델세대 2 −12 / 3 −6, 화재방지 X −12, UL 미취득 −12, 설비신뢰도등급 3 미만 −8, 부품상태진단 미적용 −4, 배터리서버 미적용 −2, 소화설비 가스계 −8.
- 소수 첫째 자리(사용자 결정): SOH·BMS·셀간전압편차·셀간온도편차·셀온도범위초과이력·사고영향성 감점을 반올림. 중간값은 원본 그대로. 축 점수 = 100 + 반올림된 감점 합.

**mock 범위**: 설치 2015~2025년(사용 1~12년), 배터리실 20~25℃. SOH 감점이 커서(사용년수에 따라 온도감소계수가 누적) mock POF는 대략 30~80이다. mock에선 감점이 한 번도 나지 않는 항목: 셀간전압편차(0.021~0.025)·셀간온도편차(1.0~2.5)·셀온도범위초과이력(0)·배터리실온도·습도·설비신뢰도(4~12)·배터리서버(적용) — 분기 정답은 테스트(`BRANCHES`)로 확인한다.

### 화면 라벨

원본 계산 라벨에서 "감점"만 떼고 그룹 없이 나열(예: "SOH감점" → "SOH"). 원본 데이터 보기는 POF 구성(설비정보 → SOH·BMS → 셀·배터리실 소그룹) · COF 구성(부하율 포함) · DOF 구성. SOH 근거 툴팁은 방전인덱스합·온도감소계수(배터리실 온도)를 보여준다.

## 값 없음(N/A) 처리 — Stage 11(2026-10-29, 마이그레이션 `b7f98e26abb7`)

사내 입력파일에서 값이 없는 칸을 `N/A`로 적으면 null로 저장한다(EF1~EF4 공통, 사용자 결정 — 권장안).

| 항목 | 규칙 |
|---|---|
| N/A로 인정하는 표기 | `N/A`, `n/a`, `#N/A`(엑셀 수식 오류) — 앞뒤 공백·대소문자 무시. `NA`·`-`·`없음` 등은 N/A가 아니다(그 컬럼의 형식·허용값 검사를 그대로 받음) |
| 빈 칸 | **지금처럼 오류** — 실수로 빠뜨린 값을 잡기 위해 N/A와 구분한다 |
| N/A를 받지 않는 컬럼 | `factory_code`, `EF_code`, 유형별 설비명(`NAME_FIELD`: EF1 `transformer_name`, EF2 `gis_name`, EF3 `tl_name`, EF4 `eqp_id`), `operation_start_time`(경과연수 계산), `voltage`(공통 필수 + EF2 누설전류 판정) → 행 오류 "N/A 불가(필수 컬럼)" |
| 계산 | 공식이 null 값을 **읽으면** 그 감점은 **0**(평가하지 않음), 파생값은 null(그 파생값을 쓰는 감점도 0). null을 읽지 않는 공식은 원래대로 — null 없는 행의 결과는 원본과 완전히 같다. **예외 — EF1 DGA 판정(2026-12-08)**: 가스 8종을 한 판정식으로 보므로, 빈 가스는 기준을 넘지 않은 것으로 보고 있는 가스로 판정한다(이전엔 하나만 비어도 감점 0이라 기준을 넘은 설비가 정상처럼 보였다). CO₂/CO 비는 둘 다 있고 CO > 0일 때만(CO 0은 이전엔 0으로 나눠 계산 실패), 8종 모두 비면 판정 없음(감점 0). TCG 합계는 6종 중 하나라도 비면 null 그대로이고, 그때는 TCG 보정 없이 가스 판정만 쓴다(2026-12-08). 구현: `backend/app/equipment_types/na.py`의 `evaluate()`를 네 유형의 `calculate()`가 공통으로 쓴다 |
| 저장 | 유형별 입력 테이블의 입력 컬럼 전부와 null이 될 수 있는 파생값(EF1 `dga_tcg`·`dga_diag`·`dielec_str_te_diag`·`acid_measure_desc`·`moisture_desc`·`furan_total`·`furan_total_per_year`·`furan_desc`·`oltc_diag`·`capa_times_load`, EF3 `load_percent`·`risk_mva`·`rep_cost`)이 null 허용. 감점(`_minus`)·계산 기준일 컬럼(`updated_at`/`measured_at`/`today`)·공통 테이블은 NOT NULL 그대로 |
| 화면 | 상세 화면·근거 툴팁·패널 부제에서 null은 "N/A"(단위·소수 서식 없이). 가이드 "종합점수 계산"에 "N/A 항목은 감점 0 — 점수가 실제보다 높게 보일 수 있음" 안내 |
| 임포트 결과 | `--check`/반영 결과에 "N/A n칸 → null로 저장, 해당 항목 감점 0: 컬럼 n건" 표시(JSON 로그 `na_values`) |
| 되돌리기 | 마이그레이션 downgrade는 null이 하나도 없을 때만 — 남아 있으면 테이블·컬럼을 알려주고 멈춘다 |

예전 동작(참고): 숫자·날짜·허용값 컬럼의 `N/A`는 행 오류로 파일 전체가 거부됐고, 허용값이 없는 EF1 판정 문자열 19개(부분방전진단·OLTC·열화상·소음·화재·설계속성 등)는 `"N/A"` 글자 그대로 저장돼 `'양호'`/`'정상'`이 아니라는 이유로 **감점이 붙었다**(예: 부분방전진단 N/A → -20). 이제는 null → 감점 0.

## 점수 지표 소수 첫째 자리 — Stage 13-0(2026-11-06, 마이그레이션 `e1a5c0d3f7b2`)

EF5(UPS) 원본이 소수 감점(사고영향성·열화상·외함)을 내면서, 점수 지표를 모든 설비유형에서 소수 첫째 자리로 저장·표시하기로 했다(사용자 결정 — (가) 방식).

| 항목 | 규칙 |
|---|---|
| 대상 | POF·COF·DOF 감점(`pof_minus` 등), POF·COF·DOF, 종합점수(`total_score`) — 계산 직후 `na.evaluate()`가 반올림(`app/equipment_types/rounding.py`의 `SCORE_FIELDS`) |
| 반올림 | 엑셀 ROUND처럼 5에서 올림(0에서 먼 쪽): -0.25 → **-0.3**, 69.19999 → 69.2. 파이썬 `round()`(짝수 쪽, -0.25 → -0.2)는 쓰지 않는다 |
| 원본 수식 | ~~원본 안의 정수 반올림(`round()`/`int()`)은 그대로~~ → 2026-11-19부터 감점을 정수로 만들던 반올림을 뺐다(아래 "감점 소수 계산") |
| 저장 | `score_snapshot`의 `pof_minus`·`pof`·`cof_minus`·`cof`·`dof_minus`·`dof` INTEGER → FLOAT(공통 테이블 변경 — 사용자 승인). 마이그레이션이 기존 `total_score`도 소수 첫째 자리로 맞춘다(차이 0.05 이내). 되돌리기는 소수 값이 없을 때만 |
| 판정 | 기준은 그대로(`> 60`, `>= 40` 등). 소수 점수는 그대로 비교한다 — 예: COF 60.3은 60 초과 |
| 화면 | 점검필요 순위(축 점수·감점 사유), 설비목록 카드·리스트, 선택된 설비 막대, 3D 그래프 정보, 원본 데이터 보기의 "○○ 감점" 칸을 소수 첫째 자리로(`formatScore()`, `na(…, { digits: 1 })`) |

## 감점 소수 계산 — Stage 20(2026-11-19, 마이그레이션 `f3b8d1e6a9c4`)

POF·COF·DOF가 소수 첫째 자리로 정해졌으므로, 감점도 **소수를 포함해 계산하고 결과만 소수 첫째 자리**로 둔다(사용자 결정 — 권장안). 원본 계산 툴이 감점을 정수로 만들던 곳은 원본과 소수만큼 다르다(의도적 차이).

| 항목 | 규칙 |
|---|---|
| 감점 항목 | 이름이 `_minus`로 끝나는 모든 계산 컬럼을 계산 직후 **float·소수 첫째 자리**로(`na.evaluate()`, `rounding.is_deduction`). 단계별 감점 `-12`도 `-12.0`, N/A로 평가하지 않은 감점도 `0.0` |
| 합산 | 항목마다 반올림한 뒤 합친다 — 화면의 항목 감점을 더하면 축 감점과 정확히 같다 |
| 운전년수 | `operation_year = round1(경과일수 / 365)`(엑셀식 반올림, 예전엔 파이썬 `round(…, 1)`) |
| 저장 | EF1~EF4 계산 결과 테이블(`transformer_`·`gis_`·`cable_`·`switchgear_score_detail`)의 감점 123개 컬럼 INTEGER → FLOAT. EF5~EF7·`score_snapshot`은 원래 FLOAT. 되돌리기는 소수 감점이 없을 때만 |
| 기존 점수 | 마이그레이션은 타입만 바꾼다 — `python -m app.db.recalculate --ef-code all`로 저장된 입력값·계산 기준일 그대로 다시 계산해야 새 규칙이 반영된다 |
| 판정 | 기준은 그대로. 개발 DB 복사본(305대)에서 판정이 바뀐 설비는 0대, 종합점수는 평균 약 -0.2점(-0.9 ~ +0.7) |

원본과 달라진 감점(정수 반올림 제거):

| 유형 | 감점 | 원본 | 지금 |
|---|---|---|---|
| 전 유형 | 경과연수 `age_minus` | `-floor(운전년수)` | `-운전년수` (12.7년 → -12.7) |
| EF1 변압기 | Furan 연평균 `furan_total_per_year` | 합계 ÷ 오늘까지의 운전년수 | 합계 ÷ **Furan 진단 시점 사용년수**(아래 절) |
| EF2 GIS | 차단기·절연 상태 `cb_stat_minus`·`insul_stat_minus` | `round(…)` | 소수 그대로 |
| EF3 케이블 | 고장률 `failure_rate_minus`, 용량 `risk_mva_minus` | `round(…)` | 소수 그대로 |
| EF4 수배전반 | 차단기 상태 `cb_stat_minus`, 피해규모 `scale_dam_chk_minus`(2026-12-16 삭제) | `round(…)`(.5는 짝수 쪽) | 소수 그대로 |
| EF5 UPS·EF6 VDP | 부품 고장확률 5종(`cb`·`cap`·`fan`·`igbt`·`board_stat_minus`), 전기실 온도 `elec_room_max_temp_minus` | `round(…)` | 소수 그대로 |
| 〃 | 부하율·모듈 순환전류·모듈 전압차·소음 감점 | `int(…)`(0 쪽 버림) | 소수 그대로 |

그대로 둔 것: EF5·EF6 차단기 교체 횟수 `int(운전년수/7.5)`(횟수), EF7 온도감소계수의 연차 번호 `int(운전년수)`(표 찾기, 소수 부분은 따로 보간), EF7 중간값 반올림(방전 인덱스 소수 셋째, 온도감소계수 소수 첫째 — 원본 공식). 원본 대조 테스트는 `backend/tests/reference_rules.py`가 원본 공식을 돌리되 위 공식만 바꾸고 같은 반올림을 적용해 비교한다.

이 규칙(과 EF2 결정)을 원본 양식에 반영한 참고용 수정본은 `ref_data_revised/`(원본 `ref_data/`는 그대로) — 시스템 계산기와 결과가 같다(`backend/tests/test_reference_revised.py`).

## 점수 갱신 실행 기록·데이터 작업 잠금 — Stage 21-1(2026-11-19, 마이그레이션 `a6c2e9f4d1b8`)

| 테이블 | 컬럼 | 설명 |
|---|---|---|
| `score_refresh_run` | `run_id`(PK), `started_at`, `finished_at`, `status`(running/success/partial/failed), `trigger`(schedule/cli/admin), `requested_by`, `as_of`(null = 저장된 기준일 재계산), `equipment_count`, `summary`(유형별 `[{ef_code, count, error}]` JSON) | 점수 갱신 1회 = 1행. 관리자 "점수 갱신" 카드·테이블 조회(`ALLOWED_TABLES`)에서 본다 |
| `data_job_lock` | `name`(PK, 지금은 `data` 하나), `holder`, `token`, `acquired_at`, `expires_at`(30분) | 점수 갱신·실제 반영 임포트·참고표 변경이 겹치지 않게. 비정상 종료로 남으면 만료 후 다음 작업이 지운다. 내부용이라 테이블 조회에는 없음 |

날짜의 뜻: 입력 테이블의 `measured_at`/`updated_at`(및 EF1 `diag_time` 등) = **진단 데이터 반영일**(임포트·행 편집 때만 바뀜, 화면 "최근 진단일"·"진단 데이터 반영"), 계산 결과 테이블(`*_score_detail`)의 `today` = **점수 기준일**(점수 갱신마다 바뀜, 화면 "점수 기준일"). `score_snapshot.computed_at`은 행을 처음 만든 시각이라 화면에서 쓰지 않는다. 날짜에 따라 바뀌는 감점은 POF뿐이다(운전년수 → 경과연수, EF2·EF4·EF5·EF6 와이블 고장확률, EF7 SOH·BMS). EF1 Furan 연평균은 2026-11-19부터 진단 시점 사용년수로 나눠 날짜와 무관하다(아래 "EF1 Furan 연평균").

## 점수 이력·입력 변경 이력 — Stage 21-3/21-4(2026-11-19, 마이그레이션 `c8e1f5a3b7d2`·`d4b9a2c6e8f1`)

설비는 `equipment_id`가 아니라 **(`ef_code`, `factory_code`, `equipment_name`)**으로 묶는다 — 교체 임포트는 설비를 지우고 새 id로 다시 만들어서, id로 묶으면 교체할 때마다 이력이 끊긴다. 이력 테이블에는 FK가 없다(설비가 지워져도 이력은 남음).

| 테이블 | 컬럼 | 설명 |
|---|---|---|
| `score_history` | `id`, `ef_code`, `factory_code`, `equipment_name`, `equipment_id`(기록 당시, 참고용), `as_of`(점수 기준일), `pof`, `cof`, `dof`, `total_score`, `status`(normal/review/replace), `recorded_at`(한국 시간) — 유니크(유형·사업장·이름·as_of) | 점수를 쓸 때마다(임포트·행 편집·점수 갱신·되돌리기) 그날 점수 1행, 같은 날 다시 계산하면 덮어씀(`ingest._record_history`). 마이그레이션이 그때 저장된 점수를 첫 이력으로 채운다. API `GET /api/equipment/{id}/history` |
| `data_change` | `change_id`, `created_at`(한국 시간), `actor`(admin/cli), `kind`(import·replace·row_edit·reference_import·reference_reset·undo), `ef_code`, `target_table`("" = 설비, 아니면 참고표 이름·`all`), `source`(파일 이름·붙여넣기·행 편집·"#N 되돌리기"), `row_count`, `unchanged_count`, `status`(applied/undone), `undone_at`, `undone_by`, `undo_of` | 반영 한 번 = 1행. 바뀐 행이 없으면 기록하지 않는다 |
| `data_change_row` | `id`, `change_id`(FK), `row_key`(설비 `사업장\|설비명`, 참고표 `표이름\|키값…`), `action`(insert/update/delete), `before`/`after`(JSON — 입력 컬럼, 설비 `before`는 `_as_of`(점수 기준일)·`_dates`(입력 테이블별 반영일 칸 `measured_at`/`updated_at` — 매일 점수 갱신으로 점수 기준일과 달라져서 따로 남김)·`_extras`(미등록 컬럼) 포함) | 되돌리기에 쓴다(`app/services/change_service.py`) |

**값이 같은 행은 반영하지 않는다(Stage 21-4)**: 추가·갱신 임포트에서 입력값(·미등록 컬럼)이 지금과 모두 같은 설비 행은 입력 테이블을 다시 쓰지 않아 **진단 데이터 반영일이 그대로**다(점수만 다시 계산 — 참고표가 바뀌었을 수 있어서). 참고표도 값이 같은 행은 건드리지 않는다. 미리보기에는 "변경 없음". 교체(`--replace`)는 예전처럼 전부 지우고 넣는다.

**되돌리기**: 추가된 설비·행은 지우고, 갱신·삭제된 것은 이전 값으로 — 설비는 입력을 되살리고 입력 테이블 반영일 칸을 `_dates` 값으로 돌린 뒤(진단 데이터 반영일 복원) 점수를 오늘 기준으로 다시 계산. 그 뒤 같은 설비·행(교체면 그 유형 전체)을 바꾼 변경이 살아 있으면 막는다(되돌리기 기록은 막지 않음). 되돌리기도 `kind=undo`로 기록되고 원래 변경은 `undone`, 되돌리기를 다시 되돌리지는 않는다.

## EF1 Furan 연평균 — 진단 시점 사용년수 (2026-11-19, 사용자 결정, 마이그레이션 `e7f3c1a9d5b2`)

```
furan_total          = 5H2F + 2FOL + 2FAL + 2ACF + 5M2F            (Furan 진단 결과)
furan_diag_year      = (Furan 진단일 − 가동년월) 일수 ÷ 365          (표시용 소수 첫째 자리, 새 계산 칸)
furan_total_per_year = furan_total ÷ (진단일 − 가동년월 일수 ÷ 365)  (반올림 전 사용년수로 나눔)
furan_desc           = 연평균 > 5 → 이상, 아니면 정상                (원본과 같음)
furan_minus          = 이상 → -24, 정상 → 0                          (원본과 같음)
```

- 왜: Furan 합계는 진단일까지 쌓인 양이라 그때까지의 사용년수로 나눠야 연평균의 뜻이 맞다. 원본은 **오늘까지의 운전년수**로 나눠 측정값이 그대로여도 해가 갈수록 판정이 좋아졌다(5개년 예측에서 -24가 풀려 POF 상승, 매일 점수 갱신에서도 어느 날 갑자기 정상) — 그리고 설치 후 18일 이내(운전년수 0.0)는 0으로 나눠 계산 오류였다. 이제 Furan은 계산 기준일과 무관하고 새 진단값을 넣을 때만 바뀐다.
- **평가 불가**: 진단일이 가동년월보다 늦지 않으면(같거나 이전) `furan_diag_year`·연평균·판정 null, 감점 0(N/A 규칙과 같음). 임포트는 거부하지 않고 경고("Furan진단일이 가동년월 이전이거나 같은 행 N건 — Furan 평가 안 함", 모듈 훅 `import_warnings` → 결과 `warnings`). Furan 진단일이 N/A여도 평가 안 함(감점 0).
- 목업: 원본 생성기는 Furan 진단일 2020-06-01 고정이라 가동년월(2015~2024)보다 빠른 행이 생겼다 → 시스템 목업은 가동년월 30일 뒤 ~ 오늘 사이. 기존 개발 DB의 EF1 목업은 진단일 2020-06-01이라 다시 만들기 전까지 상당수(복사본 125대 중 69대)가 평가 불가로 보인다 — `python -m app.db.seed --ef-code EF1 --rows <N> --reset`(EF1만 지우고 다시 만듦).
- 설치 초기(진단 시점 사용년수가 짧을 때) 연평균이 크게 나오는 성질은 원본 그대로 둔다(2026-11-19 결정).
- 원본 대조 수정본 `ref_data_revised/schema_eflms.py`에도 같은 공식(평가 불가 처리 포함).

## 진단 이력 — Stage 24-1(2026-12-07, 사용자 결정, 마이그레이션 `d2f6a8c4e0b3`)

진단일이 있는 입력 묶음을 진단일별로 쌓고, 점수는 **묶음마다 가장 최근 진단**으로 계산한다. 묶음은 유형 모듈의 `DIAGNOSIS_GROUPS`(규칙·코드 `backend/app/services/diagnosis_history.py`):

| 유형 | 묶음 | 진단일 | 묶이는 입력 | 이력 표의 감점 |
|---|---|---|---|---|
| EF1 | DGA(유중가스 분석) | `dga_diag_time` | `dga_h2`·`dga_c2h2`·`dga_c2h4`·`dga_c2h6`·`dga_ch4`·`dga_c3h8`·`dga_co`·`dga_co2` | `dga_minus` |
| EF1 | Furan 분석 | `furan_diag_time` | `furan_5H2F`·`furan_2FOL`·`furan_2FAL`·`furan_2ACF`·`furan_5M2F` | `furan_minus` |
| EF1 | 절연내력시험(2026-12-08) | `dielec_str_te_time` | `dielec_str_te_avg` | `dielec_str_te_minus` |
| EF1 | 산가도시험(2026-12-08) | `acid_measure_time` | `acid_measure_val` | `acid_measure_minus` |
| EF1 | 수분시험(2026-12-08) | `moisture_diag_time` | `moisture_rslt` | `moisture_minus` |
| EF2 | SF6 가스 분석 | `sf6_diag_time` | `sf6_so2`·`sf6_leak`·`sf6_h2o`·`sf6_purity` | `sf6_minus` |
| EF3 | 설비상태 진단(안전공사) | `recent_diag_date` | POF 진단값 전체(설비상태 `cable_condition`: 최대부하·온도·열화상·PD·시스순환전류·SVL·피뢰기 누설전류·접속함 외관·이동량과 그 측정값, Stage 27부터 GIS부하차단·부분방전 알람·이벤트 횟수). 회선별용량(제원)·가동년월은 설비 정보라 묶지 않음 | `pof` |

- 저장: 공통 표 `diagnosis_history`(`equipment_id` FK, `group_key`, `diag_date`, `values_json`, `recorded_at`, `UNIQUE(equipment_id, group_key, diag_date)`). 유형 입력 테이블(예: `gis_sf6_reading`)은 그대로 **현재값**(= 가장 최근 진단)이라 계산·화면·점수 갱신 코드는 바뀌지 않았다. 이 기능 전에 저장된 현재값은 표에 없으므로 "그 진단일의 이력 1건"으로 함께 보고 다음 반영 때 적는다(마이그레이션은 표만 만든다).
- 설비 파일 여러 줄: 묶음이 있는 유형은 같은 설비를 진단일만 다르게 여러 줄 넣을 수 있다(묶음이 없는 EF4~EF7은 지금처럼 중복 거부). 설비마다 한 행으로 모은다 — **진단이 아닌 항목은 진단일이 가장 최근인 줄**(줄의 진단일 = 그 줄 묶음 진단일 중 가장 늦은 날, 같으면 아래 줄), **묶음 값은 파일 + DB 이력 중 가장 최근 진단**. 같은 설비·묶음·진단일은 한 건(다시 넣으면 그 날짜 값을 바꿈). 옛 진단을 나중에 넣으면 이력에만 더해지고 점수는 그대로.
- 진단일 N/A(2026-12-08 변경 — 처음엔 여러 줄이면 행 오류): 여러 줄 중 어떤 줄의 묶음 진단일이 N/A면 **그 줄엔 그 진단이 없는 것**으로 보고 건너뛴다(해마다 모든 시험을 하지 않는 실제 데이터). 그 묶음의 현재값은 다른 줄·DB 이력의 가장 최근 진단. 진단일이 N/A인데 값이 적혀 있으면 이력에 넣지 않고 임포트 안내("진단일이 N/A라 이 줄의 값은 이력에 넣지 않음"). 한 줄뿐인 설비의 진단일 N/A는 지금처럼 그 줄 값을 현재값으로만 저장(이력 없음).
- 행 오류: 여러 줄인데 **진단일이 하나도 없는 줄**(어느 진단인지 모름 — 묶음이 하나인 EF2·EF3은 진단일 N/A 줄이 여기에 해당), 묶음 진단일 조합(N/A 자리 포함)이 같은 줄(다른 진단이 아니라 같은 설비 중복 — 지금처럼 거부), 같은 묶음·진단일인데 값이 다른 줄(묶음이 여럿인 EF1에서 DGA 진단일은 같고 Furan만 다른 경우 등).
- 빈 값 경고(2026-12-08): 점수에 쓰는 진단(진단일 있음)에 빈(N/A) 칸이 있으면 임포트 결과 경고에 묶음마다 한 줄(설비 10대까지 이름·진단일·빈 칸, 나머지 "외 N대"). 계산은 공통 N/A 규칙 그대로 — 그 칸을 읽는 판정은 감점 0, EF1 DGA는 있는 가스로 판정(아래 "값 없음(N/A) 처리"). 이전 진단 값으로 채우지 않는다(다른 날짜 값을 섞어 판정하지 않음).
- 같은 내용(현재값·이력·미등록 컬럼 모두 같음)이면 반영하지 않는다. 옛 진단 하나만 더해도 바뀐 것으로 본다.
- 교체(`--replace`)는 그 유형 설비와 함께 이력도 지우고 파일 내용으로 다시 쌓는다. 설비를 지우면 이력도 지운다(점수 이력·변경 이력은 남음).
- 변경 기록·되돌리기: 설비 행의 before/after에 `_history`(묶음별 진단일·값)가 들어가고, 되돌리면 이력도 그때 값으로 돌아간다(이 기능 전 기록은 이력을 건드리지 않음).
- 화면(2026-12-07 안 1): 설비 상세 "원본 데이터 전체 보기"에서 진단일 줄 옆 `이력 N건` 칩이나 묶음의 값 줄(예: 수분)을 누르면 **화면 가운데 팝업**으로 이력이 열린다(2026-12-08 — 처음엔 3열 아래 펼침이었다). 닫기는 ✕·Esc·바깥 클릭(닫으면 연 칩으로 포커스 복귀), 머리의 **묶음 탭**으로 같은 설비의 다른 묶음(변압기 DGA·Furan·절연내력·산가도·수분)으로 바로 넘어간다(이력이 없는 묶음은 탭에서 뺌), 휴대폰 폭은 전체 화면. 본문은 왼쪽 표(항목 × 진단일: 진단일이 열로 과거 → 최근, 마지막 행 감점, 점수 반영 열 표시, 행 이름을 누르면 그 항목 그래프 — EF3처럼 항목이 많아도 옆으로 넓어지지 않고, 진단이 많이 쌓이면 표 칸 안에서 가로 스크롤), 오른쪽 항목 탭 + 그래프(숫자 = 꺾은선 + 감점 기준선, 글자 = 진단별 상태 점, 감점 = 막대). 한 번에 한 묶음, 다른 설비를 고르거나 원본 데이터를 접으면 닫힘. 개발 DB 목업 이력: EF2 SF6(2021~2025, 열화 4대), EF1 DGA·절연내력·산가도·수분(2021~2025, 열화 5대)·Furan(2021~2025, 가동 1년 미만인 해는 뺌, 열화 3대) — EF1은 `backend/sample_data/ef1/sample_history.dat`. API `EquipmentDetail.diagnosis_history`(묶음별 `columns`(dtype 포함)·`entries`·`charts`).
- 그래프 탭·기준(`DIAGNOSIS_GROUPS`의 `charts`): EF2 수분(150·300 초과)·순도(95 이하, 수분 150 초과일 때만)·SO₂(1 이상)·누기(있음), EF1 DGA 판정 가스 8종(H₂·C₂H₂·C₂H₄·C₂H₆·CH₄·C₃H₈·CO·CO₂, 추적관리1·2·이상 단계 — 2026-12-08부터 그 설비 절연유의 기준 `limits_by`, 탭 설명에 TCG 보정. TCG 때문에 기준선 하나로 최종 감점이 정해지지 않아 기준선 테스트는 가스 판정(보정 전) `chart_score`로 확인)·Furan 5종(기준선 없음, 합계 ÷ 사용년수 판정)·절연내력 평균값(20 **미만** 부적합 — 기준 비교 `lt` 추가)·산가도(0.2 이상 요주의, 0.4 이상 부적합)·수분(40 이상 요주의, 50 초과 이상), EF3 진단결과 4종(요주의·이상)·접속함 외관(이상)·케이블이동량(1·3·5 초과)·최고온도·상간온도차(고장률 식에 연속으로 들어가 기준선 없음). 순도 97 이하는 수분 150 초과면 이미 −10이라 점수를 바꾸지 않아 기준선에서 뺐다. 기준선 바로 위·아래와 감점 값을 실제 계산기에 넣어 감점이 달라지는지 `tests/test_diagnosis_history.py`가 확인한다. 임포트 결과·관리자 미리보기에 "진단 이력" 안내(여러 줄 설비, 이력에만 더해지는 옛 진단).

### 빈 진단 항목 — Stage 30(2026-12-10, 사용자 결정)

실데이터는 항목별 진단일이 따로 있어, 어떤 진단일에 일부 항목 값이 없을 수 있다.

- 입력: 진단 묶음 **값 칸**의 빈 칸은 N/A와 같이 받는다(행 오류 아님) — "그 진단일엔 그 항목 진단 없음"으로 이력에 null. 진단일·설비명 등 필수 칸의 빈 칸은 지금처럼 오류. 진단일은 있는데 그 묶음 값이 모두 빈 줄은 진단이 없는 것으로 보고 이력에 넣지 않는다. 설비 파일·진단 이력 전용 파일 공통.
- 계산: 묶음의 가장 최근 진단을 쓰되, 그날 값이 없는 항목은 **그 항목 값이 있는 가장 최근 진단**의 값으로 채운다(`diagnosis_history.resolve`). 어느 진단에도 값이 없는 항목만 공통 N/A 규칙(감점 0) + 임포트 경고 "…빈 값 N대(이전 진단에도 값 없음)". 채운 항목은 임포트 안내(history_notes) "최근 진단에 없는 항목은 이전 진단 값으로 계산(항목 날짜)".
- EF1 Furan은 예외(`"fallback": "group"`) — 연평균이 합계 ÷ 진단 시점 사용년수라 성분마다 다른 날짜 값을 섞지 않고, 다섯 성분이 다 있는 가장 최근 진단 전체(진단일 포함)를 쓴다(없으면 가장 최근 진단 그대로).
- 저장: 유형 입력 테이블에는 채운 값이 들어가 점수 갱신·5개년 예측·상세가 같은 값으로 계산한다. 이력에는 원래 값(빈 항목 null). 관리자 내려받기·행 편집은 이력의 원래 값(빈 항목 N/A)을 보여 줘서, 다시 넣어도 이전 값이 그날 측정값으로 바뀌지 않는다(`raw_current`).
- 화면: 이력 표의 빈 칸은 "—", 항목 그래프는 그 항목 값이 있는 진단일만 그리고 앞뒤 점을 잇는다(감점 탭은 모든 진단일). 이력 표의 날짜별 감점은 그날까지의 이력으로 같은 규칙을 적용해 계산한다. 원본 데이터 보기에서 이전 진단에서 채운 값 옆에 "(YYYY-MM-DD 값)"(API 묶음 `carried`).
- 이 규칙 전에 넣은 데이터: 최근 진단에 N/A 항목이 있던 설비는 그 진단 줄을 다시 넣으면(같은 값이라도 묶음 파일 재반영) 새 규칙으로 채워진다. 개발 DB는 빈 항목이 있는 이력이 없어 점수 변화 없음(2026-12-10 확인).

### 진단 이력 전용 파일 — Stage 24-2(2026-12-08, 사용자 결정)

설비 파일 여러 줄 방식은 진단이 아닌 칸까지 줄마다 채워야 해서, **진단 묶음 하나의 값만** 담은 파일을 따로 받는다(설비 파일 방식도 그대로 쓴다). 코드 `backend/app/services/history_file_service.py`, 마이그레이션 없음(같은 `diagnosis_history` 표).

- 형식: 묶음마다 파일 하나. 헤더 = `factory_code` · 설비명 컬럼(유형 `NAME_FIELD` — EF1 `transformer_name`, EF2 `gis_name` 등) · 묶음 진단일 · 묶음 값(위 표 "묶이는 입력"). **컬럼 이름은 설비 파일과 같다**(설비 파일에서 열만 잘라 붙여도 됨). 읽기 규칙(탭 구분·UTF-8/CP949·따옴표·날짜 4가지 표기·한글 항목명 행 건너뛰기)은 설비 파일과 같다. 예(EF1 DGA):
  `factory_code	transformer_name	dga_diag_time	dga_h2	dga_c2h2	dga_c2h4	dga_c2h6	dga_ch4	dga_c3h8	dga_co	dga_co2`
- 넣기: 같은 설비·진단일이 이미 있으면 그 값을 바꾸고(갱신), 없으면 더한다(추가). **지우기·교체는 없다**(잘못 넣은 진단일 지우기는 다음 후보).
- 행 오류: **등록되지 않은 설비**(이력 파일로는 설비를 만들지 않는다 — 진단이 아닌 입력이 없다), 설비·진단일 N/A·빈 칸, 파일 안 같은 설비·같은 진단일 두 줄, 형식·허용값 오류. 묶음 값 칸이 하나라도 없으면 파일 오류. 오류가 한 행이라도 있으면 전체 미반영.
- 값 칸은 N/A 가능(그 칸을 읽는 판정은 감점 0) — 점수에 쓰게 되는 진단에 빈 칸이 있으면 위 "빈 값 경고"(그 묶음만).
- 점수: 합친 이력(DB + 파일)에서 그 묶음의 **가장 최근 진단이 바뀐 설비만** 입력 테이블 현재값을 바꾸고 점수를 오늘 기준으로 다시 계산한다. 이때도 그 묶음 값이 없는 입력 테이블(예: DGA를 넣을 때 부하·정기점검)의 진단 데이터 반영일은 그대로 둔다. 옛 진단만 더해지면 이력에만 들어가고 점수·반영일은 그대로.
- 바뀐 것이 없는 줄은 "변경 없음"(반영 안 함). 미리보기 줄 구분은 추가·갱신·변경 없음 + `최근`(이 줄이 그 설비의 최근 진단이 됨 = 점수에 씀).
- 변경 이력: kind `history_import`("진단 이력 넣기", 대상은 설비 데이터와 같음) — 설비별 전후 입력값·`_history`라 설비 데이터 되돌리기와 같은 방법으로 되돌린다(같은 설비를 그 뒤 바꾼 변경이 있으면 막힘).
- 내려받기: 넣는 파일과 같은 형식(1행 한글 항목명, 2행 영문 헤더, UTF-8 BOM) — 모든 설비의 그 묶음 모든 진단일(사업장·설비명 순, 진단일 오래된 순, 이 기능 전 현재값도 1건). 그대로 다시 넣으면 바뀌는 것이 없다.
- 쓰는 곳: 명령줄 `python -m app.db.import_history --ef-code EF1 --group dga --file <파일> [--check]` / `python -m app.db.export_history --ef-code EF1 --group dga --out <파일>`, 관리자 "데이터 입력" 탭 대상 "진단 이력 · 묶음"(붙여넣기 추가·갱신만, 행 편집 없음 — 고칠 때는 내려받아 고친 뒤 다시 붙여넣기) + 내려받기 표 "진단 이력" 열. API는 기존 `template`·`import`·`export`에 `history=<묶음 key>`.
- 묶음 key: EF1 `dga`·`furan`·`dielectric`·`acid`·`moisture`, EF2 `sf6`, EF3 `condition`.
- 샘플: `backend/sample_data/ef1/sample_history_<묶음>.dat`(짝 = `sample_history.dat`), `ef2/sample_history_sf6.dat`·`ef3/sample_history_condition.dat`(짝 = `sample_valid.dat`) — 짝 설비 파일을 빈 DB에 넣고 묶음별로 내려받아 만들었다(`tests/test_history_file.py`가 짝 DB에 다시 넣으면 변경 없음을 확인). 설비 파일을 다시 만들면 이 파일도 다시 만든다. 개발 DB 목업 이력(짝 = 개발 PC DB 설비, 2026-12-09): `ef2/mock_history_sf6_2021_2025.dat`(2021~2025)·`ef3/mock_history_condition_2022_2025.dat`(2022~2025 옛 진단만) — 넣는 방법은 README "6) (선택) 진단 이력 목업 넣기".

## 한글 항목명 행 (Stage 22-9, 2026-11-24)

관리자 데이터 입력의 설비유형별 내려받기(.dat)는 **1행에 한글 항목명**(각 컬럼 정의의 `label`, 없으면 영문명), **2행에 영문 헤더**, 3행부터 데이터를 쓴다(설비 데이터·참고표 모두). 임포트는 둘째 줄이 첫 줄보다 영문 컬럼명과 더 많이 맞으면 첫 줄을 한글 항목명 행으로 보고 건너뛰므로, 내려받은 파일을 그대로 다시 넣을 수 있다. 영문 헤더만 있는 사내 입력파일은 예전과 같다. 컬럼 매칭은 여전히 영문명으로만 한다. 오류 줄 번호는 실제 파일 줄 번호다.

## 미확정/자동 캡처 컬럼

사내 입력파일에 위 목록에 없는 헤더가 오면 `equipment_extra_attribute`(equipment_id, column_name, value, inferred_type, source_file, imported_at)에 자동 보관된다 — 정식 컬럼으로 승격하려면 이 문서와 위 테이블 정의를 함께 갱신하는 마이그레이션이 필요하다.

## 5개년 POF 예측 요약 — Stage 26-2(2026-12-08, 시안 수정안 A)

대시보드 점검필요 카드 안 "5개년 POF(설비상태) 예측 분포" 펼침이 쓰는 API `GET /api/equipment/projection-summary`(대시보드와 같은 권한, DB에 쓰지 않음). 계산은 설비 상세의 5개년 예측(`equipment_service._projection` — 저장된 입력으로 기준일만 1년씩 늦춰 재계산, 진단값은 그대로라고 가정)과 같다.

- 응답: `base_date`(가장 늦은 점수 기준일 — 연도 표기 기준), `years`(5), `items[]` — 설비마다 `statuses`·`pof`(0년차 = 저장된 점수 ~ 5년차), `first_change`(처음 판정이 바뀌는 해, 없으면 null), `change_labels`(그 해 값이 바뀐 POF 감점 항목), `trend`(worse/better/mixed/same).
- 속도: 305대 약 1.6초라 결과를 프로세스마다 한 벌 저장해 두고, DB·오늘 날짜·점수 이력 마지막 기록 시각·설비 수·마지막 변경 이력 번호가 같으면 다시 쓴다(점수가 다시 계산되면 기록 시각이 바뀐다).
- 화면: 처음 펼칠 때 받는다. 메인 화면 사업장·설비유형 필터(설비 번호)로 거르므로 KPI와 숫자가 같다. 왼쪽 연도별 세로 누적 기둥(아래부터 즉시교체·교체검토·정상) + 같은 연도 열의 설비유형별/사업장별 표(보이는 설비에 유형·사업장이 2개 이상일 때만, 둘 다면 탭, 숫자 기준은 기둥에서 고른 상태 — 기본 즉시교체), 오른쪽 설비 목록(고른 칸·묶음, 아무것도 안 고르면 변화 예상 설비). 펼침 버튼·상자 모양은 설비 상세 "원본 데이터 전체 보기"와 같다.
