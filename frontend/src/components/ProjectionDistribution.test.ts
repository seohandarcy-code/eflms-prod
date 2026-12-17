import { beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import type { EquipmentStatus, ProjectionSummaryItem } from "../types/equipment";

// 5개년 POF 예측 분포(Stage 26-2) — 처음 펼칠 때 받고, 기둥·표 칸으로 목록을 좁히고, 필터에 따라 표를 보이거나 숨긴다
const S: Record<string, EquipmentStatus> = { n: "normal", r: "review", x: "replace" };
function item(id: number, ef: string, efName: string, fac: string, codes: string): ProjectionSummaryItem {
  const statuses = codes.split("").map((c) => S[c]);
  const first = statuses.findIndex((s, y) => y > 0 && s !== statuses[y - 1]);
  return {
    equipment_id: id, factory_code: fac, ef_code: ef, ef_name: efName, equipment_name: `E${id}`, statuses,
    pof: [60, 59, 58, 57, 56, 55], first_change: first === -1 ? null : first, change_labels: ["경과연수"],
    trend: first === -1 ? "same" : "worse",
  };
}
const ITEMS = [
  item(1, "EF1", "변압기", "H1", "nnrrrr"),
  item(2, "EF1", "변압기", "K1", "rrrxxx"),
  item(3, "EF7", "배터리", "H1", "rxxxxx"),
  item(4, "EF7", "배터리", "K1", "xxxxxx"),
];

vi.mock("../api/equipment", () => ({
  fetchProjectionSummary: vi.fn(async () => ({ base_date: "2026-12-08", years: 5, items: ITEMS })),
}));

import { fetchProjectionSummary } from "../api/equipment";
import ProjectionDistribution from "./ProjectionDistribution.vue";

async function openPanel(ids = [1, 2, 3, 4]) {
  const w = mount(ProjectionDistribution, { props: { equipmentIds: ids } });
  await w.find(".proj-toggle").trigger("click");
  await flushPromises();
  return w;
}

describe("ProjectionDistribution", () => {
  beforeEach(() => vi.mocked(fetchProjectionSummary).mockClear());

  it("loads on first open only and shows changed equipment by default", async () => {
    const w = mount(ProjectionDistribution, { props: { equipmentIds: [1, 2, 3, 4] } });
    expect(fetchProjectionSummary).not.toHaveBeenCalled();
    expect(w.find(".proj-toggle").text()).toContain("전체 보기");
    await w.find(".proj-toggle").trigger("click");
    await flushPromises();
    expect(fetchProjectionSummary).toHaveBeenCalledTimes(1);
    expect(w.find(".proj-toggle").text()).toContain("접기");
    expect(w.find(".proj-list-title").text()).toBe("2031년까지 상태 변화 설비 3대");
    // 기둥 위 숫자 = 그 해 판정이 바뀐 설비 수(올해는 –)
    expect(w.findAll(".proj-col-top").map((e) => e.find("b").exists() ? e.find("b").text() : e.text())).toEqual(["–", "1", "1", "1", "0", "0"]);
    expect(w.find(".proj-change-sum").text().replace(/\s+/g, " ")).toBe("5년 합 3");
    expect(w.find(".proj-row-label").text()).toBe("상태 변화 설비(전년 대비)");
    await w.find(".proj-toggle").trigger("click");
    await w.find(".proj-toggle").trigger("click");
    await flushPromises();
    expect(fetchProjectionSummary).toHaveBeenCalledTimes(1);
  });

  it("sums review + replace in the table by default and toggles statuses", async () => {
    const w = await openPanel();
    const pressed = () => w.findAll(".proj-metric-btn").filter((b) => b.attributes("aria-pressed") === "true").map((b) => b.text());
    expect(pressed()).toEqual(["교체검토", "즉시교체"]);
    expect(w.find('button[aria-label="배터리 올해 교체검토·즉시교체 2대"]').exists()).toBe(true);
    await w.find('button[aria-label="변압기 2027 교체검토·즉시교체 1대"]').trigger("click");
    expect(w.find(".proj-list-title").text()).toBe("변압기 · 2027년 교체검토·즉시교체 1대");
    await w.findAll(".proj-metric-btn")[0].trigger("click"); // 정상 켜기 → 고른 칸도 같이
    expect(pressed()).toEqual(["정상", "교체검토", "즉시교체"]);
    expect(w.find(".proj-list-title").text()).toBe("변압기 · 2027년 정상·교체검토·즉시교체 2대");
    await w.findAll(".proj-metric-btn")[1].trigger("click");
    await w.findAll(".proj-metric-btn")[2].trigger("click");
    await w.findAll(".proj-metric-btn")[0].trigger("click"); // 마지막 하나는 끌 수 없음
    expect(pressed()).toEqual(["정상"]);
    await w.find(".proj-toggle").trigger("click");
    await w.find(".proj-toggle").trigger("click");
    expect(pressed()).toEqual(["교체검토", "즉시교체"]);
  });

  it("filters the list by a column segment, then by a table row", async () => {
    const w = await openPanel();
    await w.find('button[aria-label="2029 즉시교체 3대"]').trigger("click");
    expect(w.find(".proj-list-title").text()).toBe("2029년 즉시교체 3대");
    expect(w.findAll(".proj-metric-btn").filter((b) => b.attributes("aria-pressed") === "true").map((b) => b.text())).toEqual(["즉시교체"]);
    await w.find('button[aria-label="배터리 2029 즉시교체 2대"]').trigger("click");
    expect(w.find(".proj-list-title").text()).toBe("배터리 · 2029년 즉시교체 2대");
    expect(w.findAll(".proj-chip").map((c) => c.text())).toEqual(["2029년 · 즉시교체 ✕", "배터리 ✕"]);
    await w.findAll(".proj-chip")[0].trigger("click");
    expect(w.find(".proj-list-title").text()).toBe("배터리 · 2031년까지 상태 변화 설비 1대");
    await w.find(".proj-link").trigger("click");
    expect(w.find(".proj-list-title").text()).toBe("2031년까지 상태 변화 설비 3대");
  });

  it("picks a change year from the year buttons or the number above a column", async () => {
    const w = await openPanel();
    const years = () => w.findAll(".proj-year-btn").map((b) => b.text().replace(/\s+/g, " "));
    expect(years()).toEqual(["2031년까지 3", "2027 1", "2028 1", "2029 1", "2030 0", "2031 0"]);
    await w.findAll(".proj-year-btn")[2].trigger("click"); // 2028
    expect(w.find(".proj-list-title").text()).toBe("2028년 상태 변화 설비 1대 악화 1 · 개선 0");
    expect(w.findAll(".proj-item").map((i) => i.find(".proj-item-when").text().replace(/\s+/g, " "))).toEqual(["2028년 · 악화정상→교체검토"]);
    // 기둥 칸을 고르면 변화 연도는 풀린다
    await w.find('button[aria-label="2029 즉시교체 3대"]').trigger("click");
    expect(w.findAll(".proj-year-btn.on")).toHaveLength(0);
    // 기둥 위 숫자를 누르면 그 연도가 다시 골라지고 칸 선택은 풀린다
    await w.findAll(".proj-col-top")[3].trigger("click"); // 2029
    expect(w.find(".proj-list-title").text()).toBe("2029년 상태 변화 설비 1대 악화 1 · 개선 0");
    expect(w.find(".proj-chips").exists()).toBe(false);
    await w.findAll(".proj-col-top")[3].trigger("click"); // 다시 누르면 전체
    expect(w.find(".proj-list-title").text()).toBe("2031년까지 상태 변화 설비 3대");
  });

  it("shows the table only for 2+ types or sites, with tabs when both", async () => {
    const both = await openPanel();
    expect(both.findAll(".proj-tabs button").map((b) => b.text())).toEqual(["설비유형별", "사업장별"]);
    const one = await openPanel([1, 2]); // 변압기만, 사업장 H1·K1
    expect(one.find(".proj-tabs").exists()).toBe(false);
    expect(one.find(".proj-tab-single").text()).toBe("사업장별");
    const single = await openPanel([1]);
    expect(single.find(".proj-matrix").exists()).toBe(false);
  });

  it("emits select for a clicked equipment", async () => {
    const w = await openPanel();
    await w.findAll(".proj-item")[0].trigger("click");
    expect(w.emitted("select")?.[0]).toEqual([3]);
  });

  it("reloads when the dashboard data changes while open", async () => {
    const w = await openPanel();
    await w.setProps({ version: [] });
    await flushPromises();
    expect(fetchProjectionSummary).toHaveBeenCalledTimes(2);
  });
});
