"""??PC?먯꽌 6?쒓컙留덈떎 ?ㅽ뻾(Windows ?묒뾽 ?ㅼ?以꾨윭):
3???좎씤 ?섏쭛 -> 濡쒖뺄 DB 媛깆떊 -> data/snapshot.json ??GitHub???щ┝ -> 怨듦컻 ?ъ씠???먮룞 ?щ같??
GitHub ?쒕쾭?먯꽌???뚯뒪(psdeals.net)? ?뚰뀗???쒓뎅??遊?李⑤떒??嫄몃━誘濡?
??PC?먯꽌 紐⑥? ?곗씠?곕? 怨듦컻 ?ъ씠?멸? ????ъ슜?⑸땲??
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
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # ?묒뾽 ?ㅼ?以꾨윭 ?ㅽ뻾 ??肄섏넄 李????꾩?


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
        raise RuntimeError(f"git {' '.join(args)} ?ㅽ뙣: {(r.stderr or r.stdout).strip()}")
    return r


def main() -> None:
    sys.path.insert(0, str(ROOT))
    from db import init_db, replace_deals
    from scraper import collect_all_deals

    deals = collect_all_deals()
    init_db()
    replace_deals(deals)  # PC 濡쒖뺄 ?쒕쾭(127.0.0.1:5050)??理쒖떊 ?곹깭濡?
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
    log(f"?섏쭛 ?꾨즺: ?꾩껜 {len(deals)}嫄? AAA 80%+ {len(aaa)}嫄?{groups}")

    git("pull", "--rebase", "--autostash", "-q")
    git("add", "data/snapshot.json")
    git("commit", "-q", "-m", "Update PC-collected deals snapshot", "--", "data/snapshot.json")
    git("push", "-q")
    log("GitHub ?낅줈???꾨즺")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("?ㅻ쪟: " + traceback.format_exc().strip().replace("\n", " | "))
        sys.exit(1)
