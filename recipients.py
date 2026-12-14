"""سجل مستلمي الإنذار: فحص الملف ومعاينة الرسائل. لا يرسل شيئاً.

    python3 recipients.py check      # يفحص inputs/recipients.csv ويطبع ملخصاً مجمّعاً بلا عناوين
    python3 recipients.py preview    # يكتب data/outbox_preview.json من آخر بناء (site/data.json)، بلا عناوين
"""
import json
import sys
from pathlib import Path

from agews import recipients as R

ROOT = Path(__file__).resolve().parent


def main(argv):
    if not argv or argv[0] not in ("check", "preview"):
        sys.exit(__doc__)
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
