import os
import re
import html
import json
import time
import threading
import urllib.parse
from datetime import datetime, date
import requests
import feedparser
import cloudscraper
from bs4 import BeautifulSoup
from flask import Flask

BOT_TOKEN = os.environ["BOT_TOKEN"]
SEEN_FILE = "seen_jobs.json"
USERS_FILE = "users.json"

scraper = cloudscraper.create_scraper(
    browser={"browser": "chrome", "platform": "windows", "desktop": True}
)
file_lock = threading.Lock()

CATEGORIES = {
    "govt": {
        "label": "🏛️ সরকারি চাকরি",
        "feeds": [
            "https://bdgovtjob.net/feed/",
            "https://www.jobcircularbd.com/feed/",
            "https://news.google.com/rss/search?q=" + urllib.parse.quote("সরকারি চাকরি নিয়োগ বিজ্ঞপ্তি সার্কুলার") + "&hl=bn&gl=BD&ceid=BD:bn"
        ]
    },
    "private": {
        "label": "🏢 বেসরকারি ও এনজিও চাকরি",
        "feeds": [
            "https://news.google.com/rss/search?q=" + urllib.parse.quote("বেসরকারি চাকরি OR কোম্পানি নিয়োগ বিজ্ঞপ্তি OR এনজিও চাকরি") + "&hl=bn&gl=BD&ceid=BD:bn"
        ]
    },
    "bank": {
        "label": "🏦 ব্যাংক জব",
        "feeds": [
            "https://news.google.com/rss/search?q=" + urllib.parse.quote("ব্যাংক চাকরি নিয়োগ বিজ্ঞপ্তি OR বাংলাদেশ ব্যাংক নিয়োগ") + "&hl=bn&gl=BD&ceid=BD:bn"
        ]
    },
    "teacher": {
        "label": "🎓 শিক্ষক নিয়োগ ও বিসিএস",
        "feeds": [
            "https://news.google.com/rss/search?q=" + urllib.parse.quote("NTRCA নিয়োগ বিজ্ঞপ্তি OR প্রাইমারি শিক্ষক নিয়োগ OR বিসিএস সার্কুলার") + "&hl=bn&gl=BD&ceid=BD:bn"
        ]
    },
    "portal": {
        "label": "📢 জব পোর্টাল (PDF ও Apply Link)",
        "feeds": [
            "https://bdgovtjob.net/feed/",
            "https://www.jobcircularbd.com/feed/"
        ]
    }
}

HIGH_PRIORITY_KEYWORDS = [
    "বিসিএস", "bcs", "ntrca", "এনটিআরসিএ", "প্রাইমারি", "প্রাথমিক শিক্ষক", "primary",
    "বাংলাদেশ ব্যাংক", "bangladesh bank", "সমন্বিত ব্যাংক", "সোনালী ব্যাংক", "জনতা ব্যাংক", "অগ্রণী ব্যাংক", "রূপালী ব্যাংক",
    "পুলিশ", "police", "সাব-ইন্সপেক্টর", "কনস্টেবল", "nsi", "এনএসআই", "জাতীয় নিরাপত্তা গোয়েন্দা",
    "দুদক", "acc", "দুর্নীতি দমন", "মন্ত্রণালয়", "মন্ত্রণালয়", "ministry", "অধিদপ্তর", "অধিদফতর",
    "রেলওয়ে", "রেলওয়ে", "railway", "ডাক বিভাগ", "lged", "স্থানীয় সরকার", "স্বাস্থ্য অধিদপ্তর",
    "বিজিবি", "bgb", "আনসার", "ফায়ার সার্ভিস", "সেনাবাহিনী", "নৌবাহিনী", "বিমান বাহিনী",
    "কর অঞ্চল", "কাস্টমস", "আয়কর", "নির্বাচন কমিশন", "বিদ্যুৎ উন্নয়ন", "পেট্রোবাংলা", "ব্যাংক নিয়োগ",
    "ব্র্যাক", "brac", "আশা", "বসুন্ধরা", "প্রাণ", "আকিজ", "স্কয়ার", "স্কয়ার", "গ্রামীণফোন", "বিকাশ"
]

NOISE_NEWS_KEYWORDS = [
    "জানালেন", "বললেন", "বদলি", "আন্দোলন", "মামলা", "রিট", "স্থগিত",
    "দাবি", "বিক্ষোভ", "কবে", "হতে পারে", "সিদ্ধান্ত", "বৈঠক", "ফলাফল", "রেজাল্ট"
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

MONTH_MAP = {
    "january": 1, "jan": 1, "জানুয়ারি": 1, "জানুয়ারি": 1, "জানুয়ারী": 1, "জানুয়ারী": 1,
    "february": 2, "feb": 2, "ফেব্রুয়ারি": 2, "ফেব্রুয়ারি": 2, "ফেব্রুয়ারী": 2, "ফেব্রুয়ারী": 2,
    "march": 3, "mar": 3, "মার্চ": 3,
    "april": 4, "apr": 4, "এপ্রিল": 4,
    "may": 5, "মে": 5,
    "june": 6, "jun": 6, "জুন": 6,
    "july": 7, "jul": 7, "জুলাই": 7,
    "august": 8, "aug": 8, "আগস্ট": 8, "অগাস্ট": 8,
    "september": 9, "sep": 9, "sept": 9, "সেপ্টেম্বর": 9,
    "october": 10, "oct": 10, "অক্টোবর": 10,
    "november": 11, "nov": 11, "নভেম্বর": 11,
    "december": 12, "dec": 12, "ডিসেম্বর": 12
}

app = Flask(__name__)

@app.route("/")
def home():
    return "BD Job Alert Bot is running 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def bn_to_en_digits(text):
    return text.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))

def en_to_bn_digits(text):
    return str(text).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))

def load_json(filepath, default):
    with file_lock:
        if os.path.exists(filepath):
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return default
        return default

def save_json(filepath, data):
    with file_lock:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

def default_user_prefs():
    return {
        "active": True,
        "categories": ["govt", "private", "bank", "teacher", "portal"],
        "only_important": False,
        "sound": True
    }

def set_bot_commands():
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/setMyCommands"
    commands = [
        {"command": "start", "description": "বট শুরু করুন ও কন্ট্রোল মেনু খুলুন"},
        {"command": "menu", "description": "ক্যাটাগরি ও নোটিফিকেশন সেটিংস"},
        {"command": "latest", "description": "সিলেক্ট করা ক্যাটাগরির লেটেস্ট জব"},
        {"command": "deadline", "description": "ডেডলাইন কাছাকাছি থাকা জব দেখুন"},
        {"command": "stop", "description": "সব জব অ্যালার্ট বন্ধ/চালু করুন"}
    ]
    try:
        requests.post(url, json={"commands": commands}, timeout=10)
    except Exception as e:
        print(f"কমান্ড সেট করতে সমস্যা: {e}")

def main_reply_keyboard():
    return {
        "keyboard": [
            [{"text": "⚙️ ক্যাটাগরি ও সেটিংস"}, {"text": "🔍 লেটেস্ট জব দেখুন"}],
            [{"text": "⏳ ডেডলাইন কাছাকাছি"}, {"text": "⏸️ অ্যালার্ট বন্ধ/চালু"}],
            [{"text": "❌ মেনু হাইড করুন"}]
        ],
        "resize_keyboard": True,
        "is_persistent": True
    }

def build_settings_keyboard(prefs):
    keyboard = []
    for key, info in CATEGORIES.items():
        status = "✅" if key in prefs.get("categories", []) else "❌"
        keyboard.append([{"text": f"{status} {info['label']}", "callback_data": f"toggle_cat:{key}"}])

    imp_status = "✅" if prefs.get("only_important") else "❌"
    keyboard.append([{"text": f"{imp_status} 🔥 শুধু বড় ও গুরুত্বপূর্ণ সার্কুলার", "callback_data": "toggle_imp"}])

    snd_status = "🔔 চালু" if prefs.get("sound", True) else "🔕 সাইলেন্ট"
    keyboard.append([{"text": f"নোটিফিকেশন সাউন্ড: {snd_status}", "callback_data": "toggle_snd"}])

    act_status = "🟢 চালু আছে" if prefs.get("active", True) else "🔴 বন্ধ আছে"
    keyboard.append([{"text": f"অটো জব অ্যালার্ট: {act_status}", "callback_data": "toggle_active"}])

    keyboard.append([
        {"text": "🔍 লেটেস্ট জব", "callback_data": "fetch_now"},
        {"text": "⏳ ডেডলাইন কাছাকাছি", "callback_data": "fetch_deadline"}
    ])
    return {"inline_keyboard": keyboard}

def send_telegram_message(chat_id, message, silent=False, reply_markup=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message[:4000],
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
        "disable_notification": silent
    }
    if reply_markup:
        payload["reply_markup"] = json.dumps(reply_markup)
    try:
        requests.post(url, data=payload, timeout=15)
    except Exception as e:
        print(f"মেসেজ পাঠাতে সমস্যা ({chat_id}): {e}")

def send_telegram_pdf(chat_id, pdf_bytes, title, silent=True):
    try:
        tg_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendDocument"
        files = {"document": ("circular.pdf", pdf_bytes, "application/pdf")}
        data = {
            "chat_id": chat_id,
            "caption": f"📄 সার্কুলার PDF: {html.escape(title)[:900]}",
            "parse_mode": "HTML",
            "disable_notification": silent
        }
        requests.post(tg_url, data=data, files=files, timeout=30)
    except Exception as e:
        print(f"PDF পাঠাতে সমস্যা ({chat_id}): {e}")

def parse_deadline_date(deadline_str):
    """বাংলা বা ইংরেজি ডেডলাইন টেক্সট থেকে তারিখ (date) বের করে"""
    if not deadline_str:
        return None
    text = bn_to_en_digits(deadline_str).lower().replace(",", " ")

    # ১. DD/MM/YYYY বা DD-MM-YYYY বা DD.MM.YYYY
    m = re.search(r"(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})", text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        try:
            return date(y, mo, d)
        except ValueError:
            pass

    # ২. DD Month YYYY অথবা Month DD YYYY
    for m_name, m_num in MONTH_MAP.items():
        if m_name in text:
            m1 = re.search(rf"(\d{{1,2}})\s+{re.escape(m_name)}\s+(\d{{4}})", text)
            if m1:
                try:
                    return date(int(m1.group(2)), m_num, int(m1.group(1)))
                except ValueError:
                    pass
            m2 = re.search(rf"{re.escape(m_name)}\s+(\d{{1,2}})\s+(\d{{4}})", text)
            if m2:
                try:
                    return date(int(m2.group(2)), m_num, int(m2.group(1)))
                except ValueError:
                    pass
    return None

def is_actual_circular(title, link):
    if "news.google.com" not in link:
        return True
    t_lower = title.lower()
    if any(noise in t_lower for noise in NOISE_NEWS_KEYWORDS):
        return False
    must_have = ["নিয়োগ", "নিয়োগ", "সার্কুলার", "বিজ্ঞপ্তি", "পদে", "চাকরি", "circular", "recruitment", "job"]
    return any(k in t_lower for k in must_have)

def is_similar_title(title, existing_titles):
    words = set(re.findall(r"[\w\u0980-\u09FF]{3,}", title.lower()))
    if not words:
        return False
    for prev in existing_titles:
        prev_words = set(re.findall(r"[\w\u0980-\u09FF]{3,}", prev.lower()))
        if not prev_words:
            continue
        overlap = len(words & prev_words) / min(len(words), len(prev_words))
        if overlap >= 0.55:
            return True
    return False

def is_high_priority(title, vacancies):
    if any(k in title.lower() for k in HIGH_PRIORITY_KEYWORDS):
        return True
    check_text = bn_to_en_digits(title + " " + " ".join(vacancies))
    for n in re.findall(r"(\d+)\s*(?:পদে|জন|টি|vacanc|posts)", check_text, re.IGNORECASE):
        if int(n) >= 50:
            return True
    return False

def is_valid_apply_url(url):
    if not url or not url.startswith("http"):
        return False
    lower_url = url.lower()
    if any(bad in lower_url for bad in IGNORED_DOMAINS) or lower_url.endswith((".pdf", ".jpg", ".jpeg", ".png", ".webp")):
        return False
    try:
        r = scraper.head(url, allow_redirects=True, timeout=8)
        if r.status_code < 400:
            return True
        return scraper.get(url, allow_redirects=True, timeout=10, stream=True).status_code < 400
    except Exception:
        return False

def extract_deadline(soup):
    deadline_keywords = ["আবেদনের শেষ তারিখ", "আবেদন শেষ", "শেষ তারিখ", "আবেদনের সময়সীমা", "application deadline", "last date", "deadline", "closing date"]
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cols = [c.get_text(" ", strip=True) for c in row.find_all(["th", "td"])]
            if len(cols) >= 2 and any(k in cols[0].lower() for k in deadline_keywords) and cols[1].strip() and len(cols[1].strip()) < 60:
                return cols[1].strip()
    full_text = soup.get_text("\n", strip=True)
    for pat in [
        r"(?:আবেদনের শেষ তারিখ|আবেদন শেষ(?:ের তারিখ)?|শেষ তারিখ|আবেদনের সময়সীমা)\s*[:ঃ-]?\s*([^\n।,]{4,45})",
        r"(?:Application Deadline|Last Date(?: of Application)?|Deadline|Closing Date)\s*[:ঃ-]?\s*([^\n.,]{4,45})"
    ]:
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
        current_post = None
        for line in soup.get_text("\n", strip=True).split("\n"):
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
        vacancies = vacancies[:10] + [f"• ...এবং আরও {len(vacancies) - 10}টি পদ"]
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
        print(f"স্ক্র্যাপ সমস্যা ({url}): {e}")
    return valid_apply_link, pdf_link, vacancies, deadline

def format_job_message(job, days_left=None):
    safe_title = html.escape(job["title"])
    urgency = ""
    if days_left is not None:
        if days_left == 0:
            urgency = "⏳ 🔥 <b>[আজই আবেদনের শেষ দিন!]</b>\n"
        elif days_left == 1:
            urgency = "⏳ ⚠️ <b>[বাকি আছে মাত্র ১ দিন!]</b>\n"
        else:
            urgency = f"⏳ ⚠️ <b>[ডেডলাইন কাছাকাছি — বাকি {en_to_bn_digits(days_left)} দিন]</b>\n"

    header = f"🚨 🔥 <b>[গুরুত্বপূর্ণ ও বড় সার্কুলার]</b>\n<b>{job['cat_label']}</b>" if job["priority"] else f"<b>{job['cat_label']}</b>"
    msg = f"{urgency}{header}\n\n📌 {safe_title}\n"
    if job["deadline"]:
        msg += f"⏰ <b>আবেদনের শেষ তারিখ:</b> {html.escape(job['deadline'])}\n"
    if job["vacancies"]:
        msg += "\n👥 <b>পদের নাম ও পদসংখ্যা:</b>\n" + "\n".join(job["vacancies"]) + "\n"
    if job["apply_link"]:
        msg += f"\n✅ <a href='{job['apply_link']}'>সরাসরি আবেদন করুন (Verified Apply Link)</a>"
    if job["pdf_link"]:
        msg += f"\n📄 <a href='{job['pdf_link']}'>সার্কুলার PDF ডাউনলোড</a>"
    msg += f"\n🔗 <a href='{job['link']}'>বিস্তারিত দেখুন</a>"
    return msg

def send_latest_jobs_to_user(chat_id, prefs):
    """শুধুমাত্র ইউজারের সিলেক্ট করা ক্যাটাগরি থেকে লেটেস্ট জব পাঠায়"""
    selected_cats = prefs.get("categories", [])
    if not selected_cats:
        send_telegram_message(chat_id, "⚠️ আপনি কোনো ক্যাটাগরি সিলেক্ট করেননি! <b>⚙️ ক্যাটাগরি ও সেটিংস</b> থেকে অন্তত ১টি ক্যাটাগরি অন (✅) করুন।")
        return

    cat_names = ", ".join(CATEGORIES[c]["label"] for c in selected_cats if c in CATEGORIES)
    send_telegram_message(chat_id, f"⏳ আপনার সিলেক্ট করা ক্যাটাগরি ({cat_names}) থেকে লেটেস্ট সার্কুলার খোঁজা হচ্ছে...")

    found_jobs = []
    seen_links = set()
    seen_titles = []
    per_cat_limit = max(2, 10 // len(selected_cats))

    for cat_key in selected_cats:
        cat_info = CATEGORIES.get(cat_key)
        if not cat_info:
            continue
        cat_count = 0
        for feed_url in cat_info["feeds"]:
            try:
                feed = feedparser.parse(feed_url)
                for entry in feed.entries[:6]:
                    link = entry.get("link", "").strip()
                    title = entry.get("title", "নতুন সার্কুলার").strip()
                    if not link or link in seen_links:
                        continue
                    if not is_actual_circular(title, link) or is_similar_title(title, seen_titles):
                        continue

                    apply_link, pdf_link, vacancies, deadline = extract_details(link)
                    high_priority = is_high_priority(title, vacancies)

                    if prefs.get("only_important", False) and not high_priority:
                        continue

                    found_jobs.append({
                        "cat_key": cat_key, "cat_label": cat_info["label"],
                        "priority": high_priority, "title": title, "link": link,
                        "apply_link": apply_link, "pdf_link": pdf_link,
                        "vacancies": vacancies, "deadline": deadline
                    })
                    seen_links.add(link)
                    seen_titles.append(title)
                    cat_count += 1
                    if cat_count >= per_cat_limit or len(found_jobs) >= 10:
                        break
            except Exception as e:
                print(f"ইনস্ট্যান্ট ফেচ সমস্যা ({cat_key}): {e}")
            if cat_count >= per_cat_limit or len(found_jobs) >= 10:
                break
        if len(found_jobs) >= 10:
            break

    if not found_jobs:
        send_telegram_message(chat_id, "😔 এই মুহূর্তে আপনার ফিল্টার অনুযায়ী কোনো সার্কুলার পাওয়া যায়নি। 'শুধু বড় ও গুরুত্বপূর্ণ সার্কুলার' অপশনটি অফ করে আবার চেষ্টা করুন।")
        return

    found_jobs.sort(key=lambda x: x["priority"], reverse=True)
    for job in found_jobs[:10]:
        send_telegram_message(chat_id, format_job_message(job), silent=False)
        if job["pdf_link"] and job["pdf_link"].lower().endswith(".pdf"):
            try:
                p_res = scraper.get(job["pdf_link"], timeout=20)
                if p_res.status_code == 200 and len(p_res.content) < 20 * 1024 * 1024:
                    send_telegram_pdf(chat_id, p_res.content, job["title"], silent=True)
            except Exception:
                pass
        time.sleep(1)

def send_upcoming_deadline_jobs(chat_id, prefs):
    """যে জবগুলোর ডেডলাইন আগামী ১০ দিনের মধ্যে শেষ হয়ে যাবে সেগুলো আলাদা করে দেখায়"""
    selected_cats = prefs.get("categories", [])
    if not selected_cats:
        send_telegram_message(chat_id, "⚠️ আপনি কোনো ক্যাটাগরি সিলেক্ট করেননি! <b>⚙️ ক্যাটাগরি ও সেটিংস</b> থেকে অন্তত ১টি ক্যাটাগরি অন (✅) করুন।")
        return

    send_telegram_message(chat_id, "⏳ আপনার ক্যাটাগরি অনুযায়ী <b>ডেডলাইন কাছাকাছি</b> (আগামী ১০ দিনের মধ্যে শেষ হবে) এমন চাকরিগুলো খোঁজা হচ্ছে...")

    today = date.today()
    urgent_jobs = []
    seen_links = set()

    # পোর্টাল ফিডগুলোতে ডেডলাইন সবচেয়ে ভালোভাবে পাওয়া যায়
    feeds_to_check = []
    for cat_key in selected_cats:
        cat_info = CATEGORIES.get(cat_key)
        if cat_info:
            for f_url in cat_info["feeds"]:
                if "news.google.com" not in f_url:
                    feeds_to_check.append((cat_key, cat_info["label"], f_url))

    # যদি ইউজার শুধু গুগল নিউজভিত্তিক ক্যাটাগরি সিলেক্ট করে থাকে, তবে জব পোর্টাল থেকেও চেক করবে
    if not feeds_to_check:
        for f_url in CATEGORIES["portal"]["feeds"]:
            feeds_to_check.append(("portal", CATEGORIES["portal"]["label"], f_url))

    for cat_key, cat_label, feed_url in feeds_to_check:
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries[:12]:
                link = entry.get("link", "").strip()
                title = entry.get("title", "নতুন সার্কুলার").strip()
                if not link or link in seen_links:
                    continue
                seen_links.add(link)

                apply_link, pdf_link, vacancies, deadline = extract_details(link)
                if not deadline:
                    continue

                d_date = parse_deadline_date(deadline)
                if not d_date:
                    continue

                days_left = (d_date - today).days
                if 0 <= days_left <= 10:
                    high_priority = is_high_priority(title, vacancies)
                    urgent_jobs.append({
                        "cat_key": cat_key, "cat_label": cat_label,
                        "priority": high_priority, "title": title, "link": link,
                        "apply_link": apply_link, "pdf_link": pdf_link,
                        "vacancies": vacancies, "deadline": deadline,
                        "days_left": days_left
                    })
        except Exception as e:
            print(f"ডেডলাইন চেক সমস্যা: {e}")

    if not urgent_jobs:
        send_telegram_message(chat_id, "✅ আগামী ১০ দিনের মধ্যে ডেডলাইন শেষ হবে এমন কোনো সার্কুলার এই মুহূর্তে পাওয়া যায়নি।")
        return

    # সবচেয়ে কম সময় বাকি থাকা জব সবার আগে দেখাবে
    urgent_jobs.sort(key=lambda x: x["days_left"])
    for job in urgent_jobs[:8]:
        send_telegram_message(chat_id, format_job_message(job, days_left=job["days_left"]), silent=False)
        time.sleep(1)

def check_and_send_jobs():
    """প্রতি ৩ ঘণ্টা পর পর নতুন জব চেক করে শুধু অ্যাক্টিভ ইউজারদের পাঠায়"""
    time.sleep(15)
    while True:
        try:
            seen = set(load_json(SEEN_FILE, []))
            store = load_json(USERS_FILE, {"last_update_id": 0, "users": {}})
            users = store.get("users", {})

            if not users:
                time.sleep(60)
                continue

            is_first_run = len(seen) == 0
            new_jobs = []
            batch_titles = []

            for cat_key, cat_info in CATEGORIES.items():
                for feed_url in cat_info["feeds"]:
                    try:
                        feed = feedparser.parse(feed_url)
                        entries = feed.entries[:2] if is_first_run else feed.entries[:8]
                        for entry in entries:
                            link = entry.get("link", "").strip()
                            title = entry.get("title", "নতুন সার্কুলার").strip()
                            if not link or link in seen:
                                continue
                            if not is_actual_circular(title, link) or is_similar_title(title, batch_titles):
                                seen.add(link)
                                continue

                            apply_link, pdf_link, vacancies, deadline = extract_details(link)
                            high_priority = is_high_priority(title, vacancies)

                            pdf_bytes = None
                            if pdf_link and pdf_link.lower().endswith(".pdf"):
                                try:
                                    p_res = scraper.get(pdf_link, timeout=20)
                                    if p_res.status_code == 200 and len(p_res.content) < 20 * 1024 * 1024:
                                        pdf_bytes = p_res.content
                                except Exception:
                                    pass

                            new_jobs.append({
                                "cat_key": cat_key, "cat_label": cat_info["label"],
                                "priority": high_priority, "title": title, "link": link,
                                "apply_link": apply_link, "pdf_link": pdf_link,
                                "pdf_bytes": pdf_bytes, "vacancies": vacancies, "deadline": deadline
                            })
                            seen.add(link)
                            batch_titles.append(title)
                    except Exception as e:
                        print(f"{cat_key} ফিড সমস্যা: {e}")

            new_jobs.sort(key=lambda x: x["priority"], reverse=True)
            store = load_json(USERS_FILE, {"last_update_id": 0, "users": {}})
            users = store.get("users", {})

            for job in new_jobs:
                msg = format_job_message(job)
                for chat_id, prefs in users.items():
                    if not prefs.get("active", True):
                        continue
                    if job["cat_key"] not in prefs.get("categories", []):
                        continue
                    if prefs.get("only_important", False) and not job["priority"]:
                        continue
                    silent_mode = (not prefs.get("sound", True)) or (not job["priority"])
                    send_telegram_message(chat_id, msg, silent=silent_mode)
                    if job["pdf_bytes"]:
                        send_telegram_pdf(chat_id, job["pdf_bytes"], job["title"], silent=True)
                    time.sleep(0.5)

            save_json(SEEN_FILE, list(seen)[-500:])
            print(f"জব চেক সম্পন্ন। নতুন জব: {len(new_jobs)}")
        except Exception as e:
            print(f"জব লুপে সমস্যা: {e}")

        time.sleep(3 * 3600)

def poll_telegram():
    """রিয়েল-টাইমে (১ সেকেন্ডের মধ্যে) /start ও বাটন ক্লিক রেসপন্স করে"""
    set_bot_commands()
    store = load_json(USERS_FILE, {"last_update_id": 0, "users": {}})
    offset = store.get("last_update_id", 0)
    print("টেলিগ্রাম লাইভ পোলিং চালু হয়েছে...")

    while True:
        try:
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
            r = requests.get(url, params={"offset": offset + 1, "timeout": 25}, timeout=30)
            data = r.json()
            if not data.get("ok"):
                time.sleep(3)
                continue

            results = data.get("result", [])
            if results:
                store = load_json(USERS_FILE, {"last_update_id": offset, "users": {}})
                users = store.setdefault("users", {})

                for update in results:
                    offset = update["update_id"]
                    store["last_update_id"] = offset

                    if "message" in update:
                        msg = update["message"]
                        chat_id = str(msg.get("chat", {}).get("id", ""))
                        text = msg.get("text", "").strip()
                        text_lower = text.lower()
                        if not chat_id:
                            continue
                        if chat_id not in users:
                            users[chat_id] = default_user_prefs()

                        prefs = users[chat_id]

                        if text_lower in ["/start", "/menu", "/settings"] or text == "⚙️ ক্যাটাগরি ও সেটিংস":
                            if text_lower == "/start":
                                send_telegram_message(
                                    chat_id,
                                    "👋 <b>BD Job Alert Bot-এ স্বাগতম!</b>\nনিচের কন্ট্রোল বাটনগুলো দিয়ে আপনি যেকোনো সময় বট নিয়ন্ত্রণ করতে পারবেন।",
                                    reply_markup=main_reply_keyboard()
                                )
                            send_telegram_message(
                                chat_id,
                                "⚙️ <b>আপনার পছন্দের ক্যাটাগরি ও নোটিফিকেশন সেট করুন:</b>",
                                reply_markup=build_settings_keyboard(prefs)
                            )

                        elif text_lower == "/latest" or text == "🔍 লেটেস্ট জব দেখুন":
                            threading.Thread(target=send_latest_jobs_to_user, args=(chat_id, dict(prefs)), daemon=True).start()

                        elif text_lower == "/deadline" or text == "⏳ ডেডলাইন কাছাকাছি":
                            threading.Thread(target=send_upcoming_deadline_jobs, args=(chat_id, dict(prefs)), daemon=True).start()

                        elif text_lower == "/stop" or text == "⏸️ অ্যালার্ট বন্ধ/চালু":
                            prefs["active"] = not prefs.get("active", True)
                            status_msg = "🟢 <b>অটো জব অ্যালার্ট চালু করা হয়েছে!</b>" if prefs["active"] else "🔴 <b>অটো জব অ্যালার্ট বন্ধ করা হয়েছে।</b> পুনরায় চালু করতে আবার এই বাটনে ক্লিক করুন।"
                            send_telegram_message(chat_id, status_msg, reply_markup=main_reply_keyboard())

                        elif text == "❌ মেনু হাইড করুন" or text_lower == "/hide":
                            send_telegram_message(
                                chat_id,
                                "✅ নিচের মেনু বাটনগুলো হাইড করা হয়েছে। আবার ফিরিয়ে আনতে বাম পাশের নীল <b>Menu</b> বাটনে ক্লিক করে /start দিন।",
                                reply_markup={"remove_keyboard": True}
                            )

                    elif "callback_query" in update:
                        cb = update["callback_query"]
                        cb_id = cb["id"]
                        cb_data = cb.get("data", "")
                        msg = cb.get("message", {})
                        chat_id = str(msg.get("chat", {}).get("id", ""))
                        msg_id = msg.get("message_id")
                        if not chat_id:
                            continue
                        if chat_id not in users:
                            users[chat_id] = default_user_prefs()

                        prefs = users[chat_id]
                        if cb_data == "fetch_now":
                            requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery", data={"callback_query_id": cb_id, "text": "🔍 লেটেস্ট জব খোঁজা হচ্ছে..."}, timeout=10)
                            threading.Thread(target=send_latest_jobs_to_user, args=(chat_id, dict(prefs)), daemon=True).start()
                            continue

                        if cb_data == "fetch_deadline":
                            requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery", data={"callback_query_id": cb_id, "text": "⏳ ডেডলাইন কাছাকাছি জব খোঁজা হচ্ছে..."}, timeout=10)
                            threading.Thread(target=send_upcoming_deadline_jobs, args=(chat_id, dict(prefs)), daemon=True).start()
                            continue

                        if cb_data.startswith("toggle_cat:"):
                            cat = cb_data.split(":", 1)[1]
                            if cat in prefs["categories"]:
                                prefs["categories"].remove(cat)
                            else:
                                prefs["categories"].append(cat)
                        elif cb_data == "toggle_imp":
                            prefs["only_important"] = not prefs.get("only_important", False)
                        elif cb_data == "toggle_snd":
                            prefs["sound"] = not prefs.get("sound", True)
                        elif cb_data == "toggle_active":
                            prefs["active"] = not prefs.get("active", True)

                        requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery", data={"callback_query_id": cb_id, "text": "✅ আপডেট হয়েছে!"}, timeout=10)
                        if msg_id:
                            requests.post(
                                f"https://api.telegram.org/bot{BOT_TOKEN}/editMessageReplyMarkup",
                                data={"chat_id": chat_id, "message_id": msg_id, "reply_markup": json.dumps(build_settings_keyboard(prefs))},
                                timeout=10
                            )

                save_json(USERS_FILE, store)
        except Exception as e:
            print(f"পোলিং সমস্যা: {e}")
            time.sleep(5)

if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    threading.Thread(target=check_and_send_jobs, daemon=True).start()
    poll_telegram()
