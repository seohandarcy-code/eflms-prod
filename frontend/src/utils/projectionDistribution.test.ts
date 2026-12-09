import { describe, expect, it } from "vitest";
import type { EquipmentStatus, ProjectionSummaryItem } from "../types/equipment";
import { groupMatrix, groupModes, metricTone, pickItems, statusCounts, statusesLabel, toggleStatus, trendCounts, yearLabels } from "./projectionDistribution";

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

  it("counts worse and better trends", () => {
    expect(trendCounts(items)).toEqual({ worse: 3, better: 0 });
  });
});
