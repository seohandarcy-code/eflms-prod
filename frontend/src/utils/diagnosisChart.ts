// 진단 이력 그래프의 좌표 계산(Stage 24-1, 안 1) — 화면 컴포넌트(DiagnosisTrendChart.vue)는 이 결과를 그리기만 한다.
// 감점 기준선(limits)·감점이 붙는 값(bad)은 백엔드 DIAGNOSIS_GROUPS의 charts 그대로 — 여기서 기준값을 만들지 않는다.
import type { DiagnosisChart, DiagnosisEntry, DiagnosisGroup, DiagnosisLimit } from "../types/equipment";

export type TrendKind = "line" | "bar" | "category";

/** 그래프 탭 하나 — 입력 칸(charts) 또는 그 진단의 감점(score). */
export interface TrendTab {
  key: string;
  label: string;
  kind: TrendKind;
  field?: string; // 입력 칸 이름(감점 탭은 없음)
  limits: DiagnosisLimit[];
  bad: string[];
  note: string | null;
}

export interface TrendMark {
  date: string;
  label: string; // x축 표시(YYYY.MM)
  x: number;
  y: number | null; // 값 없음(N/A)이면 null — 점을 그리지 않고 선도 끊는다
  barY?: number;
  barH?: number;
  labelY: number; // 값 글씨 기준선(막대는 막대 끝 아래, 점은 점 위) — 축·진단일 글씨와 겹치지 않게 여기서 정한다
  text: string;
  bad: boolean;
  hit: string | null; // 넘은 기준선 이름(툴팁)
}

export interface TrendLine {
  y: number;
  label: string;
}

export interface TrendGeometry {
  kind: TrendKind;
  width: number;
  height: number;
  plot: { left: number; right: number; top: number; bottom: number };
  dateY: number; // x축 진단일 글씨 기준선
  marks: TrendMark[];
  segments: string[]; // polyline points — N/A에서 끊긴 구간마다 하나
  limits: TrendLine[];
  ticks: TrendLine[];
  zeroY: number | null;
}

/** 묶음의 마지막 칸이 감점(0 이하, 막대)인지 점수(EF3 POF처럼 양수, 꺾은선)인지 — 값으로 가른다. */
export function scoreIsDeduction(entries: DiagnosisEntry[]): boolean {
  return entries.every((e) => typeof e.score !== "number" || e.score <= 0);
}

export function tabsOf(charts: DiagnosisChart[], scoreLabel: string, entries: DiagnosisEntry[] = []): TrendTab[] {
  const scoreKind: TrendKind = scoreIsDeduction(entries) ? "bar" : "line";
  return [
    ...charts.map((c) => ({
      key: c.field,
      label: c.label,
      kind: (c.kind === "number" ? "line" : "category") as TrendKind,
      field: c.field,
      limits: c.limits,
      bad: c.bad,
      note: c.note,
    })),
    { key: "__score", label: scoreLabel, kind: scoreKind, limits: [], bad: [], note: "그 진단으로 계산한 값" },
  ];
}

export function overLimit(value: number, limit: DiagnosisLimit): boolean {
  if (limit.op === "gt") return value > limit.value;
  if (limit.op === "ge") return value >= limit.value;
  if (limit.op === "lt") return value < limit.value;
  return value <= limit.value;
}

/** 넘은 기준선 중 가장 나쁜 것(배열 순서 = 백엔드 선언 순서, 뒤가 더 나쁨). */
export function worstLimit(value: number, limits: DiagnosisLimit[]): DiagnosisLimit | null {
  let found: DiagnosisLimit | null = null;
  for (const l of limits) if (overLimit(value, l)) found = l;
  return found;
}

function fmtNumber(v: number): string {
  return Number.isInteger(v) ? String(v) : String(Math.round(v * 100) / 100);
}

function barTicks(deepest: number): number[] {
  if (deepest === 0) return [0];
  const mid = Math.round(deepest / 2);
  return mid === 0 || mid === deepest ? [0, deepest] : [0, mid, deepest];
}

function niceTicks(lo: number, hi: number): number[] {
  const mid = (lo + hi) / 2;
  const round = (v: number) => {
    const span = Math.abs(hi - lo) || 1;
    const digits = span >= 50 ? 0 : span >= 5 ? 1 : 2;
    return Number(v.toFixed(digits));
  };
  return [round(lo), round(mid), round(hi)];
}

// 막대 끝 아래 값 글씨 자리(px) — 가장 긴 막대도 글씨가 그림 영역 안에 들어오고 진단일 글씨와 떨어지게 축을 그만큼 늘린다
const BAR_LABEL_SPACE = 18;
const BAR_LABEL_OFFSET = 13;

function dateLabel(d: string): string {
  return d.slice(0, 7).replace("-", ".");
}

/** entries는 API 순서(최근 진단일부터) 그대로 받아 시간순으로 그린다.
 * 항목 탭은 그 항목 값이 있는 진단일만 그린다(Stage 30 — 빈 항목은 자리도 두지 않고 앞뒤 점을 잇는다). 감점 탭은 모든 진단일. */
export function buildTrend(
  entries: DiagnosisEntry[],
  tab: TrendTab,
  width: number,
  height: number,
): TrendGeometry {
  const plot = { left: 44, right: width - 56, top: 26, bottom: height - 26 };
  const dateY = height - 8;
  const hasValue = (e: DiagnosisEntry) => {
    if (tab.key === "__score" || !tab.field) return true;
    const raw = e.values[tab.field];
    return raw !== null && raw !== undefined;
  };
  const rows = [...entries].filter(hasValue).sort((a, b) => a.diag_date.localeCompare(b.diag_date));
  const n = rows.length;
  const xAt = (i: number) => (n <= 1 ? (plot.left + plot.right) / 2 : plot.left + ((plot.right - plot.left) * i) / (n - 1));

  if (tab.kind === "category") {
    const mid = (plot.top + plot.bottom) / 2;
    const marks = rows.map((e, i) => {
      const raw = tab.field ? e.values[tab.field] : null;
      const text = raw === null || raw === undefined ? "N/A" : String(raw);
      const bad = tab.bad.includes(text);
      return {
        date: e.diag_date, label: dateLabel(e.diag_date), x: xAt(i), y: raw === null || raw === undefined ? null : mid,
        labelY: mid - 14, text, bad, hit: bad ? "감점 대상" : null,
      };
    });
    return { kind: "category", width, height, plot, dateY, marks, segments: [], limits: [], ticks: [], zeroY: null };
  }

  const values = rows.map((e) => {
    const raw = tab.key === "__score" ? e.score : tab.field ? e.values[tab.field] : null;
    return typeof raw === "number" ? raw : null;
  });
  const present = values.filter((v): v is number => v !== null);
  const limitValues = tab.limits.map((l) => l.value);
  let lo: number;
  let hi: number;
  let deepest = 0; // 막대: 가장 큰 감점(눈금에 그대로 쓴다)
  if (tab.kind === "bar") {
    deepest = Math.min(0, ...present);
    const ph = plot.bottom - plot.top;
    // 가장 긴 막대의 끝이 그림 영역 아래에서 BAR_LABEL_SPACE만큼 위에 오도록 축 아래 끝을 늘린다
    lo = (deepest === 0 ? -1 : deepest) * (ph / (ph - BAR_LABEL_SPACE));
    hi = 0;
  } else {
    const all = [...present, ...limitValues];
    lo = all.length ? Math.min(...all) : 0;
    hi = all.length ? Math.max(...all) : 1;
    if (lo > 0 && lo < (hi - lo) * 0.5) lo = 0; // 0에 가까우면 0부터(작은 값을 과장하지 않게)
    const pad = (hi - lo) * 0.1 || Math.max(1, Math.abs(hi) * 0.1);
    hi += pad;
    if (lo !== 0) lo -= pad;
  }
  const yAt = (v: number) => plot.top + ((hi - v) / (hi - lo || 1)) * (plot.bottom - plot.top);

  const marks: TrendMark[] = rows.map((e, i) => {
    const v = values[i];
    const x = xAt(i);
    if (v === null) return { date: e.diag_date, label: dateLabel(e.diag_date), x, y: null, labelY: 0, text: "N/A", bad: false, hit: null };
    if (tab.kind === "bar") {
      const y0 = yAt(0);
      const barH = Math.max(2, yAt(v) - y0);
      return {
        date: e.diag_date, label: dateLabel(e.diag_date), x, y: y0 + barH,
        barY: y0, barH, labelY: y0 + barH + BAR_LABEL_OFFSET,
        text: v === 0 ? "0" : `−${fmtNumber(Math.abs(v))}`, bad: v < 0, hit: v < 0 ? "감점" : null,
      };
    }
    const hit = worstLimit(v, tab.limits);
    const y = yAt(v);
    return { date: e.diag_date, label: dateLabel(e.diag_date), x, y, labelY: y - 11, text: fmtNumber(v), bad: hit !== null, hit: hit?.label ?? null };
  });

  const segments: string[] = [];
  let current: string[] = [];
  for (const m of marks) {
    if (m.y === null) {
      if (current.length > 1) segments.push(current.join(" "));
      current = [];
    } else {
      current.push(`${m.x},${m.y}`);
    }
  }
  if (current.length > 1) segments.push(current.join(" "));

  return {
    kind: tab.kind,
    width,
    height,
    plot,
    dateY,
    marks,
    segments: tab.kind === "line" ? segments : [],
    limits: tab.limits.map((l) => ({ y: yAt(l.value), label: fmtNumber(l.value) })),
    // 막대 눈금은 실제 값(0 · 중간 · 가장 큰 감점) — 글씨 자리로 늘린 축 끝(−31.1 같은 값)은 보여주지 않는다
    ticks: (tab.kind === "bar" ? barTicks(deepest) : niceTicks(lo, hi)).map((v) => ({ y: yAt(v), label: fmtNumber(v) })),
    zeroY: tab.kind === "bar" ? yAt(0) : null,
  };
}

// ------------------------------------------------------------------ 이력 표(항목 × 진단일, 2026-12-07 개선안 ②)
// 진단일이 열(과거 → 최근, 그래프와 같은 방향), 항목이 행 — EF3처럼 칸이 많은 묶음도 옆으로 넓어지지 않는다.

export interface HistoryTableColumn {
  date: string;
  label: string; // YYYY.MM
  current: boolean; // 지금 점수에 쓰는 진단
}

export interface HistoryTableCell {
  text: string;
  bad: boolean; // 감점 기준을 넘은 값(빨간색)
}

export interface HistoryTableRow {
  key: string; // 입력 칸 이름, 감점 행은 "__score"
  label: string;
  tab: string | null; // 그래프 탭이 있는 행이면 그 탭 key(행을 눌러 탭을 고른다)
  isScore: boolean;
  cells: HistoryTableCell[];
}

export interface HistoryTable {
  columns: HistoryTableColumn[];
  rows: HistoryTableRow[];
}

/** 그 칸의 값이 감점 대상인지 — 숫자는 기준선(limits), 글자는 감점 값(bad). 그래프 탭이 없는 칸은 표시하지 않는다. */
export function isBadValue(chart: DiagnosisChart | undefined, value: unknown): boolean {
  if (!chart) return false;
  if (typeof value === "string") return chart.bad.includes(value);
  if (typeof value !== "number") return false;
  return chart.limits.some((l) => overLimit(value, l));
}

function cellText(value: unknown): string {
  if (typeof value === "number") return fmtNumber(value);
  if (typeof value === "string") return value === "" ? "(빈칸)" : value;
  return "—"; // 그날 그 항목 진단 없음(Stage 30)
}

export function buildHistoryTable(group: DiagnosisGroup): HistoryTable {
  const entries = [...group.entries].sort((a, b) => a.diag_date.localeCompare(b.diag_date));
  const charts = new Map(group.charts.map((c) => [c.field, c]));
  const rows: HistoryTableRow[] = group.columns.map((col) => {
    const chart = charts.get(col.name);
    return {
      key: col.name,
      label: col.label,
      tab: chart ? col.name : null,
      isScore: false,
      cells: entries.map((e) => ({ text: cellText(e.values[col.name]), bad: isBadValue(chart, e.values[col.name]) })),
    };
  });
  const deduction = scoreIsDeduction(entries);
  rows.push({
    key: "__score",
    label: group.score_label,
    tab: "__score",
    isScore: true,
    cells: entries.map((e) => ({
      text: typeof e.score === "number" ? e.score.toFixed(1) : "N/A",
      // 감점이면 0보다 작을 때 빨간색. EF3처럼 점수(POF)를 보여주는 묶음은 값 자체가 점수라 표시하지 않는다
      bad: deduction && typeof e.score === "number" && e.score < 0,
    })),
  });
  return {
    columns: entries.map((e) => ({ date: e.diag_date, label: dateLabel(e.diag_date), current: e.current })),
    rows,
  };
}
