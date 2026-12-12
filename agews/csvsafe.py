"""منع حقن الصيغ في ملفات CSV التي تُفتح في Excel: نص يبدأ بـ = + - @ أو tab/CR يُسبق بفاصلة علوية."""
import re

_NUM = re.compile(r"[+-]?\d+(\.\d+)?([eE][+-]?\d+)?$")


def cell(v):
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") and not _NUM.match(v):
        return "'" + v
    return v


def row(d):
    return {k: cell(v) for k, v in d.items()}
