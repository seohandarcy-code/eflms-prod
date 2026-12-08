// 진단 이력 팝업 상태(Stage 24-1, 2026-12-08 가운데 팝업으로 변경) — 상세 패널(EquipmentDetailPanel.vue)이 provide하고,
// 원본 데이터의 칩·값 줄(DiagnosisChip.vue·DiagnosisField.vue)이 inject해서 연다. 팝업 안에서 묶음 탭으로 바꿀 수 있고(switchTo),
// 닫으면 팝업을 연 칩·값 줄로 포커스가 돌아간다. 다른 설비를 고르면 닫힌다.
import { computed, reactive, type ComputedRef, type InjectionKey } from "vue";
import type { DiagnosisGroup } from "../types/equipment";

export interface DiagnosisHistoryContext {
  groups: ComputedRef<DiagnosisGroup[]>;
  state: { open: string | null; tab: string | null };
  groupOf: (field: string) => DiagnosisGroup | null;
  toggle: (groupKey: string) => void;
  select: (field: string) => void;
  switchTo: (groupKey: string) => void;
  close: () => void;
}

export const DIAGNOSIS_HISTORY: InjectionKey<DiagnosisHistoryContext> = Symbol("diagnosis-history");

export function createDiagnosisHistory(groups: () => DiagnosisGroup[]): DiagnosisHistoryContext {
  const list = computed(groups);
  const state = reactive<{ open: string | null; tab: string | null }>({ open: null, tab: null });
  const find = (key: string) => list.value.find((g) => g.key === key) ?? null;
  const firstTab = (g: DiagnosisGroup) => g.charts[0]?.field ?? "__score";
  // 팝업을 연 요소 — 닫을 때 포커스를 돌려준다(키보드 사용자가 제자리로)
  let opener: HTMLElement | null = null;
  const rememberOpener = () => {
    if (state.open === null && typeof document !== "undefined" && document.activeElement instanceof HTMLElement) {
      opener = document.activeElement;
    }
  };

  return {
    groups: list,
    state,
    groupOf: (field) => list.value.find((g) => g.columns.some((c) => c.name === field)) ?? null,
    toggle(groupKey) {
      const g = find(groupKey);
      if (!g || state.open === groupKey) {
        state.open = null;
        return;
      }
      rememberOpener();
      state.open = groupKey;
      state.tab = firstTab(g);
    },
    select(field) {
      const g = list.value.find((x) => x.columns.some((c) => c.name === field));
      if (!g) return;
      rememberOpener();
      const sameGroup = state.open === g.key;
      state.open = g.key;
      // 그래프 탭이 있는 칸이면 그 탭으로, 없으면(표에만 있는 칸) 지금 탭 유지
      if (g.charts.some((c) => c.field === field)) state.tab = field;
      else if (!sameGroup) state.tab = firstTab(g);
    },
    switchTo(groupKey) {
      const g = find(groupKey);
      if (!g || state.open === groupKey) return;
      state.open = groupKey;
      state.tab = firstTab(g);
    },
    close() {
      if (state.open === null) return;
      state.open = null;
      const el = opener;
      opener = null;
      if (el && el.isConnected) el.focus();
    },
  };
}
