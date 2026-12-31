"""GitHub Pages용 정적 사이트(_site/)를 생성합니다: index.html + deals.json"""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from scraper import build_payload, collect_all_deals

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    deals = collect_all_deals()
    payload = build_payload(deals, datetime.now(timezone.utc).isoformat(), static=True)
    (OUT / "deals.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    shutil.copy(ROOT / "templates" / "index.html", OUT / "index.html")
    print(f"fetched={len(deals)} aaa_80plus={len(payload['deals'])}")


if __name__ == "__main__":
    main()
