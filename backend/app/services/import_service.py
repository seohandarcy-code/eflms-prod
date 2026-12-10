"""사내 입력파일(.dat, 탭구분) 임포트 서비스.

파일을 읽어 검증하고, 문제가 없을 때만 기존 mock 시드와 동일한 경로
(설비유형 모듈의 `calculate` -> `ingest.ingest_row`)로 DB에 반영한다.
컬럼 정의와 계산기는 `--ef-code`로 레지스트리에서 고른다(Stage 8-2).

부분 반영 금지: 검증에 실패한 행이 하나라도 있으면 아무것도 반영하지 않고, 검증을 통과한 뒤
반영 도중(계산/DB) 실패해도 파일 전체를 rollback한다 — 파일 하나가 트랜잭션 하나다.
`replace=True`면 같은 트랜잭션 안에서 그 유형의 기존 데이터를 지우고 파일 내용으로 교체한다
(다른 유형은 그대로). `dry_run=True`면 검증과 계산까지만 하고 DB에는 쓰지 않는다(`--check`).

실제 파일에서 흔한 표기 차이(UTF-8 BOM, 값을 감싼 따옴표, `154000.0` 같은 정수의 실수 표기,
`YYYY.MM.DD`/`YYYY/MM/DD`/`YYYYMMDD` 날짜)는 받아주고, 값 자체가 틀린 것(소수 정수, NaN,
빈 숫자/날짜, 칸 수 불일치, 파일 안 중복 설비)은 행 오류로 막는다.

값 없음 표기(`N/A`·`n/a`·`#N/A`)는 null로 저장한다 — 계산에서 그 항목은 감점 0(app/equipment_types/na.py).
단 설비를 식별하거나 공통 테이블에 필수인 컬럼(사업장·설비유형·설비명·가동년월·전압)은 N/A를 거부한다.
빈 칸은 실수로 빠뜨린 값일 수 있어 지금처럼 오류다(Stage 11, 2026-10-29 결정).

진단 이력(Stage 24-1): 진단일 묶음(`DIAGNOSIS_GROUPS`)을 선언한 유형은 같은 설비를 진단일만 다르게 여러 줄 넣을 수
있다 — 설비마다 한 행으로 모아(진단이 아닌 항목은 진단일이 가장 최근인 줄, 진단 묶음은 DB 이력까지 합쳐 가장 최근 진단)
계산·저장하고, 진단일별 이력을 diagnosis_history에 쌓는다(app/services/diagnosis_history.py). 선언하지 않은 유형은
지금처럼 같은 설비 두 줄을 거부한다.
"""
from __future__ import annotations

import math
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Equipment, EquipmentExtraAttribute
from app.equipment_types.na import is_na_token
from app.equipment_types.registry import UnknownEquipmentTypeError, get_module
from app.services.dataset_service import count_type, reset_type
from app.services import change_service, diagnosis_history, job_lock
from app.services.ingest import ingest_row, save_scores
from app.services.reference_data import calc_options, empty_reference_warnings, scope_warnings


# N/A(null)를 받지 않는 컬럼 — 설비 식별(+ 유형별 NAME_FIELD)과 공통 equipment의 필수 값.
# 가동년월은 경과연수 계산에, 전압은 EF2 누설전류 판정에도 쓰인다.
NOT_NULLABLE_COLUMNS = frozenset({"factory_code", "EF_code", "operation_start_time", "voltage"})


def _match_column(columns_by_name: dict[str, dict], header: str) -> dict | None:
    """파일 헤더를 name(영문)으로만 매칭한다(앞뒤 공백·따옴표는 _parse_lines에서 이미 제거).

    INPUT_COLUMNS의 label(한글)은 항목 설명용 메타데이터일 뿐 — 실제 사내
    입력파일은 영문 헤더로만 오는 것으로 확인되어 매칭 기준에서 제외했다.
    """
    return columns_by_name.get(header.strip())


DATE_FORMATS = ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d")


def _parse_date(raw: str):
    # YYYYMMDD는 8자리 숫자일 때만 — strptime은 "2020611" 같은 자릿수 모자란 값도 억지로 해석한다.
    if len(raw) == 8 and raw.isdigit():
        return datetime.strptime(raw, "%Y%m%d").date()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(raw)


def _cast_value(raw: str, dtype: str):
    raw = raw.strip()
    if dtype == "int":
        try:
            return int(raw)
        except ValueError:
            # 엑셀 저장 시 흔한 "154000.0"은 받되, "154000.5"처럼 정수가 아닌 값은 거부한다.
            number = float(raw)
            if not number.is_integer():
                raise
            return int(number)
    if dtype == "float":
        number = float(raw)
        if not math.isfinite(number):  # float()은 "nan"/"inf"도 받아들인다
            raise ValueError(raw)
        return number
    if dtype == "date":
        return _parse_date(raw)
    return raw


def _check_allowed(value, col: dict) -> str | None:
    """컬럼에 선언된 허용값(choices/min/max/required/allow_blank)을 검사해 위반 사유를 돌려준다(없으면 None).

    선언하지 않은 컬럼은 검사하지 않는다 — EF1처럼 허용값을 두지 않은 유형은 동작이 그대로다.
    """
    if col.get("required") and value == "":
        return "빈 값"
    # allow_blank를 선언한 칸만 빈칸을 받는다(빈 문자열로 저장 — null인 N/A와 다름, Stage 22-8)
    if col.get("allow_blank") and value == "":
        return None
    choices = col.get("choices")
    if choices is not None and value not in choices:
        return f"허용값 아님({', '.join(str(c) for c in choices)})"
    if "min" in col and value < col["min"]:
        return f"{col['min']} 미만"
    if "max" in col and value > col["max"]:
        return f"{col['max']} 초과"
    return None


def _infer_type(raw: str) -> str:
    """미등록 컬럼 값의 타입을 int -> float -> date -> string 순으로 추론한다."""
    for caster, name in ((int, "int"), (float, "float")):
        try:
            caster(raw)
            return name
        except ValueError:
            continue
    try:
        datetime.strptime(raw, "%Y-%m-%d")
        return "date"
    except ValueError:
        return "string"


@dataclass
class RowError:
    row_number: int  # 파일의 실제 줄 번호(1행은 헤더)
    column: str
    raw_value: str
    reason: str


@dataclass
class ImportResult:
    file_path: str
    ef_code: str
    total_rows: int = 0
    imported_rows: int = 0
    replace: bool = False
    replaced_rows: int = 0  # replace=True일 때 지워진 기존 설비 수
    file_errors: list[str] = field(default_factory=list)
    row_errors: list[RowError] = field(default_factory=list)
    unknown_columns: list[str] = field(default_factory=list)
    ignored_columns: list[str] = field(default_factory=list)  # 유형이 IGNORED_COLUMNS로 선언한, 건너뛴 컬럼
    dry_run: bool = False
    existing_rows: int = 0  # dry_run일 때 현재 그 유형의 설비 수(--replace면 지워질 수)
    na_values: dict[str, int] = field(default_factory=dict)  # 컬럼 → N/A(null로 저장)인 칸 수
    reference_warnings: list[str] = field(default_factory=list)  # 참고표가 있는 유형(EF7~)의 빈 참고표 경고
    # 값이 하나도 바뀌지 않아 반영하지 않는(않은) 기존 설비 행 — 진단 데이터 반영일도 그대로(Stage 21-4)
    unchanged_rows: int = 0
    unchanged_row_numbers: list[int] = field(default_factory=list)
    change_id: int | None = None  # 기록된 변경 이력 번호(바뀐 행이 없으면 None)
    warnings: list[str] = field(default_factory=list)  # 유형별 데이터 경고(모듈 import_warnings 훅 — 예: EF1 Furan 진단일)
    # 진단 이력 안내(Stage 24-1) — 여러 줄로 넣은 설비·옛 진단이라 이력에만 더해지는 경우, 점수에 쓰는 진단일
    history_notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.file_errors and not self.row_errors


def _read_text(path: str) -> str:
    """UTF-8(BOM 있어도 됨)을 우선 시도하고, 실패하면 CP949(EUC-KR)로 폴백한다."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        # utf-8-sig: 엑셀/메모장이 붙이는 BOM을 떼어낸다 — 안 떼면 첫 헤더가 "\ufefffactory_code"가 돼
        # 파일 전체가 "필수 컬럼 없음"으로 거부된다.
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp949")


def _unquote(cell: str) -> str:
    cell = cell.strip()
    if len(cell) >= 2 and cell[0] == cell[-1] == '"':
        return cell[1:-1].replace('""', '"')
    return cell


def _parse_lines(
    text: str, known_names: Iterable[str] | None = None
) -> tuple[list[str], list[tuple[int, list[str]]]]:
    """헤더와 (파일 줄 번호, 칸 목록)을 돌려준다. 빈 줄은 건너뛰되 줄 번호는 실제 파일 기준.

    known_names(유형·참고표의 영문 컬럼명)를 주면, 둘째 줄이 첫 줄보다 영문 컬럼명과 더 많이 맞을 때
    첫 줄을 한글 항목명 행(내려받기 파일의 1행, Stage 22-9)으로 보고 건너뛴다.
    한글명이 없는 칸은 항목명 행에도 영문명이 들어가므로 "하나도 없음"이 아니라 개수로 비교한다.
    영문 헤더만 있는 파일은 첫 줄이 모든 컬럼명과 맞아 둘째 줄(데이터)이 넘을 수 없다.
    """
    numbered = [(n, line) for n, line in enumerate(text.splitlines(), start=1) if line.strip() != ""]
    if not numbered:
        return [], []
    split = [(n, [_unquote(c) for c in line.split("\t")]) for n, line in numbered]
    if known_names is not None and len(split) >= 2:
        known = set(known_names)
        hits = lambda cells: len({c.strip() for c in cells} & known)  # noqa: E731
        if hits(split[1][1]) > hits(split[0][1]):
            split = split[1:]
    return split[0][1], split[1:]


async def import_file(
    path: str,
    ef_code: str,
    session: AsyncSession,
    replace: bool = False,
    dry_run: bool = False,
    *,
    actor: str = "cli",
    kind: str = "import",
    source_name: str | None = None,
) -> ImportResult:
    """kind: import(추가·갱신) / row_edit(관리자 행 편집) — replace=True면 replace. actor·source_name은 변경 이력용(Stage 21-4)."""
    result = ImportResult(file_path=path, ef_code=ef_code, replace=replace, dry_run=dry_run)

    try:
        module = get_module(ef_code)
    except UnknownEquipmentTypeError as exc:
        result.file_errors.append(str(exc))
        return result
    input_columns = module.INPUT_COLUMNS
    columns_by_name = {col["name"]: col for col in input_columns}

    text = _read_text(path)
    header, raw_rows = _parse_lines(text, columns_by_name)
    if not header:
        result.file_errors.append("파일이 비어 있음")
        return result

    matched_cols = [_match_column(columns_by_name, h) for h in header]
    # 유형이 "원본엔 있지만 쓰지 않는다"고 선언한 컬럼 — 미등록 컬럼(extra 보관)과 달리 아예 버린다.
    ignored = set(getattr(module, "IGNORED_COLUMNS", ()))
    skip = [col is None and h in ignored for h, col in zip(header, matched_cols)]
    for h, col, is_skipped in zip(header, matched_cols, skip):
        if is_skipped:
            result.ignored_columns.append(h)
        elif col is None and h.strip():
            result.unknown_columns.append(h.strip())

    # 필수 입력 컬럼(스키마 전체)이 파일에 하나도 없으면 행 단위가 아니라 파일 단위 오류
    matched_names = {col["name"] for col in matched_cols if col is not None}
    missing_columns = [col["name"] for col in input_columns if col["name"] not in matched_names]
    if missing_columns:
        result.file_errors.append(f"필수 컬럼 없음: {', '.join(missing_columns)}")
        return result

    result.total_rows = len(raw_rows)

    # 1) 전체 행 검증 먼저 — 하나라도 오류가 있으면 DB에 아무것도 반영하지 않는다.
    has_groups = bool(diagnosis_history.groups(module))
    # 진단 묶음 값 칸의 빈 칸은 N/A와 같이 "그 진단일엔 그 항목 없음"(Stage 30) — 계산은 이전 진단 값으로 채운다
    group_fields = diagnosis_history.value_fields(module)
    parsed_rows: list[tuple[int, dict]] = []
    extras_per_row: list[dict[str, str]] = []
    first_row_of: dict[tuple, int] = {}  # (factory_code, 설비명) -> 처음 나온 줄 번호
    for i, raw_row in raw_rows:
        # 칸 수가 헤더와 다르면 값이 한 칸씩 밀렸거나 끝 칸이 잘린 것 — 그대로 두면 엉뚱한 컬럼에
        # 값이 들어가거나 계산 중 KeyError로 실패하므로 행 오류로 먼저 막는다.
        if len(raw_row) != len(header):
            result.row_errors.append(
                RowError(
                    row_number=i,
                    column="(행 전체)",
                    raw_value=f"{len(raw_row)}칸",
                    reason=f"칸 수 불일치(헤더 {len(header)}칸)",
                )
            )
            continue
        row: dict = {"EF_code": ef_code}
        extras: dict[str, str] = {}
        for h, col, raw_value, is_skipped in zip(header, matched_cols, raw_row, skip):
            if is_skipped:
                continue
            if col is None:
                if raw_value.strip():
                    extras[h.strip()] = raw_value.strip()
                continue
            if col["name"] in group_fields and raw_value.strip() == "":
                row[col["name"]] = None
                result.na_values[col["name"]] = result.na_values.get(col["name"], 0) + 1
                continue
            if is_na_token(raw_value):
                if col["name"] in NOT_NULLABLE_COLUMNS or col["name"] == module.NAME_FIELD:
                    result.row_errors.append(
                        RowError(row_number=i, column=col["name"], raw_value=raw_value, reason="N/A 불가(필수 컬럼)")
                    )
                else:
                    row[col["name"]] = None
                    result.na_values[col["name"]] = result.na_values.get(col["name"], 0) + 1
                continue
            try:
                value = _cast_value(raw_value, col["dtype"])
            except (ValueError, TypeError):
                if raw_value.strip() == "":
                    reason = f"빈 값({col['dtype']} 필요)"
                elif col["dtype"] == "date":
                    reason = "date 형식이 아님(YYYY-MM-DD, YYYY.MM.DD, YYYY/MM/DD, YYYYMMDD)"
                else:
                    reason = f"{col['dtype']} 형식이 아님"
                result.row_errors.append(RowError(row_number=i, column=col["name"], raw_value=raw_value, reason=reason))
                continue
            reason = _check_allowed(value, col)
            if reason:
                result.row_errors.append(RowError(row_number=i, column=col["name"], raw_value=raw_value, reason=reason))
            row[col["name"]] = value
        # 다른 유형의 파일을 잘못 지정해 넣는 실수 방지 — 행의 EF_code가 --ef-code와 같아야 한다.
        if row.get("EF_code") != ef_code:
            result.row_errors.append(
                RowError(
                    row_number=i,
                    column="EF_code",
                    raw_value=str(row.get("EF_code")),
                    reason=f"--ef-code({ef_code})와 다른 설비유형",
                )
            )
        # 같은 설비(공장 + 설비명)가 파일에 두 번 나오면 뒤 행이 앞 행을 조용히 덮어쓴다 — 거부한다.
        # 진단일 묶음이 있는 유형은 진단일별 여러 줄을 받는다(아래 _collapse_diagnosis_rows에서 검사·합침).
        key = (row.get("factory_code"), row.get(module.NAME_FIELD))
        if key in first_row_of and not has_groups:
            result.row_errors.append(
                RowError(
                    row_number=i,
                    column=module.NAME_FIELD,
                    raw_value=f"{key[0]} / {key[1]}",
                    reason=f"{first_row_of[key]}행과 같은 설비(factory_code + {module.NAME_FIELD}) 중복",
                )
            )
        else:
            first_row_of.setdefault(key, i)
        parsed_rows.append((i, row))
        extras_per_row.append(extras)

    if has_groups and not result.row_errors:
        by_key: dict[tuple, list[tuple[int, dict]]] = {}
        for i, row in parsed_rows:
            by_key.setdefault((row.get("factory_code"), row.get(module.NAME_FIELD)), []).append((i, row))
        for items in by_key.values():
            for line, column, raw_value, reason in diagnosis_history.validate_rows(module, items):
                result.row_errors.append(RowError(row_number=line, column=column, raw_value=raw_value, reason=reason))
        result.row_errors.sort(key=lambda e: e.row_number)

    if result.row_errors:
        return result

    # 진단 이력: 설비마다 한 행으로 모은다(대표 줄 = 진단일이 가장 최근인 줄)
    lines_of: dict[int, list[int]] = {i: [i] for i, _ in parsed_rows}
    entries_of: dict[int, diagnosis_history.Entries] = {}
    if has_groups:
        parsed_rows, extras_per_row, lines_of, entries_of = await _collapse_diagnosis_rows(
            session, module, parsed_rows, extras_per_row, replace, result
        )

    # 2) 계산 — DB에 쓰기 전에 전부 계산해 둔다. 실패하면 몇 번째 행인지 행 오류로 알려준다.
    # 참고표가 있는 유형(EF7~)은 DB의 참고표를 같이 넘긴다 — 없는 유형은 빈 인자(Stage 15-0).
    options = await calc_options(session, module)
    result.reference_warnings = empty_reference_warnings(module, options)
    # 사업장별 참고표(EF7 방전이력)에 행이 없는 사업장 — 막지 않고 경고(Stage 19)
    result.reference_warnings += scope_warnings(module, options, [row.get("factory_code") for _, row in parsed_rows])
    full_rows: list[dict] = []
    for i, row in parsed_rows:
        try:
            full_rows.append(module.calculate(row, **options))
        except Exception as exc:
            result.row_errors.append(
                RowError(row_number=i, column="(계산)", raw_value="", reason=f"{type(exc).__name__}: {exc}")
            )
    if result.row_errors:
        return result
    hook = getattr(module, "import_warnings", None)
    if hook is not None:
        result.warnings = hook([(i, full) for (i, _), full in zip(parsed_rows, full_rows)])
    # 점수에 쓰는 진단에 빈 칸이 있는 설비(2026-12-08) — 계산은 그대로, 데이터 확인용 경고
    result.warnings += diagnosis_history.missing_value_warnings(module, [row for _, row in parsed_rows])

    if not replace:
        unchanged = await _unchanged_rows(session, module, parsed_rows, extras_per_row, entries_of)
        result.unchanged_rows = len(unchanged)
        result.unchanged_row_numbers = sorted(n for line in unchanged for n in lines_of[line])
    if dry_run:
        result.existing_rows = await count_type(session, ef_code)
        return result

    # 3) 저장 — 기존 시드와 동일한 경로. 파일 전체를 한 트랜잭션으로.
    # 점수 갱신·다른 반영과 겹치지 않게 데이터 작업 잠금을 잡는다(Stage 21-1, app/services/job_lock.py).
    try:
        lock_token = await job_lock.acquire(session, f"임포트 {ef_code}")
    except job_lock.DataJobError as exc:
        result.file_errors.append(str(exc))
        return result
    try:
        draft = change_service.ChangeDraft(
            kind="replace" if replace else kind, ef_code=ef_code, actor=actor, source=source_name or os.path.basename(path)
        )
        return await _store(
            session, result, module, replace, parsed_rows, full_rows, extras_per_row, path, draft, entries_of
        )
    finally:
        await job_lock.release(session, lock_token)


async def _collapse_diagnosis_rows(session, module, parsed_rows, extras_per_row, replace, result):
    """같은 설비의 여러 줄을 한 행으로 — 진단이 아닌 항목은 진단일이 가장 최근인 줄, 진단 묶음은 (교체가 아니면 DB 이력까지)
    합친 이력에서 가장 최근 진단. 돌려주는 것: 대표 줄 기준 (행, 미등록 컬럼), 대표 줄 → 모든 줄, 대표 줄 → 합친 이력."""
    extras_by_line = {i: extras for (i, _), extras in zip(parsed_rows, extras_per_row)}
    by_key: dict[tuple, list[tuple[int, dict]]] = {}
    for i, row in parsed_rows:
        by_key.setdefault((row["factory_code"], row[module.NAME_FIELD]), []).append((i, row))
    rows, extras, lines_of, entries_of = [], [], {}, {}
    for (factory, name), items in by_key.items():
        line, base = diagnosis_history.latest_line(module, items)
        stored: diagnosis_history.Entries = {}
        if not replace:
            current = await change_service.find_equipment(session, module.EF_CODE, factory, name)
            if current is not None:
                loaded = await module.load_inputs(session, current.equipment_id)
                stored = await diagnosis_history.stored_entries(
                    session, module, current.equipment_id, loaded[0] if loaded else None
                )
        from_file = diagnosis_history.file_entries(module, items)
        merged = diagnosis_history.merge(stored, from_file)
        row = diagnosis_history.apply_latest(module, base, merged, multi=len(items) > 1)
        rows.append((line, row))
        extras.append(extras_by_line[line])
        lines_of[line] = sorted(i for i, _ in items)
        entries_of[line] = merged
        result.history_notes += diagnosis_history.carried_notes(module, f"{factory} / {name}", merged)
        for at, g, filled in diagnosis_history.ignored_values(module, items):
            result.history_notes.append(
                f"{factory} / {name} — {at}행 {g['label']}: 진단일이 N/A라 이 줄의 값({', '.join(filled)})은 이력에 넣지 않음"
            )
        for g in diagnosis_history.groups(module):
            dates = sorted(from_file.get(g["key"], {}))
            used = row.get(g["date"])
            if not dates or (len(items) < 2 and used in dates):
                continue
            span = dates[0].isoformat() if len(dates) == 1 else f"{dates[0].isoformat()}~{dates[-1].isoformat()}"
            tail = "" if used in dates else " — 이미 넣은 더 최근 진단이 있어 이번 값은 이력에만 더함"
            result.history_notes.append(
                f"{factory} / {name} — {g['label']}: 파일 {len(dates)}건(진단일 {span}), 점수에 쓰는 진단일 {used.isoformat()}{tail}"
            )
    return rows, extras, lines_of, entries_of


async def _unchanged_rows(session, module, parsed_rows, extras_per_row, entries_of=None) -> list[int]:
    """기존 설비와 입력값(·미등록 컬럼·진단 이력)이 모두 같은 행 번호 — 반영하지 않는다(Stage 21-4)."""
    numbers = []
    for (i, row), extras in zip(parsed_rows, extras_per_row):
        current = await change_service.find_equipment(session, module.EF_CODE, row["factory_code"], row[module.NAME_FIELD])
        if current is None:
            continue
        before = await change_service.capture_equipment(session, module, current.equipment_id)
        if before is None or not change_service.inputs_equal(module, before, row):
            continue
        if entries_of and before.get("_history") != diagnosis_history.snapshot(entries_of[i]):
            continue
        if all(before["_extras"].get(k) == v for k, v in extras.items()):
            numbers.append(i)
    return numbers


async def _store(session, result, module, replace, parsed_rows, full_rows, extras_per_row, path, draft, entries_of=None):
    ef_code = module.EF_CODE
    try:
        if replace:
            # 교체: 지금 설비 전부를 지우기 전 값으로 남긴다(되돌리기용)
            ids = (await session.execute(select(Equipment).where(Equipment.ef_code == ef_code))).scalars().all()
            for eq in ids:
                before = await change_service.capture_equipment(session, module, eq.equipment_id)
                draft.add(change_service.equipment_key(eq.factory_code, eq.equipment_name), "delete", before, None)
            result.replaced_rows = await reset_type(session, ef_code)
        skip = set(result.unchanged_row_numbers)
        for (i, row), full_row, extras in zip(parsed_rows, full_rows, extras_per_row):
            if i in skip:
                # 입력값이 같다 — 입력 테이블·진단 데이터 반영일은 그대로 두고 점수만 다시 계산한다
                # (참고표처럼 설비 밖의 값이 바뀌었을 수 있다, Stage 21-4)
                current = await change_service.find_equipment(session, ef_code, row["factory_code"], row[module.NAME_FIELD])
                await save_scores(full_row, current.equipment_id, session)
                draft.unchanged += 1
                continue
            key = change_service.equipment_key(row["factory_code"], row[module.NAME_FIELD])
            before = None
            if not replace:
                current = await change_service.find_equipment(session, ef_code, row["factory_code"], row[module.NAME_FIELD])
                if current is not None:
                    before = await change_service.capture_equipment(session, module, current.equipment_id)
            eq_id = await ingest_row(full_row, session)
            for column_name, value in extras.items():
                session.add(
                    EquipmentExtraAttribute(
                        equipment_id=eq_id,
                        column_name=column_name,
                        value=value,
                        inferred_type=_infer_type(value),
                        source_file=path,
                    )
                )
            after = change_service.input_values(module, row) | {"_extras": extras}
            if entries_of:
                await diagnosis_history.save(session, module, eq_id, entries_of[i])
                after["_history"] = diagnosis_history.snapshot(entries_of[i])
            draft.add(key, "update" if before else "insert", before, after)
        result.change_id = await change_service.save_draft(session, draft)
        await session.commit()
    except Exception as exc:
        await session.rollback()
        result.replaced_rows = 0
        result.change_id = None
        result.file_errors.append(f"반영 중 오류로 전체 rollback(0건 반영): {type(exc).__name__}: {exc}")
        return result

    result.imported_rows = len(parsed_rows) - draft.unchanged
    return result
