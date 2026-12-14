"""إرسال تجريبي عبر Telegram (قرار المالك 2026-12-14): إلى محادثة المالك وحده، قبل أي قائمة مستلمين.

- الإعداد في ~/.iq-agews-telegram.json خارج المستودع، بصلاحية 600، لأن فيه رمز البوت. ينشئ المالك البوت من
  @BotFather ويضع الرمز بنفسه؛ لا يطلبه البرنامج ولا يطبعه.
- يرسل إلى test_chat فقط. الإرسال إلى قائمة المستلمين غير مبرمج: ينتظر موافقة المالك على القائمة.
- HTTPS مع فحص الشهادة دائماً. رسائل الخطأ لا تحتوي الرمز.
- بيانات بيئة الاختبار أو العرض لا تُرسل.
"""
import json
import os
import re
import ssl
import urllib.parse
import urllib.request
from pathlib import Path

CONFIG = Path.home() / ".iq-agews-telegram.json"
TEMPLATE = {"enabled": False, "token": "", "test_chat": ""}
TOKEN = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,}")
CHAT = re.compile(r"-?\d{5,15}|@[A-Za-z][A-Za-z0-9_]{4,31}")
API = "https://api.telegram.org"


class TelegramError(Exception):
    pass


def init(path=None):
    """قالب يقرؤه صاحب الجهاز فقط. لا يكتب فوق ملف موجود."""
    path = Path(path or CONFIG)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(TEMPLATE, indent=2) + "\n")
    return path


def load(path=None):
    path = Path(path or CONFIG)
    if not path.exists():
        raise TelegramError(f"لا يوجد ملف إعداد: {path}. أنشئه بـ: python3 recipients.py telegram-init")
    if path.stat().st_mode & 0o077:
        raise TelegramError(f"ملف الإعداد يقرؤه غيرك. نفّذ: chmod 600 {path}")
    try:
        c = {**TEMPLATE, **json.loads(path.read_text("utf-8"))}
    except ValueError:
        raise TelegramError("ملف الإعداد ليس JSON صالحاً") from None     # بلا محتوى الملف
    if not TOKEN.fullmatch(str(c["token"])):
        raise TelegramError("token غير صالح أو فارغ. انسخه من @BotFather.")
    if not CHAT.fullmatch(str(c["test_chat"])):
        raise TelegramError("test_chat غير صالح: رقم محادثتك أو @اسم_القناة.")
    return c


def send(token, chat, text, opener=None, context=None):
    """يرسل رسالة نصية. يعيد message_id. لا يظهر الرمز في أي خطأ."""
    body = urllib.parse.urlencode({"chat_id": chat, "text": text, "disable_web_page_preview": "true"}).encode()
    req = urllib.request.Request(f"{API}/bot{token}/sendMessage", data=body, method="POST")
    ctx = context or ssl.create_default_context()
    try:
        with (opener or urllib.request.urlopen)(req, timeout=20, context=ctx) as r:
            res = json.loads(r.read().decode("utf-8"))
    except Exception as e:      # noqa: BLE001
        raise TelegramError(f"فشل الإرسال: {type(e).__name__}") from None
    if not res.get("ok"):
        raise TelegramError(f"رفض Telegram الرسالة: {str(res.get('description', ''))[:120]}")
    return res["result"]["message_id"]


def test_message(payload):
    """رسالة التجربة: نص المعاينة نفسه لأعلى مستوى في آخر بناء، أو رسالة "لا مستوى" إن لم يوجد."""
    from . import recipients
    data, cfg = payload["data"], payload["cfg"]
    if data.get("sandbox") or data.get("demo"):
        raise TelegramError("بيانات اختبار أو عرض: لا تُرسل")
    rec = {"governorates": [], "hazards": [], "min_level": 1}
    items = recipients._items(data, cfg, rec)[:3]
    return "[تجربة] " + recipients.text(items, cfg, "ar", "telegram")
