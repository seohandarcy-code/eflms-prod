// 설비 목록 정렬(2026-12-08 안 B) — 기준(설비명·종합점수·POF·COF·DOF) + 방향(낮은순/높은순, 설비명은 오름/내림차순).
// 시작은 설비명 오름차순(2026-12-17). 설비명은 숫자를 크기로 비교한다(eqp2 < eqp10 — compareName).
// 값이 같으면 종합점수 낮은순 → 설비명 오름차순으로 순서를 고정한다(다시 그려도 순서가 흔들리지 않게).
import type { EquipmentSummary } from "../types/equipment";
import { AXIS_NAME } from "./formatValue";

export type SortField = "total_score" | "pof" | "cof" | "dof" | "equipment_name";
export type SortDir = "asc" | "desc";

export const SORT_FIELDS: { value: SortField; label: string }[] = [
  { value: "equipment_name", label: "설비명" },
  { value: "total_score", label: "종합점수" },
  { value: "pof", label: `POF(${AXIS_NAME.pof})` },
  { value: "cof", label: `COF(${AXIS_NAME.cof})` },
  { value: "dof", label: `DOF(${AXIS_NAME.dof})` },
];

export const DEFAULT_SORT: { field: SortField; dir: SortDir } = { field: "equipment_name", dir: "asc" };

/** 설비명 비교 — 숫자는 크기로(eqp2 < eqp10), 대소문자 구분 없이. */
export function compareName(a: string, b: string): number {
  return a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" }) || a.localeCompare(b);
}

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
  return a.total_score - b.total_score || compareName(a.equipment_name, b.equipment_name);
}

export function sortEquipment(list: readonly EquipmentSummary[], field: SortField, dir: SortDir): EquipmentSummary[] {
  const sign = dir === "asc" ? 1 : -1;
  return [...list].sort((a, b) => {
    const primary =
      field === "equipment_name" ? compareName(a.equipment_name, b.equipment_name) : a[field] - b[field];
    return sign * primary || tieBreak(a, b);
  });
}
