import os
import re
import html
import json
import time
import urllib.parse
import requests
import feedparser
import cloudscraper
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
SEEN_FILE = "seen_jobs.json"

scraper = cloudscraper.create_scraper(
    browser={"browser": "chrome", "platform": "windows", "desktop": True}
)

RSS_FEEDS = {
    "🏛️ সরকারি চাকরি": "https://news.google.com/rss/search?q=" + urllib.parse.quote("সরকারি চাকরি সার্কুলার OR নিয়োগ বিজ্ঞপ্তি") + "&hl=bn&gl=BD&ceid=BD:bn",
    "🏦 ব্যাংক জব": "https://news.google.com/rss/search?q=" + urllib.parse.quote("ব্যাংক চাকরি OR বাংলাদেশ ব্যাংক নিয়োগ") + "&hl=bn&gl=BD&ceid=BD:bn",
    "🎓 শিক্ষক নিয়োগ ও বিসিএস": "https://news.google.com/rss/search?q=" + urllib.parse.quote("NTRCA OR প্রাইমারি শিক্ষক নিয়োগ OR বিসিএস সার্কুলার") + "&hl=bn&gl=BD&ceid=BD:bn",
    "📢 জব পোর্টাল (BD Govt Job)": "https://bdgovtjob.net/feed/",
    "📢 জব পোর্টাল (Job Circular BD)": "https://www.jobcircularbd.com/feed/"
}

IGNORED_DOMAINS = [
    "facebook.com", "youtube.com", "twitter.com", "x.com", "instagram.com",
    "linkedin.com", "t.me", "whatsapp.com", "bdgovtjob.net", "jobcircularbd.com",
    "google.com", "pinterest.com"
]

TRUSTED_APPLY_DOMAINS = [
    "teletalk.com.bd",
    "erecruitment.bb.org.bd",
    "jobs.bdjobs.com",
    "career.",
    "apply.",
    "recruitment.",
    "erecruitment.",
    "jobs."
]

def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_seen(seen_set):
    recent_list = list(seen_set)[-500:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(recent_list, f, ensure_ascii=False, indent=2)

def is_valid_apply_url(url):
    if not url or not url.startswith("http"):
        return False
    lower_url = url.lower()
    if any(bad in lower_url for bad in IGNORED_DOMAINS):
        return False
    if lower_url.endswith((".pdf", ".jpg", ".jpeg", ".png", ".webp")):
        return False

    try:
        r = scraper.head(url, allow_redirects=True, timeout=8)
        if r.status_code < 400:
            return True
        r = scraper.get(url, allow_redirects=True, timeout=10, stream=True)
        return r.status_code < 400
    except Exception:
        return False

def extract_deadline(soup):
    """পোস্টের টেবিল বা টেক্সট থেকে আবেদনের শেষ তারিখ (Deadline) বের করে"""
    deadline_keywords = [
        "আবেদনের শেষ তারিখ", "আবেদন শেষ", "শেষ তারিখ", "আবেদনের সময়সীমা",
        "application deadline", "last date", "deadline", "closing date"
    ]

    # ১. HTML টেবিল থেকে ডেডলাইন খোঁজা
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cols = [c.get_text(" ", strip=True) for c in row.find_all(["th", "td"])]
            if len(cols) >= 2:
                label = cols[0].lower()
                if any(k in label for k in deadline_keywords):
                    val = cols[1].strip()
                    if val and len(val) < 60:
                        return val

    # ২. সাধারণ টেক্সট থেকে ডেডলাইন খোঁজা
    full_text = soup.get_text("\n", strip=True)
    patterns = [
        r"(?:আবেদনের শেষ তারিখ|আবেদন শেষ(?:ের তারিখ)?|শেষ তারিখ|আবেদনের সময়সীমা)\s*[:ঃ-]?\s*([^\n।,]{4,45})",
        r"(?:Application Deadline|Last Date(?: of Application)?|Deadline|Closing Date)\s*[:ঃ-]?\s*([^\n.,]{4,45})"
    ]
    for pat in patterns:
        match = re.search(pat, full_text, re.IGNORECASE)
        if match:
            val = match.group(1).strip()
            # তারিখ বা সংখ্যাসূচক কিছু থাকলে তবেই গ্রহণ করবে
            if re.search(r"[০-৯0-9]", val):
                return val

    return None

def extract_vacancies(soup):
    """পোস্টের টেবিল বা টেক্সট থেকে কোন পদে কতজন লোক নিবে তা বের করে"""
    vacancies = []

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue

        headers = [th.get_text(" ", strip=True).lower() for th in rows[0].find_all(["th", "td"])]
        post_idx = -1
        count_idx = -1

        for i, h in enumerate(headers):
            if any(k in h for k in ["পদের নাম", "পদবি", "পদবী", "post name", "designation", "position"]):
                post_idx = i
            elif any(k in h for k in ["পদসংখ্যা", "পদ সংখ্যা", "শূন্য পদ", "লোকবল", "সংখ্যা", "vacancy", "vacancies", "posts"]):
                count_idx = i

        if post_idx != -1 and count_idx != -1:
            for row in rows[1:]:
                cols = [td.get_text(" ", strip=True) for td in row.find_all(["td", "th"])]
                if len(cols) > max(post_idx, count_idx):
                    p_name = cols[post_idx]
                    p_count = cols[count_idx]
                    if p_name and p_count and len(p_name) < 100:
                        vacancies.append(f"• {p_name} — <b>{p_count}</b>")
            if vacancies:
                break

    if not vacancies:
        full_text = soup.get_text("\n", strip=True)
        lines = [line.strip() for line in full_text.split("\n") if line.strip()]

        current_post = None
        for line in lines:
            post_match = re.search(r"(?:পদের নাম|পদবি|Post Name)\s*[:ঃ-]\s*(.+)", line, re.IGNORECASE)
            if post_match:
                current_post = post_match.group(1).strip()[:80]
                continue

            count_match = re.search(r"(?:পদ\s*সংখ্যা|শূন্য\s*পদ|লোকবল|Vacanc(?:y|ies))\s*[:ঃ-]\s*(.+)", line, re.IGNORECASE)
            if count_match and current_post:
                p_count = count_match.group(1).strip()[:40]
                vacancies.append(f"• {current_post} — <b>{p_count}</b>")
                current_post = None

    if not vacancies:
        full_text = soup.get_text(" ", strip=True)
        total_match = re.search(r"(?:মোট\s*পদ\s*সংখ্যা|মোট\s*শূন্য\s*পদ|মোট\s*লোকবল)\s*[:ঃ-]?\s*([০-৯0-9]+\s*(?:জন|টি)?)", full_text)
        if total_match:
            vacancies.append(f"• মোট পদসংখ্যা: <b>{total_match.group(1).strip()}</b>")

    if len(vacancies) > 10:
        extra = len(vacancies) - 10
        vacancies = vacancies[:10]
        vacancies.append(f"• ...এবং আরও {extra}টি পদ (বিস্তারিত লিংকে দেখুন)")

    return vacancies

def extract_details(url):
    """ভ্যালিড Apply Link, PDF Link, পদের তালিকা এবং ডেডলাইন বের করে"""
    valid_apply_link = None
    pdf_link = None
    vacancies = []
    deadline = None

    if "news.google.com" in url:
        return valid_apply_link, pdf_link, vacancies, deadline

    try:
        res = scraper.get(url, timeout=15)
        if res.status_code != 200:
            return valid_apply_link, pdf_link, vacancies, deadline

        raw_html = res.text
        soup = BeautifulSoup(raw_html, "html.parser")
        candidate_apply_links = []

        vacancies = extract_vacancies(soup)
        deadline = extract_deadline(soup)

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            text = a.get_text(strip=True).lower()

            if not href.startswith("http"):
                continue

            if not pdf_link:
                if href.lower().endswith(".pdf") or ("drive.google.com" in href and any(w in text for w in ["pdf", "ডাউনলোড", "সার্কুলার", "বিজ্ঞপ্তি"])):
                    pdf_link = href

            if any(d in href.lower() for d in
