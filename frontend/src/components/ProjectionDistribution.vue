<script setup lang="ts">
// 대시보드 "5개년 POF(설비상태) 예측 분포"(Stage 26-2, 시안 수정안 A) — 점검필요 카드 안의 펼침 영역.
// 펼치는 버튼·묶음 상자 모양은 설비 상세 "원본 데이터 전체 보기"와 같게 맞춘다(회색 알약 버튼, 연한 테두리 상자, 빨간 작은 제목).
// - 왼쪽: 연도별 세로 누적 기둥(아래부터 즉시교체·교체검토·정상) + 같은 연도 열의 설비유형별/사업장별 표
//   (보이는 설비에 설비유형·사업장이 2개 이상일 때만, 숫자 기준은 켠 상태들의 합 — 기본 교체검토+즉시교체, 여러 개 켤 수 있음)
// - 오른쪽: 설비 목록 — 기둥·표 칸을 고르면 그 해 그 상태 설비, 표 줄(묶음)로 더 좁힘, 아무것도 안 고르면 변화 예상 설비
// 데이터는 처음 펼칠 때 받고(`/api/equipment/projection-summary`), 메인 화면 데이터를 다시 받으면 새로 받는다.
// 사업장·설비유형 필터는 equipmentIds(메인 화면 필터를 건 설비)로 건다 — KPI와 숫자가 같다.
import { computed, ref, watch } from "vue";
import { fetchProjectionSummary } from "../api/equipment";
import type { EquipmentStatus, ProjectionSummary, ProjectionSummaryItem } from "../types/equipment";
import { formatScore } from "../utils/formatValue";
import { statusBg, statusColor, statusLabel } from "../utils/statusStyle";
import {
  DEFAULT_METRIC,
  STATUSES,
  groupMatrix,
  metricTone,
  groupModes,
  pickItems,
  statusCounts,
  statusesLabel,
  toggleStatus,
  trendCounts,
  yearLabels,
  type CellPick,
  type GroupMode,
  type GroupPick,
} from "../utils/projectionDistribution";

const props = defineProps<{ equipmentIds: number[]; version?: unknown }>();
const emit = defineEmits<{ select: [equipmentId: number] }>();

const open = ref(false);
const loading = ref(false);
const error = ref<string | null>(null);
const summary = ref<ProjectionSummary | null>(null);
const stale = ref(false);
const cell = ref<CellPick | null>(null);
const group = ref<GroupPick | null>(null);
const mode = ref<GroupMode>("type");
const metric = ref<EquipmentStatus[]>([...DEFAULT_METRIC]); // 표 숫자 기준(켠 상태들)

const STACK: EquipmentStatus[] = ["normal", "review", "replace"]; // 위에서 아래로 그린다(아래가 즉시교체)
const CHART_PX = 190;
// 표 칸 색 — 켠 상태에 따라 계열을 고른다(옅음 → 짙음, 짙은 두 칸은 흰 글자)
const RAMPS = {
  bad: { steps: ["#fbf3f2", "#f6d6d2", "#eba79f", "#d9685b", "#a8301f"], ink: "#5c1a12" },
  good: { steps: ["#f1f8f3", "#d3ead9", "#9dcfaa", "#4e9e65", "#22693a"], ink: "#173f24" },
  mixed: { steps: ["#f2f5f8", "#d9e1ea", "#aebdcd", "#6b819b", "#3c4f66"], ink: "#24303f" },
};

async function load() {
  loading.value = true;
  error.value = null;
  try {
    summary.value = await fetchProjectionSummary();
    stale.value = false;
  } catch {
    error.value = "예측 분포를 불러오지 못했습니다.";
  } finally {
    loading.value = false;
  }
}

async function toggle() {
  open.value = !open.value;
  if (open.value) {
    // 다시 펼치면 숫자 기준은 기본값으로 — 고른 칸도 그 기준과 어긋나지 않게 지운다
    metric.value = [...DEFAULT_METRIC];
    cell.value = null;
  }
  if (open.value && (!summary.value || stale.value)) await load();
}

// 메인 화면이 데이터를 다시 받으면(점수 갱신 등) 예측도 새로 — 펼쳐 있으면 바로, 아니면 다음에 펼칠 때
watch(
  () => props.version,
  () => {
    if (!summary.value) return;
    stale.value = true;
    if (open.value) void load();
  },
);

const years = computed(() => summary.value?.years ?? 5);
const labels = computed(() => yearLabels(summary.value?.base_date ?? null, years.value));
const lastLabel = computed(() => labels.value[labels.value.length - 1]);
const visible = computed<ProjectionSummaryItem[]>(() => {
  const ids = new Set(props.equipmentIds);
  return (summary.value?.items ?? []).filter((i) => ids.has(i.equipment_id));
});
const counts = computed(() => statusCounts(visible.value, years.value));
const modes = computed(() => groupModes(visible.value));
const activeMode = computed<GroupMode | null>(() => (modes.value.includes(mode.value) ? mode.value : (modes.value[0] ?? null)));
const rows = computed(() => (activeMode.value ? groupMatrix(visible.value, activeMode.value, metric.value, years.value) : []));
const rowMax = computed(() => Math.max(1, ...rows.value.flatMap((r) => r.values)));
const list = computed(() => pickItems(visible.value, cell.value, group.value));
const trends = computed(() => trendCounts(visible.value));
const replaceDelta = computed(() => counts.value.replace[years.value] - counts.value.replace[0]);

// 필터가 바뀌어 고른 묶음이 사라지면 선택도 지운다
watch([visible, activeMode], () => {
  if (group.value && (group.value.mode !== activeMode.value || !visible.value.some((i) => (group.value!.mode === "type" ? i.ef_code : i.factory_code) === group.value!.key))) {
    group.value = null;
  }
});

function segStyle(status: EquipmentStatus, y: number) {
  const total = visible.value.length || 1;
  const selected = cell.value?.year === y && cell.value.statuses.includes(status);
  return {
    height: `${Math.max(counts.value[status][y] ? 3 : 0, Math.round((counts.value[status][y] / total) * CHART_PX))}px`,
    background: statusColor(status),
    opacity: cell.value && cell.value.year !== y ? 0.42 : 1,
    boxShadow: selected ? "0 0 0 2px #fff, 0 0 0 4px #1a2230" : "none",
  };
}

function sameStatuses(a: EquipmentStatus[], b: EquipmentStatus[]) {
  return a.length === b.length && a.every((s) => b.includes(s));
}

// 기둥 칸을 누르면 숫자 기준도 그 상태 하나로 맞춘다
function pickCell(y: number, status: EquipmentStatus) {
  const same = cell.value?.year === y && sameStatuses(cell.value.statuses, [status]);
  if (same) {
    cell.value = null;
    return;
  }
  metric.value = [status];
  cell.value = { year: y, statuses: [status] };
}

// 상태 단추 — 고른 칸이 있으면 그 칸의 상태도 같이 바꿔 목록이 표 숫자와 맞게
function toggleMetric(status: EquipmentStatus) {
  metric.value = toggleStatus(metric.value, status);
  if (cell.value) cell.value = { year: cell.value.year, statuses: [...metric.value] };
}

function pickMatrix(key: string, y: number) {
  if (!activeMode.value) return;
  const same = group.value?.key === key && cell.value?.year === y && sameStatuses(cell.value.statuses, metric.value);
  if (same) {
    group.value = null;
    cell.value = null;
    return;
  }
  group.value = { mode: activeMode.value, key };
  cell.value = { year: y, statuses: [...metric.value] };
}

function cellStyle(key: string, v: number, y: number) {
  const i = v === 0 ? -1 : Math.min(4, Math.floor((v / rowMax.value) * 4.999));
  const picked = group.value?.key === key && cell.value?.year === y;
  const ramp = RAMPS[metricTone(metric.value)];
  return {
    background: i < 0 ? "#f7f8fa" : ramp.steps[i],
    color: i < 0 ? "#8891a0" : i >= 3 ? "#ffffff" : ramp.ink,
    boxShadow: picked ? "0 0 0 2px #fff, 0 0 0 4px #1a2230" : cell.value?.year === y ? "inset 0 0 0 1px #1a2230" : "none",
  };
}

function groupLabel(g: GroupPick) {
  return g.mode === "type" ? (visible.value.find((i) => i.ef_code === g.key)?.ef_name ?? g.key) : g.key;
}

const listTitle = computed(() => {
  const parts: string[] = [];
  if (group.value) parts.push(groupLabel(group.value));
  if (cell.value) parts.push(`${cell.value.year === 0 ? "올해" : `${labels.value[cell.value.year]}년`} ${statusesLabel(cell.value.statuses)}`);
  return cell.value ? `${parts.join(" · ")} ${list.value.length}대` : `${parts.length ? parts[0] + " · " : ""}변화 예상 설비 ${list.value.length}대`;
});

function chip(status: EquipmentStatus) {
  return { background: statusBg(status), color: statusColor(status) };
}

function metricStyle(status: EquipmentStatus) {
  const on = metric.value.includes(status);
  return on ? { background: statusBg(status), color: statusColor(status), borderColor: statusColor(status) } : {};
}

function whenText(item: ProjectionSummaryItem) {
  return item.first_change === null ? "변화 없음" : `${labels.value[item.first_change]}년 (+${item.first_change})`;
}

function clearAll() {
  cell.value = null;
  group.value = null;
}
</script>

<template>
  <div class="proj-section">
    <div class="proj-toggle-row">
      <button type="button" class="proj-toggle" :aria-expanded="open" @click="toggle">
        {{ open ? "5개년 POF(설비상태) 예측 분포 접기" : "5개년 POF(설비상태) 예측 분포 전체 보기" }}
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true" :style="{ transform: open ? 'rotate(180deg)' : 'none' }">
          <path d="M6 9 L12 15 L18 9" />
        </svg>
      </button>
      <span v-if="open && summary" class="proj-caption">
        보이는 설비 {{ visible.length }}대 · 5년 안에 판정이 바뀌는 설비 {{ trends.worse }}대 악화 · {{ trends.better }}대 개선
      </span>
    </div>

    <template v-if="open">
      <div v-if="loading && !summary" class="proj-muted">예측 분포를 계산하는 중...</div>
      <div v-else-if="error" class="proj-error">{{ error }} <button type="button" class="proj-link" @click="load">다시 시도</button></div>
      <div v-else-if="summary && visible.length === 0" class="proj-muted">선택한 사업장·설비유형에 설비가 없습니다.</div>
      <div v-else-if="summary" class="proj-groups">
        <div class="proj-group">
          <div class="proj-title">연도별 상태 · {{ visible.length }}대</div>
          <div class="proj-grid proj-chart">
            <div class="proj-axis-note">아래부터<br />즉시교체 · 교체검토 · 정상</div>
            <div v-for="(label, y) in labels" :key="label" class="proj-col">
              <div class="proj-col-top">{{ counts.replace[y] }}</div>
              <button
                v-for="s in STACK"
                :key="s"
                type="button"
                class="proj-seg"
                :style="segStyle(s, y)"
                :aria-label="`${label} ${statusLabel(s)} ${counts[s][y]}대`"
                :title="`${label} ${statusLabel(s)} ${counts[s][y]}대`"
                :aria-pressed="cell?.year === y && cell.statuses.includes(s)"
                @click="pickCell(y, s)"
              />
            </div>
            <div class="proj-axis-note right">즉시교체<br />5년 증감</div>
          </div>
          <div class="proj-grid proj-labels">
            <span />
            <span v-for="(label, y) in labels" :key="label" :class="{ on: cell?.year === y }">{{ label }}</span>
            <span class="proj-delta">{{ replaceDelta > 0 ? "+" : "" }}{{ replaceDelta }}</span>
          </div>

          <template v-if="activeMode">
            <div class="proj-matrix-head">
              <div v-if="modes.length > 1" class="proj-tabs" role="tablist" aria-label="묶는 기준">
                <button
                  v-for="m in modes"
                  :key="m"
                  type="button"
                  role="tab"
                  :aria-selected="activeMode === m"
                  :class="{ on: activeMode === m }"
                  @click="mode = m"
                >
                  {{ m === "type" ? "설비유형별" : "사업장별" }}
                </button>
              </div>
              <span v-else class="proj-tab-single">{{ activeMode === "type" ? "설비유형별" : "사업장별" }}</span>
              <div class="proj-metric" role="group" aria-label="표 숫자 기준 상태">
                <span>숫자 기준</span>
                <button
                  v-for="s in STATUSES"
                  :key="s"
                  type="button"
                  class="proj-metric-btn"
                  :class="{ on: metric.includes(s) }"
                  :style="metricStyle(s)"
                  :aria-pressed="metric.includes(s)"
                  @click="toggleMetric(s)"
                >
                  {{ statusLabel(s) }}
                </button>
                <small>합계 · 위 기둥 칸을 누르면 그 상태로 맞춰짐</small>
              </div>
            </div>
            <div class="proj-matrix">
              <div v-for="row in rows" :key="row.key" class="proj-grid proj-row">
                <span class="proj-row-name"><b>{{ row.label }}</b> <small>{{ row.total }}대</small></span>
                <button
                  v-for="(v, y) in row.values"
                  :key="y"
                  type="button"
                  class="proj-cell"
                  :style="cellStyle(row.key, v, y)"
                  :aria-label="`${row.label} ${labels[y]} ${statusesLabel(metric)} ${v}대`"
                  @click="pickMatrix(row.key, y)"
                >
                  {{ v }}
                </button>
                <span class="proj-delta">{{ row.delta > 0 ? "+" : "" }}{{ row.delta }}</span>
              </div>
            </div>
          </template>
        </div>

        <div class="proj-group proj-list-box">
          <div class="proj-title">설비 목록</div>
          <div v-if="cell || group" class="proj-chips">
            <button v-if="cell" type="button" class="proj-chip" @click="cell = null">
              {{ cell.year === 0 ? "올해" : `${labels[cell.year]}년` }} · {{ statusesLabel(cell.statuses) }} <span aria-hidden="true">✕</span>
            </button>
            <button v-if="group" type="button" class="proj-chip" @click="group = null">
              {{ groupLabel(group) }} <span aria-hidden="true">✕</span>
            </button>
            <button type="button" class="proj-link" @click="clearAll">모두 지우기</button>
          </div>
          <div class="proj-list-title">{{ listTitle }}</div>
          <div class="proj-list-head">
            <span>설비</span><span>올해 → {{ lastLabel }}</span><span>처음 바뀌는 해</span><span class="num">POF 올해 → {{ lastLabel }}</span>
          </div>
          <div class="proj-list">
            <button v-for="item in list" :key="item.equipment_id" type="button" class="proj-item" @click="emit('select', item.equipment_id)">
              <span class="proj-item-name"><b>{{ item.equipment_name }}</b> <small>{{ item.ef_name }} · {{ item.factory_code }}</small></span>
              <span class="proj-item-move">
                <span class="proj-status" :style="chip(item.statuses[0])">{{ statusLabel(item.statuses[0]) }}</span>
                <span aria-hidden="true">→</span>
                <span class="proj-status" :style="chip(item.statuses[item.statuses.length - 1])">{{ statusLabel(item.statuses[item.statuses.length - 1]) }}</span>
              </span>
              <span class="proj-item-when" :title="item.change_labels.join(', ')">{{ whenText(item) }}</span>
              <span class="num mono">{{ formatScore(item.pof[0]) }} → {{ formatScore(item.pof[item.pof.length - 1]) }}</span>
            </button>
            <div v-if="list.length === 0" class="proj-muted pad">해당하는 설비가 없습니다.</div>
          </div>
          <div class="proj-note">설비를 누르면 그 설비가 선택되고 아래 상세 화면(설비별 5개년 예측)으로 이어집니다.</div>
        </div>
      </div>
      <p v-if="summary" class="proj-assume">
        예측 가정: 진단·점검값은 지금 그대로라고 보고, 날짜에 따라 바뀌는 감점(경과연수·노화 고장확률·Furan 연평균·SOH 등)만 반영합니다. 판정은 POF·COF·DOF 기준 그대로입니다.
      </p>
    </template>
  </div>
</template>

<style scoped>
.proj-section {
  padding: 12px 22px 18px;
  border-top: 1px solid #eef0f3;
  font-family: "IBM Plex Sans", system-ui, sans-serif;
  color: #1a2230;
}
.proj-toggle-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
/* 설비 상세 "원본 데이터 전체 보기"(EquipmentDetailPanel .raw-toggle)와 같은 모양 */
.proj-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: 1px solid #d8dbe2;
  border-radius: 999px;
  background: #f7f8fa;
  color: #4a5361;
  font: 600 12px "IBM Plex Sans", system-ui, sans-serif;
  cursor: pointer;
}
.proj-toggle:hover {
  background: #eef0f3;
}
.proj-toggle svg {
  transition: transform 0.15s ease;
}
.proj-caption {
  font-size: 11px;
  color: #6b7380;
}
.proj-groups {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  gap: 16px;
  margin-top: 10px;
  align-items: start;
}
@media (max-width: 960px) {
  .proj-groups {
    grid-template-columns: 1fr;
  }
}
/* 원본 데이터 묶음(.raw-group / .raw-title)과 같은 상자 */
.proj-group {
  border: 1px solid #eef0f3;
  border-radius: 8px;
  padding: 10px 12px;
  min-width: 0;
}
.proj-title {
  font-weight: 600;
  font-size: 12px;
  color: #c4392b;
  margin-bottom: 8px;
}
.proj-grid {
  display: grid;
  grid-template-columns: 120px repeat(6, minmax(0, 1fr)) 52px;
  gap: 6px;
}
.proj-chart {
  align-items: end;
  height: 226px;
  border-bottom: 1px solid #c7ccd3;
  padding-bottom: 2px;
}
.proj-axis-note {
  font-size: 11px;
  color: #6b7380;
  align-self: center;
  line-height: 1.5;
}
.proj-axis-note.right {
  font-size: 10px;
  text-align: right;
}
.proj-col {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.proj-col-top {
  text-align: center;
  font-size: 11px;
  font-weight: 700;
  color: #a12e22;
  margin-bottom: 2px;
}
.proj-seg {
  display: block;
  width: 100%;
  padding: 0;
  border: none;
  border-radius: 3px;
  cursor: pointer;
}
.proj-seg:focus-visible,
.proj-cell:focus-visible,
.proj-item:focus-visible {
  outline: 2px solid #1f5fa8;
  outline-offset: 2px;
}
.proj-labels {
  padding: 6px 0 10px;
  font-size: 12px;
  color: #4a5361;
  text-align: center;
}
.proj-labels .on {
  font-weight: 700;
  color: #1a2230;
  text-decoration: underline;
}
.proj-delta {
  text-align: right;
  font-family: "IBM Plex Mono", ui-monospace, monospace;
  font-size: 12px;
  font-weight: 700;
  color: #a12e22;
}
.proj-matrix-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 0;
  border-top: 1px dashed #e2e5ea;
}
.proj-tabs {
  display: inline-flex;
  padding: 2px;
  border: 1px solid #e2e5ea;
  border-radius: 999px;
  background: #f7f8fa;
}
.proj-tabs button {
  min-height: 28px;
  padding: 0 12px;
  border: none;
  border-radius: 999px;
  background: transparent;
  color: #4a5361;
  font: 500 12px "IBM Plex Sans", system-ui, sans-serif;
  cursor: pointer;
}
.proj-tabs button.on {
  background: #fff;
  box-shadow: 0 0 0 1px #d8dbe2;
  color: #1a2230;
  font-weight: 600;
}
.proj-tab-single {
  font-size: 12px;
  font-weight: 600;
  color: #4a5361;
}
.proj-metric {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: #4a5361;
}
.proj-metric > span {
  font-weight: 600;
  margin-right: 2px;
}
.proj-metric small {
  font-size: 10px;
  color: #6b7380;
  margin-left: 2px;
}
.proj-metric-btn {
  min-height: 26px;
  padding: 0 10px;
  border: 1px solid #d8dbe2;
  border-radius: 999px;
  background: #fff;
  color: #6b7380;
  font: 500 11px "IBM Plex Sans", system-ui, sans-serif;
  cursor: pointer;
}
.proj-metric-btn.on {
  font-weight: 700;
}
.proj-metric-btn:focus-visible {
  outline: 2px solid #1f5fa8;
  outline-offset: 2px;
}
.proj-matrix {
  max-height: 290px;
  overflow-y: auto;
}
.proj-row {
  align-items: center;
  padding: 3px 0;
}
.proj-row-name {
  font-size: 12px;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.proj-row-name small,
.proj-item-name small {
  font-size: 10px;
  color: #6b7380;
  font-weight: 400;
}
.proj-cell {
  min-height: 28px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font: 700 12px "IBM Plex Mono", ui-monospace, monospace;
}
.proj-list-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.proj-list-box .proj-title {
  margin-bottom: 0;
}
.proj-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.proj-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 28px;
  padding: 0 10px;
  border: 1px solid #d8dbe2;
  border-radius: 999px;
  background: #f7f8fa;
  font: 600 12px "IBM Plex Sans", system-ui, sans-serif;
  color: #1a2230;
  cursor: pointer;
}
.proj-link {
  border: none;
  background: transparent;
  padding: 0 4px;
  font: 500 12px "IBM Plex Sans", system-ui, sans-serif;
  color: #1f5fa8;
  cursor: pointer;
}
.proj-list-title {
  font-size: 14px;
  font-weight: 700;
}
.proj-list-head,
.proj-item {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr) 86px 104px;
  gap: 8px;
  align-items: center;
}
.proj-list-head {
  padding: 6px 0;
  font-size: 11px;
  font-weight: 600;
  color: #6b7380;
  border-bottom: 1px solid #eef0f3;
}
.proj-list {
  max-height: 420px;
  overflow-y: auto;
}
.proj-item {
  width: 100%;
  padding: 6px 0;
  border: none;
  border-bottom: 1px solid #f2f3f5;
  background: transparent;
  text-align: left;
  font: 400 12px "IBM Plex Sans", system-ui, sans-serif;
  color: #1a2230;
  cursor: pointer;
}
.proj-item:hover {
  background: #fafbfc;
}
.proj-item-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.proj-item-move {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 3px;
  color: #6b7380;
}
.proj-status {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 700;
}
.proj-item-when {
  color: #4a5361;
}
.num {
  text-align: right;
}
.mono {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
}
.proj-note,
.proj-assume {
  font-size: 11px;
  color: #6b7380;
}
.proj-assume {
  margin: 10px 0 0;
}
.proj-muted {
  margin-top: 10px;
  font-size: 12px;
  color: #6b7380;
}
.proj-muted.pad {
  padding: 10px 0;
}
.proj-error {
  margin-top: 10px;
  font-size: 12px;
  color: #a12e22;
}
</style>
