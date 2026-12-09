import { afterEach, describe, expect, it, vi } from "vitest";
import type { EquipmentSummary } from "../types/equipment";
import { boundarySegments, clampScore, isRelaxed, loadChartView, planePoints, planeStats, saveChartView } from "./riskPlane";

function eq(id: number, pof: number, cof: number, dof: number): EquipmentSummary {
  return {
    equipment_id: id, factory_code: "H1", ef_code: "EF1", equipment_name: `E${id}`, voltage: 154000,
    operation_start_time: "2010-01-01", pof, cof, dof, total_score: 50, status: "review", last_diag_date: null,
  };
}

describe("riskPlane", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it("clamps scores to the 0~100 display range", () => {
    expect([clampScore(-12.5), clampScore(55), clampScore(104)]).toEqual([0, 55, 100]);
  });

  it("applies the relaxed criteria only when COF and DOF are both above 60", () => {
    expect([isRelaxed(eq(1, 50, 61, 61)), isRelaxed(eq(2, 50, 60, 90)), isRelaxed(eq(3, 50, 90, 60))]).toEqual([true, false, false]);
  });

  it("fills a point only when the hidden axis is above 60", () => {
    const list = [eq(1, 55, 78, 59), eq(2, 55, 78, 60), eq(3, 55, 78, 60.1), eq(4, -20, 40, 90)];
    expect(planePoints(list, "cof").map((p) => p.relaxedAxis)).toEqual([false, false, true, true]);
    expect(planePoints(list, "dof").map((p) => p.relaxedAxis)).toEqual([true, true, true, false]);
    const [, , , below] = planePoints(list, "cof");
    expect([below.x, below.y]).toEqual([40, 0]);
  });

  it("counts POF 0 or below and the relaxed zone per axis", () => {
    const list = [eq(1, 55, 78, 59), eq(2, 0, 70, 80), eq(3, -5, 30, 90), eq(4, 70, 61, 61)];
    expect(planeStats(list, "cof")).toEqual({ zeroOrBelow: 2, zone: 3, relaxed: 2 });
    expect(planeStats(list, "dof")).toEqual({ zeroOrBelow: 2, zone: 3, relaxed: 2 });
    expect(planeStats([eq(5, 10, 65, 20)], "dof")).toEqual({ zeroOrBelow: 0, zone: 0, relaxed: 0 });
  });

  it("remembers the last view and falls back to 3D", () => {
    expect(loadChartView()).toBe("3d");
    saveChartView("dof");
    expect(loadChartView()).toBe("dof");
    localStorage.setItem("eflms.riskChartView", "weird");
    expect(loadChartView()).toBe("3d");
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(loadChartView()).toBe("3d");
  });

  it("splits 3D boundary edges so each piece has exactly one color", () => {
    const segs = boundarySegments();
    const keys = (st: "normal" | "review" | "replace") => segs[st].map(([a, b]) => `${a}|${b}`);
    const all = [...keys("normal"), ...keys("review"), ...keys("replace")];
    expect(new Set(all).size).toBe(all.length); // 겹치는 조각 없음
    expect(segs.replace.length).toBeGreaterThan(0);
    // (COF 0, DOF 0) 모서리 기둥: 60~100 정상, 40~60 교체검토, 0~40 즉시교체
    const pillar = (st: "normal" | "review" | "replace", c: number, d: number) =>
      segs[st]
        .filter(([a, b]) => a[1] === c && b[1] === c && a[2] === d && b[2] === d && a[0] !== b[0])
        .map(([a, b]) => [a[0], b[0]]);
    expect(pillar("normal", 0, 0)).toEqual([[60, 100]]);
    expect(pillar("review", 0, 0)).toEqual([[40, 50], [50, 60]]);
    expect(pillar("replace", 0, 0)).toEqual([[0, 30], [30, 40]]);
    // 완화 구석 (100, 100): 50~100 정상, 30~50 교체검토, 0~30 즉시교체
    expect(pillar("normal", 100, 100)).toEqual([[50, 60], [60, 100]]);
    expect(pillar("review", 100, 100)).toEqual([[30, 40], [40, 50]]);
    expect(pillar("replace", 100, 100)).toEqual([[0, 30]]);
  });
});
