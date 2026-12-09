// 설비 목록 정렬(2026-12-08 안 B) — 기준(종합점수·POF·COF·DOF·설비명) + 방향(낮은순/높은순, 설비명은 오름/내림차순).
// 값이 같으면 종합점수 낮은순 → 설비명 오름차순으로 순서를 고정한다(다시 그려도 순서가 흔들리지 않게).
import type { EquipmentSummary } from "../types/equipment";
import { AXIS_NAME } from "./formatValue";

export type SortField = "total_score" | "pof" | "cof" | "dof" | "equipment_name";
export type SortDir = "asc" | "desc";

export const SORT_FIELDS: { value: SortField; label: string }[] = [
  { value: "total_score", label: "종합점수" },
  { value: "pof", label: `POF(${AXIS_NAME.pof})` },
  { value: "cof", label: `COF(${AXIS_NAME.cof})` },
  { value: "dof", label: `DOF(${AXIS_NAME.dof})` },
  { value: "equipment_name", label: "설비명" },
];

export const DEFAULT_SORT: { field: SortField; dir: SortDir } = { field: "total_score", dir: "asc" };

/** 방향 글자 — 점수는 낮은순/높은순, 설비명은 오름차순/내림차순. */
export function dirLabel(field: SortField, dir: SortDir): string {
  if (field === "equipment_name") return dir === "asc" ? "오름차순" : "내림차순";
  return dir === "asc" ? "낮은순" : "높은순";
}

/** 목록 위 안내 문구용 — 예: "POF(설비상태) 낮은순". */
export function sortLabel(field: SortField, dir: SortDir): string {
  const name = SORT_FIELDS.find((f) => f.value === field)?.label ?? field;
  return `${name} ${dirLabel(field, dir)}`;
}

function tieBreak(a: EquipmentSummary, b: EquipmentSummary): number {
  return a.total_score - b.total_score || a.equipment_name.localeCompare(b.equipment_name);
}

export function sortEquipment(list: readonly EquipmentSummary[], field: SortField, dir: SortDir): EquipmentSummary[] {
  const sign = dir === "asc" ? 1 : -1;
  return [...list].sort((a, b) => {
    const primary =
      field === "equipment_name" ? a.equipment_name.localeCompare(b.equipment_name) : a[field] - b[field];
    return sign * primary || tieBreak(a, b);
  });
}
