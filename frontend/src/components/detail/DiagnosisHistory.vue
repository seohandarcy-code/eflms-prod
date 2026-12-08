<script setup lang="ts">
// 진단 이력 팝업(Stage 24-1, 2026-12-08 사용자 요청으로 펼침 영역 → 가운데 팝업) — 원본 데이터의 "이력 N건" 칩이나 묶음의
// 값 줄을 누르면 화면 가운데에 열린다. 닫기: ✕·Esc·바깥 클릭(닫으면 연 칩으로 포커스 복귀). 머리의 묶음 탭으로 같은 설비의
// 다른 묶음(예: 변압기 DGA·Furan·절연내력·산가도·수분)으로 바로 넘어간다. 본문은 왼쪽 표(점수 반영 열 표시) + 오른쪽 항목 탭·그래프.
// 열린 묶음·탭은 상세 패널이 provide한 상태(utils/diagnosisHistoryContext.ts). 내용·라벨·기준선은 백엔드
// (app/services/diagnosis_history.py detail) 그대로.
// 표는 "항목 × 진단일"(2026-12-07 개선안 ②) — 진단일이 열(과거 → 최근, 그래프와 같은 방향)이라 EF3처럼 항목이 많아도
// 옆으로 넓어지지 않는다. 진단이 많이 쌓여 넓어지면 표 칸 안에서 가로 스크롤(오른쪽에 더 있으면 가장자리 그림자).
import { computed, inject, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { DIAGNOSIS_HISTORY } from "../../utils/diagnosisHistoryContext";
import { buildHistoryTable, tabsOf } from "../../utils/diagnosisChart";
import DiagnosisTrendChart from "./DiagnosisTrendChart.vue";

const props = defineProps<{ equipmentName?: string }>();

const ctx = inject(DIAGNOSIS_HISTORY, null);
const group = computed(() => (ctx && ctx.state.open ? ctx.groups.value.find((g) => g.key === ctx.state.open) ?? null : null));
// 묶음 탭 — 이력이 있는 묶음만(진단일이 N/A라 이력이 없는 묶음은 뺀다)
const groupTabs = computed(() => (ctx ? ctx.groups.value.filter((g) => g.entries.length > 0) : []));
const tabs = computed(() => (group.value ? tabsOf(group.value.charts, group.value.score_label, group.value.entries) : []));
const tab = computed(() => tabs.value.find((t) => t.key === ctx?.state.tab) ?? tabs.value[0] ?? null);
const table = computed(() => (group.value ? buildHistoryTable(group.value) : null));
const latest = computed(() => group.value?.entries.find((e) => e.current)?.diag_date ?? null);
const dialogEl = ref<HTMLElement | null>(null);
const isOpen = computed(() => !!(ctx && group.value && tab.value && table.value));

function pickTab(key: string) {
  if (ctx) ctx.state.tab = key;
}

function close() {
  ctx?.close();
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === "Escape") {
    event.stopPropagation();
    close();
  }
}

watch(
  isOpen,
  async (open) => {
    if (open) {
      document.addEventListener("keydown", onKeydown);
      await nextTick();
      dialogEl.value?.focus();
    } else {
      document.removeEventListener("keydown", onKeydown);
    }
  },
  { immediate: true },
);
onBeforeUnmount(() => document.removeEventListener("keydown", onKeydown));
</script>

<template>
  <Teleport to="body">
    <div v-if="ctx && group && tab && table" class="diag-backdrop" @click.self="close">
      <section
        ref="dialogEl"
        class="diag-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="diag-title"
        tabindex="-1"
      >
        <header class="diag-head">
          <div class="diag-head-text">
            <h2 id="diag-title" class="diag-title">
              <span v-if="props.equipmentName" class="diag-eq">{{ props.equipmentName }}</span>진단 이력
            </h2>
            <p class="diag-meta">
              {{ group.label }} {{ group.entries.length }}건 · 점수는
              {{ latest ? `가장 최근 진단(${latest})` : "가장 최근 진단" }}으로 계산
            </p>
          </div>
          <button type="button" class="diag-close" aria-label="진단 이력 닫기" @click="close">✕</button>
        </header>

        <div v-if="groupTabs.length > 1" class="diag-groups" role="tablist" aria-label="진단 묶음">
          <button
            v-for="g in groupTabs"
            :key="g.key"
            type="button"
            role="tab"
            class="diag-group"
            :class="{ on: g.key === group.key }"
            :aria-selected="g.key === group.key"
            @click="ctx.switchTo(g.key)"
          >{{ g.label }}<span class="diag-group-n">{{ g.entries.length }}</span></button>
        </div>

        <div class="diag-body">
          <div class="diag-scroll">
            <table class="diag-table">
              <thead>
                <tr>
                  <th class="sticky" scope="col">항목 \ {{ group.date_label }}</th>
                  <th v-for="c in table.columns" :key="c.date" scope="col" class="num" :class="{ current: c.current }" :title="c.date">
                    {{ c.label }}<span v-if="c.current" class="badge">점수 반영</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="r in table.rows" :key="r.key" :class="{ 'score-row': r.isScore, active: r.tab !== null && r.tab === tab.key }">
                  <th scope="row" class="sticky">
                    <button v-if="r.tab" type="button" class="row-pick" :aria-label="`${r.label} 그래프 보기`" @click="pickTab(r.tab)">
                      {{ r.label }}
                    </button>
                    <span v-else class="row-label">{{ r.label }}</span>
                  </th>
                  <td
                    v-for="(cell, i) in r.cells"
                    :key="table.columns[i].date"
                    class="num mono"
                    :class="{ neg: cell.bad, current: table.columns[i].current }"
                  >{{ cell.text }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="diag-chart">
            <div class="diag-tabs" role="tablist" aria-label="그래프 항목">
              <button
                v-for="t in tabs"
                :key="t.key"
                type="button"
                role="tab"
                :aria-selected="t.key === tab.key"
                class="diag-tab"
                :class="{ on: t.key === tab.key }"
                @click="pickTab(t.key)"
              >{{ t.label }}</button>
            </div>
            <div class="diag-caption">
              <b>{{ tab.label }}</b>
              <span v-if="tab.limits.length"> · 빨간 점선 = 감점 기준({{ tab.limits.map((l) => l.label).join(", ") }})</span>
              <span v-if="tab.bad.length"> · 빨간 점 = 감점 대상({{ tab.bad.join(", ") }})</span>
              <span v-if="tab.note"> · {{ tab.note }}</span>
            </div>
            <DiagnosisTrendChart :entries="group.entries" :tab="tab" />
          </div>
        </div>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.diag-backdrop {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: rgba(26, 34, 48, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  font-family: "IBM Plex Sans", system-ui, sans-serif;
  color: #1a2230;
  word-break: keep-all;
  overflow-wrap: anywhere;
}
.diag-panel {
  width: min(1040px, 100%);
  max-height: 100%;
  background: #ffffff;
  border-radius: 14px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.25);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  outline: none;
  min-width: 0;
}
.diag-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px 10px;
}
.diag-title {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: #1a2230;
}
.diag-eq {
  margin-right: 8px;
  color: #c4392b;
}
.diag-meta {
  margin: 3px 0 0;
  font-size: 12px;
  color: #5f6672;
}
.diag-close {
  flex: none;
  width: 36px;
  height: 36px;
  border: 1px solid #e2e5ea;
  background: #ffffff;
  border-radius: 8px;
  font: inherit;
  font-size: 14px;
  color: #4a5361;
  cursor: pointer;
}
.diag-close:hover {
  background: #f4f5f7;
}
.diag-groups {
  display: flex;
  gap: 4px;
  padding: 0 20px;
  border-bottom: 1px solid #eef0f3;
  overflow-x: auto;
}
.diag-group {
  flex: none;
  min-height: 36px;
  padding: 6px 12px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  font: inherit;
  font-size: 13px;
  color: #5f6672;
  cursor: pointer;
  white-space: nowrap;
}
.diag-group:hover {
  color: #1a2230;
}
.diag-group.on {
  color: #c4392b;
  font-weight: 600;
  border-bottom-color: #c4392b;
}
.diag-group-n {
  margin-left: 6px;
  font-size: 11px;
  color: #8a919c;
}
.diag-group.on .diag-group-n {
  color: #c4392b;
}
.diag-body {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  align-items: flex-start;
  padding: 16px 20px 20px;
  overflow-y: auto;
  min-height: 0;
}
.diag-scroll {
  overflow-x: auto;
  max-width: 100%;
  flex: 0 1 auto;
  min-width: 0; /* 없으면 flex 칸이 표 너비만큼 늘어 스크롤 대신 테두리 밖으로 넘친다 */
  /* 오른쪽에 더 있으면 가장자리 그림자(끝까지 스크롤하면 사라짐 — background-attachment local/scroll) */
  background:
    linear-gradient(to left, #ffffff 30%, rgba(255, 255, 255, 0)) right center / 24px 100% no-repeat local,
    linear-gradient(to left, rgba(43, 49, 59, 0.14), rgba(43, 49, 59, 0)) right center / 12px 100% no-repeat scroll;
}
.diag-chart {
  flex: 1 1 360px;
  min-width: 0;
  display: grid;
  gap: 8px;
}
.diag-table {
  border-collapse: collapse;
  font-size: 11px;
  color: #4a5361;
  white-space: nowrap;
}
.diag-table th,
.diag-table td {
  padding: 5px 10px;
  border-bottom: 1px solid #eef0f3;
  text-align: left;
}
.diag-table th {
  font-weight: 600;
  color: #5f6672;
  background: #fafbfc;
}
.diag-table .num {
  text-align: right;
}
.diag-table .sticky {
  position: sticky;
  left: 0;
  background: #ffffff;
}
.diag-table th.sticky {
  background: #fafbfc;
}
.diag-table tbody th {
  font-weight: 400;
  background: #ffffff;
}
.diag-table .current {
  background: #fdf3f2;
}
.diag-table thead th.current {
  background: #fbe6e3;
}
.diag-table tr.score-row th,
.diag-table tr.score-row td {
  border-top: 1px solid #d9dde3;
  font-weight: 600;
}
.diag-table tr.active th {
  box-shadow: inset 2px 0 0 #c4392b;
}
.diag-table tr.active th,
.diag-table tr.active td:not(.current) {
  background: #fafbfc;
}
.row-pick {
  border: 0;
  padding: 0;
  background: transparent;
  font: inherit;
  color: #2a548f;
  text-decoration: underline;
  text-decoration-color: #c9d6ea;
  text-underline-offset: 2px;
  cursor: pointer;
  text-align: left;
}
.row-pick:hover {
  text-decoration-color: currentColor;
}
.row-label {
  color: #4a5361;
}
.mono {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
}
.neg {
  color: #c4392b;
  font-weight: 600;
}
.badge {
  margin-left: 6px;
  font-family: inherit;
  font-size: 10px;
  font-weight: 600;
  color: #ffffff;
  background: #c4392b;
  border-radius: 3px;
  padding: 1px 5px;
}
.diag-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.diag-tab {
  min-height: 30px;
  padding: 3px 12px;
  border-radius: 15px;
  border: 1px solid #e2e5ea;
  background: #ffffff;
  color: #4a5361;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.diag-tab.on {
  background: #2b313b;
  border-color: #2b313b;
  color: #ffffff;
}
.diag-caption {
  font-size: 11px;
  color: #5f6672;
}
.diag-caption b {
  color: #2b313b;
}
.diag-tab:focus-visible,
.diag-close:focus-visible,
.diag-group:focus-visible,
.row-pick:focus-visible {
  outline: 2px solid #3b6fb6;
  outline-offset: 1px;
}
/* 휴대폰 폭 — 전체 화면 */
@media (max-width: 640px) {
  .diag-backdrop {
    padding: 0;
  }
  .diag-panel {
    width: 100%;
    height: 100%;
    max-height: none;
    border-radius: 0;
  }
  .diag-head,
  .diag-groups,
  .diag-body {
    padding-left: 16px;
    padding-right: 16px;
  }
}
</style>
