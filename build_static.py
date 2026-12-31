"""GitHub Pages용 정적 사이트(_site/)를 생성합니다: index.html + deals.json

GitHub 서버에서 직접 수집이 막힌 곳(플스, 닌텐도 한국)은
이 PC가 올린 data/snapshot.json 으로 채웁니다. (48시간 지난 데이터는 사용 안 함)
"""
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from scraper import build_payload, collect_all_deals

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"
SNAP = ROOT / "data" / "snapshot.json"
MAX_SNAPSHOT_AGE = timedelta(hours=48)


def merge_snapshot(live: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not SNAP.exists():
        print("snapshot: 없음")
        return live
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    age = datetime.now(timezone.utc) - datetime.fromisoformat(snap["collected_at"])
    if age > MAX_SNAPSHOT_AGE:
        print(f"snapshot: {age} 지남 -> 사용 안 함 (PC가 오래 꺼져 있었음)")
        return live
    live_groups = {(d["platform"], d["region"]) for d in live}
    extra = [d for d in snap["deals"] if (d["platform"], d["region"]) not in live_groups]
    used = sorted({f"{d['platform']}/{d['region']}" for d in extra})
    print(f"snapshot: {int(age.total_seconds() // 60)}분 전 데이터, 보충 {len(extra)}건 {used}")
    return live + extra


def main() -> None:
    OUT.mkdir(exist_ok=True)
    deals = merge_snapshot(collect_all_deals())
    payload = build_payload(deals, datetime.now(timezone.utc).isoformat(), static=True)
    (OUT / "deals.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    shutil.copy(ROOT / "templates" / "index.html", OUT / "index.html")
    print(f"total={len(deals)} aaa_80plus={len(payload['deals'])}")


if __name__ == "__main__":
    main()
