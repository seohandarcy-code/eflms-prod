<script setup lang="ts">
// EF4(수배전반) 상세 본문 (Stage 10-4). Ef1~Ef3DetailBody.vue와 같은 틀:
// 패널의 "원본 데이터 전체 보기" 펼침 영역(요약 4줄은 2026-10-29 패널에서 뺐다 — 그 자리는 POF·COF·DOF 막대).
// 다른 유형처럼 POF·COF·DOF 구성 세 묶음만 두고, 축마다 원본 계산 툴의 소계(PoF 내구성·열적·물리적 /
// CoF 계통·비용·기간 / DoF 계통·비용·복구시간)로 나눠 보여준다. 설치위치는 POF 구성의 첫 소그룹(2026-10-29).
// 스타일은 부모 패널이 :deep()으로 입힌다.
// Stage 32(2026-12-16 개정): 부품열화 4칸 + 종합, 부하율 %, 장기미조작, 판넬구분 → 등급·설비교체기간(개월),
// 공급신뢰도 A/B/C(N+N/N+1/미적용), 부품단종여부구분 + 등급, 스펙강화 FAN·조명등 따로.
import type { Ef4TypeDetail } from "../../types/equipment";
import { na } from "../../utils/formatValue";
import { reliabilityLabel } from "../../utils/scoreBreakdown";

defineProps<{ typeDetail: Ef4TypeDetail }>();
</script>

<template>
  <div class="raw-group">
    <div class="raw-title">POF(설비상태) 구성</div>
    <div class="raw-subgrid">
      <div class="raw-subgroup">
        <div class="raw-subtitle">설치위치</div>
        <div class="raw-fields">
          <div class="raw-field"><span>eqp_id_명</span><b>{{ na(typeDetail.spec.eqp_id_name) }}</b></div>
          <div class="raw-field"><span>eqp-설치건물</span><b>{{ na(typeDetail.spec.eqp_building) }}</b></div>
          <div class="raw-field"><span>층</span><b>{{ na(typeDetail.spec.eqp_floor) }}</b></div>
          <div class="raw-field"><span>설비식별</span><b>{{ na(typeDetail.spec.eqp_disting) }}</b></div>
        </div>
      </div>

      <div class="raw-subgroup">
        <div class="raw-subtitle">내구성 (합계 {{ na(typeDetail.score_detail.durability_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>사용년수</span><b>{{ na(typeDetail.score_detail.operation_year, { unit: "년" }) }}</b></div>
          <div class="raw-field"><span>경과년수 감점</span><b class="neg">{{ na(typeDetail.score_detail.age_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>차단기상태점수</span><b>{{ na(typeDetail.score_detail.cb_stat, { digits: 4 }) }}</b></div>
          <div class="raw-field"><span>차단기고장확률 감점</span><b class="neg">{{ na(typeDetail.score_detail.cb_stat_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>

      <div class="raw-subgroup">
        <div class="raw-subtitle">열적 (합계 {{ na(typeDetail.score_detail.thermal_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>점검결과 반영일</span><b>{{ na(typeDetail.condition.measured_at) }}</b></div>
          <div class="raw-field"><span>BUSBAR/고압케이블열화</span><b>{{ na(typeDetail.condition.part_thermal_chk) }}</b></div>
          <div class="raw-field"><span>CT/PT(GPT)열화</span><b>{{ na(typeDetail.condition.part_thermal_chk2) }}</b></div>
          <div class="raw-field"><span>S.A열화</span><b>{{ na(typeDetail.condition.part_thermal_chk3) }}</b></div>
          <div class="raw-field"><span>제어회로열화</span><b>{{ na(typeDetail.condition.part_thermal_chk4) }}</b></div>
          <div class="raw-field"><span>각종부품열화 종합</span><b>{{ na(typeDetail.score_detail.part_thermal_chk_total) }}</b></div>
          <div class="raw-field"><span>각종부품열화여부 감점</span><b class="neg">{{ na(typeDetail.score_detail.part_thermal_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>전기실평균온도</span><b>{{ na(typeDetail.condition.elec_room_avg_temp, { unit: "℃" }) }}</b></div>
          <div class="raw-field"><span>전기실온도 감점</span><b class="neg">{{ na(typeDetail.score_detail.elec_room_avg_temp_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>각상별온도편차</span><b>{{ na(typeDetail.condition.temp_diff_chk, { unit: "℃" }) }}</b></div>
          <div class="raw-field"><span>각상별온도편차 감점</span><b class="neg">{{ na(typeDetail.score_detail.temp_diff_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>차단기CLIP최고온도</span><b>{{ na(typeDetail.condition.max_temp_chk, { unit: "℃" }) }}</b></div>
          <div class="raw-field"><span>차단기CLIP최고온도 감점</span><b class="neg">{{ na(typeDetail.score_detail.max_temp_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>부하율</span><b>{{ na(typeDetail.condition.load_chk, { unit: "%" }) }}</b></div>
          <div class="raw-field"><span>부하율 감점</span><b class="neg">{{ na(typeDetail.score_detail.load_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>

      <div class="raw-subgroup">
        <div class="raw-subtitle">물리적 (합계 {{ na(typeDetail.score_detail.phy_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>외함정상상태확인</span><b>{{ na(typeDetail.condition.ex_box_chk) }}</b></div>
          <div class="raw-field"><span>외함정상상태확인 감점</span><b class="neg">{{ na(typeDetail.score_detail.ex_box_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>차단기소음</span><b>{{ na(typeDetail.condition.noise_chk) }}</b></div>
          <div class="raw-field"><span>차단기소음 감점</span><b class="neg">{{ na(typeDetail.score_detail.noise_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>모선부(접촉부)BOLT풀림</span><b>{{ na(typeDetail.condition.bolt_chk) }}</b></div>
          <div class="raw-field"><span>BOLT풀림 감점</span><b class="neg">{{ na(typeDetail.score_detail.bolt_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>차단기장기미조작(3년이내)</span><b>{{ na(typeDetail.condition.cb_ctrl_chk) }}</b></div>
          <div class="raw-field"><span>차단기장기미조작 감점</span><b class="neg">{{ na(typeDetail.score_detail.cb_ctrl_chk_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>
    </div>
  </div>

  <div class="raw-group">
    <div class="raw-title">COF(고장영향성) 구성</div>
    <div class="raw-subgrid">
      <div class="raw-subgroup">
        <div class="raw-subtitle">계통 (합계 {{ na(typeDetail.score_detail.cof_sys_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>설치건물</span><b>{{ na(typeDetail.spec.install_building) }}</b></div>
          <div class="raw-field"><span>설치건물 감점</span><b class="neg">{{ na(typeDetail.score_detail.install_building_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>공급계통</span><b>{{ na(typeDetail.consequence.sup_sys_chk) }}</b></div>
          <div class="raw-field"><span>공급계통 감점</span><b class="neg">{{ na(typeDetail.score_detail.sup_sys_chk_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>

      <div class="raw-subgroup">
        <div class="raw-subtitle">비용 (합계 {{ na(typeDetail.score_detail.cof_cost_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>생산/비생산</span><b>{{ na(typeDetail.consequence.prod_chk) }}</b></div>
          <div class="raw-field"><span>생산/비생산 감점</span><b class="neg">{{ na(typeDetail.score_detail.prod_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>계통내판넬구분</span><b>{{ na(typeDetail.consequence.op_chk_type) }}</b></div>
          <div class="raw-field"><span>판넬 등급</span><b>{{ na(typeDetail.score_detail.op_chk) }}</b></div>
          <div class="raw-field"><span>계통내판넬구분 감점</span><b class="neg">{{ na(typeDetail.score_detail.op_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>교체비용</span><b>{{ na(typeDetail.consequence.replace_chk) }}</b></div>
          <div class="raw-field"><span>교체비용 감점</span><b class="neg">{{ na(typeDetail.score_detail.replace_chk_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>

      <div class="raw-subgroup">
        <div class="raw-subtitle">기간 (합계 {{ na(typeDetail.score_detail.cof_recov_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>설비교체기간(판넬구분)</span><b>{{ na(typeDetail.score_detail.replace_time_chk, { unit: "개월" }) }}</b></div>
          <div class="raw-field"><span>설비교체기간 감점</span><b class="neg">{{ na(typeDetail.score_detail.replace_time_chk_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>
    </div>
  </div>

  <div class="raw-group">
    <div class="raw-title">DOF(고장예방력) 구성</div>
    <div class="raw-subgrid">
      <div class="raw-subgroup">
        <div class="raw-subtitle">계통 (합계 {{ na(typeDetail.score_detail.dof_sys_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>공급신뢰도(이중화여부)</span><b>{{ reliabilityLabel(typeDetail.design.reliability) }}</b></div>
          <div class="raw-field"><span>공급신뢰도 감점</span><b class="neg">{{ na(typeDetail.score_detail.reliability_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>ATO구성여부</span><b>{{ na(typeDetail.design.ato) }}</b></div>
          <div class="raw-field"><span>ATO구성여부 감점</span><b class="neg">{{ na(typeDetail.score_detail.ato_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>

      <div class="raw-subgroup">
        <div class="raw-subtitle">비용 (합계 {{ na(typeDetail.score_detail.dof_cost_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>차단기정밀점검</span><b>{{ na(typeDetail.design.cb_inspect) }}</b></div>
          <div class="raw-field"><span>차단기정밀점검 감점</span><b class="neg">{{ na(typeDetail.score_detail.cb_inspect_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>계전기점검</span><b>{{ na(typeDetail.design.relay_chk) }}</b></div>
          <div class="raw-field"><span>계전기점검 감점</span><b class="neg">{{ na(typeDetail.score_detail.relay_chk_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>온라인진단</span><b>{{ na(typeDetail.design.online_diag) }}</b></div>
          <div class="raw-field"><span>온라인진단 감점</span><b class="neg">{{ na(typeDetail.score_detail.online_diag_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>

      <div class="raw-subgroup">
        <div class="raw-subtitle">복구시간 (합계 {{ na(typeDetail.score_detail.dof_recov_minus, { digits: 1 }) }})</div>
        <div class="raw-fields">
          <div class="raw-field"><span>설치년도</span><b>{{ na(typeDetail.score_detail.operation_start_year) }}</b></div>
          <div class="raw-field"><span>부품단종여부구분</span><b>{{ na(typeDetail.design.part_shortage_type) }}</b></div>
          <div class="raw-field"><span>부품단종 등급</span><b>{{ na(typeDetail.score_detail.part_shortage) }}</b></div>
          <div class="raw-field"><span>부품단종여부 감점</span><b class="neg">{{ na(typeDetail.score_detail.part_shortage_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>관통형CT적용</span><b>{{ na(typeDetail.score_detail.ct_use) }}</b></div>
          <div class="raw-field"><span>관통형CT적용 감점</span><b class="neg">{{ na(typeDetail.score_detail.ct_use_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>장수명fan적용</span><b>{{ na(typeDetail.score_detail.longlife_fan_use) }}</b></div>
          <div class="raw-field"><span>스펙강화(장수명FAN) 감점</span><b class="neg">{{ na(typeDetail.score_detail.spec_use_minus, { digits: 1 }) }}</b></div>
          <div class="raw-field"><span>조명등개선품적용</span><b>{{ na(typeDetail.score_detail.lighting_use) }}</b></div>
          <div class="raw-field"><span>스펙강화(조명등) 감점</span><b class="neg">{{ na(typeDetail.score_detail.spec_use2_minus, { digits: 1 }) }}</b></div>
        </div>
      </div>
    </div>
  </div>
</template>
