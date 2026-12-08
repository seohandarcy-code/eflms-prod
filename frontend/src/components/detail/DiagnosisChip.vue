<script setup lang="ts">
// 원본 데이터의 진단일 줄 옆 "이력 N건" 칩(Stage 24-1) — 누르면 그 묶음의 이력(표 + 그래프) 팝업이 열린다(2026-12-08).
import { computed, inject } from "vue";
import { DIAGNOSIS_HISTORY } from "../../utils/diagnosisHistoryContext";

const props = defineProps<{ group: string }>();
const ctx = inject(DIAGNOSIS_HISTORY, null);
const group = computed(() => ctx?.groups.value.find((g) => g.key === props.group) ?? null);
const open = computed(() => ctx?.state.open === props.group);
</script>

<template>
  <button
    v-if="ctx && group && group.entries.length"
    type="button"
    class="diag-chip"
    :class="{ open }"
    aria-haspopup="dialog"
    :aria-label="`${group.label} 진단 이력 ${group.entries.length}건 보기`"
    @click.stop="ctx.toggle(props.group)"
  >
    이력 {{ group.entries.length }}건
  </button>
</template>

<style scoped>
.diag-chip {
  margin-left: 6px;
  padding: 1px 8px;
  border-radius: 10px;
  border: 1px solid #c4392b;
  background: #ffffff;
  color: #c4392b;
  font-family: inherit;
  font-size: 10px;
  font-weight: 600;
  line-height: 16px;
  cursor: pointer;
  white-space: nowrap;
}
.diag-chip.open {
  background: #c4392b;
  color: #ffffff;
}
.diag-chip:focus-visible {
  outline: 2px solid #3b6fb6;
  outline-offset: 1px;
}
</style>
