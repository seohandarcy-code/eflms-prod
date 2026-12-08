import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, h, nextTick, provide } from "vue";
import { mount, type VueWrapper } from "@vue/test-utils";
import DiagnosisHistory from "./DiagnosisHistory.vue";
import DiagnosisChip from "./DiagnosisChip.vue";
import { createDiagnosisHistory, DIAGNOSIS_HISTORY } from "../../utils/diagnosisHistoryContext";
import type { DiagnosisGroup } from "../../types/equipment";

// 진단 이력 팝업(2026-12-08) — 칩으로 열고, 묶음 탭으로 바꾸고, Esc·바깥 클릭·✕로 닫으면 칩으로 포커스가 돌아온다.
const group = (key: string, label: string, n: number): DiagnosisGroup => ({
  key, label, date_label: "진단일", score_label: `${label} 감점`,
  columns: [{ name: `${key}_v`, label: "값", dtype: "float" }],
  charts: [{ field: `${key}_v`, label: "값", kind: "number", limits: [], bad: [], note: null }],
  entries: Array.from({ length: n }, (_, i) => ({
    diag_date: `${2025 - i}-11-01`, values: { [`${key}_v`]: 10 + i }, score: 0, current: i === 0,
  })),
});
const groups = [group("dga", "DGA", 6), group("acid", "산가도", 5), group("none", "이력 없음", 0)];

// 그래프(DiagnosisTrendChart)가 칸 너비를 ResizeObserver로 읽는다 — jsdom에는 없어서 빈 구현으로 채운다
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as unknown as typeof ResizeObserver;

let wrapper: VueWrapper | null = null;
afterEach(() => {
  wrapper?.unmount();
  wrapper = null;
  document.body.innerHTML = "";
});

function mountHost() {
  const Host = defineComponent({
    setup() {
      provide(DIAGNOSIS_HISTORY, createDiagnosisHistory(() => groups));
      return () => h("div", [h(DiagnosisChip, { group: "dga" }), h(DiagnosisHistory, { equipmentName: "H1 / TR1" })]);
    },
  });
  wrapper = mount(Host, { attachTo: document.body });
  return wrapper;
}

const dialog = () => document.body.querySelector<HTMLElement>("[role=dialog]");

describe("DiagnosisHistory 팝업", () => {
  it("칩을 누르면 가운데 팝업이 열리고, 이력이 있는 묶음만 탭으로 보인다", async () => {
    const w = mountHost();
    expect(dialog()).toBeNull();
    await w.find(".diag-chip").trigger("click");
    await nextTick();
    expect(dialog()?.getAttribute("aria-modal")).toBe("true");
    expect(dialog()?.textContent).toContain("H1 / TR1");
    const tabs = [...document.body.querySelectorAll(".diag-group")].map((b) => b.textContent);
    expect(tabs).toEqual(["DGA6", "산가도5"]);
    expect(document.activeElement).toBe(dialog());
  });

  it("묶음 탭으로 다른 묶음 이력으로 바뀐다", async () => {
    const w = mountHost();
    await w.find(".diag-chip").trigger("click");
    await nextTick();
    document.body.querySelectorAll<HTMLButtonElement>(".diag-group")[1].click();
    await nextTick();
    expect(document.body.querySelector(".diag-group.on")?.textContent).toBe("산가도5");
    expect(document.body.querySelector(".diag-meta")?.textContent).toContain("산가도 5건");
  });

  it("Esc·바깥 클릭·✕로 닫히고, 연 칩으로 포커스가 돌아온다", async () => {
    const w = mountHost();
    const chip = w.find(".diag-chip").element as HTMLElement;
    for (const closeBy of ["esc", "backdrop", "x"] as const) {
      chip.focus();
      chip.click();
      await nextTick();
      await nextTick();
      expect(dialog()).not.toBeNull();
      if (closeBy === "esc") document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
      if (closeBy === "backdrop") document.body.querySelector<HTMLElement>(".diag-backdrop")!.click();
      if (closeBy === "x") document.body.querySelector<HTMLButtonElement>(".diag-close")!.click();
      await nextTick();
      expect(dialog(), closeBy).toBeNull();
      expect(document.activeElement, closeBy).toBe(chip);
    }
  });
});
