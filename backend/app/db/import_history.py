"""진단 이력 전용 파일 임포트 CLI (Stage 24-2). 진단 묶음 하나의 값만 담은 파일을 넣는다.

    .venv/Scripts/python -m app.db.import_history --ef-code EF1 --group dga --file <DGA이력.dat>
    .venv/Scripts/python -m app.db.import_history --ef-code EF1 --group dga --file <파일> --check

헤더: factory_code · 설비명 컬럼 · 묶음 진단일 컬럼 · 묶음 값 컬럼(설비 파일과 같은 이름). 묶음 key는 --group 없이
잘못 주면 있는 묶음 목록을 알려준다. 같은 설비·진단일은 갱신, 새 진단일은 추가(지우기·교체 없음). 등록되지 않은 설비는
행 오류. 그 묶음 최근 진단이 바뀐 설비만 점수를 다시 계산한다(app/services/history_file_service.py).
"""
import argparse
import asyncio
import json
import logging
import sys
from dataclasses import asdict
from datetime import datetime, timezone

from app.db.session import async_session_factory
from app.services.history_file_service import import_history_file

logger = logging.getLogger("eflms.import_history")
logging.basicConfig(level=logging.INFO, format="%(message)s")


async def run(path: str, ef_code: str, group: str, check: bool) -> bool:
    async with async_session_factory() as session:
        result = await import_history_file(session, path, ef_code, group, dry_run=check)

    logger.info(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **{k: v for k, v in asdict(result).items() if k not in ("row_errors", "row_actions", "history_notes")},
        "row_errors": [asdict(e) for e in result.row_errors],
        "ok": result.ok,
    }, ensure_ascii=False, default=str))

    name = f"{ef_code} 진단 이력 {result.group_label or group}"
    if result.ok:
        verb = "점검 통과(반영 안 함)" if result.dry_run else "반영 완료"
        print(f"[완료] {name} {verb} — 파일 {result.total_rows}줄: 추가 {result.inserted_entries} · 갱신 {result.updated_entries}"
              f" · 변경 없음 {result.unchanged_rows}, 설비 {result.equipment_count}대(점수 다시 계산 {result.score_changed}대)")
        if result.change_id:
            print(f"  변경 이력 #{result.change_id}")
    else:
        print("[실패] 점검 실패" if result.dry_run else f"[실패] {name} 임포트를 중단함(0건 반영)")
        for fe in result.file_errors:
            print(f"  - {fe}")
        for e in result.row_errors:
            print(f"  - {e.row_number}행 {e.column}: '{e.raw_value}' ({e.reason})")
    if result.unknown_columns:
        print(f"  이력 파일에 없는 컬럼(저장 안 함): {', '.join(result.unknown_columns)}")
    for w in result.warnings:
        print(f"  [경고] {w}")
    return result.ok


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="EFLMS 진단 이력 파일 임포트")
    parser.add_argument("--ef-code", required=True, help="설비유형 코드 (예: EF1)")
    parser.add_argument("--group", required=True, help="진단 묶음 key (예: dga, furan, sf6, condition)")
    parser.add_argument("--file", required=True, help="임포트할 .dat 파일 경로")
    parser.add_argument("--check", action="store_true", help="검증만 하고 DB에는 반영하지 않음")
    args = parser.parse_args()
    ok = asyncio.run(run(args.file, args.ef_code, args.group, args.check))
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
