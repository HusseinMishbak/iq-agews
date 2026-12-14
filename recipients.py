"""سجل مستلمي الإنذار: فحص الملف ومعاينة الرسائل. لا يرسل شيئاً.

    python3 recipients.py check      # يفحص inputs/recipients.csv ويطبع ملخصاً مجمّعاً بلا عناوين
    python3 recipients.py preview    # يكتب data/outbox_preview.json من آخر بناء (site/data.json)، بلا عناوين
    python3 recipients.py telegram-init   # ينشئ ~/.iq-agews-telegram.json (600) لتضع فيه رمز البوت ورقم محادثتك
    python3 recipients.py telegram-test   # يرسل رسالة تجربة إلى محادثتك أنت فقط (test_chat)
"""
import json
import sys
from pathlib import Path

from agews import recipients as R, telegram as TG

ROOT = Path(__file__).resolve().parent


def main(argv):
    if not argv or argv[0] not in ("check", "preview", "telegram-init", "telegram-test"):
        sys.exit(__doc__)
    if argv[0] == "telegram-init":
        try:
            print("أُنشئ", TG.init(), "— ضع فيه token من @BotFather ورقم محادثتك في test_chat.")
        except FileExistsError:
            print("الملف موجود، ولم يُكتب فوقه:", TG.CONFIG)
        return 0
    if argv[0] == "telegram-test":
        site = ROOT / "site" / "data.json"
        if not site.exists():
            sys.exit("لا يوجد site/data.json: شغّل python3 run.py أولاً")
        try:
            c = TG.load()
            mid = TG.send(c["token"], c["test_chat"], TG.test_message(json.loads(site.read_text("utf-8"))))
        except TG.TelegramError as e:
            sys.exit(str(e))
        print(f"أُرسلت رسالة التجربة إلى محادثتك (message_id {mid}). لم يُرسل شيء إلى غيرك.")
        return 0
    recs, errs = R.load()
    for e in errs:
        print("مرفوض:", e)
    if not R.FILE.exists():
        print(f"لا يوجد {R.FILE.relative_to(ROOT)}. انسخ القالب {R.TEMPLATE.relative_to(ROOT)} واملأه.")
    if argv[0] == "check":
        print(json.dumps(R.summary(recs), ensure_ascii=False, indent=1))
        return 1 if errs else 0
    site = ROOT / "site" / "data.json"
    if not site.exists():
        sys.exit("لا يوجد site/data.json: شغّل python3 run.py أولاً")
    p = json.loads(site.read_text("utf-8"))
    out = R.preview(p["data"], p["cfg"], recs)
    dst = ROOT / "data" / "outbox_preview.json"
    dst.parent.mkdir(exist_ok=True)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), "utf-8")
    print(out.get("refused") or f"كُتبت معاينة {len(out['messages'])} رسالة في {dst.relative_to(ROOT)}. لم يُرسل شيء.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
