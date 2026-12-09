// 대시보드 "5개년 POF(설비상태) 예측 분포"(Stage 26-2, 시안 수정안 A) 계산 — 화면은 이 결과를 그리기만 한다.
// - 연도별 상태 수(세로 누적 기둥), 설비유형별/사업장별 × 연도 표(숫자 기준은 고른 상태, 기본 즉시교체)
// - 선택: 기둥·표 칸 = {연도, 상태} 한 칸, 표의 줄 = 묶음(설비유형 또는 사업장). 목록은 두 조건을 모두 만족하는 설비.
//   아무 칸도 안 골랐으면 "변화 예상 설비"(5년 안에 판정이 바뀌는 설비).
import type { EquipmentStatus, ProjectionSummaryItem } from "../types/equipment";

export const STATUSES: EquipmentStatus[] = ["normal", "review", "replace"];
export type GroupMode = "type" | "site";
export interface CellPick {
  year: number;
  status: EquipmentStatus;
}
export interface GroupPick {
  mode: GroupMode;
  key: string;
}
export interface MatrixRow {
  key: string;
  label: string;
  total: number;
  values: number[];
  delta: number;
}

const RANK: Record<EquipmentStatus, number> = { normal: 0, review: 1, replace: 2 };

/** 연도 칸 이름 — 0년차는 "올해", 그 뒤는 실제 연도(점수 기준일 기준). */
export function yearLabels(baseDate: string | null, years: number): string[] {
  const base = baseDate ? Number(baseDate.slice(0, 4)) : new Date().getFullYear();
  return Array.from({ length: years + 1 }, (_, y) => (y === 0 ? "올해" : String(base + y)));
}

export function statusCounts(items: ProjectionSummaryItem[], years: number): Record<EquipmentStatus, number[]> {
  const out = { normal: Array(years + 1).fill(0), review: Array(years + 1).fill(0), replace: Array(years + 1).fill(0) };
  for (const item of items) item.statuses.forEach((s, y) => (out[s][y] += 1));
  return out;
}

/** 표를 보여줄 묶음 — 보이는 설비에 사업장(설비유형)이 2개 이상일 때만. 설비유형을 먼저(기본 탭). */
export function groupModes(items: ProjectionSummaryItem[]): GroupMode[] {
  const modes: GroupMode[] = [];
  if (new Set(items.map((i) => i.ef_code)).size > 1) modes.push("type");
  if (new Set(items.map((i) => i.factory_code)).size > 1) modes.push("site");
  return modes;
}

function groupKey(item: ProjectionSummaryItem, mode: GroupMode): string {
  return mode === "type" ? item.ef_code : item.factory_code;
}

/** 묶음 × 연도 표 — 값은 그 해 status인 설비 수. 설비유형은 코드순(EF1~), 사업장은 이름순. */
export function groupMatrix(items: ProjectionSummaryItem[], mode: GroupMode, status: EquipmentStatus, years: number): MatrixRow[] {
  const rows = new Map<string, MatrixRow>();
  for (const item of items) {
    const key = groupKey(item, mode);
    let row = rows.get(key);
    if (!row) {
      row = { key, label: mode === "type" ? item.ef_name : key, total: 0, values: Array(years + 1).fill(0), delta: 0 };
      rows.set(key, row);
    }
    row.total += 1;
    item.statuses.forEach((s, y) => {
      if (s === status) row!.values[y] += 1;
    });
  }
  return [...rows.values()]
    .map((r) => ({ ...r, delta: r.values[years] - r.values[0] }))
    .sort((a, b) => a.key.localeCompare(b.key, undefined, { numeric: true }));
}

/** 목록 — 고른 칸(연도·상태)과 묶음을 모두 만족하는 설비. 칸을 안 골랐으면 변화 예상 설비. */
export function pickItems(items: ProjectionSummaryItem[], cell: CellPick | null, group: GroupPick | null): ProjectionSummaryItem[] {
  let list = group ? items.filter((i) => groupKey(i, group.mode) === group.key) : items;
  list = cell ? list.filter((i) => i.statuses[cell.year] === cell.status) : list.filter((i) => i.first_change !== null);
  const last = (i: ProjectionSummaryItem) => i.statuses.length - 1;
  return [...list].sort(
    (a, b) =>
      (a.first_change ?? 99) - (b.first_change ?? 99) ||
      RANK[b.statuses[last(b)]] - RANK[a.statuses[last(a)]] ||
      a.pof[last(a)] - b.pof[last(b)] ||
      a.equipment_name.localeCompare(b.equipment_name),
  );
}

export function trendCounts(items: ProjectionSummaryItem[]): { worse: number; better: number } {
  return {
    worse: items.filter((i) => i.trend === "worse" || i.trend === "mixed").length,
    better: items.filter((i) => i.trend === "better" || i.trend === "mixed").length,
  };
}
