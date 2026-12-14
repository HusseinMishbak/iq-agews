"""مدخل المرشد الزراعي (المحور 4): لكل محافظة، المخاطر التي بلغت "مراقبة" فأعلى بلغة غير المختص، ورسالة قصيرة جاهزة.

لا يكتب نصائح زراعية من عنده: السبب من plain_reason (نفسه في النشرة البريدية واللوحة)، والإجراءات من بروتوكول
الإرشاد الزراعي (مسودة)، والرسالة تقول دائماً إنها غير رسمية وتذكر المستوى غير المؤكد من لجنة التفعيل.
"""
from . import i18n, mailer, protocols

SITE = "https://husseinmishbak.github.io/iq-agews/"


def build(data, cfg):
    synthetic = bool(data.get("sandbox") or data.get("demo"))      # الصفحة تقول إن الرسائل اصطناعية في بيئة الاختبار
    tasks = data.get("action_tasks") or []
    out = {}
    for r in data["results"]:
        if r.get("skipped"):
            continue
        items = []
        for hz, z in (r.get("hazards") or {}).items():
            lv = z.get("level") or 0
            if lv < 1 or z.get("context_only") or hz not in cfg["hazards"]:
                continue
            ok = lv < 2 or protocols.approved_level(tasks, r["id"], hz, lv) >= lv
            item = {"hazard_id": hz, "level": lv, "confirmed": ok}
            for lang in ("ar", "en"):
                T = (lambda s: s) if lang == "ar" else (lambda s: i18n.tx(s, "en"))
                why = mailer.plain_reason(r, hz, lang)
                head = "IQ-AgEWS (غير رسمي)" if lang == "ar" else "IQ-AgEWS (unofficial)"
                unconf = "" if ok else (" (لم تؤكده لجنة التفعيل)" if lang == "ar" else " (not confirmed by the activation committee)")
                item[f"why_{lang}"] = why
                item[f"message_{lang}"] = (f"{head}: {T(r['name'])} – {T(cfg['hazards'][hz]['name'])}: "
                                           f"{T(cfg['levels'][str(lv)]['name'])}{unconf}. {why} {SITE}{'' if lang == 'ar' else '?lang=en'}")
            items.append(item)
        out[r["id"]] = sorted(items, key=lambda x: -x["level"])
    return {"synthetic": synthetic, "governorates": out}
