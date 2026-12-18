import os
import json
import time
import urllib.parse
import requests
import feedparser

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
SEEN_FILE = "seen_jobs.json"

# সরকারি, ব্যাংক ও শিক্ষক নিয়োগের RSS ফিড তালিকা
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
    # ফাইল যেন অতিরিক্ত বড় না হয়, তাই সর্বশেষ ৫০০টি লিংক রাখা হবে
    recent_list = list(seen_set)[-500:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(recent_list, f, ensure_ascii=False, indent=2)

def send_telegram(message):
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

def main():
    seen = load_seen()
    is_first_run = len(seen) == 0
    new_count = 0

    for category, feed_url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(feed_url)
            # প্রথমবার রান করলে প্রতিটি ক্যাটাগরি থেকে সর্বোচ্চ ২টি করে স্যাম্পল পাঠাবে
            entries = feed.entries[:2] if is_first_run else feed.entries[:8]

            for entry in entries:
                link = entry.get("link", "").strip()
                title = entry.get("title", "নতুন সার্কুলার").strip()

                if not link or link in seen:
                    continue

                msg = (
                    f"<b>{category}</b>\n\n"
                    f"📌 {title}\n\n"
                    f"🔗 <a href='{link}'>বিস্তারিত দেখুন</a>"
                )
                send_telegram(msg)
                seen.add(link)
                new_count += 1
                time.sleep(1.5)  # টেলিগ্রামের রেট লিমিট এড়াতে ছোট বিরতি
        except Exception as e:
            print(f"{category} চেক করতে সমস্যা হয়েছে: {e}")

    save_seen(seen)
    print(f"কাজ শেষ। মোট নতুন সার্কুলার পাঠানো হয়েছে: {new_count}")

if __name__ == "__main__":
    main()
