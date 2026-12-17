import json
import urllib.request
import time
from datetime import datetime

TOKEN = "DCFAAH0ACIUCQLOKURVFUMQNKYFCMOCRVSNJTAVQUNQSERSGNXCZHOOYLJCLYUYI"
BASE_URL = "https://botapi.rubika.ir/v3/"

# ==================== ابزار پایه ====================

def api(method, data=None):
    url = BASE_URL + TOKEN + "/" + method
    body = json.dumps(data or {}).encode('utf-8')
    req = urllib.request.Request(
        url, data=body,
        headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode('utf-8'))
    except Exception as e:
        print("API ERR:", repr(e))
        return None

def send(chat_id, text):
    return api("sendMessage", {"chat_id": chat_id, "text": text})

# ==================== ذخیره‌سازی وضعیت ====================

owner_map = {}          # chat_id -> owner_user_id
admin_map = {}          # chat_id -> set(user_ids)
pending_title = {}      # chat_id -> True (منتظر نام جدید گروه)

def is_owner(chat_id, user_id):
    return owner_map.get(chat_id) == user_id

def is_admin(chat_id, user_id):
    if is_owner(chat_id, user_id):
        return True
    return user_id in admin_map.get(chat_id, set())

def set_owner(chat_id, user_id):
    owner_map[chat_id] = user_id
    admin_map.setdefault(chat_id, set()).add(user_id)

def add_admin(chat_id, user_id):
    admin_map.setdefault(chat_id, set()).add(user_id)

# ==================== عملیات API ====================

def delete_msg(chat_id, msg_id):
    return api("deleteMessage", {"chat_id": chat_id, "message_id": msg_id})

def pin_msg(chat_id, msg_id):
    return api("pinMessage", {"chat_id": chat_id, "message_id": msg_id})

def ban_user(chat_id, user_id):
    return api("banChatMember", {"chat_id": chat_id, "user_id": user_id})

def promote_admin(chat_id, user_id):
    return api("promoteChatMember", {"chat_id": chat_id, "user_id": user_id})

def set_title(chat_id, title):
    return api("setChatTitle", {"chat_id": chat_id, "title": title})

# ==================== راهنما ====================

HELP_TEXT = """📋 دستورات ربات مدیریت گروه:

🔹 فعال‌سازی
「فعال」 — فعال‌سازی ربات (فقط بار اول)

🔹 عملیات پاسخ (روی پیام ریپلای کنید)
حذف — حذف پیام ریپلای‌شده
سنجاق — سنجاق کردن پیام
بن — بن کردن فرستنده
ادمین — ارتقا به ادمین
مالک — تعیین مالک جدید (فقط مالک فعلی)

🔹 تغییر نام گروه
تغییر اسم گروه به [نام جدید]

🔹 جستجو
جستجو [متن] — جستجو در پیام‌های اخیر گروه

🔹 دستورات اسلش
/help — راهنما
/owner — نمایش مالک
/admins — لیست ادمین‌ها
/status — وضعیت ربات
"""

# ==================== پردازش پیام ====================

def handle(chat_id, user_id, text, reply_to_id, msg_id):
    text = (text or "").strip()

    # --- فعال‌سازی ---
    if text == "فعال":
        if chat_id in owner_map:
            send(chat_id, "✅ ربات قبلاً فعال شده است.")
        else:
            set_owner(chat_id, user_id)
            send(chat_id, "✅ ربات فعال شد!\n👑 شما به عنوان مالک تنظیم شدید.\n\nاز /help برای دیدن دستورات استفاده کنید.")
        return

    # گروه فعال نشده → سکوت
    if chat_id not in owner_map:
        return

    # --- منتظر نام جدید گروه ---
    if pending_title.get(chat_id):
        pending_title[chat_id] = False
        if is_admin(chat_id, user_id):
            set_title(chat_id, text)
            send(chat_id, f"✅ نام گروه به «{text}» تغییر کرد.")
        else:
            send(chat_id, "❌ فقط مالک یا ادمین می‌تواند نام گروه را تغییر دهد.")
        return

    # --- دستورات اسلش (همه) ---
    if text == "/help":
        send(chat_id, HELP_TEXT)
        return
    if text == "/owner":
        send(chat_id, f"👑 مالک گروه: {owner_map.get(chat_id)}")
        return
    if text == "/admins":
        aids = admin_map.get(chat_id, set())
        send(chat_id, "🛡 ادمین‌ها:\n" + "\n".join(str(x) for x in aids))
        return
    if text == "/status":
        send(chat_id, f"🟢 ربات فعال است.\nمالک: {owner_map.get(chat_id)}")
        return

    # --- از اینجا فقط مالک/ادمین ---
    if not is_admin(chat_id, user_id):
        return

    # --- تغییر نام گروه ---
    if text.startswith("تغییر اسم گروه به "):
        new_name = text.replace("تغییر اسم گروه به ", "", 1).strip()
        if new_name:
            set_title(chat_id, new_name)
            send(chat_id, f"✅ نام گروه به «{new_name}» تغییر کرد.")
        else:
            pending_title[chat_id] = True
            send(chat_id, "📝 نام جدید گروه را بنویسید:")
        return

    # --- جستجو ---
    if text.startswith("جستجو "):
        query = text.replace("جستجو ", "", 1).strip()
        if not query:
            send(chat_id, "❌ فرمت: جستجو [متن]")
            return
        # جستجو در پیام‌های اخیر از طریق getUpdates (پیام‌های ذخیره‌شده در حافظه ربات)
        # نکته: API ربات روبیکا متد جستجوی مستقیم پیام ندارد،
        # بنابراین جستجو بر اساس پیام‌های دریافت‌شده اخیر انجام می‌شود.
        send(chat_id, f"🔍 جستجو برای «{query}»: (قابلیت جستجوی کامل پیام‌های تاریخی در API ربات روبیکا موجود نیست)")
        return

    # --- عملیات پاسخ ---
    if reply_to_id is None:
        if text in ("حذف", "سنجاق", "بن", "ادمین", "مالک"):
            send(chat_id, "❌ روی یک پیام ریپلای کنید و سپس دستور را بنویسید.")
        return

    if text == "حذف":
        res = delete_msg(chat_id, reply_to_id)
        print("DELETE RESULT:", res)
        if res and res.get("status") == "OK":
            send(chat_id, "🗑 پیام حذف شد.")
        else:
            send(chat_id, "❌ حذف ناموفق بود. ربات باید ادمین با مجوز حذف پیام باشد.")
        return

    if text == "سنجاق":
        res = pin_msg(chat_id, reply_to_id)
        if res and res.get("status") == "OK":
            send(chat_id, "📌 پیام سنجاق شد.")
        else:
            send(chat_id, "❌ سنجاق ناموفق بود. ربات باید ادمین با مجوز سنجاق باشد.")
        return

    if text == "بن":
        # reply_to_message_id فقط شناسه پیام است، sender_id ندارد.
        # باید از user_id خود پیام ریپلای‌شده استفاده کرد، اما API ربات آن را برنمی‌گرداند.
        # راه‌حل: کاربر باید @username یا user_id هدف را همراه دستور بفرستد.
        send(chat_id, "❌ برای بن کردن، شناسه کاربر هدف را بنویسید: بن [user_id]")
        return

    if text.startswith("بن "):
        target = text.replace("بن ", "", 1).strip()
        if target:
            res = ban_user(chat_id, target)
            if res and res.get("status") == "OK":
                send(chat_id, f"🚫 کاربر {target} بن شد.")
            else:
                send(chat_id, f"❌ بن ناموفق بود. ربات باید ادمین با مجوز بن باشد.")
        return

    if text == "ادمین":
        send(chat_id, "❌ برای ارتقا به ادمین، شناسه کاربر هدف را بنویسید: ادمین [user_id]")
        return

    if text.startswith("ادمین "):
        target = text.replace("ادمین ", "", 1).strip()
        if target:
            add_admin(chat_id, target)
            promote_admin(chat_id, target)
            send(chat_id, f"🛡 کاربر {target} به ادمین ارتقا یافت.")
        return

    if text == "مالک":
        if not is_owner(chat_id, user_id):
            send(chat_id, "❌ فقط مالک فعلی می‌تواند مالک جدید تعیین کند.")
            return
        send(chat_id, "❌ برای تعیین مالک جدید، شناسه کاربر هدف را بنویسید: مالک [user_id]")
        return

    if text.startswith("مالک "):
        if not is_owner(chat_id, user_id):
            send(chat_id, "❌ فقط مالک فعلی می‌تواند مالک جدید تعیین کند.")
            return
        target = text.replace("مالک ", "", 1).strip()
        if target:
            set_owner(chat_id, target)
            send(chat_id, f"👑 کاربر {target} به عنوان مالک جدید تنظیم شد.")
        return

# ==================== حلقه اصلی ====================

def main():
    print("Bot started. Waiting for updates...")
    offset = None

    while True:
        try:
            params = {}
            if offset:
                params["offset_id"] = offset

            res = api("getUpdates", params)
            if not res or res.get("status") != "OK":
                time.sleep(3)
                continue

            data = res.get("data", {})
            updates = data.get("updates", [])
            next_off = data.get("next_offset_id")

            for u in updates:
                if u.get("type") != "NewMessage":
                    continue

                chat_id = u.get("chat_id")
                msg = u.get("new_message") or {}
                text = msg.get("text", "")
                user_id = msg.get("sender_id")
                msg_id = msg.get("message_id")

                # ✅ فیلد صحیح: reply_to_message_id (رشته)
                reply_to_id = msg.get("reply_to_message_id")

                handle(chat_id, user_id, text, reply_to_id, msg_id)

            if next_off:
                offset = next_off

            time.sleep(1)

        except KeyboardInterrupt:
            print("Stopped.")
            break
        except Exception as e:
            print("ERR:", repr(e))
            time.sleep(3)

if __name__ == "__main__":
    main()
