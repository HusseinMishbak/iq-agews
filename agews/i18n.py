"""ترجمة نصوص البيانات عند الإخراج (ملفات CAP). الخوارزمية نفسها في assets/i18n.js، ويطابقهما اختبار."""
import json
import re
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).resolve().parent / "assets" / "i18n"
AR = re.compile("[ء-ي]")


@lru_cache
def load(lang):
    p = DIR / f"{lang}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


@lru_cache
def _patterns(lang):
    return [(re.compile(a), b) for a, b in load(lang).get("_patterns", [])]


def ready(lang):
    return bool(load(lang).get("_complete"))


def tx(s, lang="en"):
    """نص البيانات بلغة العرض. ما لا ترجمة له يبقى كما هو."""
    d = load(lang).get("_data", {})
    if not isinstance(s, str) or not AR.search(s):
        return s
    if s in d:
        return d[s]
    for rx, to in _patterns(lang):
        m = rx.fullmatch(s)
        if m:
            return re.sub(r"\$(\d)", lambda k: tx(m[int(k[1])] or "", lang), to)
    for sep, out in (("؛ ", "; "), ("، ", ", ")):
        if sep in s:
            return (sep if load(lang).get("_dir") == "rtl" else out).join(tx(x, lang) for x in s.split(sep))   # لغة RTL (الكردية) تبقي الفاصلة العربية
    return s
