#!/usr/bin/env python3
"""النشرة اليومية بالبريد.

  python3 send_bulletin.py             # معاينة فقط: site/mail/ar.html وen.html، ولا يُرسل شيء
  python3 send_bulletin.py --init      # ينشئ ~/.iq-agews-mail.json لتملأه بنفسك
  python3 send_bulletin.py --test      # رسالة واحدة إلى عنوان المرسل نفسه (from)
  python3 send_bulletin.py --send      # إلى كل المستلمين. يتطلب enabled: true

daily.py يستدعي --send تلقائياً حين يكون enabled: true.
"""
import argparse
import json
import smtplib
import sys
from pathlib import Path

from agews import mailer

ROOT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description="النشرة اليومية بالبريد")
    g = ap.add_mutually_exclusive_group()
    for f in ("init", "test", "send"):
        g.add_argument(f"--{f}", action="store_true")
    a = ap.parse_args()
    try:
        if a.init:
            print(f"أُنشئ {mailer.init()}. املأه، ثم جرّب: python3 send_bulletin.py --test")
            return
        p = ROOT / "site" / "data.json"
        if not p.exists():
            sys.exit("لا لوحة مبنية. نفّذ أولاً: python3 run.py --all")
        payload = json.loads(p.read_text("utf-8"))
        if not (a.test or a.send):
            out = ROOT / "site" / "mail"
            out.mkdir(exist_ok=True)
            for lang in ("ar", "en"):
                subject, _, doc = mailer.content(payload, lang)
                (out / f"{lang}.html").write_text(doc, "utf-8")
                print(f"{out / (lang + '.html')}\n  {subject}")
            print("معاينة فقط. لم يُرسل شيء.")
            return
        c = mailer.load()
        if a.send and c["enabled"] is not True:
            sys.exit("الإرسال معطّل (enabled: false).")
        r = mailer.send(payload, c, ROOT / "data" / "bulletin_log.json", only=c["from"] if a.test else None)
        print(f"أُرسلت {r['sent']}، فشلت {r['failed']}، سبق إرسالها اليوم {r['skipped']}.")
        sys.exit(bool(r["failed"]))
    except FileExistsError:
        sys.exit(f"{mailer.CONFIG} موجود. لم يتغير.")
    except mailer.MailError as e:
        sys.exit(str(e))
    except smtplib.SMTPAuthenticationError:
        sys.exit("رفض الخادم اسم المستخدم أو كلمة المرور.")
    except (smtplib.SMTPException, OSError) as e:
        sys.exit(f"تعذر الاتصال بخادم البريد: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
