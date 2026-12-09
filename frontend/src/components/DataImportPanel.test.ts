import { beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { createPinia, setActivePinia } from "pinia";

// 진단 이력 전용 파일(Stage 24-2) — 대상에 묶음이 보이고, 고르면 추가·갱신 붙여넣기만, 검증 요청에 묶음 key가 실린다
vi.mock("../api/admin", () => ({
  fetchDataTargets: vi.fn(async () => [
    {
      ef_code: "EF1",
      ef_name: "변압기",
      equipment_count: 3,
      reference_tables: [],
      history_groups: [
        { key: "dga", label: "DGA(유중가스 분석)", rows: 12 },
        { key: "furan", label: "Furan 분석", rows: 4 },
      ],
    },
  ]),
  fetchDataTemplate: vi.fn(async (_t: string, ef: string, table: string, history = "") => ({
    ef_code: ef,
    table,
    history,
    key: history ? ["factory_code", "transformer_name", "dga_diag_time"] : ["factory_code", "transformer_name"],
    columns: [],
    header: "",
  })),
  importPastedData: vi.fn(async () => ({
    kind: "history",
    ok: true,
    file_path: "붙여넣기",
    ef_code: "EF1",
    replace: false,
    dry_run: true,
    total_rows: 2,
    file_errors: [],
    row_errors: [],
    unknown_columns: [],
    equipment_count: 1,
    score_changed: 1,
    row_actions: [
      { row_number: 2, action: "추가", current: false },
      { row_number: 3, action: "갱신", current: true },
    ],
  })),
  downloadDataExport: vi.fn(async () => 12),
  downloadFullSqlDump: vi.fn(),
}));

import { downloadDataExport, fetchDataTemplate, importPastedData } from "../api/admin";
import DataImportPanel from "./DataImportPanel.vue";
import { useAuthStore } from "../stores/auth";

async function mountPanel() {
  const wrapper = mount(DataImportPanel, { global: { stubs: { ScoreRefreshCard: true, DataRowEditor: true } } });
  await flushPromises();
  return wrapper;
}

describe("DataImportPanel 진단 이력 파일", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    useAuthStore().$patch({ token: "t" } as never);
    vi.mocked(importPastedData).mockClear();
    vi.mocked(fetchDataTemplate).mockClear();
  });

  it("묶음을 고르면 교체·행 편집을 막고, 검증 요청에 묶음 key를 싣는다", async () => {
    const w = await mountPanel();
    const radio = w.findAll("input[type=radio]").find((r) => (r.element as HTMLInputElement).value === "history:dga")!;
    expect(radio.element.parentElement?.textContent).toContain("진단 이력 · DGA(유중가스 분석) (12건)");
    await radio.setValue();
    await flushPromises();
    expect(vi.mocked(fetchDataTemplate)).toHaveBeenLastCalledWith("t", "EF1", "", "dga");
    expect((w.find("input[type=radio][value=true]").element as HTMLInputElement).disabled).toBe(true);
    const gridTab = w.findAll("button[role=tab]").find((b) => b.text() === "행 편집")!;
    expect((gridTab.element as HTMLButtonElement).disabled).toBe(true);

    await w.find("textarea").setValue("factory_code\ttransformer_name\tdga_diag_time\nH1\tTR1\t2023-11-01\nH1\tTR1\t2025-11-01");
    await w.findAll("button").find((b) => b.text() === "검증")!.trigger("click");
    await flushPromises();
    expect(vi.mocked(importPastedData).mock.calls[0][1]).toMatchObject({ history: "dga", table: "", replace: false, check: true });
    expect(w.findAll(".tag-current")).toHaveLength(1); // 최근 진단이 되는 줄
    expect(w.text()).toContain("최근 진단이 바뀌는 1대는 점수를 다시 계산합니다");
  });

  it("내려받기 표에 묶음별 버튼", async () => {
    const w = await mountPanel();
    await w.findAll("button").find((b) => b.text() === "Furan 분석")!.trigger("click");
    await flushPromises();
    expect(vi.mocked(downloadDataExport)).toHaveBeenCalledWith("t", "EF1", "", "furan");
    expect(w.text()).toContain("EF1 진단 이력 Furan 분석 12건을 내려받았습니다.");
  });
});
