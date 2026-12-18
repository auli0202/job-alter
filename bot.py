import os
import json
import time
import urllib.parse
import requests
import feedparser
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
SEEN_FILE = "seen_jobs.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

RSS_FEEDS = {
    "🏛️ সরকারি চাকরি": "https://news.google.com/rss/search?q=" + urllib.parse.quote("সরকারি চাকরি সার্কুলার OR নিয়োগ বিজ্ঞপ্তি") + "&hl=bn&gl=BD&ceid=BD:bn",
    "🏦 ব্যাংক জব": "https://news.google.com/rss/search?q=" + urllib.parse.quote("ব্যাংক চাকরি OR বাংলাদেশ ব্যাংক নিয়োগ") + "&hl=bn&gl=BD&ceid=BD:bn",
    "🎓 শিক্ষক নিয়োগ ও বিসিএস": "https://news.google.com/rss/search?q=" + urllib.parse.quote("NTRCA OR প্রাইমারি শিক্ষক নিয়োগ OR বিসিএস সার্কুলার") + "&hl=bn&gl=BD&ceid=BD:bn",
    "📢 জব পোর্টাল (BD Govt Job)": "https://bdgovtjob.net/feed/",
    "📢 জব পোর্টাল (Job Circular BD)": "https://www.jobcircularbd.com/feed/"
}

def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_seen(seen_set):
    recent_list = list(seen_set)[-500:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(recent_list, f, ensure_ascii=False, indent=2)

def extract_details(url):
    """পোস্টের ভেতর থেকে Apply Link এবং PDF Link খুঁজে বের করে"""
    apply_link = None
    pdf_link = None

    # Google News রিডাইরেক্ট লিংক স্ক্র্যাপ করা কঠিন, তাই শুধু জব পোর্টাল বা সরাসরি সাইট স্ক্র্যাপ করবে
    if "news.google.com" in url:
        return apply_link, pdf_link

    try:
        res = requests.get(url, headers=HEADERS, timeout=12)
        if res.status_code != 200:
            return apply_link, pdf_link

        soup = BeautifulSoup(res.text, "html.parser")

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            text = a.get_text(strip=True).lower()

            if not href.startswith("http"):
                continue

            # PDF লিংক খোঁজা
            if not pdf_link:
                if href.lower().endswith(".pdf") or ("drive.google.com" in href and ("pdf" in text or "ডাউনলোড" in text or "সার্কুলার" in text)):
                    pdf_link = href

            # Apply লিংক খোঁজা
            if not apply_link:
                apply_domains = ["teletalk.com.bd", "erecruitment.bb.org.bd", "jobs.bdjobs.com", "career.", "apply."]
                apply_keywords = ["apply online", "apply now", "আবেদন করুন", "অনলাইন আবেদন", "আবেদনের লিংক"]
                if any(d in href.lower() for d in apply_domains) or any(k in text for k in apply_keywords):
                    if not href.lower().endswith(".pdf"):
                        apply_link = href

            if pdf_link and apply_link:
                break
    except Exception as e:
        print(f"পেজ স্ক্র্যাপ করতে সমস্যা ({url}): {e}")

    return apply_link, pdf_link

def send_telegram_message(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    try:
        r = requests.post(url, data=payload, timeout=15)
        r.raise_for_status()
    except Exception as e:
        print(f"মেসেজ পাঠাতে সমস্যা হয়েছে: {e}")

def send_telegram_pdf(pdf_url, caption):
    """সরাসরি PDF ফাইল হলে টেলিগ্রামে ডকুমেন্ট হিসেবে পাঠাবে"""
    if not pdf_url.lower().endswith(".pdf"):
        return False

    try:
        pdf_res = requests.get(pdf_url, headers=HEADERS, timeout=20, stream=True)
        content_type = pdf_res.headers.get("Content-Type", "").lower()
        if pdf_res.status_code == 200 and ("pdf" in content_type or pdf_url.lower().endswith(".pdf")):
            # ফাইল সাইজ ২০ এমবির কম হলে তবেই পাঠাবে
            pdf_bytes = pdf_res.content
            if len(pdf_bytes) < 20 * 1024 * 1024:
                tg_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendDocument"
                files = {"document": ("circular.pdf", pdf_bytes, "application/pdf")}
                data = {"chat_id": CHAT_ID, "caption": caption[:1000], "parse_mode": "HTML"}
                r = requests.post(tg_url, data=data, files=files, timeout=30)
                if r.status_code == 200:
                    return True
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

                apply_link, pdf_link = extract_details(link)

                msg = f"<b>{category}</b>\n\n📌 {title}\n"
                if apply_link:
                    msg += f"\n📝 <a href='{apply_link}'>অনলাইনে আবেদন করুন (Apply Link)</a>"
                if pdf_link:
                    msg += f"\n📄 <a href='{pdf_link}'>সার্কুলার PDF ডাউনলোড</a>"
                msg += f"\n🔗 <a href='{link}'>বিস্তারিত দেখুন</a>"

                # সরাসরি PDF পাঠানো গেলে ক্যাপশনসহ PDF পাঠাবে, নাহলে সাধারণ মেসেজ পাঠাবে
                sent_as_pdf = False
                if pdf_link and pdf_link.lower().endswith(".pdf"):
                    sent_as_pdf = send_telegram_pdf(pdf_link, msg)

                if not sent_as_pdf:
                    send_telegram_message(msg)

                seen.add(link)
                new_count += 1
                time.sleep(2)
        except Exception as e:
            print(f"{category} চেক করতে সমস্যা হয়েছে: {e}")

    save_seen(seen)
    print(f"কাজ শেষ। মোট নতুন সার্কুলার পাঠানো হয়েছে: {new_count}")

if __name__ == "__main__":
    main()
