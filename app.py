import threading
from flask import Flask, jsonify, render_template
from db import get_last_updated, init_db, load_all_deals, replace_deals
from scraper import build_payload, collect_all_deals

app = Flask(__name__)
_refresh_lock = threading.Lock()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/deals.json")
def deals_json():
    return jsonify(build_payload(load_all_deals(), get_last_updated(), static=False))


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    if not _refresh_lock.acquire(blocking=False):
        return jsonify({"status": "already_running"}), 202
    try:
        deals = collect_all_deals()
        replace_deals(deals)
        return jsonify({"status": "ok", "total_fetched": len(deals)})
    finally:
        _refresh_lock.release()


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5050, debug=False)
