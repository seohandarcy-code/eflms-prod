"""진단 이력 (Stage 24-1, 2026-12-07).

진단일이 있는 입력 묶음을 유형 모듈이 `DIAGNOSIS_GROUPS`로 선언한다(없으면 이 기능을 쓰지 않는 유형 — 지금처럼 동작):

    DIAGNOSIS_GROUPS = [{"key": "sf6", "label": "SF6 가스 분석", "date": "sf6_diag_time",
                         "fields": ["sf6_so2", ...], "score_field": "sf6_minus", "score_label": "SF6 감점",
                         "charts": {"sf6_h2o": {"limits": [{"value": 150, "op": "gt", "label": "150 초과 −10"}]},
                                    "sf6_leak": {"bad": ["있음"]}}}]

`charts`(선택)는 상세 화면 이력 그래프의 탭(순서대로)과 표시 기준 — 숫자 칸은 감점 기준선 `limits`(op gt 초과·ge 이상·
le 이하·lt 미만, 위·아래 판정에 다른 값이 필요하면 `given`), 글자 칸은 감점이 붙는 값 `bad`, 설명 `note`. 기준선이 실제 계산과 같은지
tests/test_diagnosis_history.py가 기준선 바로 위·아래 값을 계산기에 넣어 확인한다(감점 기준을 프론트에 하드코딩하지 않는다).
설비 입력값에 따라 기준이 다르면 `limits_by`({"field": 입력 컬럼, "default": 값, "options": {값: limits}}) — 상세 화면은
그 설비 값의 limits를 준다(EF1 DGA 절연유별, 2026-12-08). 기준선 하나로 최종 감점이 정해지지 않는 묶음은 `chart_score`
(행 → 감점, 선택)로 테스트가 확인할 점수를 준다(EF1 DGA — TCG 보정 전 가스 판정).

규칙(2026-12-07 사용자 결정)
- 설비 파일에 같은 설비가 진단일만 다르게 여러 줄 있어도 받는다. 묶음마다 진단일별 이력 1건씩 쌓는다
  (같은 설비·묶음·진단일 = 한 건 — 다시 넣으면 그 날짜 값을 바꾼다).
- 점수와 화면의 현재값은 **묶음마다 진단일이 가장 최근인 값**이다. 옛 진단을 나중에 넣으면 이력에만 더해지고 점수는 그대로.
- 진단이 아닌 항목(부하율·등급 등)은 진단일이 가장 최근인 줄의 값을 쓴다(줄의 진단일 = 그 줄 묶음 진단일 중 가장 늦은 날,
  같으면 파일에서 아래 줄).
- 진단일이 N/A인 묶음(2026-12-08 변경): 그 설비가 한 줄뿐이면 이력 없이 지금처럼 그 줄 값을 현재값으로.
  여러 줄이면 "그 줄엔 그 진단이 없음"으로 보고 건너뛴다(이력에 넣지 않음 — 값이 적혀 있으면 안내만, 임포트 history_notes).
  그 묶음의 현재값은 다른 줄·DB 이력의 가장 최근 진단. 한 줄에 진단일이 하나도 없으면 행 오류(어느 진단인지 모름).
- 묶음 진단일 조합(N/A 자리 포함)이 같은 두 줄은 같은 설비 중복으로 거부(지금처럼), 같은 묶음·진단일인데 값이 다른 줄도 행 오류.
- 빈 진단 항목(2026-12-10, Stage 30 사용자 결정): 묶음 값 칸의 빈 칸·N/A는 "그 진단일엔 그 항목 진단 없음"(이력에 null).
  계산은 묶음의 가장 최근 진단을 쓰되, 그날 값이 없는 항목은 **그 항목 값이 있는 가장 최근 진단**의 값으로 채운다
  (`resolve`, 출처 날짜는 `carried` — 상세 화면 원본 데이터 옆 표시·임포트 안내). 어느 진단에도 값이 없는 항목만 공통 N/A
  규칙(감점 0). 진단일을 계산에 쓰는 묶음(EF1 Furan 연평균)은 `"fallback": "group"` — 항목을 섞지 않고 값이 모두 있는 가장 최근
  진단 전체를 쓴다(없으면 가장 최근 진단 그대로). 진단일은 있는데 값이 모두 빈 묶음은 이력에 넣지 않는다.
  유형 입력 테이블에는 채운 값이 저장되므로 점수 갱신·5개년 예측·상세는 같은 값으로 계산한다. 내려받기·행 편집은
  이력의 원래 값(빈 항목은 N/A)을 보여 줘서, 다시 넣어도 이전 값이 그 날짜 측정값으로 바뀌지 않는다(`raw_current`).

유형 입력 테이블(예: gis_sf6_reading)은 그대로 "현재값"이다 — 계산·화면·점수 갱신 코드는 바뀌지 않는다.
이 기능 전에 저장된 값은 diagnosis_history에 없으므로, 현재값을 "그 진단일의 이력 1건"으로 함께 보고 다음 반영 때 적는다.

이 모듈의 함수는 commit하지 않는다.
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import now_kst_naive
from app.db.models import DiagnosisHistory

# 묶음별 이력: {group_key: {진단일: {컬럼: 값}}}
Entries = dict[str, dict[date, dict[str, Any]]]


def groups(module) -> list[dict]:
    return list(getattr(module, "DIAGNOSIS_GROUPS", ()) or ())


def value_fields(module) -> set[str]:
    """진단 묶음 값 칸(진단일 제외) — 빈 칸을 받는 칸."""
    return {f for g in groups(module) for f in g["fields"]}


def _dtypes(module) -> dict[str, str]:
    return {c["name"]: c.get("dtype") for c in module.INPUT_COLUMNS}


def _jsonable(value: Any) -> Any:
    return value.isoformat() if isinstance(value, date) else value


def _typed(value: Any, dtype: str | None) -> Any:
    if value is not None and dtype == "date" and isinstance(value, str):
        return date.fromisoformat(value)
    return value


# ------------------------------------------------------------------ 파일 줄 → 이력
def row_date(module, row: dict) -> date | None:
    """줄의 진단일 — 묶음 진단일 중 가장 늦은 날(없으면 None)."""
    dates = [row.get(g["date"]) for g in groups(module) if row.get(g["date"]) is not None]
    return max(dates) if dates else None


def validate_rows(module, numbered_rows: list[tuple[int, dict]]) -> list[tuple[int, str, str, str]]:
    """같은 설비의 여러 줄 검사 — (줄 번호, 컬럼, 값, 사유). 한 줄이면 검사할 것이 없다."""
    if len(numbered_rows) < 2:
        return []
    errors = []
    seen: dict[tuple[str, date], tuple[int, dict]] = {}
    seen_dates: dict[tuple, int] = {}
    for line, row in numbered_rows:
        dates = tuple(row.get(g["date"]) for g in groups(module))
        if all(d is None for d in dates):
            first = groups(module)[0]
            errors.append((line, first["date"], "N/A", "같은 설비가 여러 줄이면 줄마다 진단일이 하나는 있어야 함"))
            continue
        # 묶음 진단일(N/A 자리 포함)이 모두 같은 줄은 다른 진단이 아니라 같은 설비가 두 번 들어간 것 — 중복으로 거부한다
        if dates in seen_dates:
            errors.append((line, module.NAME_FIELD, f"{row.get('factory_code')} / {row.get(module.NAME_FIELD)}",
                           f"{seen_dates[dates]}행과 같은 설비·같은 진단일 중복"))
            continue
        seen_dates.setdefault(dates, line)
        for g in groups(module):
            d = row.get(g["date"])
            if d is None:  # 이 줄엔 그 진단이 없다(2026-12-08) — 건너뛴다
                continue
            values = {f: row.get(f) for f in g["fields"]}
            prev = seen.get((g["key"], d))
            if prev is not None and prev[1] != values:
                errors.append((line, g["date"], d.isoformat(), f"{prev[0]}행과 {g['label']} 진단일이 같은데 값이 다름"))
            seen.setdefault((g["key"], d), (line, values))
    return errors


def latest_line(module, numbered_rows: list[tuple[int, dict]]) -> tuple[int, dict]:
    """진단일이 가장 최근인 줄(같으면 파일에서 아래 줄) — 진단이 아닌 항목은 이 줄 값을 쓴다."""
    return max(numbered_rows, key=lambda item: (row_date(module, item[1]) or date.min, item[0]))


def file_entries(module, numbered_rows: list[tuple[int, dict]]) -> Entries:
    """파일 줄 → 묶음별 이력. 진단일은 있는데 그 묶음 값이 모두 비어 있으면 그 진단은 없는 것으로 본다(Stage 30)."""
    out: Entries = {g["key"]: {} for g in groups(module)}
    for _, row in sorted(numbered_rows):
        for g in groups(module):
            d = row.get(g["date"])
            values = {f: row.get(f) for f in g["fields"]}
            if d is not None and any(v is not None for v in values.values()):
                out[g["key"]][d] = values
    return out


def merge(base: Entries, newer: Entries) -> Entries:
    """newer가 같은 진단일 값을 덮어쓴다."""
    keys = set(base) | set(newer)
    return {k: {**base.get(k, {}), **newer.get(k, {})} for k in keys}


def resolve(group: dict, by_date: dict[date, dict], upto: date | None = None) -> tuple[date, dict, dict[str, date]] | None:
    """계산에 쓸 묶음 진단 — (진단일, 값, 이전 진단에서 채운 항목 → 그 진단일). upto가 있으면 그날까지의 이력만 본다.

    항목별(기본): 가장 최근 진단의 값, 빈 항목은 그 항목 값이 있는 가장 최근 진단에서 채운다(Stage 30).
    묶음 전체(`fallback: "group"`, EF1 Furan): 값이 모두 있는 가장 최근 진단 그대로(없으면 가장 최근 진단)."""
    dates = sorted((d for d in by_date if upto is None or d <= upto), reverse=True)
    if not dates:
        return None
    fields = group["fields"]
    if group.get("fallback") == "group":
        full = next((d for d in dates if all(by_date[d].get(f) is not None for f in fields)), dates[0])
        return full, dict(by_date[full]), {}
    latest = dates[0]
    values = dict(by_date[latest])
    carried: dict[str, date] = {}
    for f in fields:
        if values.get(f) is not None:
            continue
        older = next((d for d in dates[1:] if by_date[d].get(f) is not None), None)
        if older is not None:
            values[f] = by_date[older][f]
            carried[f] = older
    return latest, values, carried


def apply_latest(module, row: dict, entries: Entries, multi: bool = False) -> dict:
    """묶음마다 계산에 쓸 진단(`resolve`)으로 바꾼 입력 행. 한 줄 입력에서 진단일이 N/A인 묶음은 줄 값을 그대로 둔다.
    여러 줄 입력(multi)이면 대표 줄에 그 묶음 진단일이 없어도 다른 줄·DB 이력의 진단을 쓴다(2026-12-08)."""
    out = dict(row)
    for g in groups(module):
        if row.get(g["date"]) is None and not multi:
            continue
        picked = resolve(g, entries.get(g["key"]) or {})
        if picked is None:
            continue
        d, values, _ = picked
        out[g["date"]] = d
        out.update(values)
    return out


def carried_fields(module, entries: Entries) -> dict[str, dict[str, date]]:
    """묶음별로 이전 진단에서 채운 항목 → 그 진단일(없는 묶음은 뺀다)."""
    out = {}
    for g in groups(module):
        picked = resolve(g, entries.get(g["key"]) or {})
        if picked and picked[2]:
            out[g["key"]] = picked[2]
    return out


def carried_notes(module, name: str, entries: Entries, only: str | None = None) -> list[str]:
    """임포트 안내 — "설비 — 묶음: 항목은 이전 진단(날짜) 값으로 계산"."""
    labels = {c["name"]: c.get("label", c["name"]) for c in module.INPUT_COLUMNS}
    out = []
    for g in groups(module):
        if only is not None and g["key"] != only:
            continue
        carried = carried_fields(module, entries).get(g["key"])
        if carried:
            parts = ", ".join(f"{labels.get(f, f)} {d.isoformat()}" for f, d in carried.items())
            out.append(f"{name} — {g['label']}: 최근 진단에 없는 항목은 이전 진단 값으로 계산({parts})")
    return out


def raw_current(module, row: dict, entries: Entries) -> dict:
    """내려받기·행 편집용 — 계산에 쓰는 진단일의 원래 이력 값(빈 항목은 None)으로 바꾼 행.
    입력 테이블에는 이전 진단에서 채운 값이 들어 있어, 그대로 내보내면 다시 넣을 때 그 값이 그날 측정값이 된다."""
    out = dict(row)
    for g in groups(module):
        d = row.get(g["date"])
        raw = (entries.get(g["key"]) or {}).get(d)
        if d is not None and raw is not None:
            out.update({f: raw.get(f) for f in g["fields"]})
    return out


def ignored_values(module, numbered_rows: list[tuple[int, dict]]) -> list[tuple[int, dict, list[str]]]:
    """여러 줄 입력에서 진단일이 N/A인데 값이 적힌 묶음 — (줄 번호, 묶음, 값이 있는 칸). 이력에 넣지 않고 안내만 한다."""
    if len(numbered_rows) < 2:
        return []
    out = []
    for line, row in sorted(numbered_rows, key=lambda item: item[0]):
        for g in groups(module):
            if row.get(g["date"]) is None:
                filled = [f for f in g["fields"] if row.get(f) is not None]
                if filled:
                    out.append((line, g, filled))
    return out


def missing_value_warnings(module, rows: list[dict], shown: int = 10) -> list[str]:
    """점수에 쓰는 진단(진단일 있음)에 빈 칸이 있는 설비 — 묶음마다 경고 한 줄(설비 shown대까지 이름, 나머지는 '외 N대').
    rows는 이전 진단으로 채운 뒤의 행이라, 여기 남는 빈 칸은 어느 진단에도 값이 없는 항목이다(Stage 30)."""
    out = []
    for g in groups(module):
        hits = []
        for row in rows:
            d = row.get(g["date"])
            if d is None:
                continue
            missing = [f for f in g["fields"] if row.get(f) is None]
            if missing:
                hits.append(f"{row.get('factory_code')}/{row.get(module.NAME_FIELD)}({d.isoformat()}: {', '.join(missing)})")
        if not hits:
            continue
        listed = ", ".join(hits[:shown]) + (f" 외 {len(hits) - shown}대" if len(hits) > shown else "")
        note = g.get("missing_note") or "그 칸을 읽는 판정은 하지 않음(감점 0)"
        out.append(f"{g['label']} 최근 진단에 빈 값 {len(hits)}대(이전 진단에도 값 없음) — {listed}. {note}")
    return out


# ------------------------------------------------------------------ DB
async def stored_entries(session: AsyncSession, module, equipment_id: int, current_row: dict | None) -> Entries:
    """DB 이력 + 지금 현재값(그 진단일이 이력에 없으면 1건으로 본다 — 이 기능 전에 저장된 값)."""
    out: Entries = {g["key"]: {} for g in groups(module)}
    if not out:
        return out
    dtypes = _dtypes(module)
    rows = (await session.execute(
        select(DiagnosisHistory).where(DiagnosisHistory.equipment_id == equipment_id)
    )).scalars().all()
    for h in rows:
        if h.group_key in out:
            raw = json.loads(h.values_json)
            out[h.group_key][h.diag_date] = {k: _typed(v, dtypes.get(k)) for k, v in raw.items()}
    if current_row is not None:
        for g in groups(module):
            d = current_row.get(g["date"])
            if d is not None and d not in out[g["key"]]:
                out[g["key"]][d] = {f: current_row.get(f) for f in g["fields"]}
    return out


async def save(session: AsyncSession, module, equipment_id: int, entries: Entries) -> None:
    """설비의 이력을 entries로 맞춘다(지우고 다시 쓴다)."""
    if not groups(module):
        return
    await session.execute(delete(DiagnosisHistory).where(DiagnosisHistory.equipment_id == equipment_id))
    now = now_kst_naive()
    for key, by_date in entries.items():
        for d, values in by_date.items():
            session.add(DiagnosisHistory(
                equipment_id=equipment_id, group_key=key, diag_date=d, recorded_at=now,
                values_json=json.dumps({k: _jsonable(v) for k, v in values.items()}, ensure_ascii=False),
            ))


async def delete_for(session: AsyncSession, equipment_ids) -> None:
    """설비(들)의 이력을 지운다 — equipment_ids는 id 목록 또는 select 서브쿼리."""
    await session.execute(delete(DiagnosisHistory).where(DiagnosisHistory.equipment_id.in_(equipment_ids)))


# ------------------------------------------------------------------ 변경 기록(되돌리기)용
def snapshot(entries: Entries) -> dict[str, list[dict]]:
    """JSON으로 남길 모양 — 묶음별 진단일 순."""
    return {
        key: [{"date": d.isoformat(), "values": {k: _jsonable(v) for k, v in by_date[d].items()}} for d in sorted(by_date)]
        for key, by_date in sorted(entries.items())
    }


def from_snapshot(module, data: dict[str, list[dict]] | None) -> Entries:
    dtypes = _dtypes(module)
    out: Entries = {g["key"]: {} for g in groups(module)}
    for key, items in (data or {}).items():
        for item in items:
            out.setdefault(key, {})[date.fromisoformat(item["date"])] = {
                k: _typed(v, dtypes.get(k)) for k, v in item["values"].items()
            }
    return out


# ------------------------------------------------------------------ 화면
def _limits_for(spec: dict, row: dict) -> list[dict]:
    """그래프 기준선 — limits_by가 있으면 그 설비 입력값(없거나 모르는 값이면 default)의 기준."""
    by = spec.get("limits_by")
    if not by:
        return spec.get("limits", [])
    options = by["options"]
    value = row.get(by["field"])
    return options.get(value if value in options else by["default"], [])


async def detail(session: AsyncSession, module, equipment_id: int) -> list[dict]:
    """상세 화면의 진단 이력 표 — 묶음마다 최근 진단일부터, 그 진단으로 계산한 감점과 점수 반영 여부."""
    if not groups(module):
        return []
    from app.services.reference_data import calc_options  # 순환 import 방지

    loaded = await module.load_inputs(session, equipment_id)
    if loaded is None:
        return []
    row, as_of = loaded
    entries = await stored_entries(session, module, equipment_id, row)
    options = await calc_options(session, module)
    labels = {c["name"]: c.get("label", c["name"]) for c in module.INPUT_COLUMNS}
    dtypes = _dtypes(module)
    out = []
    for g in groups(module):
        items = []
        by_date = entries[g["key"]]
        for d in sorted(by_date, reverse=True):
            values = by_date[d]
            # 그날 진단의 감점 — 그날까지의 이력으로 빈 항목을 채워 계산한다(점수 계산과 같은 규칙, Stage 30)
            used_date, used, _ = resolve(g, by_date, upto=d)
            calc = module.calculate({**row, **used, g["date"]: used_date}, as_of=as_of, **options)
            items.append({
                "diag_date": d,
                "values": {k: _jsonable(v) for k, v in values.items()},
                "score": calc.get(g["score_field"]),
                "current": d == row.get(g["date"]) and all(v is None or row.get(k) == v for k, v in values.items()),
            })
        picked = resolve(g, by_date)
        out.append({
            "key": g["key"], "label": g["label"], "date_label": labels.get(g["date"], g["date"]),
            "score_label": g["score_label"],
            "columns": [{"name": f, "label": labels.get(f, f), "dtype": dtypes.get(f) or "str"} for f in g["fields"]],
            "entries": items,
            # 원본 데이터(현재값) 중 이전 진단에서 채운 항목 → 그 진단일
            "carried": {f: d.isoformat() for f, d in (picked[2] if picked else {}).items()},
            "charts": [
                {
                    "field": f, "label": labels.get(f, f),
                    "kind": "number" if dtypes.get(f) in ("int", "float") else "category",
                    "limits": _limits_for(spec, row), "bad": spec.get("bad", []), "note": spec.get("note"),
                }
                for f, spec in (g.get("charts") or {}).items()
            ],
        })
    return out
