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

def extract_vacancies(soup):
    """পোস্টের টেবিল বা টেক্সট থেকে কোন পদে কতজন লোক নিবে তা বের করে"""
    vacancies = []

    # ১. HTML টেবিল থেকে পদের নাম ও পদসংখ্যা খোঁজা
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

    # ২. টেবিল না থাকলে প্যারাগ্রাফ/লিস্ট থেকে "পদের নাম" ও "পদসংখ্যা" খোঁজা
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

    # ৩. আলাদা পদ না পেলে অন্তত "মোট পদসংখ্যা" খোঁজা
    if not vacancies:
        full_text = soup.get_text(" ", strip=True)
        total_match = re.search(r"(?:মোট\s*পদ\s*সংখ্যা|মোট\s*শূন্য\s*পদ|মোট\s*লোকবল)\s*[:ঃ-]?\s*([০-৯0-9]+\s*(?:জন|টি)?)", full_text)
        if total_match:
            vacancies.append(f"• মোট পদসংখ্যা: <b>{total_match.group(1).strip()}</b>")

    # মেসেজ যেন অতিরিক্ত লম্বা না হয়, তাই সর্বোচ্চ ১০টি পদ দেখাবে
    if len(vacancies) > 10:
        extra = len(vacancies) - 10
        vacancies = vacancies[:10]
        vacancies.append(f"• ...এবং আরও {extra}টি পদ (বিস্তারিত লিংকে দেখুন)")

    return vacancies

def extract_details(url):
    """ভ্যালিড Apply Link, PDF Link এবং পদের তালিকা বের করে"""
    valid_apply_link = None
    pdf_link = None
    vacancies = []

    if "news.google.com" in url:
        return valid_apply_link, pdf_link, vacancies

    try:
        res = scraper.get(url, timeout=15)
        if res.status_code != 200:
            return valid_apply_link, pdf_link, vacancies

        raw_html = res.text
        soup = BeautifulSoup(raw_html, "html.parser")
        candidate_apply_links = []

        # পদের নাম ও পদসংখ্যা বের করা
        vacancies = extract_vacancies(soup)

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            text = a.get_text(strip=True).lower()

            if not href.startswith("http"):
                continue

            if not pdf_link:
                if href.lower().endswith(".pdf") or ("drive.google.com" in href and any(w in text for w in ["pdf", "ডাউনলোড", "সার্কুলার", "বিজ্ঞপ্তি"])):
                    pdf_link = href

            if any(d in href.lower() for d in TRUSTED_APPLY_DOMAINS):
                candidate_apply_links.insert(0, href)
            elif any(k in text for k in ["apply online", "apply now", "আবেদন করুন", "অনলাইন আবেদন", "আবেদনের লিংক"]):
                candidate_apply_links.append(href)

        teletalk_matches = re.findall(r"https?://[a-zA-Z0-9-]+\.teletalk\.com\.bd[^\s\"'<>]*", raw_html)
        for tm in teletalk_matches:
            clean_tm = tm.rstrip(".,;)")
            if clean_tm not in candidate_apply_links:
                candidate_apply_links.insert(0, clean_tm)

        checked = set()
        for link in candidate_apply_links:
            if link in checked:
                continue
            checked.add(link)
            if is_valid_apply_url(link):
                valid_apply_link = link
                break

    except Exception as e:
        print(f"পেজ স্ক্র্যাপ করতে সমস্যা ({url}): {e}")

    return valid_apply_link, pdf_link, vacancies

def send_telegram_message(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message[:4000],  # টেলিগ্রামের সর্বোচ্চ মেসেজ লিমিট
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    try:
        r = requests.post(url, data=payload, timeout=15)
        r.raise_for_status()
    except Exception as e:
        print(f"মেসেজ পাঠাতে সমস্যা হয়েছে: {e}")

def send_telegram_pdf(pdf_url, title):
    if not pdf_url.lower().endswith(".pdf"):
        return False
    try:
        pdf_res = scraper.get(pdf_url, timeout=20)
        if pdf_res.status_code == 200 and len(pdf_res.content) < 20 * 1024 * 1024:
            tg_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendDocument"
            files = {"document": ("circular.pdf", pdf_res.content, "application/pdf")}
            data = {"chat_id": CHAT_ID, "caption": f"📄 সার্কুলার PDF: {html.escape(title)[:900]}", "parse_mode": "HTML"}
            r = requests.post(tg_url, data=data, files=files, timeout=30)
            return r.status_code == 200
    except Exception as e:
        print(f"PDF পাঠাতে সমস্যা হয়েছে: {e}")
    return False

def main():
    seen = load_seen()
    is_first_run = len(seen) == 0
    new_count = 0

    for category, feed_url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(feed_url)
            entries = feed.entries[:2] if is_first_run else feed.entries[:8]

            for entry in entries:
                link = entry.get("link", "").strip()
                title = entry.get("title", "নতুন সার্কুলার").strip()

                if not link or link in seen:
                    continue

                apply_link, pdf_link, vacancies = extract_details(link)

                safe_title = html.escape(title)
                msg = f"<b>{category}</b>\n\n📌 {safe_title}\n"

                if vacancies:
                    msg += "\n👥 <b>পদের নাম ও পদসংখ্যা:</b>\n" + "\n".join(vacancies) + "\n"

                if apply_link:
                    msg += f"\n✅ <a href='{apply_link}'>সরাসরি আবেদন করুন (Verified Apply Link)</a>"
                if pdf_link:
                    msg += f"\n📄 <a href='{pdf_link}'>সার্কুলার PDF ডাউনলোড</a>"
                msg += f"\n🔗 <a href='{link}'>বিস্তারিত দেখুন</a>"

                # বিস্তারিত মেসেজটি আগে পাঠাবে যাতে পদের তালিকা না কাটে
                send_telegram_message(msg)

                # সরাসরি PDF ফাইল থাকলে সেটিও আলাদা ডকুমেন্ট হিসেবে পাঠিয়ে দেবে
                if pdf_link and pdf_link.lower().endswith(".pdf"):
                    send_telegram_pdf(pdf_link, title)

                seen.add(link)
                new_count += 1
                time.sleep(2)
        except Exception as e:
            print(f"{category} চেক করতে সমস্যা হয়েছে: {e}")

    save_seen(seen)
    print(f"কাজ শেষ। মোট নতুন সার্কুলার পাঠানো হয়েছে: {new_count}")

if __name__ == "__main__":
    main()
