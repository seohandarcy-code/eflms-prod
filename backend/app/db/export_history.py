"""진단 이력 전용 파일 내려받기 CLI (Stage 24-2). 넣는 파일과 같은 형식(1행 한글 항목명, 2행 영문 헤더, UTF-8 BOM).

    .venv/Scripts/python -m app.db.export_history --ef-code EF1 --group dga --out <파일.dat>

모든 설비의 그 묶음 모든 진단일(진단일 오래된 순). 그대로 import_history에 다시 넣으면 바뀌는 것이 없다.
"""
import argparse
import asyncio
import sys

from app.db.session import async_session_factory
from app.services.data_admin_service import DataAdminError, export_history


async def run(ef_code: str, group: str, out: str) -> bool:
    async with async_session_factory() as session:
        try:
            text, count = await export_history(session, ef_code, group)
        except DataAdminError as exc:
            print(f"[실패] {exc}")
            return False
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        f.write(text)
    print(f"[완료] {ef_code} 진단 이력 {group} {count}행 → {out}")
    return True


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="EFLMS 진단 이력 파일 내려받기")
    parser.add_argument("--ef-code", required=True, help="설비유형 코드 (예: EF1)")
    parser.add_argument("--group", required=True, help="진단 묶음 key (예: dga, furan, sf6, condition)")
    parser.add_argument("--out", required=True, help="저장할 .dat 파일 경로")
    args = parser.parse_args()
    raise SystemExit(0 if asyncio.run(run(args.ef_code, args.group, args.out)) else 1)


if __name__ == "__main__":
    main()
