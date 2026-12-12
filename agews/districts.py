"""الأقضية: مطابقة اسم القضاء المكتوب في البلاغ مع جدول OCHA (config/districts.json) ضمن محافظته.

البلاغ يُكتب باليد، فتختلف الهمزات والتاء المربوطة والياء، و"أبو/أبي". المطابقة تطبّع هذه الفروق فقط،
ولا تخمّن: اسم لا يطابق قضاءً معروفاً في المحافظة يبقى كما كُتب، مع ملاحظة جودة.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "config" / "districts.json"
_STRIP = re.compile(r"[ً-ْـ]")          # التشكيل والتطويل


def normalize(s):
    """صيغة مقارنة: بلا تشكيل، والهمزات ألفاً، وى→ي، وة→ه، وأبو/أبي/أبا → اب، وبلا "ال" التعريف ولا مسافات زائدة."""
    s = _STRIP.sub("", str(s or "")).strip()
    s = re.sub("[أإآٱ]", "ا", s).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    s = re.sub(r"^قضاء\s+", "", s)
    s = re.sub(r"\b(?:ابو|ابي|ابا)\s+", "اب ", s)
    words = [w[2:] if w.startswith("ال") and len(w) > 3 else w for w in re.split(r"[\s\-–_]+", s) if w]
    return " ".join(words)


@lru_cache
def table(path=PATH):
    d = json.loads(Path(path).read_text("utf-8"))
    by = {}
    for x in d["districts"]:
        by.setdefault(x["gov_id"], {})[normalize(x["ar"])] = x
        for alias in x.get("aliases_ar", []):
            by[x["gov_id"]][normalize(alias)] = x
    return by


ARABIC = re.compile("[\u0621-\u064A]")


def match(gov_id, text, path=PATH):
    """(السجل، None) إن طابق، أو (None، سبب) إن لم يطابق. السبب يذكر إن كان القضاء في محافظة أخرى."""
    key = normalize(text)
    if not key:
        return None, None
    t = table(path)
    if key in t.get(gov_id, {}):
        return t[gov_id][key], None
    elsewhere = sorted({x["gov_id"] for g in t.values() for k, x in g.items() if k == key})
    if elsewhere:
        return None, f"القضاء '{text}' يتبع محافظة أخرى ({'، '.join(elsewhere)})"
    return None, f"قضاء غير معروف في جدول OCHA للمحافظة: '{text}'"
