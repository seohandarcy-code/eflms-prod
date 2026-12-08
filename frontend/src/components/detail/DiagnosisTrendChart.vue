<script setup lang="ts">
// 진단 이력 그래프(Stage 24-1, 안 1) — 한 탭 = 한 계열(범례 없음, 제목이 이름). 숫자는 꺾은선 + 감점 기준선(빨간 점선),
// 기준을 넘은 진단은 빨간 점 + 값 글자로(색만으로 구분하지 않음). 글자 칸은 진단별 상태 점, 감점은 아래로 내려가는 막대.
// 좌표 계산은 utils/diagnosisChart.ts, 기준값은 백엔드 그대로. 마우스를 올리면 그 진단의 툴팁(표가 같은 내용의 표 보기).
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import type { DiagnosisEntry } from "../../types/equipment";
import { buildTrend, type TrendTab } from "../../utils/diagnosisChart";

const props = defineProps<{ entries: DiagnosisEntry[]; tab: TrendTab }>();

const HEIGHT = 240;
const box = ref<HTMLElement | null>(null);
const width = ref(520);
const hover = ref<number | null>(null);
let observer: ResizeObserver | null = null;

onMounted(() => {
  if (!box.value) return;
  width.value = Math.max(280, box.value.clientWidth);
  observer = new ResizeObserver(([entry]) => {
    width.value = Math.max(280, Math.floor(entry.contentRect.width));
  });
  observer.observe(box.value);
});
onBeforeUnmount(() => observer?.disconnect());

const geo = computed(() => buildTrend(props.entries, props.tab, width.value, HEIGHT));
const step = computed(() => {
  const n = geo.value.marks.length;
  return n <= 1 ? geo.value.plot.right - geo.value.plot.left : (geo.value.plot.right - geo.value.plot.left) / (n - 1);
});
const summary = computed(
  () => `${props.tab.label} 진단 이력: ` + geo.value.marks.map((m) => `${m.label} ${m.text}${m.bad ? "(감점)" : ""}`).join(", "),
);
const tip = computed(() => {
  if (hover.value === null) return null;
  const m = geo.value.marks[hover.value];
  if (!m) return null;
  const left = Math.min(Math.max(m.x - 80, 0), width.value - 160);
  return { m, style: { left: `${left}px`, top: `${Math.max(0, (m.y ?? geo.value.plot.top) - 64)}px` } };
});
</script>

<template>
  <div ref="box" class="trend" @mouseleave="hover = null">
    <svg :width="geo.width" :height="geo.height" role="img" :aria-label="summary">
      <g class="ticks">
        <template v-for="t in geo.ticks" :key="'t' + t.label">
          <line :x1="geo.plot.left" :x2="geo.plot.right" :y1="t.y" :y2="t.y" />
          <text :x="geo.plot.left - 6" :y="t.y + 3" text-anchor="end">{{ t.label }}</text>
        </template>
      </g>
      <line v-if="geo.kind === 'category'" class="cat-axis" :x1="geo.plot.left" :x2="geo.plot.right"
        :y1="(geo.plot.top + geo.plot.bottom) / 2" :y2="(geo.plot.top + geo.plot.bottom) / 2" />
      <g class="limits">
        <template v-for="l in geo.limits" :key="'l' + l.label">
          <line :x1="geo.plot.left" :x2="geo.plot.right" :y1="l.y" :y2="l.y" />
          <text :x="geo.plot.right + 6" :y="l.y + 3">{{ l.label }}</text>
        </template>
      </g>
      <polyline v-for="(pts, i) in geo.segments" :key="'s' + i" class="series" :points="pts" />
      <line v-if="geo.zeroY !== null" class="zero" :x1="geo.plot.left" :x2="geo.plot.right" :y1="geo.zeroY" :y2="geo.zeroY" />

      <g v-for="(m, i) in geo.marks" :key="m.date" class="mark" :class="{ bad: m.bad, on: hover === i }">
        <template v-if="m.y !== null">
          <rect v-if="geo.kind === 'bar'" class="bar" :x="m.x - 12" :y="m.barY" width="24" :height="m.barH" rx="3" />
          <circle v-else class="dot" :cx="m.x" :cy="m.y" :r="geo.kind === 'category' ? 7 : 5" />
          <text class="value" :x="m.x" :y="m.labelY" text-anchor="middle">{{ m.text }}</text>
        </template>
        <text class="date" :x="m.x" :y="geo.dateY" text-anchor="middle">{{ m.label }}</text>
        <rect class="hit" :x="m.x - step / 2" :y="0" :width="step" :height="geo.height" @mouseenter="hover = i" />
      </g>
    </svg>
    <div v-if="tip" class="tip" :style="tip.style" role="status">
      <div class="tip-date">{{ tip.m.date }}</div>
      <div><b>{{ tab.label }}</b> {{ tip.m.text }}</div>
      <div v-if="tip.m.hit" class="tip-hit">{{ tip.m.hit }}</div>
    </div>
  </div>
</template>

<style scoped>
.trend {
  position: relative;
  width: 100%;
  min-width: 0;
}
svg {
  display: block;
  overflow: visible;
  font-family: "IBM Plex Mono", ui-monospace, monospace;
}
.ticks line {
  stroke: #eef0f3;
}
.ticks text,
.date {
  font-size: 10px;
  fill: #5f6672;
}
.cat-axis,
.zero {
  stroke: #c9ced6;
}
.limits line {
  stroke: #c4392b;
  stroke-dasharray: 4 3;
}
.limits text {
  font-size: 10px;
  font-weight: 600;
  fill: #c4392b;
}
.series {
  fill: none;
  stroke: #3b6fb6;
  stroke-width: 2;
  stroke-linejoin: round;
}
.dot {
  fill: #ffffff;
  stroke: #3b6fb6;
  stroke-width: 2;
}
.bar {
  fill: #c9d6ea;
}
.value {
  font-size: 10px;
  font-weight: 600;
  fill: #4a5361;
}
.mark.bad .dot {
  fill: #c4392b;
  stroke: #ffffff;
}
.mark.bad .bar {
  fill: #c4392b;
}
.mark.bad .value {
  fill: #c4392b;
}
.mark.on .dot {
  stroke-width: 3;
}
.hit {
  fill: transparent;
  cursor: default;
}
.tip {
  position: absolute;
  width: 160px;
  box-sizing: border-box;
  pointer-events: none;
  background: #2b313b;
  color: #ffffff;
  border-radius: 6px;
  padding: 6px 8px;
  font-size: 11px;
  line-height: 1.5;
}
.tip-date {
  font-family: "IBM Plex Mono", ui-monospace, monospace;
  color: #c9ced6;
}
.tip-hit {
  color: #ffb4a8;
  font-weight: 600;
}
</style>
