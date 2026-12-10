import { describe, expect, it } from "vitest";
import type { DiagnosisChart, DiagnosisEntry, DiagnosisGroup } from "../types/equipment";
import { buildHistoryTable, buildTrend, overLimit, tabsOf, worstLimit } from "./diagnosisChart";

// P1 / gicb16 SF6(2021~2025) — API 순서 그대로(최근 진단일부터)
const entries: DiagnosisEntry[] = [
  { diag_date: "2025-11-01", values: { sf6_h2o: 350, sf6_leak: "있음", sf6_purity: null }, score: -27, current: true },
  { diag_date: "2024-11-01", values: { sf6_h2o: 58.27, sf6_leak: "없음", sf6_purity: 99.4 }, score: 0, current: false },
  { diag_date: "2023-11-01", values: { sf6_h2o: 52.44, sf6_leak: "없음", sf6_purity: 99.5 }, score: 0, current: false },
];
const charts: DiagnosisChart[] = [
  {
    field: "sf6_h2o", label: "수분", kind: "number", note: null, bad: [],
    limits: [{ value: 150, op: "gt", label: "150 초과 −10" }, { value: 300, op: "gt", label: "300 초과 −15" }],
  },
  { field: "sf6_purity", label: "순도", kind: "number", note: null, bad: [], limits: [{ value: 95, op: "le", label: "95 이하 −15" }] },
  { field: "sf6_leak", label: "누기", kind: "category", note: null, bad: ["있음"], limits: [] },
];

describe("diagnosisChart", () => {
  it("탭은 백엔드 순서 그대로 + 마지막에 감점", () => {
    expect(tabsOf(charts, "SF6 감점").map((t) => [t.key, t.kind])).toEqual([
      ["sf6_h2o", "line"], ["sf6_purity", "line"], ["sf6_leak", "category"], ["__score", "bar"],
    ]);
  });

  it("기준선 판정 — 초과·이상·이하·미만, 넘은 것 중 가장 나쁜 기준", () => {
    expect(overLimit(150, { value: 150, op: "gt", label: "" })).toBe(false);
    expect(overLimit(1, { value: 1, op: "ge", label: "" })).toBe(true);
    expect(overLimit(95, { value: 95, op: "le", label: "" })).toBe(true);
    expect(overLimit(20, { value: 20, op: "lt", label: "" })).toBe(false); // 절연내력 20 미만 부적합
    expect(overLimit(19.9, { value: 20, op: "lt", label: "" })).toBe(true);
    expect(worstLimit(350, charts[0].limits)?.label).toBe("300 초과 −15");
    expect(worstLimit(58, charts[0].limits)).toBeNull();
  });

  it("숫자 탭: 시간순, 기준 넘은 진단만 빨강, 기준선이 축 안에 들어온다", () => {
    const tabs = tabsOf(charts, "SF6 감점");
    const g = buildTrend(entries, tabs[0], 520, 240);
    expect(g.marks.map((m) => [m.label, m.text, m.bad, m.hit])).toEqual([
      ["2023.11", "52.44", false, null], ["2024.11", "58.27", false, null], ["2025.11", "350", true, "300 초과 −15"],
    ]);
    expect(g.marks[0].x).toBeLessThan(g.marks[2].x);
    expect(g.segments).toHaveLength(1);
    for (const l of g.limits) expect(l.y).toBeGreaterThanOrEqual(g.plot.top);
    expect(g.marks[2].y!).toBeLessThan(g.limits[1].y); // 350이 300 선보다 위
  });

  it("값 없는 진단일은 그 항목 그래프에서 빼고 앞뒤 점을 잇는다(Stage 30)", () => {
    const g = buildTrend(entries, tabsOf(charts, "x")[1], 520, 240);
    expect(g.marks.map((m) => m.label)).toEqual(["2023.11", "2024.11"]);
    expect(g.marks.every((m) => m.y !== null)).toBe(true);
    expect(g.marks[0].x).toBe(g.plot.left);
    expect(g.marks[1].x).toBe(g.plot.right);
    expect(g.segments).toEqual([`${g.marks[0].x},${g.marks[0].y} ${g.marks[1].x},${g.marks[1].y}`]);
    // 감점 탭은 모든 진단일
    expect(buildTrend(entries, tabsOf(charts, "x")[3], 520, 240).marks).toHaveLength(3);
  });

  it("글자 탭은 감점 대상 값을 표시, 감점 탭은 0에서 아래로 막대", () => {
    const tabs = tabsOf(charts, "SF6 감점");
    expect(buildTrend(entries, tabs[2], 520, 240).marks.map((m) => [m.text, m.bad])).toEqual([
      ["없음", false], ["없음", false], ["있음", true],
    ]);
    const bars = buildTrend(entries, tabs[3], 520, 240);
    expect(bars.marks.map((m) => [m.text, m.bad])).toEqual([["0", false], ["0", false], ["−27", true]]);
    expect(bars.marks[2].barY).toBe(bars.zeroY);
    expect(bars.marks[2].barH!).toBeGreaterThan(bars.marks[0].barH!);
  });

  it("막대 값 글씨는 그림 영역 안, 진단일 글씨와 10px 이상 떨어진다(가장 큰 감점이 −5·−27·−60이어도)", () => {
    const bar = tabsOf(charts, "SF6 감점")[3];
    for (const deepest of [-5, -27, -60]) {
      const g = buildTrend([{ ...entries[0], score: deepest }, entries[1], entries[2]], bar, 520, 240);
      for (const m of g.marks) {
        expect(m.labelY).toBeLessThanOrEqual(g.plot.bottom);
        expect(g.dateY - m.labelY).toBeGreaterThanOrEqual(10);
      }
      // 눈금은 실제 값 — 글씨 자리로 늘린 축 끝은 보이지 않는다
      expect(g.ticks.map((t) => t.label)).toEqual(["0", String(Math.round(deepest / 2)), String(deepest)]);
    }
  });

  it("이력 표는 항목 × 진단일 — 열은 과거 → 최근, 마지막 행은 감점, 기준 넘은 칸만 빨강", () => {
    const group: DiagnosisGroup = {
      key: "sf6", label: "SF6 가스 분석", date_label: "진단일", score_label: "SF6 감점", entries, charts,
      columns: [
        { name: "sf6_so2", label: "SO2", dtype: "float" },
        { name: "sf6_leak", label: "누기", dtype: "str" },
        { name: "sf6_h2o", label: "수분", dtype: "float" },
        { name: "sf6_purity", label: "순도", dtype: "float" },
      ],
    };
    const t = buildHistoryTable(group);
    expect(t.columns.map((c) => [c.label, c.current])).toEqual([["2023.11", false], ["2024.11", false], ["2025.11", true]]);
    expect(t.rows.map((r) => [r.key, r.tab])).toEqual([
      ["sf6_so2", null], ["sf6_leak", "sf6_leak"], ["sf6_h2o", "sf6_h2o"], ["sf6_purity", "sf6_purity"], ["__score", "__score"],
    ]);
    const byKey = Object.fromEntries(t.rows.map((r) => [r.key, r.cells.map((c) => [c.text, c.bad])]));
    expect(byKey.sf6_h2o).toEqual([["52.44", false], ["58.27", false], ["350", true]]);
    expect(byKey.sf6_leak).toEqual([["없음", false], ["없음", false], ["있음", true]]);
    expect(byKey.sf6_so2).toEqual([["—", false], ["—", false], ["—", false]]); // 값 없는 칸
    expect(byKey.sf6_purity[2]).toEqual(["—", false]);
    expect(byKey.__score).toEqual([["0.0", false], ["0.0", false], ["-27.0", true]]);
  });

  it("점수(EF3 POF처럼 양수)를 보여주는 묶음은 감점 막대 대신 꺾은선, 표에서 빨갛게 하지 않는다", () => {
    const pofEntries: DiagnosisEntry[] = [
      { diag_date: "2026-01-01", values: {}, score: 55.3, current: true },
      { diag_date: "2024-01-01", values: {}, score: 71.2, current: false },
    ];
    const [scoreTab] = tabsOf([], "POF", pofEntries);
    expect(scoreTab.kind).toBe("line");
    const g = buildTrend(pofEntries, scoreTab, 520, 240);
    expect(g.marks.map((m) => [m.text, m.bad])).toEqual([["71.2", false], ["55.3", false]]);
    const table = buildHistoryTable({
      key: "condition", label: "설비상태", date_label: "안전공사최근진단일", score_label: "POF", columns: [], charts: [], entries: pofEntries,
    });
    expect(table.rows[0].cells.map((c) => c.bad)).toEqual([false, false]);
  });

  it("꺾은선 값 글씨도 위쪽 여백 안, 진단일 글씨와 떨어진다", () => {
    for (const t of tabsOf(charts, "SF6 감점").slice(0, 2)) {
      const g = buildTrend(entries, t, 520, 240);
      for (const m of g.marks.filter((x) => x.y !== null)) {
        expect(m.labelY).toBeGreaterThanOrEqual(10);
        expect(g.dateY - m.labelY).toBeGreaterThanOrEqual(10);
      }
    }
  });
});
