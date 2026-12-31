import html as html_lib
import os
import re
import time
from urllib.parse import urlsplit
from typing import Any
import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

AAA_PUBLISHERS = (
    "sony", "playstation", "nintendo", "square enix", "capcom", "bandai namco",
    "sega", "atlus", "ubisoft", "electronic arts", "ea ", "activision", "blizzard",
    "bethesda", "rockstar", "2k", "take-two", "warner bros", "wb games", "cd projekt",
    "fromsoftware", "konami", "koei tecmo", "microsoft", "xbox", "thq nordic",
    "deep silver", "focus entertainment", "focus home", "505 games", "devolver",
    "larian", "remedy", "bungie", "bioware", "valve", "krafton", "nexon",
    "pearl abyss", "neowiz", "ncsoft", "arc system works", "spike chunsoft",
    "nippon ichi", "nis america", "marvelous", "falcom", "level-5", "paradox",
    "gearbox", "io interactive", "team17", "rebellion", "codemasters", "techland",
)

NON_GAME_KEYWORDS = (
    "soundtrack", "ost", "season pass", "avatar", "theme", "starter pack",
    "coin", "points", "virtual currency", "skin pack", "costume pack",
    "weapon pack", "booster", "사운드트랙", "시즌 패스", "아바타", "테마", "코인",
    "의상 팩", "스타터 팩", "추가 콘텐츠", "dlc",
    "coloring book", "pet groomer", "30 in 1", "31in1", "hentai", "fables mosaic",
    "mahjong", "sudoku", "solitaire", "trivia", "quiz",
    "lite", "demo", "trial", "체험판", "무료판", "prologue", "episode 1",
)

DIAG = bool(os.environ.get("GAME_RADAR_DIAG"))
_BLOCK_HINTS = ("cloudflare", "cf-chl", "captcha", "just a moment", "attention required", "access denied", "forbidden", "akamai", "incapsula")


def _diag_response(r: requests.Response, *args: Any, **kwargs: Any) -> None:
    """진단 모드: 모든 응답의 상태 코드/크기/차단 흔적을 출력"""
    head = r.text[:20000]
    title_m = re.search(r"<title[^>]*>(.*?)</title>", head, re.S | re.I)
    title = _clean_text(title_m.group(1))[:60] if title_m else ""
    hints = [h for h in _BLOCK_HINTS if h in head.lower()]
    u = urlsplit(r.url)
    redirects = "->".join(str(x.status_code) for x in r.history)
    print(
        f"[diag] {r.status_code}{' (redirect ' + redirects + ')' if redirects else ''} "
        f"{u.netloc}{u.path} len={len(r.content)} server={r.headers.get('server', '')!r} "
        f"title={title!r} hints={hints}",
        flush=True,
    )


def _diag_error(e: Exception) -> None:
    if DIAG:
        print(f"[diag] ERROR {type(e).__name__}: {str(e)[:200]}", flush=True)


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", html_lib.unescape(text)).strip()


def _parse_number(text: str) -> float:
    cleaned = re.sub(r"[^\d.]", "", text)
    if not cleaned:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _evaluate_aaa(
    title: str,
    regular_price: float,
    currency: str,
    publisher: str = "",
    cheapshark_aaa: bool = False,
) -> tuple[bool, str]:
    lower_title = title.lower()
    if any(kw in lower_title for kw in NON_GAME_KEYWORDS):
        return False, ""

    matched_pub = bool(publisher) and _is_major_publisher(publisher)

    if currency == "KRW":
        min_base = 35000
        high_base = 49000
        price_label = f"정가 ₩{int(regular_price):,}"
    elif currency == "USD":
        min_base = 29.99
        high_base = 44.99
        price_label = f"정가 ${regular_price:.2f}"
    else:
        min_base = 29.99
        high_base = 44.99
        price_label = f"정가 €{regular_price:.2f}"

    if regular_price < min_base:
        return False, ""

    if cheapshark_aaa:
        return True, f"{price_label} · AAA 인증"
    if publisher:
        # When publisher metadata is available, require a known major publisher
        if matched_pub and regular_price >= min_base:
            return True, f"{price_label} · {publisher}"
        return False, ""
    if regular_price >= high_base:
        return True, f"{price_label} · 풀프라이스 타이틀"
    return False, ""


def fetch_steam_deals(session: requests.Session) -> list[dict[str, Any]]:
    deals: dict[str, dict[str, Any]] = {}
    ratings: dict[str, tuple[int, int]] = {}  # appid -> (긍정 %, 평가 수)

    # 1) CheapShark AAA Steam deals (US)
    aaa_appids: set[str] = set()
    for page in range(3):
        try:
            r = session.get(
                "https://www.cheapshark.com/api/1.0/deals",
                params={"storeID": 1, "AAA": 1, "onSale": 1, "pageSize": 60, "pageNumber": page},
                timeout=12,
            )
            if r.status_code != 200:
                break
            items = r.json()
            if not items:
                break
            for item in items:
                appid = str(item.get("steamAppID") or "")
                if appid:
                    aaa_appids.add(appid)
                savings = round(float(item.get("savings", 0)))
                if savings < 80 or not appid:
                    continue
                normal = float(item.get("normalPrice", 0))
                sale = float(item.get("salePrice", 0))
                title = item.get("title", "")
                if item.get("steamRatingPercent") and item.get("steamRatingCount"):
                    ratings[appid] = (int(item["steamRatingPercent"]), int(item["steamRatingCount"]))
                is_aaa, reason = _evaluate_aaa(title, normal, "USD", cheapshark_aaa=True)
                deals[f"steam_global_{appid}"] = {
                    "id": f"steam_global_{appid}",
                    "platform": "steam",
                    "region": "global",
                    "title": title,
                    "discount_pct": savings,
                    "sale_price": sale,
                    "regular_price": normal,
                    "currency": "USD",
                    "sale_price_fmt": f"${sale:.2f}",
                    "regular_price_fmt": f"${normal:.2f}",
                    "image_url": f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg",
                    "store_url": f"https://store.steampowered.com/app/{appid}/",
                    "publisher": "",
                    "is_aaa": 1 if is_aaa else 0,
                    "aaa_reason": reason,
                }
        except Exception as e:
            _diag_error(e)
            break

    # 2) Steam Store Search (KR and US) for top specials (games only: category1=998)
    for region, cc, lang, currency in [
        ("kr", "kr", "korean", "KRW"),
        ("global", "us", "english", "USD"),
    ]:
        for start in (0, 100, 200):
            try:
                r = session.get(
                    "https://store.steampowered.com/search/results/",
                    params={
                        "query": "",
                        "start": start,
                        "count": 100,
                        "specials": 1,
                        "category1": 998,
                        "cc": cc,
                        "l": lang,
                        "infinite": 1,
                    },
                    timeout=12,
                )
                if r.status_code != 200:
                    break
                html_text = r.json().get("results_html", "")
                if not html_text:
                    break
                rows = re.findall(
                    r'<a [^>]*data-ds-appid="(\d+)"[^>]*>(.*?)</a>',
                    html_text,
                    re.S,
                )
                for appid, body in rows:
                    disc_m = re.search(r'class="discount_pct"[^>]*>-(\d+)%<', body)
                    if not disc_m:
                        continue
                    discount_pct = int(disc_m.group(1))
                    if discount_pct < 80:
                        continue
                    title_m = re.search(r'<span class="title"[^>]*>(.*?)</span>', body, re.S)
                    orig_m = re.search(r'class="discount_original_price"[^>]*>(.*?)<', body)
                    final_m = re.search(r'class="discount_final_price"[^>]*>(.*?)<', body)
                    if not (title_m and orig_m and final_m):
                        continue
                    title = _clean_text(title_m.group(1))
                    orig_fmt = _clean_text(orig_m.group(1))
                    final_fmt = _clean_text(final_m.group(1))
                    orig_val = _parse_number(orig_fmt)
                    final_val = _parse_number(final_fmt)
                    is_aaa, reason = _evaluate_aaa(
                        title,
                        orig_val,
                        currency,
                        cheapshark_aaa=(appid in aaa_appids),
                    )
                    # 스팀 검색 결과에 들어 있는 사용자 평가 툴팁에서 평점 추출
                    rev_m = re.search(r'search_review_summary[^"]*"\s+data-tooltip-html="([^"]+)"', body)
                    if rev_m:
                        tip = html_lib.unescape(rev_m.group(1))
                        m_ko = re.search(r"([\d,]+)개 중 (\d+)%", tip)
                        m_en = re.search(r"(\d+)% of the ([\d,]+) user reviews", tip)
                        if m_ko:
                            got = (int(m_ko.group(2)), int(m_ko.group(1).replace(",", "")))
                        elif m_en:
                            got = (int(m_en.group(1)), int(m_en.group(2).replace(",", "")))
                        else:
                            got = None
                        if got and got[1] > ratings.get(appid, (0, 0))[1]:
                            ratings[appid] = got  # 평가 수가 더 많은 쪽 사용
                    key = f"steam_{region}_{appid}"
                    deals[key] = {
                        "id": key,
                        "platform": "steam",
                        "region": region,
                        "title": title,
                        "discount_pct": discount_pct,
                        "sale_price": final_val,
                        "regular_price": orig_val,
                        "currency": currency,
                        "sale_price_fmt": final_fmt,
                        "regular_price_fmt": orig_fmt,
                        "image_url": f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg",
                        "store_url": f"https://store.steampowered.com/app/{appid}/",
                        "publisher": "",
                        "is_aaa": 1 if is_aaa else 0,
                        "aaa_reason": reason,
                    }
            except Exception as e:
                _diag_error(e)
                break

    # 3) Fetch KR prices for CheapShark AAA >=80% appids not yet in KR results
    missing_kr = [
        k.replace("steam_global_", "")
        for k in deals
        if k.startswith("steam_global_") and f"steam_kr_{k.replace('steam_global_', '')}" not in deals
    ]
    if missing_kr:
        try:
            r = session.get(
                "https://store.steampowered.com/api/appdetails",
                params={"appids": ",".join(missing_kr[:40]), "cc": "kr", "filters": "price_overview"},
                timeout=12,
            )
            if r.status_code == 200:
                pdata = r.json()
                for appid, info in pdata.items():
                    if not info.get("success"):
                        continue
                    po = (info.get("data") or {}).get("price_overview")
                    if not po:
                        continue
                    dp = int(po.get("discount_percent", 0))
                    if dp < 80:
                        continue
                    g_item = deals[f"steam_global_{appid}"]
                    orig_val = po.get("initial", 0) / 100.0
                    final_val = po.get("final", 0) / 100.0
                    is_aaa, reason = _evaluate_aaa(g_item["title"], orig_val, "KRW", cheapshark_aaa=True)
                    deals[f"steam_kr_{appid}"] = {
                        "id": f"steam_kr_{appid}",
                        "platform": "steam",
                        "region": "kr",
                        "title": g_item["title"],
                        "discount_pct": dp,
                        "sale_price": final_val,
                        "regular_price": orig_val,
                        "currency": "KRW",
                        "sale_price_fmt": po.get("final_formatted", f"₩{int(final_val):,}"),
                        "regular_price_fmt": po.get("initial_formatted", f"₩{int(orig_val):,}"),
                        "image_url": g_item["image_url"],
                        "store_url": g_item["store_url"],
                        "publisher": "",
                        "is_aaa": 1 if is_aaa else 0,
                        "aaa_reason": reason,
                    }
        except Exception as e:
            _diag_error(e)
            pass

    for d in deals.values():
        got = ratings.get(d["id"].split("_")[-1])
        if got:
            d["rating"], d["rating_count"], d["rating_source"] = got[0], got[1], "스팀 유저 평가"
    return list(deals.values())


# psdeals.net은 연속 요청에 '사람 확인(human-check)'을 띄움 -> 하루 1회, 한국 스토어만, 천천히 읽고
# 확인 화면이 뜨면 즉시 중단 (우회/재시도하지 않음)
PSN_ENABLED = True
PSN_MAX_PAGES = 20
PSN_DELAY_SEC = 3.0

_LANG_WORDS = ("한국어", "영어", "일본어", "중국어")
_PS_EDITION_NOISE = (
    r"\bPS[45]™?\s*용\s*", r"\s*PS4\s*&\s*PS5\b", r"\s*PS[45]\s*버전\b",
    r"\s*\((?:PS[45]®?|PS4™?|PS5™?)\)", r"\s*-\s*PS[45]\b",
)


def _clean_ps_title(raw: str) -> str:
    title = raw
    # 끝에 붙는 언어 표시 "(중국어(간체자), 한국어, 영어...)" 제거 (괄호 중첩 포함)
    while True:
        m = re.search(r"\s*\((?:[^()]|\([^()]*\))*\)\s*$", title)
        if not m or not any(w in m.group(0) for w in _LANG_WORDS):
            break
        title = title[: m.start()].rstrip()
    for pat in _PS_EDITION_NOISE:
        title = re.sub(pat, " ", title)
    return re.sub(r"\s+", " ", title).strip()


def fetch_psn_deals(session: requests.Session) -> list[dict[str, Any]]:
    if not PSN_ENABLED:
        return []
    deals: dict[str, dict[str, Any]] = {}  # key: 정리된 제목 (PS4/PS5판 하나로)
    region, store_slug, currency = "kr", "kr-store", "KRW"
    for page in range(1, PSN_MAX_PAGES + 1):
        if page > 1:
            time.sleep(PSN_DELAY_SEC)
        try:
            r = session.get(
                f"https://psdeals.net/{store_slug}/discounts",
                params={"platforms": "ps5,ps4", "sort": "discount", "page": page},
                timeout=15,
            )
        except Exception as e:
            _diag_error(e)
            break
        if r.status_code != 200 or "human-check" in r.url or "Just a moment" in r.text[:3000]:
            print(f"[psn] {page}페이지에서 차단/확인 화면 감지 (status={r.status_code}) -> 오늘 수집 중단", flush=True)
            break
        cards = r.text.split('class="game-collection-item-link"')[1:]
        if not cards:
            break
        # psdeals는 'PS Plus 추가 할인 포함' 할인율로 정렬 -> 그 기준으로 멈출 시점 판단
        page_best = 0
        for card in cards:
            best_m = re.findall(r'class="game-collection-item-discount(?:-bonus)?"[^>]*>-(\d+)%<', card)
            page_best = max([page_best, *map(int, best_m)])
            disc_m = re.search(r'class="game-collection-item-discount"[^>]*>-(\d+)%<', card)
            href_m = re.search(r'href="([^"]+)"', card)
            title_m = re.search(r'class="game-collection-item-details-title"[^>]*>(.*?)</span>', card, re.S)
            sale_m = re.search(r'class="game-collection-item-price-discount"[^>]*>([^<]+)<', card)
            orig_m = re.search(r'class="game-collection-item-price strikethrough"[^>]*>([^<]+)<', card)
            if not (disc_m and href_m and title_m and sale_m and orig_m):
                continue
            discount_pct = int(disc_m.group(1))
            if discount_pct < 80:
                continue
            title = _clean_ps_title(_clean_text(title_m.group(1)))
            sale_fmt, orig_fmt = _clean_text(sale_m.group(1)), _clean_text(orig_m.group(1))
            sale_val, orig_val = _parse_number(sale_fmt), _parse_number(orig_fmt)
            norm = title.lower()
            if norm in deals and deals[norm]["sale_price"] <= sale_val:
                continue
            href = href_m.group(1)
            gid_m = re.search(r"/game/(\d+)/", href)
            img_m = re.search(r'<img[^>]+src="(https://image\.api\.playstation\.com/[^"]+)"', card)
            is_aaa, reason = _evaluate_aaa(title, orig_val, currency)
            deals[norm] = {
                "id": f"psn_{region}_{gid_m.group(1) if gid_m else abs(hash(href))}",
                "platform": "playstation", "region": region, "title": title,
                "discount_pct": discount_pct, "sale_price": sale_val, "regular_price": orig_val,
                "currency": currency, "sale_price_fmt": sale_fmt, "regular_price_fmt": orig_fmt,
                "image_url": img_m.group(1) if img_m else "", "store_url": f"https://psdeals.net{href}",
                "publisher": "", "is_aaa": 1 if is_aaa else 0, "aaa_reason": reason,
            }
        if page_best < 80:
            break
    return list(deals.values())


NINTENDO_KR_SALE = "https://store.nintendo.co.kr/digital/sale"


def _is_major_publisher(name: str) -> bool:
    n = name.lower().strip()
    if n in ("ea", "2k", "level5"):
        return True
    return any(p.strip() in n for p in AAA_PUBLISHERS if len(p.strip()) > 2)


def _parse_nintendo_kr_items(page_html: str, publisher: str) -> list[dict[str, Any]]:
    out = []
    for block in page_html.split('class="product-item-info"')[1:]:
        link_m = re.search(r'class="product-item-link"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        final_m = re.search(r'data-price-amount="(\d+(?:\.\d+)?)"[^>]*data-price-type="finalPrice"', block)
        old_m = re.search(r'data-price-amount="(\d+(?:\.\d+)?)"[^>]*data-price-type="oldPrice"', block)
        if not (link_m and final_m and old_m):
            continue
        sale_val, orig_val = float(final_m.group(1)), float(old_m.group(1))
        if orig_val <= 0:
            continue
        discount_pct = round((1.0 - sale_val / orig_val) * 100)
        if discount_pct < 80:
            continue
        url = link_m.group(1).strip()
        title = _clean_text(link_m.group(2))
        img_m = re.search(r'class="product-image-photo"[^>]*src="([^"]+)"', block)
        is_aaa, reason = _evaluate_aaa(title, orig_val, "KRW", publisher=publisher)
        key = f"nintendo_kr_{url.rstrip('/').split('/')[-1]}"
        out.append({
            "id": key, "platform": "nintendo", "region": "kr", "title": title,
            "discount_pct": discount_pct, "sale_price": sale_val, "regular_price": orig_val,
            "currency": "KRW", "sale_price_fmt": f"₩{int(sale_val):,}", "regular_price_fmt": f"₩{int(orig_val):,}",
            "image_url": img_m.group(1) if img_m else "", "store_url": url, "publisher": publisher,
            "is_aaa": 1 if is_aaa else 0, "aaa_reason": reason,
        })
    return out


def fetch_nintendo_deals(session: requests.Session) -> list[dict[str, Any]]:
    deals: dict[str, dict[str, Any]] = {}

    # 1) 닌텐도 한국: 세일 상품이 3천 개가 넘어서, '메이커' 필터로 주요 퍼블리셔 할인만 읽음
    try:
        r = session.get(NINTENDO_KR_SALE, timeout=15)
        pubs = re.findall(
            r'data-label="([^"]+)">\s*<a[^>]*href="[^"]*publisher=(\d+)"[^>]*>.*?class="count">(\d+)',
            r.text, re.S,
        )
        majors = [(html_lib.unescape(n), pid, int(c)) for n, pid, c in pubs if _is_major_publisher(html_lib.unescape(n))]
        for name, pid, count in majors:
            for page in range(1, min(-(-count // 24), 10) + 1):
                time.sleep(1.0)  # 사이트 부담 줄이기
                rp = session.get(NINTENDO_KR_SALE, params={"publisher": pid, "p": page}, timeout=15)
                if rp.status_code != 200:
                    break
                for d in _parse_nintendo_kr_items(rp.text, name):
                    deals[d["id"]] = d
    except Exception as e:
        _diag_error(e)

    # 2) 닌텐도 해외: 닌텐도 유럽 공식 검색 (EUR), 정가 29.99유로 이상만
    try:
        r = session.get(
            "https://searching.nintendo-europe.com/en/select",
            params={
                "q": "*",
                "fq": "type:GAME AND price_has_discount_b:true AND price_discount_percentage_f:[80 TO 100]"
                      " AND price_regular_f:[29.99 TO *]",
                "rows": 500,
                "wt": "json",
            },
            timeout=15,
        )
        if r.status_code == 200:
            for doc in r.json().get("response", {}).get("docs", []):
                title = doc.get("title", "").strip()
                discount_pct = round(float(doc.get("price_discount_percentage_f", 0)))
                orig_val = float(doc.get("price_regular_f") or 0)
                sale_val = float(doc.get("price_lowest_f") or 0)
                publisher = doc.get("publisher", "")
                if discount_pct < 80 or orig_val <= 0 or not title:
                    continue
                is_aaa, reason = _evaluate_aaa(title, orig_val, "EUR", publisher=publisher)
                nsuid = (doc.get("nsuid_txt") or [doc.get("fs_id", title)])[0]
                rel_url = doc.get("url", "")
                store_url = f"https://www.nintendo.com{rel_url}" if rel_url.startswith("/") else "https://www.nintendo.com/en-gb/"
                img_url = doc.get("image_url_h2x1_s") or doc.get("image_url_sq_s") or doc.get("image_url") or ""
                if img_url.startswith("//"):
                    img_url = "https:" + img_url
                key = f"nintendo_global_{nsuid}"
                deals[key] = {
                    "id": key, "platform": "nintendo", "region": "global", "title": title,
                    "discount_pct": discount_pct, "sale_price": sale_val, "regular_price": orig_val,
                    "currency": "EUR", "sale_price_fmt": f"€{sale_val:.2f}", "regular_price_fmt": f"€{orig_val:.2f}",
                    "image_url": img_url, "store_url": store_url, "publisher": publisher,
                    "is_aaa": 1 if is_aaa else 0, "aaa_reason": reason,
                }
    except Exception as e:
        _diag_error(e)

    return list(deals.values())


def build_payload(deals: list[dict[str, Any]], last_updated: str | None, static: bool) -> dict[str, Any]:
    """AAA 딜(80%+)만 추려 웹 화면용 JSON 페이로드를 만듭니다. (필터/중복 제거는 브라우저에서 처리)"""
    rows = [d for d in deals if d.get("is_aaa") and d.get("discount_pct", 0) >= 80]
    rows.sort(key=lambda d: (-d["discount_pct"], 0 if d["region"] == "kr" else 1, -d["regular_price"], d["title"]))
    return {"deals": rows, "last_updated": last_updated, "static": static}


def collect_all_deals() -> list[dict[str, Any]]:
    session = requests.Session()
    session.headers.update(HEADERS)
    if DIAG:
        session.hooks["response"].append(_diag_response)
    all_deals: list[dict[str, Any]] = []
    for name, fn in (("steam", fetch_steam_deals), ("playstation", fetch_psn_deals), ("nintendo", fetch_nintendo_deals)):
        got = fn(session)
        if DIAG:
            by_region = {r: sum(1 for d in got if d["region"] == r) for r in ("kr", "global")}
            print(f"[diag] SUMMARY {name}: {by_region}", flush=True)
        all_deals.extend(got)
    return all_deals
