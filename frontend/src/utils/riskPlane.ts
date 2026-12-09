import type { EquipmentStatus, EquipmentSummary } from "../types/equipment";

// 분포도 판정 기준(Stage 28). backend app/services/equipment_service.py의 classify_status와 반드시 같아야 한다 —
// COF·DOF가 둘 다 60 초과면 완화 기준(정상 >50 / 즉시교체 <30), 아니면 기본 기준(정상 >60 / 즉시교체 <40).
export const NORMAL_BAR = 60;
export const REPLACE_BAR = 40;
export const RELAXED_NORMAL_BAR = 50;
export const RELAXED_REPLACE_BAR = 30;
export const RELAX_AXIS_BAR = 60;

export type PlaneAxis = "cof" | "dof";
export type ChartView = "3d" | PlaneAxis;

export const CHART_VIEWS: { key: ChartView; label: string }[] = [
  { key: "3d", label: "3D 보기" },
  { key: "cof", label: "POF·COF 평면" },
  { key: "dof", label: "POF·DOF 평면" },
];

// 실데이터에선 점수가 0 미만이 될 수 있다(원본 공식대로 저장) — 표시만 0~100으로 자른다.
export function clampScore(value: number): number {
  return Math.max(0, Math.min(100, value));
}

/** 완화 기준(50/30)이 적용되는 설비 — COF·DOF 모두 60 초과 */
export function isRelaxed(item: EquipmentSummary): boolean {
  return item.cof > RELAX_AXIS_BAR && item.dof > RELAX_AXIS_BAR;
}

export function otherAxis(axis: PlaneAxis): PlaneAxis {
  return axis === "cof" ? "dof" : "cof";
}

export interface PlanePoint {
  item: EquipmentSummary;
  x: number;
  y: number;
  /** 평면에 안 보이는 축도 60 초과 — 가로축도 60 초과면 완화 기준(50/30)이 적용되는 설비. 속 찬 점으로 그린다. */
  relaxedAxis: boolean;
}

export function planePoints(list: EquipmentSummary[], axis: PlaneAxis): PlanePoint[] {
  const other = otherAxis(axis);
  return list.map((item) => ({
    item,
    x: clampScore(item[axis]),
    y: clampScore(item.pof),
    relaxedAxis: item[other] > RELAX_AXIS_BAR,
  }));
}

export interface PlaneStats {
  /** POF 0 이하 — 평면에서는 0선에 겹쳐 그려진다 */
  zeroOrBelow: number;
  /** 가로축 60 초과 구역의 설비 수 */
  zone: number;
  /** 그중 완화 기준이 적용되는 설비 수(COF·DOF 모두 60 초과) */
  relaxed: number;
}

export function planeStats(list: EquipmentSummary[], axis: PlaneAxis): PlaneStats {
  const other = otherAxis(axis);
  let zeroOrBelow = 0;
  let zone = 0;
  let relaxed = 0;
  for (const item of list) {
    if (item.pof <= 0) zeroOrBelow += 1;
    if (item[axis] > RELAX_AXIS_BAR) {
      zone += 1;
      if (item[other] > RELAX_AXIS_BAR) relaxed += 1;
    }
  }
  return { zeroOrBelow, zone, relaxed };
}

// 마지막에 고른 보기는 이 브라우저에만 기억한다(저장이 막힌 환경이면 3D로 시작).
const VIEW_KEY = "eflms.riskChartView";

export function loadChartView(): ChartView {
  try {
    const saved = localStorage.getItem(VIEW_KEY);
    return CHART_VIEWS.some((v) => v.key === saved) ? (saved as ChartView) : "3d";
  } catch {
    return "3d";
  }
}

export function saveChartView(view: ChartView): void {
  try {
    localStorage.setItem(VIEW_KEY, view);
  } catch {
    // 저장이 막혀도 화면 동작에는 영향 없음
  }
}

// ── 3D 판정 경계 테두리(Stage 28 덧붙임) ──────────────────────────────────────────────
// 세 구역을 칸(격자) 단위 입체로 보고, 입체의 "꺾이는 모서리"만 선으로 뽑는다.
// - 정상 입체: POF가 정상 기준(구석은 완화 50, 아니면 60) 이상인 칸
// - 교체검토 입체: POF가 즉시교체 기준(구석 30, 아니면 40) 이상인 칸(정상 구역 포함 — 예전 노랑 상자와 같은 모양)
// - 즉시교체 입체: POF가 즉시교체 기준 이하인 칸
// 선은 모두 격자 한 칸 길이 조각이라, 길이가 다르게 겹치던 모서리 기둥(예: 정상 60~100 / 교체검토 40~100)도
// 같은 조각으로 나뉜다. 같은 조각은 정상 > 교체검토 > 즉시교체 순으로 한 색만 남겨, 보는 각도와 관계없이 색이 하나다.
export type Pt3 = [number, number, number]; // [POF, COF, DOF]
export type Segment = [Pt3, Pt3];

const POF_GRID = [0, RELAXED_REPLACE_BAR, REPLACE_BAR, RELAXED_NORMAL_BAR, NORMAL_BAR, 100];
const AXIS_GRID = [0, RELAX_AXIS_BAR, 100];
const GRIDS = [POF_GRID, AXIS_GRID, AXIS_GRID];

type CellTest = (pofLow: number, pofHigh: number, corner: boolean) => boolean;
const SOLIDS: { status: EquipmentStatus; inside: CellTest }[] = [
  { status: "normal", inside: (lo, _hi, c) => lo >= (c ? RELAXED_NORMAL_BAR : NORMAL_BAR) },
  { status: "review", inside: (lo, _hi, c) => lo >= (c ? RELAXED_REPLACE_BAR : REPLACE_BAR) },
  { status: "replace", inside: (_lo, hi, c) => hi <= (c ? RELAXED_REPLACE_BAR : REPLACE_BAR) },
];

function cellInside(test: CellTest, idx: number[]): boolean {
  if (idx.some((v, axis) => v < 0 || v >= GRIDS[axis].length - 1)) return false;
  const corner = AXIS_GRID[idx[1]] >= RELAX_AXIS_BAR && AXIS_GRID[idx[2]] >= RELAX_AXIS_BAR;
  return test(POF_GRID[idx[0]], POF_GRID[idx[0] + 1], corner);
}

/** 한 입체의 꺾이는 모서리 — 둘레 네 칸 중 안쪽이 1·3칸이거나 대각선 2칸일 때만(평평한 면 위 선은 뺌) */
function creaseSegments(test: CellTest): Segment[] {
  const out: Segment[] = [];
  for (let axis = 0; axis < 3; axis++) {
    const [u, v] = [0, 1, 2].filter((a) => a !== axis);
    for (let i = 0; i < GRIDS[axis].length - 1; i++) {
      for (let j = 0; j < GRIDS[u].length; j++) {
        for (let k = 0; k < GRIDS[v].length; k++) {
          const around = [
            [j - 1, k - 1],
            [j, k - 1],
            [j, k],
            [j - 1, k],
          ].map(([a, b]) => {
            const idx = [0, 0, 0];
            idx[axis] = i;
            idx[u] = a;
            idx[v] = b;
            return cellInside(test, idx);
          });
          const n = around.filter(Boolean).length;
          const diagonal = n === 2 && around[0] === around[2];
          if (n !== 1 && n !== 3 && !diagonal) continue;
          const a: Pt3 = [0, 0, 0];
          a[u] = GRIDS[u][j];
          a[v] = GRIDS[v][k];
          const b: Pt3 = [...a];
          a[axis] = GRIDS[axis][i];
          b[axis] = GRIDS[axis][i + 1];
          out.push([a, b]);
        }
      }
    }
  }
  return out;
}

function segmentKey([a, b]: Segment): string {
  return `${a.join(",")}|${b.join(",")}`;
}

/** 상태별 경계 테두리 조각 — 겹치는 조각은 정상 > 교체검토 > 즉시교체 하나에만 들어간다 */
export function boundarySegments(): Record<EquipmentStatus, Segment[]> {
  const drawn = new Set<string>();
  const result = { normal: [], review: [], replace: [] } as Record<EquipmentStatus, Segment[]>;
  for (const { status, inside } of SOLIDS) {
    for (const seg of creaseSegments(inside)) {
      const key = segmentKey(seg);
      if (drawn.has(key)) continue;
      drawn.add(key);
      result[status].push(seg);
    }
  }
  return result;
}
