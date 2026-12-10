<script setup lang="ts">
// EF1(변압기) 상세 본문 — Stage 8-5에 EquipmentDetailPanel.vue에서 그대로 옮겼다(내용 무변경).
// 패널의 "원본 데이터 전체 보기" 펼침 영역(요약 4줄은 2026-10-29 패널에서 뺐다 — 그 자리는 POF·COF·DOF 막대).
// 스타일은 부모 패널이 :deep()으로 입힌다(raw-* 클래스).
import type { Ef1TypeDetail } from "../../types/equipment";
import DiagnosisChip from "./DiagnosisChip.vue";
import DiagnosisField from "./DiagnosisField.vue";
import { na } from "../../utils/formatValue";

defineProps<{ typeDetail: Ef1TypeDetail }>();
</script>

<template>
        <div class="raw-group">
          <div class="raw-title">POF(설비상태) 구성</div>
          <div class="raw-subgrid">
            <div class="raw-subgroup">
              <div class="raw-subtitle">경과연수</div>
              <div class="raw-fields">
                <div class="raw-field"><span>가동연수</span><b>{{ na(typeDetail.score_detail.operation_year, { unit: "년" }) }}</b></div>
                <div class="raw-field"><span>경과연수 감점</span><b class="neg">{{ na(typeDetail.score_detail.age_minus, { digits: 1 }) }}</b></div>
              </div>
            </div>

            <div class="raw-subgroup">
              <div class="raw-subtitle">DGA (유중가스)</div>
              <div class="raw-fields">
                <div class="raw-field"><span>진단일<DiagnosisChip group="dga" /></span><b>{{ na(typeDetail.dga.diag_time) }}</b></div>
                <!-- 절연유별 가스 기준(2026-12-08) — 비면 광유 기준 -->
                <div class="raw-field"><span>절연유(판정 기준)</span><b>{{ typeDetail.spec.oil_type ?? "N/A(광유 기준)" }}</b></div>
                <DiagnosisField field="dga_h2" label="H2">{{ na(typeDetail.dga.dga_h2) }}</DiagnosisField>
                <DiagnosisField field="dga_c2h2" label="C2H2">{{ na(typeDetail.dga.dga_c2h2) }}</DiagnosisField>
                <DiagnosisField field="dga_c2h4" label="C2H4">{{ na(typeDetail.dga.dga_c2h4) }}</DiagnosisField>
                <DiagnosisField field="dga_c2h6" label="C2H6">{{ na(typeDetail.dga.dga_c2h6) }}</DiagnosisField>
                <DiagnosisField field="dga_ch4" label="CH4">{{ na(typeDetail.dga.dga_ch4) }}</DiagnosisField>
                <DiagnosisField field="dga_c3h8" label="C3H8">{{ na(typeDetail.dga.dga_c3h8) }}</DiagnosisField>
                <DiagnosisField field="dga_co" label="CO">{{ na(typeDetail.dga.dga_co) }}</DiagnosisField>
                <DiagnosisField field="dga_co2" label="CO2">{{ na(typeDetail.dga.dga_co2) }}</DiagnosisField>
                <div class="raw-field"><span>TCG</span><b>{{ na(typeDetail.score_detail.dga_tcg) }}</b></div>
                <div class="raw-field"><span>판정</span><b>{{ na(typeDetail.score_detail.dga_diag) }}</b></div>
                <div class="raw-field"><span>감점</span><b class="neg">{{ na(typeDetail.score_detail.dga_minus, { digits: 1 }) }}</b></div>
              </div>
            </div>

            <div class="raw-subgroup">
              <div class="raw-subtitle">Furan</div>
              <div class="raw-fields">
                <div class="raw-field"><span>진단일<DiagnosisChip group="furan" /></span><b>{{ na(typeDetail.furan.diag_time) }}</b></div>
                <DiagnosisField field="furan_5H2F" label="5H2F">{{ na(typeDetail.furan.furan_5h2f) }}</DiagnosisField>
                <DiagnosisField field="furan_2FOL" label="2FOL">{{ na(typeDetail.furan.furan_2fol) }}</DiagnosisField>
                <DiagnosisField field="furan_2FAL" label="2FAL">{{ na(typeDetail.furan.furan_2fal) }}</DiagnosisField>
                <DiagnosisField field="furan_2ACF" label="2ACF">{{ na(typeDetail.furan.furan_2acf) }}</DiagnosisField>
                <DiagnosisField field="furan_5M2F" label="5M2F">{{ na(typeDetail.furan.furan_5m2f) }}</DiagnosisField>
                <div class="raw-field"><span>합계</span><b>{{ na(typeDetail.score_detail.furan_total) }}</b></div>
                <div class="raw-field"><span>진단 시점 사용년수</span><b>{{ na(typeDetail.score_detail.furan_diag_year, { digits: 1, unit: "년" }) }}</b></div>
                <div class="raw-field"><span>연간환산</span><b>{{ na(typeDetail.score_detail.furan_total_per_year, { digits: 2 }) }}</b></div>
                <div class="raw-field"><span>판정</span><b>{{ na(typeDetail.score_detail.furan_desc) }}</b></div>
                <div class="raw-field"><span>감점</span><b class="neg">{{ na(typeDetail.score_detail.furan_minus, { digits: 1 }) }}</b></div>
              </div>
            </div>

            <div class="raw-subgroup">
              <div class="raw-subtitle">절연내력시험</div>
              <div class="raw-fields">
                <div class="raw-field"><span>진단일<DiagnosisChip group="dielectric" /></span><b>{{ na(typeDetail.dielectric.diag_time) }}</b></div>
                <DiagnosisField field="dielec_str_te_avg" label="평균값">{{ na(typeDetail.dielectric.dielec_str_te_avg, { digits: 1, unit: "kV" }) }}</DiagnosisField>
                <div class="raw-field"><span>판정</span><b>{{ na(typeDetail.score_detail.dielec_str_te_diag) }}</b></div>
                <div class="raw-field"><span>감점</span><b class="neg">{{ na(typeDetail.score_detail.dielec_str_te_minus, { digits: 1 }) }}</b></div>
              </div>
            </div>

            <div class="raw-subgroup">
              <div class="raw-subtitle">유중시험</div>
              <div class="raw-fields">
                <div class="raw-field"><span>절연유</span><b>{{ na(typeDetail.spec.oil_type) }}</b></div>
                <div class="raw-field"><span>산가도 진단일<DiagnosisChip group="acid" /></span><b>{{ na(typeDetail.oil.acid_measure_time) }}</b></div>
                <DiagnosisField field="acid_measure_val" label="산가도">{{ na(typeDetail.oil.acid_measure_val) }}</DiagnosisField>
                <div class="raw-field"><span>산가도 판정</span><b>{{ na(typeDetail.score_detail.acid_measure_desc) }}</b></div>
                <div class="raw-field"><span>산가도 감점</span><b class="neg">{{ na(typeDetail.score_detail.acid_measure_minus, { digits: 1 }) }}</b></div>
                <div class="raw-field"><span>수분 진단일<DiagnosisChip group="moisture" /></span><b>{{ na(typeDetail.oil.moisture_diag_time) }}</b></div>
                <DiagnosisField field="moisture_rslt" label="수분">{{ na(typeDetail.oil.moisture_rslt) }}</DiagnosisField>
                <div class="raw-field"><span>수분 판정</span><b>{{ na(typeDetail.score_detail.moisture_desc) }}</b></div>
                <div class="raw-field"><span>수분 감점</span><b class="neg">{{ na(typeDetail.score_detail.moisture_minus, { digits: 1 }) }}</b></div>
              </div>
            </div>

            <div class="raw-subgroup">
              <div class="raw-subtitle">부하상태</div>
              <div class="raw-fields">
                <div class="raw-field"><span>측정일</span><b>{{ na(typeDetail.load.measured_at) }}</b></div>
                <div class="raw-field"><span>부하율</span><b>{{ na(typeDetail.load.load_percent, { unit: "%" }) }}</b></div>
                <div class="raw-field"><span>권선최고온도</span><b>{{ na(typeDetail.load.coil_max_temp, { unit: "℃" }) }}</b></div>
                <div class="raw-field"><span>부하 감점</span><b class="neg">{{ na(typeDetail.score_detail.load_minus, { digits: 1 }) }}</b></div>
                <div class="raw-field"><span>온도 감점</span><b class="neg">{{ na(typeDetail.score_detail.temp_minus, { digits: 1 }) }}</b></div>
              </div>
            </div>

            <div class="raw-subgroup">
              <div class="raw-subtitle">점검진단</div>
              <div class="raw-fields">
                <div class="raw-field"><span>측정일</span><b>{{ na(typeDetail.inspection.measured_at) }}</b></div>
                <div class="raw-field"><span>부분방전</span><b>{{ na(typeDetail.inspection.part_discharge_diag) }}</b></div>
                <div class="raw-field"><span>부분방전 감점</span><b class="neg">{{ na(typeDetail.score_detail.part_discharge_minus, { digits: 1 }) }}</b></div>
                <div class="raw-field"><span>96T진단</span><b>{{ na(typeDetail.inspection.oltc_96t_diag) }}</b></div>
                <div class="raw-field"><span>96T 감점</span><b class="neg">{{ na(typeDetail.score_detail.oltc_96t_minus, { digits: 1 }) }}</b></div>
                <div class="raw-field"><span>탭절환횟수</span><b>{{ na(typeDetail.inspection.oltc_rslt) }}</b></div>
                <div class="raw-field"><span>탭절환타입</span><b>{{ na(typeDetail.inspection.oltc_type) }}</b></div>
                <div class="raw-field"><span>OLTC진단</span><b>{{ na(typeDetail.score_detail.oltc_diag) }}</b></div>
                <div class="raw-field"><span>OLTC 감점</span><b class="neg">{{ na(typeDetail.score_detail.oltc_minus, { digits: 1 }) }}</b></div>
                <div class="raw-field"><span>열화상</span><b>{{ na(typeDetail.inspection.thermal_img_temp) }}</b></div>
                <div class="raw-field"><span>열화상 감점</span><b class="neg">{{ na(typeDetail.score_detail.thermal_img_minus, { digits: 1 }) }}</b></div>
                <div class="raw-field"><span>이상소음</span><b>{{ na(typeDetail.inspection.noise_diag) }}</b></div>
                <div class="raw-field"><span>소음 감점</span><b class="neg">{{ na(typeDetail.score_detail.noise_minus, { digits: 1 }) }}</b></div>
              </div>
            </div>
          </div>
        </div>

        <div class="raw-group">
          <div class="raw-title">COF(고장영향성) 구성</div>
          <div class="raw-fields">
            <div class="raw-field"><span>1차전압</span><b>{{ na(typeDetail.score_detail.first_voltage, { locale: true }) }}</b></div>
            <div class="raw-field"><span>1차전압 감점</span><b class="neg">{{ na(typeDetail.score_detail.first_voltage_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>용량×부하율</span><b>{{ na(typeDetail.score_detail.capa_times_load, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>생산성 감점</span><b class="neg">{{ na(typeDetail.score_detail.productivity_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>화재취약성</span><b>{{ na(typeDetail.design.fire_vul_type) }}</b></div>
            <div class="raw-field"><span>화재취약성 감점</span><b class="neg">{{ na(typeDetail.score_detail.fire_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>화재확산장소</span><b>{{ na(typeDetail.design.fire_spread_loc) }}</b></div>
            <div class="raw-field"><span>화재확산 감점</span><b class="neg">{{ na(typeDetail.score_detail.fire_spread_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>비상대응시간 등급</span><b>{{ na(typeDetail.design.emerge_response_1s) }}</b></div>
            <div class="raw-field"><span>비상대응 감점</span><b class="neg">{{ na(typeDetail.score_detail.emerge_response_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>교체비용 등급</span><b>{{ na(typeDetail.design.rep_cost) }}</b></div>
            <div class="raw-field"><span>교체비용 감점</span><b class="neg">{{ na(typeDetail.score_detail.rep_cost_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>교체시간 등급</span><b>{{ na(typeDetail.design.rep_time) }}</b></div>
            <div class="raw-field"><span>교체기간 감점</span><b class="neg">{{ na(typeDetail.score_detail.rep_time_minus, { digits: 1 }) }}</b></div>
          </div>
        </div>

        <div class="raw-group">
          <div class="raw-title">DOF(고장예방력) 구성</div>
          <div class="raw-fields">
            <div class="raw-field"><span>예비화</span><b>{{ na(typeDetail.design.redundancy) }}</b></div>
            <div class="raw-field"><span>예비화 감점</span><b class="neg">{{ na(typeDetail.score_detail.redundancy_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>계통자동전환</span><b>{{ na(typeDetail.design.ato) }}</b></div>
            <div class="raw-field"><span>자동전환 감점</span><b class="neg">{{ na(typeDetail.score_detail.ato_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>온라인 유중가스</span><b>{{ na(typeDetail.design.online_og_chk) }}</b></div>
            <div class="raw-field"><span>유중가스 감점</span><b class="neg">{{ na(typeDetail.score_detail.online_og_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>안전공사 정밀점검</span><b>{{ na(typeDetail.design.offline_safety_chk) }}</b></div>
            <div class="raw-field"><span>정밀점검 감점</span><b class="neg">{{ na(typeDetail.score_detail.offline_safety_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>보호요소수</span><b>{{ na(typeDetail.design.sec_num) }}</b></div>
            <div class="raw-field"><span>보호요소 감점</span><b class="neg">{{ na(typeDetail.score_detail.sec_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>알람요소수</span><b>{{ na(typeDetail.design.alarm_num) }}</b></div>
            <div class="raw-field"><span>알람요소 감점</span><b class="neg">{{ na(typeDetail.score_detail.alarm_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>절연1단계상승</span><b>{{ na(typeDetail.design.insul_1st_lvup) }}</b></div>
            <div class="raw-field"><span>권선 감점</span><b class="neg">{{ na(typeDetail.score_detail.winding_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>고밀도절연지 종류</span><b>{{ na(typeDetail.design.high_insul_adt) }}</b></div>
            <div class="raw-field"><span>수명향상 감점</span><b class="neg">{{ na(typeDetail.score_detail.prod_life_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>이중절연</span><b>{{ na(typeDetail.design.double_insul) }}</b></div>
            <div class="raw-field"><span>접속부 감점</span><b class="neg">{{ na(typeDetail.score_detail.connect_part_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>온도상승한도</span><b>{{ na(typeDetail.design.install_55k) }}</b></div>
            <div class="raw-field"><span>온도한도 감점</span><b class="neg">{{ na(typeDetail.score_detail.temp_inc_limit_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>SFRA시험</span><b>{{ na(typeDetail.design.sfra_test) }}</b></div>
            <div class="raw-field"><span>SFRA 감점</span><b class="neg">{{ na(typeDetail.score_detail.test_reliability_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>부싱</span><b>{{ na(typeDetail.design.rip_install) }}</b></div>
            <div class="raw-field"><span>부싱 감점</span><b class="neg">{{ na(typeDetail.score_detail.bushing_minus, { digits: 1 }) }}</b></div>
            <div class="raw-field"><span>OLTC(진공식)</span><b>{{ na(typeDetail.design.vacuum_set) }}</b></div>
            <div class="raw-field"><span>OLTC 감점</span><b class="neg">{{ na(typeDetail.score_detail.oltc2_minus, { digits: 1 }) }}</b></div>
          </div>
        </div>
</template>
