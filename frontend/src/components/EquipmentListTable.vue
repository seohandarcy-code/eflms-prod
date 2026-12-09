<script setup lang="ts">
import type { EquipmentSummary } from "../types/equipment";
import type { SortField } from "../utils/equipmentSort";
import { formatMonth } from "../utils/formatDate";
import { formatScore } from "../utils/formatValue";
import { statusBg, statusColor, statusLabel } from "../utils/statusStyle";

// typeNames: ef_code → 설비유형 이름. 비어 있으면 코드를 그대로 보여준다(Stage 8-5).
// sortField: 목록 정렬 기준(2026-12-08) — 그 열을 진하게 표시한다(정렬 조작은 목록 위 선택 상자·방향 버튼).
withDefaults(
  defineProps<{ items: EquipmentSummary[]; activeId: number | null; typeNames?: Record<string, string>; sortField?: SortField }>(),
  { typeNames: () => ({}), sortField: undefined },
);
const emit = defineEmits<{ select: [equipmentId: number] }>();
</script>

<template>
  <table class="equipment-table">
    <thead>
      <tr>
        <th :class="{ sorted: sortField === 'equipment_name' }">설비명</th>
        <th>설비유형</th>
        <th>사업장</th>
        <th>가동년월</th>
        <th class="num" :class="{ sorted: sortField === 'pof' }">POF</th>
        <th class="num" :class="{ sorted: sortField === 'cof' }">COF</th>
        <th class="num" :class="{ sorted: sortField === 'dof' }">DOF</th>
        <th class="num" :class="{ sorted: sortField === 'total_score' }">종합점수</th>
        <th>상태</th>
      </tr>
    </thead>
    <tbody>
      <tr
        v-for="item in items"
        :key="item.equipment_id"
        class="row"
        :class="{ active: activeId === item.equipment_id }"
        :style="activeId === item.equipment_id ? { borderLeftColor: statusColor(item.status) } : {}"
        @click="emit('select', item.equipment_id)"
      >
        <td class="name" :class="{ sorted: sortField === 'equipment_name' }">{{ item.equipment_name }}</td>
        <td>{{ typeNames[item.ef_code] ?? item.ef_code }}</td>
        <td>{{ item.factory_code }}</td>
        <td class="mono">{{ formatMonth(item.operation_start_time) }}</td>
        <td class="num mono" :class="{ sorted: sortField === 'pof' }">{{ formatScore(item.pof) }}</td>
        <td class="num mono" :class="{ sorted: sortField === 'cof' }">{{ formatScore(item.cof) }}</td>
        <td class="num mono" :class="{ sorted: sortField === 'dof' }">{{ formatScore(item.dof) }}</td>
        <td class="num mono score" :class="{ sorted: sortField === 'total_score' }">{{ item.total_score.toFixed(1) }}</td>
        <td>
          <span class="chip" :style="{ background: statusBg(item.status), color: statusColor(item.status) }">
            {{ statusLabel(item.status) }}
          </span>
        </td>
      </tr>
    </tbody>
  </table>
</template>

<style scoped>
/* 정렬 기준 열 강조(2026-12-08) */
th.sorted {
  color: #1a2230;
}
td.sorted {
  font-weight: 700;
  color: #1a2230;
}
.equipment-table {
  width: 100%;
  border-collapse: collapse;
  background: #fff;
  border: 1px solid #e2e5ea;
  border-radius: 8px;
  overflow: hidden;
  font: 500 13px "IBM Plex Sans", sans-serif;
}
thead {
  background: #f4f5f7;
}
th {
  text-align: left;
  padding: 10px 14px;
  font: 600 11px "IBM Plex Sans", sans-serif;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #8891a0;
  border-bottom: 1px solid #e2e5ea;
}
th.num {
  text-align: right;
}
.row {
  cursor: pointer;
  border-left: 3px solid transparent;
}
.row:hover {
  background: #f9fafb;
}
.row.active {
  background: #fafbfc;
  font-weight: 600;
}
td {
  padding: 9px 14px;
  border-bottom: 1px solid #eef0f3;
  color: #4a5361;
}
.name {
  font-weight: 700;
  color: #1a2230;
}
.num {
  text-align: right;
}
.mono {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
}
.score {
  color: #1a2230;
  font-weight: 700;
}
.chip {
  display: inline-block;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}
</style>
