<script setup lang="ts">
import { computed } from "vue";
import type { EquipmentSummary } from "../types/equipment";
import type { SortField } from "../utils/equipmentSort";
import { formatMonth } from "../utils/formatDate";
import { formatScore } from "../utils/formatValue";
import { statusBg, statusColor, statusLabel } from "../utils/statusStyle";

// typeName: 설비유형 이름(예: 변압기, GIS). 주면 카드에 유형 배지를 붙인다(Stage 8-5).
// sortField: 목록 정렬 기준(2026-12-08) — 그 값(POF·COF·DOF·종합점수) 이름을 굵게 표시한다.
const props = defineProps<{ summary: EquipmentSummary; active?: boolean; typeName?: string; sortField?: SortField }>();
const emit = defineEmits<{ select: [equipmentId: number] }>();

function clampWidth(value: number): number {
  return Math.max(0, Math.min(100, value));
}

const color = computed(() => statusColor(props.summary.status));
</script>

<template>
  <div
    class="equipment-card"
    :class="{ active }"
    :style="active ? { borderColor: color, boxShadow: `0 0 0 2px ${color}26` } : {}"
    @click="emit('select', summary.equipment_id)"
  >
    <div class="card-head">
      <div>
        <span class="name">{{ summary.equipment_name }}</span>
        <span class="meta"><span v-if="typeName" class="type-badge">{{ typeName }}</span>{{ summary.factory_code }} · 가동 {{ formatMonth(summary.operation_start_time) }}</span>
      </div>
      <span class="chip" :style="{ background: statusBg(summary.status), color }">
        <span class="dot" :style="{ background: color }"></span>
        {{ statusLabel(summary.status) }}
      </span>
    </div>

    <div class="mini-bars">
      <div class="bar-row" :class="{ sorted: sortField === 'pof' }">
        <span>POF</span>
        <div class="bar-track"><div class="bar-fill" :style="{ width: clampWidth(summary.pof) + '%', background: color }" /></div>
        <span class="bar-value mono">{{ formatScore(summary.pof) }}</span>
      </div>
      <div class="bar-row" :class="{ sorted: sortField === 'cof' }">
        <span>COF</span>
        <div class="bar-track"><div class="bar-fill" :style="{ width: clampWidth(summary.cof) + '%', background: color }" /></div>
        <span class="bar-value mono">{{ formatScore(summary.cof) }}</span>
      </div>
      <div class="bar-row" :class="{ sorted: sortField === 'dof' }">
        <span>DOF</span>
        <div class="bar-track"><div class="bar-fill" :style="{ width: clampWidth(summary.dof) + '%', background: color }" /></div>
        <span class="bar-value mono">{{ formatScore(summary.dof) }}</span>
      </div>
      <div class="foot">
        <span class="score" :class="{ sorted: sortField === 'total_score' }">종합점수 {{ summary.total_score.toFixed(1) }}</span>
        <span class="date">{{ summary.last_diag_date }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 정렬 기준 값 강조(2026-12-08) */
.bar-row.sorted > span,
.score.sorted {
  color: #1a2230;
  font-weight: 700;
}
.equipment-card {
  background: #fff;
  border: 1px solid #e2e5ea;
  border-radius: 8px;
  padding: 16px;
  cursor: pointer;
}
.equipment-card:hover {
  border-color: #c7ccd3;
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 10px;
  gap: 8px;
}
.name {
  font-weight: 700;
}
.meta {
  display: block;
  font-size: 11px;
  color: #8891a0;
}
.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px 3px 8px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}
.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}
.mini-bars {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.bar-row {
  display: grid;
  grid-template-columns: 34px 1fr 30px;
  gap: 8px;
  align-items: center;
  font-size: 11px;
  color: #8891a0;
}
.bar-track {
  height: 5px;
  background: #eef0f3;
  border-radius: 3px;
  overflow: hidden;
}
.bar-fill {
  height: 100%;
}
.bar-value {
  font-size: 11px;
  color: #4a5361;
  text-align: right;
}
.foot {
  display: flex;
  justify-content: space-between;
  margin-top: 10px;
  font-size: 11px;
  color: #8891a0;
}
.score {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-weight: 700;
  color: #1a2230;
}
.mono {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
}
.type-badge {
  font-size: 10px;
  font-weight: 600;
  color: #4a5568;
  background: #eef0f3;
  border-radius: 3px;
  padding: 1px 5px;
  margin-right: 5px;
}
</style>
