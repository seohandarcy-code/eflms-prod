import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import type { EquipmentSummary } from "../types/equipment";

// 분포도 평면 보기(Stage 28) — 고른 점은 상태색을 유지하고, 둘레에 고리를 따로 그린다
const plot = { on: vi.fn(), removeAllListeners: vi.fn() };
vi.mock("plotly.js-gl3d-dist-min", () => ({
  default: { newPlot: vi.fn(async () => plot), react: vi.fn(), purge: vi.fn() },
}));

import Plotly from "plotly.js-gl3d-dist-min";
import RiskScatterChart from "./RiskScatterChart.vue";

function eq(id: number, status: EquipmentSummary["status"], pof: number, cof: number, dof: number): EquipmentSummary {
  return {
    equipment_id: id, factory_code: "H1", ef_code: "EF1", equipment_name: `E${id}`, voltage: 154000,
    operation_start_time: "2010-01-01", pof, cof, dof, total_score: 50, status, last_diag_date: null,
  };
}
const LIST = [eq(1, "normal", 80, 30, 30), eq(2, "review", 50, 70, 20), eq(3, "replace", 20, 90, 90)];

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Trace = Record<string, any>;
function lastTraces(): Trace[] {
  const calls = vi.mocked(Plotly.newPlot).mock.calls;
  return calls[calls.length - 1][1] as Trace[];
}

describe("RiskScatterChart plane view", () => {
  beforeEach(() => {
    vi.mocked(Plotly.newPlot).mockClear();
    localStorage.setItem("eflms.riskChartView", "cof");
  });
  afterEach(() => localStorage.clear());

  it("keeps the status color on the selected point and rings it", async () => {
    mount(RiskScatterChart, { props: { equipmentList: LIST, selectedId: 2 } });
    await flushPromises();
    const traces = lastTraces();
    const markers = traces.filter((t) => t.showlegend);
    expect(markers).toHaveLength(3);
    for (const t of markers) expect(t.selected.marker.color).toBeUndefined();
    const rings = traces.filter((t) => t.hoverinfo === "skip" && t.marker?.symbol === "circle-open");
    expect(rings).toHaveLength(2);
    for (const r of rings) expect([r.x, r.y]).toEqual([[70], [50]]);
  });

  it("draws no ring without a selection", async () => {
    mount(RiskScatterChart, { props: { equipmentList: LIST, selectedId: null } });
    await flushPromises();
    expect(lastTraces().filter((t) => t.marker?.symbol === "circle-open")).toHaveLength(0);
  });
});
