import threading
from flask import Flask, jsonify, render_template, request
from db import init_db, query_deals, replace_deals
from scraper import collect_all_deals

app = Flask(__name__)
_refresh_lock = threading.Lock()
_refreshing = False


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/deals")
def api_deals():
    regions_raw = request.args.get("regions", "kr,global")
    regions = [r.strip() for r in regions_raw.split(",") if r.strip() in ("kr", "global")]

    platforms_raw = request.args.get("platforms", "playstation,nintendo,steam")
    platforms = [
        p.strip()
        for p in platforms_raw.split(",")
        if p.strip() in ("playstation", "nintendo", "steam")
    ]

    try:
        min_discount = int(request.args.get("min_discount", "90"))
    except ValueError:
        min_discount = 90
    if min_discount not in (80, 90):
        min_discount = 90 if min_discount >= 90 else 80

    search = request.args.get("q", "")

    deals, last_updated = query_deals(
        regions=regions,
        platforms=platforms,
        min_discount=min_discount,
        search=search,
    )
    return jsonify(
        {
            "deals": deals,
            "count": len(deals),
            "last_updated": last_updated,
            "refreshing": _refreshing,
        }
    )


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    global _refreshing
    if not _refresh_lock.acquire(blocking=False):
        return jsonify({"status": "already_running", "refreshing": True}), 202
    _refreshing = True
    try:
        deals = collect_all_deals()
        replace_deals(deals)
        return jsonify({"status": "ok", "total_fetched": len(deals)})
    finally:
        _refreshing = False
        _refresh_lock.release()


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5050, debug=False)
