import { describe, expect, it } from "vitest";
import type { EquipmentStatus, ProjectionSummaryItem } from "../types/equipment";
import {
  changeCounts,
  groupMatrix,
  groupModes,
  metricTone,
  pickItems,
  statusCounts,
  statusesLabel,
  toggleStatus,
  transitionLabel,
  transitions,
  trendCounts,
  yearLabels,
} from "./projectionDistribution";

const S: Record<string, EquipmentStatus> = { n: "normal", r: "review", x: "replace" };
function item(id: number, ef: string, fac: string, codes: string, pof5 = 50, trend: ProjectionSummaryItem["trend"] = "same"): ProjectionSummaryItem {
  const statuses = codes.split("").map((c) => S[c]);
  const first = statuses.findIndex((s, y) => y > 0 && s !== statuses[y - 1]);
  return {
    equipment_id: id, factory_code: fac, ef_code: ef, ef_name: ef === "EF1" ? "변압기" : "배터리", equipment_name: `E${id}`,
    statuses, pof: [60, 59, 58, 57, 56, pof5], first_change: first === -1 ? null : first, change_labels: [], trend,
  };
}
const items = [
  item(1, "EF1", "H1", "nnrrrr", 56, "worse"),
  item(2, "EF1", "K1", "rrrxxx", 37, "worse"),
  item(3, "EF7", "H1", "rxxxxx", 24, "worse"),
  item(4, "EF7", "K1", "xxxxxx", 10),
  item(5, "EF1", "H1", "nnnnnn", 70),
];

describe("projectionDistribution", () => {
  it("labels years from the score date", () => {
    expect(yearLabels("2026-12-08", 5)).toEqual(["올해", "2027", "2028", "2029", "2030", "2031"]);
  });

  it("counts statuses per year", () => {
    const c = statusCounts(items, 5);
    expect(c.replace).toEqual([1, 2, 2, 3, 3, 3]);
    expect(c.normal[0] + c.review[0] + c.replace[0]).toBe(5);
  });

  it("shows the table only when 2+ types or sites are visible", () => {
    expect(groupModes(items)).toEqual(["type", "site"]);
    expect(groupModes(items.filter((i) => i.factory_code === "H1" && i.ef_code === "EF1"))).toEqual([]);
    expect(groupModes(items.filter((i) => i.ef_code === "EF1"))).toEqual(["site"]);
  });

  it("builds the group × year table for the picked statuses (summed)", () => {
    const rows = groupMatrix(items, "type", ["replace"], 5);
    expect(rows.map((r) => [r.label, r.total, r.values, r.delta])).toEqual([
      ["변압기", 3, [0, 0, 0, 1, 1, 1], 1],
      ["배터리", 2, [1, 2, 2, 2, 2, 2], 1],
    ]);
    expect(groupMatrix(items, "site", ["review"], 5).map((r) => r.key)).toEqual(["H1", "K1"]);
    const sum = groupMatrix(items, "type", ["review", "replace"], 5);
    expect(sum.map((r) => [r.label, r.values, r.delta])).toEqual([
      ["변압기", [1, 1, 2, 2, 2, 2], 1],
      ["배터리", [2, 2, 2, 2, 2, 2], 0],
    ]);
  });

  it("toggles metric statuses in fixed order and keeps at least one", () => {
    expect(toggleStatus(["review", "replace"], "normal")).toEqual(["normal", "review", "replace"]);
    expect(toggleStatus(["review", "replace"], "review")).toEqual(["replace"]);
    expect(toggleStatus(["replace"], "replace")).toEqual(["replace"]);
    expect(statusesLabel(["replace", "review"])).toBe("교체검토·즉시교체");
    expect([metricTone(["review", "replace"]), metricTone(["normal"]), metricTone(["normal", "replace"])]).toEqual(["bad", "good", "mixed"]);
  });

  it("lists changed items by default, else the picked cell within the picked group", () => {
    expect(pickItems(items, null, null).map((i) => i.equipment_id)).toEqual([3, 1, 2]);
    expect(pickItems(items, { year: 3, statuses: ["replace"] }, null).map((i) => i.equipment_id)).toEqual([3, 2, 4]);
    expect(pickItems(items, { year: 3, statuses: ["replace"] }, { mode: "type", key: "EF7" }).map((i) => i.equipment_id)).toEqual([3, 4]);
    expect(pickItems(items, { year: 0, statuses: ["normal", "review"] }, { mode: "type", key: "EF1" }).map((i) => i.equipment_id)).toEqual([1, 2, 5]);
    expect(pickItems(items, null, { mode: "site", key: "H1" }).map((i) => i.equipment_id)).toEqual([3, 1]);
  });

  // 2026-12-17: 기둥 위 숫자 = 그 해 판정이 바뀐 설비 수(앞 해 대비, 악화·개선 구분), 목록은 변화 연도로 고를 수 있다
  const mixed = [
    ...items,
    item(6, "EF7", "K1", "nrrnxx", 30, "mixed"), // 2027 악화, 2029 개선, 2030 악화(두 단계여도 1회)
    item(7, "EF1", "K1", "xxrrrr", 55, "better"), // 2028 개선
  ];

  it("lists each year-to-year change once, as worse or better", () => {
    expect(transitions(mixed[5]).map((t) => [t.year, transitionLabel(t), t.kind])).toEqual([
      [1, "정상→교체검토", "worse"],
      [3, "교체검토→정상", "better"],
      [4, "정상→즉시교체", "worse"],
    ]);
    expect(transitions(items[4])).toEqual([]);
  });

  it("counts changed equipment per year (year 0 has no previous year)", () => {
    const c = changeCounts(mixed, 5);
    expect(c.worse).toEqual([0, 2, 1, 1, 1, 0]);
    expect(c.better).toEqual([0, 0, 1, 1, 0, 0]);
    expect(c.total).toEqual([0, 2, 2, 2, 1, 0]);
  });

  it("filters the list by change year, worse first, and keeps one row per item for all years", () => {
    expect(pickItems(mixed, null, null, 3).map((i) => i.equipment_id)).toEqual([2, 6]); // 2 악화, 6 개선
    expect(pickItems(mixed, null, null, 2).map((i) => i.equipment_id)).toEqual([1, 7]);
    expect(pickItems(mixed, null, null, 5)).toEqual([]);
    expect(pickItems(mixed, null, { mode: "type", key: "EF7" }, 1).map((i) => i.equipment_id)).toEqual([3, 6]);
    expect(pickItems(mixed, null, null).map((i) => i.equipment_id)).toEqual([3, 6, 7, 1, 2]); // 5년 전체 — 6은 세 번 바뀌어도 한 줄
    // 칸을 고르면 변화 연도는 무시(화면은 둘을 함께 고르지 않음)
    expect(pickItems(mixed, { year: 3, statuses: ["replace"] }, null, 1).map((i) => i.equipment_id)).toEqual([3, 2, 4]);
  });

  it("counts worse and better trends", () => {
    expect(trendCounts(items)).toEqual({ worse: 3, better: 0 });
  });
});
