"""ما ينقص لإضافة محافظة (جاهزية المرحلة F). لا يضيف شيئاً.

    python3 governorate_readiness.py halabja --name حلبجة
"""
import argparse
import sys

from agews import readiness


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("gid", help="معرّف المحافظة، مثل halabja")
    ap.add_argument("--name", help="الاسم العربي، لكشف تداخلها مع قضاء قائم")
    a = ap.parse_args(argv)
    r = readiness.governorate(a.gid, name_ar=a.name)
    print(f"ملفات الإعداد لكل محافظة: {len(r['covered'])} تذكرها، {len(r['missing'])} لا تذكرها")
    for f in r["missing"]:
        print(f"  ✗ {f}")
    print(f"ملفات المخزن الناقصة: {len(r['cache_missing'])}")
    for f in r["cache_missing"]:
        print(f"  ✗ data/cache/{f}")
    for n in r["notes"]:
        print(f"  ! {n}")
    return 0 if not (r["missing"] or r["cache_missing"]) else 1


if __name__ == "__main__":
    sys.exit(main())
