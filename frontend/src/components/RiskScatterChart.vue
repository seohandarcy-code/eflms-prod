<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import Plotly from "plotly.js-gl3d-dist-min";
import type { Data, Layout, PlotlyHTMLElement } from "plotly.js";
import type { EquipmentStatus, EquipmentSummary } from "../types/equipment";
import { AXIS_NAME, formatScore } from "../utils/formatValue";
import { statusColor, statusLabel } from "../utils/statusStyle";
import {
  CHART_VIEWS,
  NORMAL_BAR,
  RELAX_AXIS_BAR,
  RELAXED_NORMAL_BAR,
  RELAXED_REPLACE_BAR,
  REPLACE_BAR,
  boundarySegments,
  clampScore,
  isRelaxed,
  loadChartView,
  otherAxis,
  planePoints,
  planeStats,
  saveChartView,
  type ChartView,
  type PlaneAxis,
} from "../utils/riskPlane";

const props = withDefaults(
  defineProps<{ equipmentList: EquipmentSummary[]; selectedId: number | null; typeNames?: Record<string, string> }>(),
  { typeNames: () => ({}) },
);
const emit = defineEmits<{ select: [equipmentId: number]; hover: [equipmentId: number | null] }>();

// 설비유형은 마커 모양으로 구분한다(상태는 지금처럼 색). 등장 순서(코드 정렬)대로 배정.
const TYPE_SYMBOLS = ["circle", "diamond", "square", "cross", "x"];
const TYPE_GLYPHS: Record<string, string> = { circle: "●", diamond: "◆", square: "■", cross: "✚", x: "✕" };

function typeCodes(list: EquipmentSummary[]): string[] {
  return [...new Set(list.map((item) => item.ef_code))].sort();
}

function symbolFor(codes: string[], efCode: string): string {
  return TYPE_SYMBOLS[Math.max(0, codes.indexOf(efCode)) % TYPE_SYMBOLS.length];
}

const CARD_WIDTH = 192;
const CARD_HEIGHT = 92;

const plotEl = ref<HTMLDivElement | null>(null);
const hovering = ref(false);
const hoveredItem = ref<EquipmentSummary | null>(null);
const cursorPos = ref({ x: 0, y: 0 });
let gd: PlotlyHTMLElement | null = null;

// 판정 경계 테두리(정상 초록 · 교체검토 노랑 · 즉시교체 빨강) — 조각 계산은 utils/riskPlane.ts boundarySegments.
// 겹치는 조각은 거기서 이미 한 색만 남겼으므로 여기서는 [POF, COF, DOF] → Plotly x=COF, y=DOF, z=POF로 옮겨 그리기만 한다.
const STATUS_ORDER: EquipmentStatus[] = ["normal", "review", "replace"];
function buildBoundaryTraces(): Data[] {
  const segments = boundarySegments();
  return STATUS_ORDER.map((status) => {
    const x: (number | null)[] = [];
    const y: (number | null)[] = [];
    const z: (number | null)[] = [];
    for (const [a, b] of segments[status]) {
      x.push(a[1], b[1], null);
      y.push(a[2], b[2], null);
      z.push(a[0], b[0], null);
    }
    return {
      type: "scatter3d",
      mode: "lines",
      x,
      y,
      z,
      line: { color: statusColor(status), width: 3 },
      hoverinfo: "skip",
      showlegend: false,
    } as Data;
  });
}

const cardStyle = computed(() => {
  const width = plotEl.value?.clientWidth ?? 0;
  const height = plotEl.value?.clientHeight ?? 0;
  const maxLeft = Math.max(width - CARD_WIDTH - 4, 4);
  const maxTop = Math.max(height - CARD_HEIGHT - 4, 4);
  const left = Math.min(Math.max(cursorPos.value.x + 16, 4), maxLeft);
  const top = Math.min(Math.max(cursorPos.value.y + 16, 4), maxTop);
  const color = hoveredItem.value ? statusColor(hoveredItem.value.status) : "#1a2230";
  return { left: `${left}px`, top: `${top}px`, borderColor: color };
});

// 정상/교체검토/즉시교체 설비를 별도 trace로 그려, 범례에서 각각 독립적으로 켜고 끌 수 있게 한다.
// 3D는 x=COF · y=DOF · z=POF(Stage 28), 평면은 x=COF 또는 DOF · y=POF. 평면에서는 안 보이는 축이 60 이하인 설비를
// 같은 유형 모양의 빈 점(-open)으로 그려, 완화 기준(50/30)이 누구에게 적용되는지 보이게 한다.
function buildMarkerTrace(
  groupList: EquipmentSummary[],
  name: string,
  color: string,
  size: number,
  selectedId: number | null,
  selectionExists: boolean,
  codes: string[],
  view: ChartView,
): Data {
  const selectedIndex = selectedId === null ? -1 : groupList.findIndex((item) => item.equipment_id === selectedId);

  const common = {
    mode: "markers",
    name,
    showlegend: true,
    text: groupList.map((item) => item.equipment_name),
    customdata: groupList.map((item) => item.equipment_id),
    // 네이티브 호버 라벨은 쓰지 않는다 — 커스텀 오버레이 카드로 완전히 대체한다.
    // (Plotly의 loneHover/hovertemplateString 렌더링 경로 자체를 타지 않게 됨)
    hoverinfo: "none",
  };

  let trace: Record<string, unknown>;
  if (view === "3d") {
    trace = {
      ...common,
      type: "scatter3d",
      x: groupList.map((item) => clampScore(item.cof)),
      y: groupList.map((item) => clampScore(item.dof)),
      z: groupList.map((item) => clampScore(item.pof)),
      marker: {
        // Plotly gl3d는 marker.size가 스칼라일 때와 배열일 때 크기 산정 방식이 달라
        // 눈에 띄게 다르게 보인다. 분리 전(단일 trace, 배열 크기)과 동일하게 보이도록
        // 그룹 내 모든 점에 같은 값을 반복한 배열로 넘긴다.
        size: groupList.map(() => size),
        symbol: groupList.map((item) => symbolFor(codes, item.ef_code)),
        color,
        line: { color: "#fff", width: 1 },
      },
    };
  } else {
    const points = planePoints(groupList, view);
    trace = {
      ...common,
      type: "scatter",
      x: points.map((p) => p.x),
      y: points.map((p) => p.y),
      marker: {
        size: size + 2,
        symbol: points.map((p) => symbolFor(codes, p.item.ef_code) + (p.relaxedAxis ? "" : "-open")),
        color,
        // 빈 점은 테두리가 곧 점이라 상태색·두껍게, 속 찬 점은 흰 테두리
        line: { color: points.map((p) => (p.relaxedAxis ? "#fff" : color)), width: points.map((p) => (p.relaxedAxis ? 1 : 2)) },
      },
    };
  }

  // 선택된 설비가 (어느 trace든) 실제로 존재할 때만 강조/흐림을 적용한다.
  // 이 그룹에 없으면 selectedpoints:[]가 되어 이 trace 전체가 흐려진다.
  if (selectionExists) {
    trace.selectedpoints = selectedIndex >= 0 ? [selectedIndex] : [];
    // 고른 점도 상태색·모양을 그대로 둔다(색을 덮으면 판정 구분이 사라짐) — 평면은 따로 고리(buildSelectionRing)로 표시
    trace.selected = { marker: { size: view === "3d" ? 16 : 14, opacity: 1 } };
    trace.unselected = { marker: { opacity: 0.35 } };
  }

  return trace as Data;
}

// 평면 보기에서 고른 점 둘레 고리 — 흰 틈 + 진한 남색 테두리(5개년 예측 분포의 고른 칸 표시와 같은 모양).
// hoverinfo "skip"이라 마우스 올림·클릭을 받지 않아 아래 점이 그대로 선택된다.
function buildSelectionRing(list: EquipmentSummary[], selectedId: number | null, axis: PlaneAxis): Data[] {
  const item = selectedId === null ? undefined : list.find((eq) => eq.equipment_id === selectedId);
  if (!item) return [];
  const [p] = planePoints([item], axis);
  const ring = (size: number, color: string, width: number): Data =>
    ({
      type: "scatter",
      mode: "markers",
      x: [p.x],
      y: [p.y],
      showlegend: false,
      hoverinfo: "skip",
      marker: { symbol: "circle-open", size, color, line: { color, width } },
    }) as Data;
  return [ring(21, "#ffffff", 3), ring(26, "#1a2230", 2.5)];
}

function groupByStatus(list: EquipmentSummary[], status: EquipmentStatus): EquipmentSummary[] {
  return list.filter((item) => item.status === status);
}

function buildTraces(list: EquipmentSummary[], selectedId: number | null, view: ChartView): Data[] {
  const normalList = groupByStatus(list, "normal");
  const reviewList = groupByStatus(list, "review");
  const replaceList = groupByStatus(list, "replace");
  const selectionExists = selectedId !== null && list.some((item) => item.equipment_id === selectedId);
  const codes = typeCodes(list);

  const markers = [
    buildMarkerTrace(normalList, `정상 설비 : ${normalList.length} 건`, statusColor("normal"), 7, selectedId, selectionExists, codes, view),
    buildMarkerTrace(reviewList, `교체검토 필요설비 : ${reviewList.length} 건`, statusColor("review"), 8, selectedId, selectionExists, codes, view),
    buildMarkerTrace(replaceList, `즉시교체 필요설비 : ${replaceList.length} 건`, statusColor("replace"), 9, selectedId, selectionExists, codes, view),
  ];
  if (view !== "3d") return [...markers, ...buildSelectionRing(list, selectedId, view)];

  return [...buildBoundaryTraces(), ...markers];
}

const AXIS_STYLE = { range: [0, 100], backgroundcolor: "#F4F5F7", gridcolor: "#E2E5EA", zerolinecolor: "#C7CCD3" };

// 3D 시작 상자 배율: 칸 폭이 SCENE_FULL_WIDTH 이상이면 최대, 좁으면 폭에 비례해 줄인다(칸 높이 480px 기준 값).
const SCENE_RATIO_MAX = 1.2;
const SCENE_FULL_WIDTH = 560;

function sceneRatio(width: number): number {
  if (!width) return SCENE_RATIO_MAX;
  return Math.round(SCENE_RATIO_MAX * Math.min(1, width / SCENE_FULL_WIDTH) * 100) / 100;
}

const layout3d: Partial<Layout> = {
  autosize: true,
  margin: { l: 0, r: 0, t: 10, b: 0 },
  paper_bgcolor: "rgba(0,0,0,0)",
  // 범례는 그림 안 오른쪽 위에 겹쳐 둔다 — 기본 위치(바깥 오른쪽)면 Plotly가 범례 폭만큼 3D 영역을 줄여
  // 그림이 왼쪽으로 쏠리고, 키우면 오른쪽이 잘린다(2026-12-17).
  legend: { x: 1, xanchor: "right", y: 1, yanchor: "top", bgcolor: "rgba(255,255,255,0.7)" },
  scene: {
    // Stage 28: POF를 세로(z)로 세우고, 바닥(COF·DOF)을 비스듬히 내려다보는 각도로 시작한다(center→eye = (-0.75, -1.28, 0.75)).
    // 시작 크기는 상자 배율 aspectratio로 정한다(2026-12-17) — 직교 투영은 칸 높이에 맞춰 그리고 center→eye 거리로는 크기가 바뀌지 않는다.
    // 칸 폭이 넉넉하면 SCENE_RATIO_MAX, 좁으면 폭에 맞춰 줄여 축 제목·눈금이 잘리지 않게 한다(sceneRatio).
    // center·eye를 같은 만큼 COF−·DOF+ 쪽으로 조금 옮겨(각도 유지) 그림이 칸 가운데에 오게 한다.
    aspectmode: "manual",
    aspectratio: { x: SCENE_RATIO_MAX, y: SCENE_RATIO_MAX, z: SCENE_RATIO_MAX },
    xaxis: { title: { text: `COF(${AXIS_NAME.cof})` }, ...AXIS_STYLE },
    yaxis: { title: { text: `DOF(${AXIS_NAME.dof})` }, ...AXIS_STYLE },
    zaxis: { title: { text: `POF(${AXIS_NAME.pof})` }, ...AXIS_STYLE },
    // 원근 투영(perspective)은 스크롤 확대가 카메라를 시선 방향으로 실제로 이동시키는 방식이라
    // 여러 번 스크롤하면 회전이 섞인 것처럼 느껴지는 부작용이 있다. 직교 투영(orthographic)은
    // 확대가 순수한 배율 변경이라 이 문제가 없다.
    // (plotly.js 타입 정의에 projection이 아직 없어 캐스팅— 런타임에는 정식 지원되는 옵션)
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    camera: { eye: { x: -0.81, y: -1.245, z: 0.71 }, center: { x: -0.06, y: 0.035, z: -0.04 }, projection: { type: "orthographic" } } as any,
  },
};

// 평면 보기(Stage 28): 판정 구역 색 띠 + 기본 기준 실선(60/40) + 가로축 60 초과 구역의 완화 기준 점선(50/30).
// 두 축은 범위·눈금 길이가 같다(2026-12-17 — 세로축 scaleanchor x · scaleratio 1, 칸 가운데 정사각형, 칸 높이는 3D와 같은 480px).
const X_RANGE: [number, number] = [-4, 104];
const Y_RANGE: [number, number] = [-4, 104];
const BAND = { normal: "#E4F3EA", review: "#FCEFD8", replace: "#FBE7E4" };
const ZONE_FILL = "rgba(31, 95, 168, 0.06)";

function axisTitle(axis: PlaneAxis | "pof"): string {
  return `${axis.toUpperCase()}(${AXIS_NAME[axis]})`;
}

function planeLayout(list: EquipmentSummary[], axis: PlaneAxis): Partial<Layout> {
  const stats = planeStats(list, axis);
  const [x0, x1] = X_RANGE;
  const rect = (xa: number, xb: number, ya: number, yb: number, fill: string) => ({
    type: "rect" as const, layer: "below" as const, x0: xa, x1: xb, y0: ya, y1: yb, fillcolor: fill, line: { width: 0 },
  });
  const hline = (y: number, xa: number, color: string, dash: "solid" | "dash") => ({
    type: "line" as const, x0: xa, x1: x1, y0: y, y1: y, line: { color, width: 1.5, dash },
  });
  const note = (x: number, y: number, text: string, color: string, xanchor: "left" | "right", yanchor: "top" | "bottom") => ({
    x, y, text, showarrow: false, xanchor, yanchor, font: { size: 11, color }, bgcolor: "rgba(255,255,255,0.75)", borderpad: 2,
  });
  const other = otherAxis(axis).toUpperCase();
  const annotations = [
    note(x0 + 1, Y_RANGE[1] - 1, `정상 · POF ${NORMAL_BAR} 초과`, "#146b45", "left", "top"),
    note(x0 + 1, NORMAL_BAR - 1, `교체검토 · ${REPLACE_BAR}~${NORMAL_BAR}`, "#7a4f00", "left", "top"),
    note(x0 + 1, REPLACE_BAR - 1, `즉시교체 · ${REPLACE_BAR} 미만`, "#a12e22", "left", "top"),
    note(x1 - 0.5, RELAXED_NORMAL_BAR, `완화 ${RELAXED_NORMAL_BAR}`, "#146b45", "right", "bottom"),
    note(x1 - 0.5, RELAXED_REPLACE_BAR, `완화 ${RELAXED_REPLACE_BAR}`, "#7a4f00", "right", "bottom"),
    // 구역 이름만 — 자세한 뜻은 마우스 설명과 차트 아래 속 찬 점/빈 점 설명(2026-12-17 A안)
    {
      ...note(RELAX_AXIS_BAR + 1, Y_RANGE[1] - 1, "완화 구역", "#174a85", "left", "top"),
      hovertext: `${axis.toUpperCase()} ${RELAX_AXIS_BAR} 초과 구역 — ${other}도 ${RELAX_AXIS_BAR} 초과인 설비(속 찬 점)는 완화 기준 ${RELAXED_NORMAL_BAR}/${RELAXED_REPLACE_BAR}, 아니면(빈 점) 기본 기준 ${NORMAL_BAR}/${REPLACE_BAR}`,
    },
  ];
  if (stats.zeroOrBelow > 0) {
    annotations.push(note(x0 + 1, 2, `POF 0 이하 ${stats.zeroOrBelow}대는 0선에 모아 표시`, "#4a5361", "left", "bottom"));
  }
  return {
    autosize: true,
    margin: { l: 56, r: 12, t: 12, b: 44 },
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "#fff",
    showlegend: false,
    hovermode: "closest",
    dragmode: "pan",
    xaxis: {
      title: { text: axisTitle(axis) }, range: X_RANGE, tickvals: [0, 20, 40, 60, 80, 100], zeroline: false,
      gridcolor: "rgba(255,255,255,0.9)", showline: true, linecolor: "#8891a0",
      constrain: "domain", // 정사각형으로 줄인 그래프를 칸 가운데에(범위는 그대로)
    },
    yaxis: {
      title: { text: axisTitle("pof") }, range: Y_RANGE, tickvals: [0, 20, 40, 60, 80, 100], zeroline: false,
      gridcolor: "rgba(255,255,255,0.9)", showline: true, linecolor: "#8891a0",
      scaleanchor: "x", scaleratio: 1, constrain: "domain",
    },
    shapes: [
      rect(x0, x1, NORMAL_BAR, Y_RANGE[1], BAND.normal),
      rect(x0, x1, REPLACE_BAR, NORMAL_BAR, BAND.review),
      rect(x0, x1, Y_RANGE[0], REPLACE_BAR, BAND.replace),
      rect(RELAX_AXIS_BAR, x1, Y_RANGE[0], Y_RANGE[1], ZONE_FILL),
      { type: "line", x0: RELAX_AXIS_BAR, x1: RELAX_AXIS_BAR, y0: Y_RANGE[0], y1: Y_RANGE[1], line: { color: "rgba(31,95,168,0.45)", width: 1, dash: "dot" } },
      hline(NORMAL_BAR, x0, statusColor("normal"), "solid"),
      hline(REPLACE_BAR, x0, statusColor("review"), "solid"),
      hline(RELAXED_NORMAL_BAR, RELAX_AXIS_BAR, statusColor("normal"), "dash"),
      hline(RELAXED_REPLACE_BAR, RELAX_AXIS_BAR, statusColor("review"), "dash"),
    ],
    annotations,
  } as Partial<Layout>;
}

const config = { displayModeBar: false, responsive: true };

const view = ref<ChartView>(loadChartView());

function selectView(next: ChartView) {
  if (next === view.value) return;
  view.value = next;
  saveChartView(next);
}

function onContainerMouseMove(event: MouseEvent) {
  if (!plotEl.value) return;
  const rect = plotEl.value.getBoundingClientRect();
  cursorPos.value = { x: event.clientX - rect.left, y: event.clientY - rect.top };
}

function currentLayout(): Partial<Layout> {
  if (view.value !== "3d") return planeLayout(props.equipmentList, view.value);
  const r = sceneRatio(plotEl.value?.clientWidth ?? 0);
  return { ...layout3d, scene: { ...layout3d.scene, aspectratio: { x: r, y: r, z: r } } };
}

function detachPlot() {
  if (!gd) return;
  gd.removeAllListeners("plotly_click");
  gd.removeAllListeners("plotly_hover");
  gd.removeAllListeners("plotly_unhover");
  Plotly.purge(gd);
  gd = null;
}

// 3D ↔ 평면은 그림 설정(scene / xaxis·yaxis)이 달라 지우고 새로 그린다. 같은 보기 안의 데이터·선택 변경은 react로 갱신.
async function drawPlot() {
  if (!plotEl.value) return;
  detachPlot();
  hovering.value = false;
  hoveredItem.value = null;
  const plot = await Plotly.newPlot(plotEl.value, buildTraces(props.equipmentList, props.selectedId, view.value), currentLayout(), config);
  gd = plot;
  plot.on("plotly_click", (event) => {
    const id = event.points?.[0]?.customdata;
    if (typeof id === "number") emit("select", id);
  });
  plot.on("plotly_hover", (event) => {
    hovering.value = true;
    const id = event.points?.[0]?.customdata;
    const resolvedId = typeof id === "number" ? id : null;
    const item = resolvedId !== null ? (props.equipmentList.find((eq) => eq.equipment_id === resolvedId) ?? null) : null;
    hoveredItem.value = item;
    emit("hover", resolvedId);
  });
  plot.on("plotly_unhover", () => {
    hovering.value = false;
    hoveredItem.value = null;
    emit("hover", null);
  });
}

onMounted(async () => {
  if (!plotEl.value) return;
  plotEl.value.addEventListener("mousemove", onContainerMouseMove);
  await drawPlot();
});

watch(
  [() => props.equipmentList, () => props.selectedId],
  ([list, selectedId]) => {
    if (gd) {
      hoveredItem.value = null;
      Plotly.react(gd, buildTraces(list, selectedId, view.value), currentLayout(), config);
    }
  },
);

watch(view, () => {
  emit("hover", null);
  void drawPlot();
});

onUnmounted(() => {
  plotEl.value?.removeEventListener("mousemove", onContainerMouseMove);
  detachPlot();
});

const normalCount = computed(() => groupByStatus(props.equipmentList, "normal").length);
const reviewCount = computed(() => groupByStatus(props.equipmentList, "review").length);
const replaceCount = computed(() => groupByStatus(props.equipmentList, "replace").length);
const viewHint = computed(() =>
  view.value === "3d"
    ? "드래그로 회전 · 오른쪽 드래그로 이동 · 스크롤로 확대/축소 · 점 클릭 시 설비 선택 · 초록 선 = 정상 경계 · 노랑 선 = 교체검토 경계 · 빨강 선 = 즉시교체 구역 테두리(겹치는 선은 정상 > 교체검토 우선) · 위로 갈수록 POF(설비상태)가 좋음"
    : `드래그로 이동 · 스크롤로 확대/축소 · 더블클릭으로 처음 크기 · 점 클릭 시 설비 선택 · 색 띠 = 판정 구역 · 실선 ${NORMAL_BAR}/${REPLACE_BAR} = 기본 기준 · 점선 = 완화 기준`,
);
// 평면 보기 전용 범례 — 속 찬 점/빈 점이 무엇을 뜻하는지(안 보이는 축 기준)
const fillLegend = computed(() => {
  if (view.value === "3d") return null;
  const hidden = otherAxis(view.value).toUpperCase();
  const shown = view.value.toUpperCase();
  return {
    filled: `속 찬 점: ${hidden}도 ${RELAX_AXIS_BAR} 초과 → 완화 구역(${shown} ${RELAX_AXIS_BAR} 초과)에서 점선 ${RELAXED_NORMAL_BAR}/${RELAXED_REPLACE_BAR} 적용`,
    hollow: `빈 점: ${hidden} ${RELAX_AXIS_BAR} 이하 → 실선 ${NORMAL_BAR}/${REPLACE_BAR} 적용`,
  };
});
// 마우스 올림 카드의 "적용 기준" — 판정에 실제로 쓰인 기준(세 보기 공통)
const hoveredCriteria = computed(() => {
  const item = hoveredItem.value;
  if (!item) return "";
  return isRelaxed(item)
    ? `적용 기준: 완화(정상 >${RELAXED_NORMAL_BAR} / 즉시교체 <${RELAXED_REPLACE_BAR})`
    : `적용 기준: 기본(정상 >${NORMAL_BAR} / 즉시교체 <${REPLACE_BAR})`;
});
// 두 가지 이상 유형이 섞여 있을 때만 "모양 = 설비유형" 범례를 보여준다.
const typeLegend = computed(() => {
  const codes = typeCodes(props.equipmentList);
  if (codes.length < 2) return "";
  return codes.map((code) => `${TYPE_GLYPHS[symbolFor(codes, code)]} ${props.typeNames[code] ?? code}`).join("  ");
});
</script>

<template>
  <div>
    <div class="view-bar">
      <div class="view-tabs" role="tablist" aria-label="분포도 보기">
        <button
          v-for="v in CHART_VIEWS"
          :key="v.key"
          type="button"
          role="tab"
          class="view-tab"
          :class="{ active: view === v.key }"
          :aria-selected="view === v.key"
          @click="selectView(v.key)"
        >
          {{ v.label }}
        </button>
      </div>
    </div>
    <div class="chart-wrap">
      <div ref="plotEl" :style="{ width: '100%', height: '480px', cursor: hovering ? 'pointer' : 'default' }"></div>

      <div v-if="hoveredItem" class="hover-card" :style="cardStyle">
        <div class="hc-head">
          <span class="hc-dot" :style="{ background: statusColor(hoveredItem.status) }"></span>
          <span class="hc-name">{{ hoveredItem.equipment_name }}</span>
          <span class="hc-score">{{ hoveredItem.total_score.toFixed(1) }}점</span>
        </div>
        <div class="hc-status" :style="{ color: statusColor(hoveredItem.status) }">
          {{ statusLabel(hoveredItem.status) }} · {{ typeNames[hoveredItem.ef_code] ?? hoveredItem.ef_code }}
        </div>
        <div class="hc-axes">POF {{ formatScore(hoveredItem.pof) }} · COF {{ formatScore(hoveredItem.cof) }} · DOF {{ formatScore(hoveredItem.dof) }}</div>
        <div class="hc-criteria">{{ hoveredCriteria }}</div>
      </div>
    </div>

    <div style="font-size: 11px; color: #8891a0; padding: 0 8px 6px">
      ● 정상 {{ normalCount }}대&nbsp;&nbsp;● 교체검토 필요설비 {{ reviewCount }}대&nbsp;&nbsp;● 즉시교체 필요설비 {{ replaceCount }}대<template v-if="typeLegend"> · 모양: {{ typeLegend }}</template> · {{ viewHint }}
    </div>
    <div v-if="fillLegend" class="fill-legend">
      <span><b aria-hidden="true">●</b> {{ fillLegend.filled }}</span>
      <span><b aria-hidden="true">○</b> {{ fillLegend.hollow }}</span>
    </div>
  </div>
</template>

<style scoped>
.view-bar {
  display: flex;
  justify-content: flex-end;
  padding: 0 8px 4px;
}
.view-tabs {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 3px;
  background: #eef1f5;
  border-radius: 9px;
}
.view-tab {
  min-height: 32px;
  padding: 0 12px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: #4a5361;
  font: 600 12px "IBM Plex Sans KR", "IBM Plex Sans", system-ui, sans-serif;
  cursor: pointer;
}
.view-tab:hover {
  color: #1f5fa8;
}
.view-tab.active {
  background: #fff;
  color: #1f5fa8;
  box-shadow: 0 1px 3px rgba(26, 34, 48, 0.18);
}
.view-tab:focus-visible {
  outline: 2px solid #1f5fa8;
  outline-offset: 1px;
}
.chart-wrap {
  position: relative;
}
.hover-card {
  position: absolute;
  width: 192px;
  background: #fff;
  border: 1px solid #1a2230;
  border-radius: 9px;
  padding: 11px 14px;
  box-shadow: 0 8px 18px rgba(0, 0, 0, 0.14);
  pointer-events: none;
  font-family: "IBM Plex Sans", system-ui, sans-serif;
}
.hc-head {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: #4a5361;
  margin-bottom: 6px;
}
.hc-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex: 0 0 auto;
}
.hc-name {
  font-weight: 700;
  color: #1a2230;
}
.hc-score {
  margin-left: auto;
  font-family: "IBM Plex Mono", ui-monospace, monospace;
}
.hc-status {
  font-size: 15px;
  font-weight: 700;
  margin-bottom: 6px;
}
.hc-axes {
  font-size: 11px;
  font-family: "IBM Plex Mono", ui-monospace, monospace;
  color: #4a5361;
  opacity: 0.85;
  border-top: 1px solid rgba(0, 0, 0, 0.08);
  padding-top: 6px;
}
.hc-criteria {
  margin-top: 4px;
  font-size: 11px;
  color: #4a5361;
}
.fill-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  padding: 0 8px 8px;
  font-size: 11px;
  color: #4a5361;
}
.fill-legend b {
  color: #1a2230;
  font-weight: 400;
  margin-right: 2px;
}
</style>
