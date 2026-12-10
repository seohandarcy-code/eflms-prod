"""진단 이력 전용 파일 넣기·내려받기 (Stage 24-2, 2026-12-08 사용자 결정).

설비 파일에 같은 설비를 진단일별 여러 줄로 넣는 방법(Stage 24-1)은 진단이 아닌 칸까지 다 채워야 한다. 이 파일은
**진단 묶음 하나**(`DIAGNOSIS_GROUPS`의 key — EF1 dga·furan·dielectric·acid·moisture, EF2 sf6, EF3 condition)의
값만 담는다:

    factory_code  <설비명 컬럼(NAME_FIELD)>  <묶음 진단일 컬럼>  <묶음 값 컬럼...>

컬럼 이름은 설비 파일과 같다(설비 파일에서 열만 잘라 붙여도 된다). 읽기 규칙(탭 구분·UTF-8/CP949·따옴표·날짜 4가지
표기·한글 항목명 행 건너뛰기·N/A)은 설비 임포트와 같다(import_service의 함수를 그대로 쓴다).

규칙
- 같은 설비·같은 진단일이 이미 있으면 그 값을 바꾸고(갱신), 없으면 더한다(추가). 지우기·교체는 없다(다음 후보).
- 등록되지 않은 설비, 진단일 N/A·빈 칸, 파일 안 같은 설비·진단일 두 줄은 행 오류 — 이력 파일로 설비를 만들지 않는다.
- 값 칸은 빈 칸·N/A 가능 = 그날 그 항목 진단 없음(Stage 30) — 계산은 그 항목 값이 있는 이전 진단으로 채운다(diagnosis_history.resolve,
  안내 history_notes). 어느 진단에도 없으면 빈 값 경고(missing_value_warnings). 값이 모두 빈 줄은 진단이 없는 것으로 보고 건너뛴다.
- 합친 이력에서 그 묶음의 가장 최근 진단이 바뀐 설비만 입력 테이블 현재값을 바꾸고 점수를 다시 계산한다(오늘 기준).
  옛 진단만 더해지면 이력에만 들어가고 점수·진단 데이터 반영일은 그대로. 현재값을 바꿀 때도 그 묶음 값이 없는
  입력 테이블의 반영일은 그대로 둔다.
- 바뀐 것이 없는 설비는 반영하지 않는다. 오류가 한 행이라도 있으면 전체를 반영하지 않고, 반영 중 실패해도 전체 rollback.
- 변경 이력(kind=history_import, 설비 데이터와 같은 target_table "")에 설비별 전후 값(_history 포함)을 남겨 되돌릴 수 있다.

내려받기는 넣는 파일과 같은 형식(한글 항목명 행 + 영문 헤더) — 모든 설비의 모든 진단일(이 기능 전 현재값 포함,
진단일 오래된 순). 내려받은 파일을 그대로 다시 넣으면 바뀌는 것이 없다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DiagnosisHistory, Equipment
from app.equipment_types.na import is_na_token
from app.equipment_types.registry import UnknownEquipmentTypeError, get_module
from app.services import change_service, diagnosis_history, job_lock
from app.services.import_service import RowError, _cast_value, _check_allowed, _parse_lines, _read_text
from app.services.ingest import ingest_row
from app.services.reference_data import calc_options

ACTION_INSERT = "추가"
ACTION_UPDATE = "갱신"
ACTION_SAME = "변경 없음"


class HistoryFileError(ValueError):
    """잘못된 유형·묶음 — 메시지를 그대로 사용자에게 보여준다."""


@dataclass
class HistoryImportResult:
    file_path: str
    ef_code: str
    group: str
    group_label: str = ""
    dry_run: bool = False
    total_rows: int = 0
    inserted_entries: int = 0  # 새로 더하는(더한) 진단일
    updated_entries: int = 0  # 값을 바꾸는(바꾼) 진단일
    unchanged_rows: int = 0  # 지금과 같아 반영하지 않는 줄
    equipment_count: int = 0  # 이력이 바뀌는(바뀐) 설비 수
    score_changed: int = 0  # 그 묶음 최근 진단이 바뀌어 점수를 다시 계산하는(한) 설비 수
    imported_rows: int = 0  # 반영한 줄 수(검증만이면 0)
    change_id: int | None = None
    file_errors: list[str] = field(default_factory=list)
    row_errors: list[RowError] = field(default_factory=list)
    unknown_columns: list[str] = field(default_factory=list)
    na_values: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    history_notes: list[str] = field(default_factory=list)
    # 줄별 구분 — 추가/갱신/변경 없음, current = 이 줄 진단이 그 설비의 최근 진단(점수에 씀)
    row_actions: list[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.file_errors and not self.row_errors


# ------------------------------------------------------------------ 묶음·양식
def resolve(ef_code: str, group_key: str) -> tuple[Any, dict]:
    try:
        module = get_module(ef_code)
    except UnknownEquipmentTypeError as exc:
        raise HistoryFileError(str(exc)) from None
    groups = diagnosis_history.groups(module)
    if not groups:
        raise HistoryFileError(f"{ef_code}에는 진단 이력 묶음이 없음")
    for g in groups:
        if g["key"] == group_key:
            return module, g
    raise HistoryFileError(f"{ef_code}에 없는 진단 묶음: {group_key} (있는 묶음: {', '.join(g['key'] for g in groups)})")


def column_names(module, group: dict) -> list[str]:
    return ["factory_code", module.NAME_FIELD, group["date"], *group["fields"]]


def columns(module, group: dict) -> list[dict]:
    by_name = {c["name"]: c for c in module.INPUT_COLUMNS}
    return [by_name[n] for n in column_names(module, group)]


def required_names(module, group: dict) -> set[str]:
    """N/A를 받지 않는 칸 — 설비와 진단일."""
    return {"factory_code", module.NAME_FIELD, group["date"]}


async def group_counts(session: AsyncSession, module) -> dict[str, int]:
    """묶음별 저장된 이력 건수(diagnosis_history 행 — 이 기능 전 현재값은 다음 반영 때 적히므로 빠질 수 있다)."""
    rows = (await session.execute(
        select(DiagnosisHistory.group_key, func.count())
        .join(Equipment, Equipment.equipment_id == DiagnosisHistory.equipment_id)
        .where(Equipment.ef_code == module.EF_CODE)
        .group_by(DiagnosisHistory.group_key)
    )).all()
    return dict(rows)


# ------------------------------------------------------------------ 읽기·검증
def _parse(text: str, module, group: dict, result: HistoryImportResult) -> list[tuple[int, dict]]:
    names = column_names(module, group)
    cols = {c["name"]: c for c in columns(module, group)}
    header, raw_rows = _parse_lines(text, names)
    if not header:
        result.file_errors.append("파일이 비어 있음")
        return []
    header = [h.strip() for h in header]
    for h in header:
        if h and h not in cols:
            result.unknown_columns.append(h)
    missing = [n for n in names if n not in header]
    if missing:
        result.file_errors.append(f"필수 컬럼 없음: {', '.join(missing)}")
        return []
    result.total_rows = len(raw_rows)
    required = required_names(module, group)
    parsed = []
    for line, cells in raw_rows:
        if len(cells) != len(header):
            result.row_errors.append(RowError(line, "(행 전체)", f"{len(cells)}칸", f"칸 수 불일치(헤더 {len(header)}칸)"))
            continue
        row: dict = {}
        for h, raw in zip(header, cells):
            col = cols.get(h)
            if col is None:
                continue
            if h in group["fields"] and raw.strip() == "":  # 빈 칸 = 그날 그 항목 진단 없음(Stage 30)
                row[h] = None
                result.na_values[h] = result.na_values.get(h, 0) + 1
                continue
            if is_na_token(raw):
                if h in required:
                    result.row_errors.append(RowError(line, h, raw, "N/A 불가(설비·진단일)"))
                else:
                    row[h] = None
                    result.na_values[h] = result.na_values.get(h, 0) + 1
                continue
            try:
                value = _cast_value(raw, col["dtype"])
            except (ValueError, TypeError):
                if raw.strip() == "":
                    reason = f"빈 값({col['dtype']} 필요)"
                elif col["dtype"] == "date":
                    reason = "date 형식이 아님(YYYY-MM-DD, YYYY.MM.DD, YYYY/MM/DD, YYYYMMDD)"
                else:
                    reason = f"{col['dtype']} 형식이 아님"
                result.row_errors.append(RowError(line, h, raw, reason))
                continue
            reason = _check_allowed(value, col)
            if reason:
                result.row_errors.append(RowError(line, h, raw, reason))
            row[h] = value
        parsed.append((line, row))
    return parsed


# ------------------------------------------------------------------ 넣기
def _touched_models(module, group: dict) -> set[str]:
    """그 묶음 값이 들어 있는 입력 테이블 — 현재값을 바꿀 때 반영일을 새로 적는 테이블(대소문자 무시, 예: furan_5H2F)."""
    wanted = {f.lower() for f in group["fields"]}
    out = set()
    for model in change_service._input_models(module):
        if wanted & {c.name.lower() for c in model.__table__.columns}:
            out.add(model.__tablename__)
    return out


async def _restore_dates(session: AsyncSession, module, equipment_id: int, dates: dict, keep: set[str]) -> None:
    models = {m.__tablename__: m for m in change_service._input_models(module)}
    for table, cols in (dates or {}).items():
        model = models.get(table)
        if model is None or table in keep:
            continue
        values = {c: date.fromisoformat(v) if isinstance(v, str) else v for c, v in cols.items() if hasattr(model, c)}
        if values:
            await session.execute(update(model).where(model.equipment_id == equipment_id).values(**values))


async def import_history_text(
    session: AsyncSession,
    text: str,
    ef_code: str,
    group_key: str,
    *,
    dry_run: bool = False,
    actor: str = "cli",
    source_name: str = "",
) -> HistoryImportResult:
    """진단 이력 파일 내용을 검증(dry_run) 또는 반영한다. 잘못된 유형·묶음은 file_errors."""
    result = HistoryImportResult(file_path=source_name, ef_code=ef_code, group=group_key, dry_run=dry_run)
    try:
        module, group = resolve(ef_code, group_key)
    except HistoryFileError as exc:
        result.file_errors.append(str(exc))
        return result
    result.group_label = group["label"]
    name_field = module.NAME_FIELD
    date_col = group["date"]

    parsed = _parse(text, module, group, result)
    if result.file_errors:
        return result

    # 설비 등록 여부·파일 안 중복
    seen: dict[tuple, int] = {}
    equipment: dict[tuple, Equipment] = {}
    for line, row in parsed:
        key = (row.get("factory_code"), row.get(name_field))
        if None in key or row.get(date_col) is None:
            continue  # N/A·형식 오류는 위에서 이미 행 오류
        if key not in equipment:
            eq = await change_service.find_equipment(session, ef_code, key[0], key[1])
            if eq is None:
                result.row_errors.append(RowError(line, name_field, f"{key[0]} / {key[1]}", "등록되지 않은 설비(이력 파일로는 설비를 만들지 않음)"))
                continue
            equipment[key] = eq
        dup = (*key, row[date_col])
        if dup in seen:
            result.row_errors.append(RowError(line, date_col, row[date_col].isoformat(), f"{seen[dup]}행과 같은 설비·같은 진단일 중복"))
            continue
        seen[dup] = line
    result.row_errors.sort(key=lambda e: e.row_number)
    if result.row_errors:
        return result

    # 설비별로 합친다
    by_key: dict[tuple, list[tuple[int, dict]]] = {}
    for line, row in parsed:
        by_key.setdefault((row["factory_code"], row[name_field]), []).append((line, row))
    options = await calc_options(session, module)
    plans = []  # (equipment, before, new_row 또는 None(현재값 그대로), merged)
    actions: dict[int, dict] = {}
    new_current_rows = []
    for key, items in by_key.items():
        eq = equipment[key]
        loaded = await module.load_inputs(session, eq.equipment_id)
        if loaded is None:
            for line, _ in items:
                result.row_errors.append(RowError(line, name_field, f"{key[0]} / {key[1]}", "설비 입력값을 읽지 못함"))
            continue
        current_row, _as_of = loaded
        stored = await diagnosis_history.stored_entries(session, module, eq.equipment_id, current_row)
        before_group = dict(stored.get(group_key, {}))
        file_group = {row[date_col]: {f: row.get(f) for f in group["fields"]} for _, row in items
                      if any(row.get(f) is not None for f in group["fields"])}  # 값이 모두 빈 줄 = 진단 없음
        merged = diagnosis_history.merge(stored, {group_key: file_group})
        picked = diagnosis_history.resolve(group, merged[group_key])
        latest = picked[0] if picked else None  # 점수에 쓰는 진단일(값이 모두 빈 줄만 있고 이력도 없으면 None)
        changed_lines = []
        for line, row in items:
            d = row[date_col]
            if d not in file_group:  # 값이 모두 빈 줄 — 넣을 것이 없다
                action = ACTION_SAME
            elif d not in before_group:
                action = ACTION_INSERT
            elif before_group[d] != file_group[d]:
                action = ACTION_UPDATE
            else:
                action = ACTION_SAME
            actions[line] = {"row_number": line, "action": action, "current": d == latest,
                             "key": [key[0], key[1], d.isoformat()]}
            if action == ACTION_INSERT:
                result.inserted_entries += 1
            elif action == ACTION_UPDATE:
                result.updated_entries += 1
            else:
                result.unchanged_rows += 1
            if action != ACTION_SAME:
                changed_lines.append(line)
        if not changed_lines:
            continue
        new_row = diagnosis_history.apply_latest(module, current_row, merged, multi=True)
        values_changed = not change_service.inputs_equal(module, current_row, new_row)
        if values_changed:
            try:
                module.calculate(new_row, **options)
            except Exception as exc:  # 계산 실패 — 그 설비 줄에 표시
                for line in changed_lines:
                    result.row_errors.append(RowError(line, "(계산)", "", f"{type(exc).__name__}: {exc}"))
                continue
            new_current_rows.append(new_row)
        plans.append((eq, current_row, new_row if values_changed else None, merged))
        dates = sorted(file_group)
        span = dates[0].isoformat() if len(dates) == 1 else f"{dates[0].isoformat()}~{dates[-1].isoformat()}"
        tail = f" → 점수에 쓰는 진단일 {latest.isoformat()}(점수 다시 계산)" if values_changed else " — 점수에 쓰는 진단은 그대로(이력에만)"
        result.history_notes.append(f"{key[0]} / {key[1]} — {group['label']} 파일 {len(dates)}건(진단일 {span}){tail}")
        result.history_notes += diagnosis_history.carried_notes(module, f"{key[0]} / {key[1]}", merged, only=group_key)
    result.row_errors.sort(key=lambda e: e.row_number)
    if result.row_errors:
        return result
    result.row_actions = [actions[line] for line, _ in parsed]
    result.equipment_count = len(plans)
    result.score_changed = sum(1 for p in plans if p[2] is not None)
    # 점수에 쓰게 되는 진단에 빈 값 — 이 묶음 것만(다른 묶음 빈 값은 이 파일과 상관없다)
    result.warnings = [w for w in diagnosis_history.missing_value_warnings(module, new_current_rows)
                       if w.startswith(f"{group['label']} 최근 진단")]
    if dry_run or not plans:
        return result

    try:
        lock_token = await job_lock.acquire(session, f"진단 이력 {ef_code} {group_key}")
    except job_lock.DataJobError as exc:
        result.file_errors.append(str(exc))
        return result
    try:
        draft = change_service.ChangeDraft(
            kind="history_import", ef_code=ef_code, actor=actor,
            source=f"{group['label']} · {os.path.basename(source_name) or '붙여넣기'}",
        )
        draft.unchanged = len(by_key) - len(plans)
        touched = _touched_models(module, group)
        for eq, current_row, new_row, merged in plans:
            before = await change_service.capture_equipment(session, module, eq.equipment_id)
            if new_row is not None:
                await ingest_row(module.calculate(new_row, **options), session)
                await _restore_dates(session, module, eq.equipment_id, before.get("_dates"), touched)
            await diagnosis_history.save(session, module, eq.equipment_id, merged)
            after = change_service.input_values(module, new_row or current_row) | {
                "_extras": before.get("_extras", {}),
                "_history": diagnosis_history.snapshot(merged),
            }
            draft.add(change_service.equipment_key(eq.factory_code, eq.equipment_name), "update", before, after)
        result.change_id = await change_service.save_draft(session, draft)
        await session.commit()
    except Exception as exc:
        await session.rollback()
        result.change_id = None
        result.file_errors.append(f"반영 중 오류로 전체 rollback(0건 반영): {type(exc).__name__}: {exc}")
        return result
    finally:
        await job_lock.release(session, lock_token)
    result.imported_rows = result.total_rows - result.unchanged_rows
    return result


async def import_history_file(session: AsyncSession, path: str, ef_code: str, group_key: str, *, dry_run: bool = False,
                              actor: str = "cli") -> HistoryImportResult:
    return await import_history_text(session, _read_text(path), ef_code, group_key, dry_run=dry_run, actor=actor,
                                     source_name=path)


# ------------------------------------------------------------------ 내려받기
async def export_rows(session: AsyncSession, ef_code: str, group_key: str) -> tuple[list[str], list[list[Any]]]:
    """(헤더, 값 행) — 모든 설비(사업장·설비명 순)의 그 묶음 이력, 진단일 오래된 순."""
    module, group = resolve(ef_code, group_key)
    names = column_names(module, group)
    eqs = (await session.execute(
        select(Equipment).where(Equipment.ef_code == ef_code).order_by(Equipment.factory_code, Equipment.equipment_name)
    )).scalars().all()
    rows = []
    for eq in eqs:
        loaded = await module.load_inputs(session, eq.equipment_id)
        if loaded is None:
            continue
        entries = await diagnosis_history.stored_entries(session, module, eq.equipment_id, loaded[0])
        for d in sorted(entries.get(group_key, {})):
            values = entries[group_key][d]
            rows.append([eq.factory_code, eq.equipment_name, d, *(values.get(f) for f in group["fields"])])
    return names, rows
