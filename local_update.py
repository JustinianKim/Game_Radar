"""이 PC에서 6시간마다 실행(Windows 작업 스케줄러):
3사 할인 수집 -> 로컬 DB 갱신 -> data/snapshot.json 을 GitHub에 올림 -> 공개 사이트 자동 재배포

GitHub 서버에서는 플스(psdeals.net)와 닌텐도 한국이 봇 차단에 걸리므로,
이 PC에서 모은 데이터를 공개 사이트가 대신 사용합니다.
"""
import json
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SNAP = ROOT / "data" / "snapshot.json"
LOG = ROOT / "data" / "local_update.log"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # 작업 스케줄러 실행 시 콘솔 창 안 띄움


def log(msg: str) -> None:
    LOG.parent.mkdir(exist_ok=True)
    line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def git(*args: str) -> subprocess.CompletedProcess:
    r = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True,
        encoding="utf-8", errors="replace", creationflags=NO_WINDOW,
    )
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 실패: {(r.stderr or r.stdout).strip()}")
    return r


def main() -> None:
    sys.path.insert(0, str(ROOT))
    from db import init_db, replace_deals
    from scraper import collect_all_deals

    deals = collect_all_deals()
    init_db()
    replace_deals(deals)  # PC 로컬 서버(127.0.0.1:5050)도 최신 상태로

    aaa = sorted((d for d in deals if d["is_aaa"] and d["discount_pct"] >= 80), key=lambda d: d["id"])
    groups: dict[str, int] = {}
    for d in aaa:
        k = f"{d['platform']}/{d['region']}"
        groups[k] = groups.get(k, 0) + 1

    SNAP.parent.mkdir(exist_ok=True)
    SNAP.write_text(
        json.dumps({"collected_at": datetime.now(timezone.utc).isoformat(), "deals": aaa}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    log(f"수집 완료: 전체 {len(deals)}건, AAA 80%+ {len(aaa)}건 {groups}")

    git("pull", "--rebase", "--autostash", "-q")
    git("add", "data/snapshot.json")
    git("commit", "-q", "-m", "Update PC-collected deals snapshot", "--", "data/snapshot.json")
    git("push", "-q")
    log("GitHub 업로드 완료")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("오류: " + traceback.format_exc().strip().replace("\n", " | "))
        sys.exit(1)
