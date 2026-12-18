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
CHAT_ID = str(os.environ["CHAT_ID"])
SEEN_FILE = "seen_jobs.json"
SETTINGS_FILE = "settings.json"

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

# বাংলাদেশের গুরুত্বপূর্ণ ও বড় সার্কুলারের কী-ওয়ার্ড
HIGH_PRIORITY_KEYWORDS = [
    "বিসিএস", "bcs", "ntrca", "এনটিআরসিএ", "প্রাইমারি", "প্রাথমিক শিক্ষক", "primary",
    "বাংলাদেশ ব্যাংক", "bangladesh bank", "সমন্বিত ব্যাংক", "সোনালী ব্যাংক", "জনতা ব্যাংক", "অগ্রণী ব্যাংক", "রূপালী ব্যাংক",
    "পুলিশ", "police", "সাব-ইন্সপেক্টর", "কনস্টেবল", "nsi", "এনএসআই", "জাতীয় নিরাপত্তা গোয়েন্দা",
    "দুদক", "acc", "দুর্নীতি দমন", "মন্ত্রণালয়", "মন্ত্রণালয়", "ministry", "অধিদপ্তর", "অধিদফতর",
    "রেলওয়ে", "রেলওয়ে", "railway", "ডাক বিভাগ", "lged", "স্থানীয় সরকার", "স্বাস্থ্য অধিদপ্তর",
    "বিজিবি", "bgb", "আনসার", "ফায়ার সার্ভিস", "সেনাবাহিনী", "নৌবাহিনী", "বিমান বাহিনী",
    "কর অঞ্চল", "কাস্টমস", "আয়কর", "নির্বাচন কমিশন", "বিদ্যুৎ উন্নয়ন", "পেট্রোবাংলা", "ব্যাংক নিয়োগ"
]

IGNORED_DOMAINS = [
    "facebook.com", "youtube.com", "twitter.com", "x.com", "instagram.com",
    "linkedin.com", "t.me", "whatsapp.com", "bdgovtjob.net", "jobcircularbd.com",
    "google.com", "pinterest.com"
]

TRUSTED_APPLY_DOMAINS = [
    "teletalk.com.bd", "erecruitment.bb.org.bd", "jobs.bdjobs.com",
    "career.", "apply.", "recruitment.", "erecruitment.", "jobs."
]

def bn_to_en_digits(text):
    bn = "০১২৩৪৫৬৭৮৯"
    en = "0123456789"
    return text.translate(str.maketrans(bn, en))

def load_json(filepath, default):
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    return default

def save_json(filepath, data):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def send_telegram_message(message, silent=False):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
        "disable_notification": silent
    }
    try:
        r = requests.post(url, data=payload, timeout=15)
        r.raise_for_status()
    except Exception as e:
        print(f"মেসেজ পাঠাতে সমস্যা হয়েছে: {e}")

def send_telegram_pdf(pdf_url, title, silent=False):
    if not pdf_url.lower().endswith(".pdf"):
        return False
    try:
        pdf_res = scraper.get(pdf_url, timeout=20)
        if pdf_res.status_code == 200 and len(pdf_res.content) < 20 * 1024 * 1024:
            tg_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendDocument"
            files = {"document": ("circular.pdf", pdf_res.content, "application/pdf")}
            data = {
                "chat_id": CHAT_ID,
                "caption": f"📄 সার্কুলার PDF: {html.escape(title)[:900]}",
                "parse_mode": "HTML",
                "disable_notification": silent
            }
            r = requests.post(tg_url, data=data, files=files, timeout=30)
            return r.status_code == 200
    except Exception as e:
        print(f"PDF পাঠাতে সমস্যা হয়েছে: {e}")
    return False

def process_bot_commands(settings):
    """টেলিগ্রামে ইউজারের পাঠানো কমান্ড পড়ে নোটিফিকেশন সেটিংস আপডেট করে"""
    offset = settings.get("last_update_id", 0)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
    try:
        r = requests.get(url, params={"offset": offset + 1, "timeout": 5}, timeout=10)
        data = r.json()
        if not data.get("ok"):
            return settings

        for update in data.get("result", []):
            settings["last_update_id"] = update["update_id"]
            msg = update.get("message", {})
            if str(msg.get("chat", {}).get("id", "")) != CHAT_ID:
                continue

            text = msg.get("text", "").strip().lower()
            if text == "/important_only":
                settings["only_important"] = True
                send_telegram_message("✅ <b>সেটিংস আপডেট:</b> এখন থেকে <b>শুধুমাত্র গুরুত্বপূর্ণ ও বড় সার্কুলারগুলোই</b> পাঠানো হবে।")
            elif text == "/all_jobs":
                settings["only_important"] = False
                send_telegram_message("✅ <b>সেটিংস আপডেট:</b> এখন থেকে সব সার্কুলার আসবে (বড়গুলোতে সাউন্ড নোটিফিকেশন, সাধারণগুলো সাইলেন্ট)।")
            elif text == "/priority_on":
                settings["priority_sound"] = True
                send_telegram_message("🔔 <b>নোটিফিকেশন চালু:</b> বড় ও গুরুত্বপূর্ণ সার্কুলারের জন্য আলাদা সাউন্ড নোটিফিকেশন অন করা হয়েছে।")
            elif text == "/priority_off":
                settings["priority_sound"] = False
                send_telegram_message("🔕 <b>সাইলেন্ট মোড:</b> সব জব আপডেট এখন শব্দ ছাড়াই (সাইলেন্টলি) আসবে।")
            elif text in ["/status", "/help"]:
                mode = "শুধু গুরুত্বপূর্ণ ও বড় সার্কুলার" if settings.get("only_important") else "সব সার্কুলার (গুরুত্বপূর্ণগুলো প্রায়োরিটি পাবে)"
                sound = "চালু (🔔)" if settings.get("priority_sound", True) else "বন্ধ / সাইলেন্ট (🔕)"
                send_telegram_message(
                    f"⚙️ <b>বর্তমান বট সেটিংস:</b>\n"
                    f"• জব মোড: <b>{mode}</b>\n"
                    f"• গুরুত্বপূর্ণ জব নোটিফিকেশন: <b>{sound}</b>\n\n"
                    f"<b>কমান্ড তালিকা:</b>\n"
                    f"/important_only — শুধু বড় ও গুরুত্বপূর্ণ জব\n"
                    f"/all_jobs — সব জব\n"
                    f"/priority_on — গুরুত্বপূর্ণ জবে সাউন্ড অন\n"
                    f"/priority_off — সব মেসেজ সাইলেন্ট"
                )
    except Exception as e:
        print(f"কমান্ড চেক করতে সমস্যা: {e}")

    return settings

def is_high_priority(title, vacancies):
    """সার্কুলারটি বড় বা গুরুত্বপূর্ণ কি না তা যাচাই করে"""
    title_lower = title.lower()
    if any(k in title_lower for k in HIGH_PRIORITY_KEYWORDS):
        return True

    # শিরোনামে বা পদসংখ্যায় ৫০ বা তার বেশি লোক নিয়োগের উল্লেখ থাকলে হাই-প্রায়োরিটি হবে
    check_text = bn_to_en_digits(title + " " + " ".join(vacancies))
    nums = re.findall(r"(\d+)\s*(?:পদে|জন|টি|vacanc|posts)", check_text, re.IGNORECASE)
    for n in nums:
        if int(n) >= 50:
            return True

    return False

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
    deadline_keywords = [
        "আবেদনের শেষ তারিখ", "আবেদন শেষ", "শেষ তারিখ", "আবেদনের সময়সীমা",
        "application deadline", "last date", "deadline", "closing date"
    ]
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cols = [c.get_text(" ", strip=True) for c in row.find_all(["th", "td"])]
            if len(cols) >= 2 and any(k in cols[0].lower() for k in deadline_keywords):
                val = cols[1].strip()
                if val and len(val) < 60:
                    return val

    full_text = soup.get_text("\n", strip=True)
    patterns = [
        r"(?:আবেদনের শেষ তারিখ|আবেদন শেষ(?:ের তারিখ)?|শেষ তারিখ|আবেদনের সময়সীমা)\s*[:ঃ-]?\s*([^\n।,]{4,45})",
        r"(?:Application Deadline|Last Date(?: of Application)?|Deadline|Closing Date)\s*[:ঃ-]?\s*([^\n.,]{4,45})"
    ]
    for pat in patterns:
        match = re.search(pat, full_text, re.IGNORECASE)
        if match and re.search(r"[০-৯0-9]", match.group(1)):
            return match.group(1).strip()
    return None

def extract_vacancies(soup):
    vacancies = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        headers = [th.get_text(" ", strip=True).lower() for th in rows[0].find_all(["th", "td"])]
        post_idx = next((i for i, h in enumerate(headers) if any(k in h for k in ["পদের নাম", "পদবি", "পদবী", "post name", "designation", "position"])), -1)
        count_idx = next((i for i, h in enumerate(headers) if any(k in h for k in ["পদসংখ্যা", "পদ সংখ্যা", "শূন্য পদ", "লোকবল", "সংখ্যা", "vacancy", "vacancies", "posts"])), -1)

        if post_idx != -1 and count_idx != -1:
            for row in rows[1:]:
                cols = [td.get_text(" ", strip=True) for td in row.find_all(["td", "th"])]
                if len(cols) > max(post_idx, count_idx) and cols[post_idx] and cols[count_idx] and len(cols[post_idx]) < 100:
                    vacancies.append(f"• {cols[post_idx]} — <b>{cols[count_idx]}</b>")
            if vacancies:
                break

    if not vacancies:
        full_text = soup.get_text("\n", strip=True)
        current_post = None
        for line in full_text.split("\n"):
            line = line.strip()
            post_match = re.search(r"(?:পদের নাম|পদবি|Post Name)\s*[:ঃ-]\s*(.+)", line, re.IGNORECASE)
            if post_match:
                current_post = post_match.group(1).strip()[:80]
                continue
            count_match = re.search(r"(?:পদ\s*সংখ্যা|শূন্য\s*পদ|লোকবল|Vacanc(?:y|ies))\s*[:ঃ-]\s*(.+)", line, re.IGNORECASE)
            if count_match and current_post:
                vacancies.append(f"• {current_post} — <b>{count_match.group(1).strip()[:40]}</b>")
                current_post = None

    if not vacancies:
        total_match = re.search(r"(?:মোট\s*পদ\s*সংখ্যা|মোট\s*শূন্য\s*পদ|মোট\s*লোকবল)\s*[:ঃ-]?\s*([০-৯0-9]+\s*(?:জন|টি)?)", soup.get_text(" ", strip=True))
        if total_match:
            vacancies.append(f"• মোট পদসংখ্যা: <b>{total_match.group(1).strip()}</b>")

    if len(vacancies) > 10:
        extra = len(vacancies) - 10
        vacancies = vacancies[:10] + [f"• ...এবং আরও {extra}টি পদ (বিস্তারিত লিংকে দেখুন)"]
    return vacancies

def extract_details(url):
    valid_apply_link, pdf_link, vacancies, deadline = None, None, [], None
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
            if not pdf_link and (href.lower().endswith(".pdf") or ("drive.google.com" in href and any(w in text for w in ["pdf", "ডাউনলোড", "সার্কুলার", "বিজ্ঞপ্তি"]))):
                pdf_link = href
            if any(d in href.lower() for d in TRUSTED_APPLY_DOMAINS):
                candidate_apply_links.insert(0, href)
            elif any(k in text for k in ["apply online", "apply now", "আবেদন করুন", "অনলাইন আবেদন", "আবেদনের লিংক"]):
                candidate_apply_links.append(href)

        for tm in re.findall(r"https?://[a-zA-Z0-9-]+\.teletalk\.com\.bd[^\s\"'<>]*", raw_html):
            clean_tm = tm.rstrip(".,;)")
            if clean_tm not in candidate_apply_links:
                candidate_apply_links.insert(0, clean_tm)

        for link in dict.fromkeys(candidate_apply_links):
            if is_valid_apply_url(link):
                valid_apply_link = link
                break
    except Exception as e:
        print(f"পেজ স্ক্র্যাপ করতে সমস্যা ({url}): {e}")

    return valid_apply_link, pdf_link, vacancies, deadline

def main():
    seen = set(load_json(SEEN_FILE, []))
    settings = load_json(SETTINGS_FILE, {"only_important": True, "priority_sound": True, "last_update_id": 0})

    # ১. ইউজারের নতুন কোনো কমান্ড থাকলে তা প্রসেস করা
    settings = process_bot_commands(settings)

    is_first_run = len(seen) == 0
    jobs_to_send = []

    for category, feed_url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(feed_url)
            entries = feed.entries[:3] if is_first_run else feed.entries[:10]

            for entry in entries:
                link = entry.get("link", "").strip()
                title = entry.get("title", "নতুন সার্কুলার").strip()
                if not link or link in seen:
                    continue

                apply_link, pdf_link, vacancies, deadline = extract_details(link)
                high_priority = is_high_priority(title, vacancies)

                # "শুধু গুরুত্বপূর্ণ" মোড অন থাকলে সাধারণ সার্কুলার স্কিপ করবে
                if settings.get("only_important", True) and not high_priority:
                    seen.add(link)
                    continue

                jobs_to_send.append({
                    "priority": high_priority,
                    "category": category,
                    "title": title,
                    "link": link,
                    "apply_link": apply_link,
                    "pdf_link": pdf_link,
                    "vacancies": vacancies,
                    "deadline": deadline
                })
                seen.add(link)
        except Exception as e:
            print(f"{category} চেক করতে সমস্যা হয়েছে: {e}")

    # ২. হাই-প্রায়োরিটি জবগুলো সবার আগে পাঠানোর জন্য সর্ট করা
    jobs_to_send.sort(key=lambda x: x["priority"], reverse=True)

    for job in jobs_to_send:
        safe_title = html.escape(job["title"])
        if job["priority"]:
            header = f"🚨 🔥 <b>[গুরুত্বপূর্ণ ও বড় সার্কুলার]</b>\n<b>{job['category']}</b>"
            silent_mode = not settings.get("priority_sound", True)
        else:
            header = f"<b>{job['category']}</b>"
            silent_mode = True  # সাধারণ জবগুলো সবসময় সাইলেন্টলি যাবে

        msg = f"{header}\n\n📌 {safe_title}\n"
        if job["deadline"]:
            msg += f"⏰ <b>আবেদনের শেষ তারিখ:</b> {html.escape(job['deadline'])}\n"
        if job["vacancies"]:
            msg += "\n👥 <b>পদের নাম ও পদসংখ্যা:</b>\n" + "\n".join(job["vacancies"]) + "\n"
        if job["apply_link"]:
            msg += f"\n✅ <a href='{job['apply_link']}'>সরাসরি আবেদন করুন (Verified Apply Link)</a>"
        if job["pdf_link"]:
            msg += f"\n📄 <a href='{job['pdf_link']}'>সার্কুলার PDF ডাউনলোড</a>"
        msg += f"\n🔗 <a href='{job['link']}'>বিস্তারিত দেখুন</a>"

        send_telegram_message(msg, silent=silent_mode)

        if job["pdf_link"] and job["pdf_link"].lower().endswith(".pdf"):
            send_telegram_pdf(job["pdf_link"], job["title"], silent=True)

        time.sleep(2)

    save_json(SEEN_FILE, list(seen)[-500:])
    save_json(SETTINGS_FILE, settings)
    print(f"কাজ শেষ। মোট পাঠানো হয়েছে: {len(jobs_to_send)}")

if __name__ == "__main__":
    main()
