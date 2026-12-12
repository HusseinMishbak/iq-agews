"""تمرين الاستعادة: يستعيد آخر نسخة احتياطية إلى مجلد مؤقت ويفحصها، دون أن يمس data/.

    python3 restore_drill.py                       # آخر نسخة في ~/IQ-AgEWS-backup
    python3 restore_drill.py --day ~/IQ-AgEWS-backup/2027-01-05

رمز الخروج 1 إن فشل أي فحص. الاستعادة الفعلية قرار بشري: انسخ الملف من مجلد النسخة إلى data/ يدوياً.
"""
import argparse
import sys
from pathlib import Path

import daily
from agews import restore

ROOT = Path(__file__).resolve().parent


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--day", help="مجلد نسخة يومية بعينها")
    ap.add_argument("--max-age", type=int, default=2, help="أقصى عمر مقبول للنسخة بالأيام")
    a = ap.parse_args(argv)
    day = Path(a.day).expanduser() if a.day else restore.latest(daily.BACKUP)
    if day is None or not day.is_dir():
        print(f"لا نسخة احتياطية في {a.day or daily.BACKUP}")
        return 1
    print(f"النسخة: {day}")
    checks = restore.drill(day, ROOT / "data", daily.PRECIOUS, max_age_days=a.max_age)
    for name, ok, detail in checks:
        print(f"{'✓' if ok else '✗'} {name}: {detail}")
    return 0 if all(ok for _, ok, _ in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
