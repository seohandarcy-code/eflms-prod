import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";
import type { DiagnosisGroup } from "../../types/equipment";
import { DIAGNOSIS_HISTORY, createDiagnosisHistory } from "../../utils/diagnosisHistoryContext";
import DiagnosisField from "./DiagnosisField.vue";

// Stage 30 — 최근 진단에 없는 항목은 이전 진단 값으로 계산하고, 원본 데이터 값 옆에 그 진단일을 붙인다
const group: DiagnosisGroup = {
  key: "sf6", label: "SF6 가스 분석", date_label: "SF6 진단일", score_label: "SF6 감점",
  columns: [{ name: "sf6_h2o", label: "수분", dtype: "float" }, { name: "sf6_purity", label: "순도", dtype: "float" }],
  entries: [{ diag_date: "2025-11-01", values: { sf6_h2o: null, sf6_purity: 99.5 }, score: -10, current: true }],
  charts: [], carried: { sf6_h2o: "2024-11-01" },
};

function mountField(field: string) {
  return mount(DiagnosisField, {
    props: { field, label: field },
    slots: { default: "200" },
    global: { provide: { [DIAGNOSIS_HISTORY as symbol]: createDiagnosisHistory(() => [group]) } },
  });
}

describe("DiagnosisField", () => {
  it("이전 진단에서 채운 값이면 출처 진단일을 붙인다", () => {
    expect(mountField("sf6_h2o").find(".carried").text()).toBe("(2024-11-01 값)");
    expect(mountField("sf6_purity").find(".carried").exists()).toBe(false);
  });
});
