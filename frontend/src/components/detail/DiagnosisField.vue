<script setup lang="ts">
// 원본 데이터의 값 줄 — 진단 이력 묶음에 속한 칸이면 눌러서 이력을 연다(Stage 24-1). 고른 칸은 표시가 남는다.
// 이력이 없는 유형·칸이면 지금과 같은 일반 줄로 그린다. 값 서식은 부모가 슬롯으로 넘긴다(na() 그대로).
import { computed, inject } from "vue";
import { DIAGNOSIS_HISTORY } from "../../utils/diagnosisHistoryContext";

const props = defineProps<{ field: string; label: string; neg?: boolean }>();
const ctx = inject(DIAGNOSIS_HISTORY, null);
const clickable = computed(() => !!ctx && (ctx.groupOf(props.field)?.entries.length ?? 0) > 0);
// 최근 진단에 이 항목이 없어 이전 진단 값으로 계산한 경우 그 진단일(Stage 30)
const carriedFrom = computed(() => ctx?.groupOf(props.field)?.carried?.[props.field] ?? null);
const active = computed(() => {
  if (!ctx || !clickable.value) return false;
  const g = ctx.groupOf(props.field);
  return ctx.state.open === g?.key && ctx.state.tab === props.field;
});
</script>

<template>
  <button v-if="clickable" type="button" class="raw-field diag-field" :class="{ active }" @click="ctx?.select(props.field)">
    <span>{{ label }}</span><b :class="{ neg }"><slot /><small v-if="carriedFrom" class="carried" :title="`최근 진단에 이 항목이 없어 ${carriedFrom} 진단 값으로 계산`">({{ carriedFrom }} 값)</small></b>
  </button>
  <div v-else class="raw-field"><span>{{ label }}</span><b :class="{ neg }"><slot /></b></div>
</template>

<style scoped>
.diag-field {
  width: 100%;
  border: 0;
  margin: 0;
  padding: 1px 4px;
  margin-left: -4px;
  box-sizing: content-box;
  background: transparent;
  font: inherit;
  text-align: left;
  border-radius: 4px;
  cursor: pointer;
}
.carried {
  margin-left: 4px;
  font-size: 10px;
  font-weight: 400;
  color: #8891a0;
}
.diag-field:hover {
  background: #f4f5f7;
}
.diag-field.active {
  background: #fdf3f2;
  box-shadow: inset 2px 0 0 #c4392b;
}
.diag-field:focus-visible {
  outline: 2px solid #3b6fb6;
  outline-offset: 1px;
}
</style>
