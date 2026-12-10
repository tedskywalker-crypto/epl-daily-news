import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Dict, Any

import feedparser
from dateutil import parser as date_parser
from google import genai
from google.genai import types
from jinja2 import Environment, FileSystemLoader

# --- 基本路徑設定 ---
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "news.json"
TEMPLATE_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "docs"
ARTICLES_DIR = OUTPUT_DIR / "articles"

# --- 英超相關 RSS 來源 ---
RSS_FEEDS = [
    {
        "name": "BBC Sport",
        "url": "https://feeds.bbci.co.uk/sport/football/rss.xml",
    },
    {
        "name": "Sky Sports",
        "url": "https://www.skysports.com/rss/0,20514,11095,00.xml",
    },
]

# 用於篩選英超相關新聞的關鍵字（可依需求增減）
EPL_KEYWORDS = [
    "premier league", "arsenal", "aston villa", "bournemouth", "brentford",
    "brighton", "chelsea", "crystal palace", "everton", "fulham", "ipswich",
    "leicester", "liverpool", "man city", "manchester city", "man utd",
    "manchester united", "newcastle", "nottingham forest", "southampton",
    "tottenham", "spurs", "west ham", "wolves", "wolverhampton",
    "guardiola", "arteta", "slot", "amorim", "maresca", "haaland", "salah",
]

MAX_NEW_ARTICLES_PER_RUN = 5
MAX_TOTAL_ARTICLES = 120
TAIPEI_TZ = timezone(timedelta(hours=8))


def load_existing_news() -> List[Dict[str, Any]]:
    if DATA_FILE.exists():
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_news(articles: List[Dict[str, Any]]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(articles[:MAX_TOTAL_ARTICLES], f, ensure_ascii=False, indent=2)


def is_epl_related(title: str, summary: str) -> bool:
    text = f"{title} {summary}".lower()
    return any(kw in text for kw in EPL_KEYWORDS)


def slugify(text: str, date_str: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    clean = clean[:50].strip("-") or "epl-news"
    return f"{date_str}-{clean}"


def fetch_candidate_entries(existing_urls: set) -> List[Dict[str, str]]:
    candidates = []
    seen_titles = set()

    for feed_info in RSS_FEEDS:
        try:
            parsed = feedparser.parse(feed_info["url"])
        except Exception as e:
            print(f"[WARN] Failed to parse {feed_info['name']}: {e}")
            continue

        for entry in parsed.entries[:25]:
            link = entry.get("link", "").strip()
            title = entry.get("title", "").strip()
            summary = re.sub(r"<[^>]+>", "", entry.get("summary", "")).strip()
            published_raw = entry.get("published", "")

            if not link or not title or link in existing_urls:
                continue
            if title.lower() in seen_titles:
                continue
            if not is_epl_related(title, summary):
                continue

            try:
                pub_dt = date_parser.parse(published_raw) if published_raw else datetime.now(timezone.utc)
                if pub_dt.tzinfo is None:
                    pub_dt = pub_dt.replace(tzinfo=timezone.utc)
            except Exception:
                pub_dt = datetime.now(timezone.utc)

            seen_titles.add(title.lower())
            candidates.append({
                "source_name": feed_info["name"],
                "source_url": link,
                "raw_title": title,
                "raw_summary": summary,
                "published_iso": pub_dt.astimezone(TAIPEI_TZ).isoformat(),
                "date_str": pub_dt.astimezone(TAIPEI_TZ).strftime("%Y-%m-%d"),
            })

    return candidates[:MAX_NEW_ARTICLES_PER_RUN]


def synthesize_with_gemini(client: genai.Client, item: Dict[str, str]) -> Dict[str, Any]:
    """
    使用 Gemini 將英文新聞重點編譯成台灣繁體中文原創風格摘要（非逐字機翻，降低重複內容風險）。
    """
    prompt = f"""
你是一位專業的台灣英超足球體育編輯。請根據以下英文新聞來源的標題與摘要，用自然流暢的「台灣繁體中文」撰寫一篇重點新聞報導與戰術/賽事觀察。
請遵守以下原則：
1. 使用台灣常見足球譯名（例如：曼聯、曼城、兵工廠、利物浦、切爾西、熱刺、紐卡索聯）。
2. 不要逐字直譯，而是用新聞編譯的方式重寫，並補充「本則看點」與「對英超局勢的潛在影響」。
3. 嚴格基於提供的資訊，不要捏造未提及的比分或轉會金額。

來源媒體：{item['source_name']}
英文標題：{item['raw_title']}
英文摘要：{item['raw_summary']}

請以 JSON 格式回傳，包含以下欄位：
- title_zh: 吸引人且準確的繁體中文新聞標題（30字以內）
- category: 分類標籤（從「賽況戰報」、「轉會傳聞」、「傷停動態」、「焦點評論」中擇一）
- team_tag: 相關主要球隊名稱（例如「曼聯」、「英超綜合」）
- key_points: 3個重點條列（字串陣列）
- body_paragraphs: 2到3段繁體中文報導內文（字串陣列，每段80-150字）
"""

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.4,
        ),
    )

    data = json.loads(response.text)
    slug = slugify(item["raw_title"], item["date_str"])

    return {
        "slug": slug,
        "title_zh": data.get("title_zh", item["raw_title"]),
        "category": data.get("category", "焦點評論"),
        "team_tag": data.get("team_tag", "英超綜合"),
        "key_points": data.get("key_points", []),
        "body_paragraphs": data.get("body_paragraphs", [item["raw_summary"]]),
        "source_name": item["source_name"],
        "source_url": item["source_url"],
        "published_at": item["published_iso"],
        "date_display": item["date_str"],
    }


def render_site(articles: List[Dict[str, Any]]) -> None:
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
    site_url = os.environ.get("SITE_URL", "https://example.pages.dev").rstrip("/")
    adsense_id = os.environ.get("ADSENSE_CLIENT_ID", "").strip()
    now_taipei = datetime.now(TAIPEI_TZ).strftime("%Y-%m-%d %H:%M (TST)")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    ARTICLES_DIR.mkdir(parents=True, exist_ok=True)

    # 1. 首頁 index.html
    index_tpl = env.get_template("index.html")
    with open(OUTPUT_DIR / "index.html", "w", encoding="utf-8") as f:
        f.write(
            index_tpl.render(
                articles=articles,
                updated_at=now_taipei,
                site_url=site_url,
                adsense_id=adsense_id,
            )
        )

    # 2. 各篇文章頁
    article_tpl = env.get_template("article.html")
    for idx, art in enumerate(articles):
        related = [a for i, a in enumerate(articles) if i != idx][:3]
        with open(ARTICLES_DIR / f"{art['slug']}.html", "w", encoding="utf-8") as f:
            f.write(
                article_tpl.render(
                    article=art,
                    related_articles=related,
                    site_url=site_url,
                    adsense_id=adsense_id,
                )
            )

    # 3. 隱私權政策頁（AdSense 審核必備）
    privacy_tpl = env.get_template("privacy.html")
    with open(OUTPUT_DIR / "privacy.html", "w", encoding="utf-8") as f:
        f.write(privacy_tpl.render(site_url=site_url, adsense_id=adsense_id))

    # 4. Sitemap 與 robots.txt（SEO 收錄必備）
    urls = [f"{site_url}/", f"{site_url}/privacy.html"] + [
        f"{site_url}/articles/{a['slug']}.html" for a in articles
    ]
    sitemap_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for u in urls:
        sitemap_lines.append(f"  <url><loc>{u}</loc></url>")
    sitemap_lines.append("</urlset>")

    with open(OUTPUT_DIR / "sitemap.xml", "w", encoding="utf-8") as f:
        f.write("\n".join(sitemap_lines))

    with open(OUTPUT_DIR / "robots.txt", "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n")


def main() -> None:
    demo_mode = "--demo" in sys.argv
    articles = load_existing_news()
    existing_urls = {a["source_url"] for a in articles}

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not demo_mode and api_key:
        client = genai.Client(api_key=api_key)
        candidates = fetch_candidate_entries(existing_urls)
        print(f"[INFO] Found {len(candidates)} new EPL candidate articles.")

        new_articles = []
        for item in candidates:
            try:
                synthesized = synthesize_with_gemini(client, item)
                new_articles.append(synthesized)
                print(f"[OK] Synthesized: {synthesized['title_zh']}")
            except Exception as e:
                print(f"[ERROR] Gemini synthesis failed for {item['raw_title']}: {e}")

        if new_articles:
            articles = new_articles + articles
            save_news(articles)
    else:
        print("[INFO] Running in demo/static render mode (no API calls made).")

    render_site(articles)
    print(f"[DONE] Rendered {len(articles)} articles into {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
