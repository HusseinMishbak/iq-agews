"""Public Iraqi Open Data Portal (NOGP) catalogue connector.

This connector indexes public metadata and resource descriptors only. It does not
assume that XLSX attachments are live feeds or that they are safe to feed into
alert rules without a separate schema/quality review.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API_BASE = "https://nogp.gov.iq/api/v1"
PORTAL_HOST = "nogp.gov.iq"
USER_AGENT = "IQ-AgEWS-National-Data-Gateway/0.1"

# Curated datasets relevant to climate, water, environment and public-health context.
# These are source categories, not declarations that their measurements are real-time.
FOCUS_DATASETS = {
    97: {
        "domain": "water_quality",
        "use": "بيانات تاريخية/مرجعية لنوعية المياه ومياه الشرب والمياه الجوفية (2024).",
        "alert_eligible": False,
    },
    101: {
        "domain": "air_quality",
        "use": "قاعدة بيانات الهواء لعام 2024؛ مرجع تاريخي يحتاج تعريف المحطات والمتغيرات والوحدات.",
        "alert_eligible": False,
    },
    103: {
        "domain": "meteorology",
        "use": "بيانات أحوال جوية منشورة؛ تُراجع فترات الرصد قبل استخدامها في المعايرة.",
        "alert_eligible": False,
    },
    100: {
        "domain": "industrial_environment",
        "use": "سياق للمصادر الصناعية ومحطات معالجة مياه الصرف الصحي.",
        "alert_eligible": False,
    },
    99: {
        "domain": "environmental_compliance",
        "use": "سياق للموافقات والتراخيص البيئية، وليس قياساً تشغيلياً.",
        "alert_eligible": False,
    },
    68: {
        "domain": "health_capacity",
        "use": "مرجع مكاني/إحصائي للمؤسسات الصحية؛ لا يحتوي بحد ذاته على بلاغات وبائية.",
        "alert_eligible": False,
    },
    121: {
        "domain": "health_demography",
        "use": "إحصاءات ولادات سياقية/ديموغرافية وليست بيانات ترصد وبائي لحظية.",
        "alert_eligible": False,
    },
    87: {
        "domain": "health_capacity",
        "use": "معلومات عن المؤسسات الصحية المشمولة بالضمان الصحي؛ لا تُعد تغذية وبائية.",
        "alert_eligible": False,
    },
}


class NOGPError(RuntimeError):
    pass


def _secure_portal_url(url: str | None) -> str | None:
    """Accept only NOGP URLs and normalize its documented HTTP links to HTTPS."""
    if not url:
        return None
    parsed = urllib.parse.urlsplit(str(url).strip())
    if parsed.hostname not in {PORTAL_HOST, "www." + PORTAL_HOST}:
        return None
    if parsed.scheme not in {"http", "https"}:
        return None
    return urllib.parse.urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, ""))


def _curl_json(path: str, params: dict | None = None, timeout: int = 25) -> dict:
    if not shutil.which("curl"):
        raise NOGPError("الأمر curl غير متاح؛ تعذّر الاتصال الآمن ببوابة NOGP.")
    url = API_BASE.rstrip("/") + "/" + path.lstrip("/")
    if params:
        url += "?" + urllib.parse.urlencode(params)
    marker = b"\n__IQAGEWS_META__"
    args = [
        "curl", "--fail", "--silent", "--show-error", "--location",
        "--max-time", str(timeout), "--proto", "=https",
        "--proto-redir", "=https",
        "--header", "Accept: application/json",
        "--header", f"User-Agent: {USER_AGENT}",
        "--write-out", "\n__IQAGEWS_META__%{http_code}\t%{content_type}",
        url,
    ]
    try:
        proc = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    except OSError as exc:
        raise NOGPError(f"تعذّر تشغيل curl: {exc}") from exc
    if proc.returncode:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise NOGPError(f"فشل طلب بوابة NOGP: {detail or proc.returncode}")
    body, sep, meta = proc.stdout.rpartition(marker)
    if not sep:
        raise NOGPError("استجابة NOGP لا تحتوي بيانات حالة HTTP.")
    try:
        code = int(meta.split(b"\t", 1)[0])
    except (ValueError, IndexError):
        raise NOGPError("تعذّر قراءة حالة HTTP من استجابة NOGP.")
    if code < 200 or code >= 300:
        raise NOGPError(f"أعادت بوابة NOGP حالة HTTP {code}.")
    try:
        payload = json.loads(body.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NOGPError("استجابة بوابة NOGP ليست JSON صالحاً.") from exc
    if not isinstance(payload, dict) or payload.get("success") is not True:
        error = (payload.get("error") or {}).get("message_ar") or (payload.get("error") or {}).get("message") or "استجابة غير ناجحة"
        raise NOGPError(f"رفضت بوابة NOGP الطلب: {error}")
    return payload


def _fetch_paginated(endpoint: str) -> tuple[list[dict], dict]:
    rows: list[dict] = []
    page = 1
    meta: dict = {}
    while page <= 20:
        result = _curl_json(endpoint, {"page": page, "page_size": 100, "lang": "both"})
        batch = result.get("data") or []
        if not isinstance(batch, list):
            raise NOGPError(f"صيغة قائمة {endpoint} غير متوقعة.")
        rows.extend(x for x in batch if isinstance(x, dict))
        meta = result.get("meta") or {}
        total_pages = int(meta.get("total_pages") or 1)
        if page >= total_pages or not batch:
            break
        page += 1
    return rows, meta


def _localized(value, lang="ar"):
    if isinstance(value, dict):
        return value.get(lang) or value.get("en") or ""
    return value or ""


def _normalize_dataset(item: dict, resource_payload: dict | None = None) -> dict:
    did = int(item.get("id") or 0)
    detail = FOCUS_DATASETS.get(did, {})
    org = item.get("organization") or {}
    category = item.get("category") or {}
    resources = []
    license_info = (resource_payload or {}).get("license") or item.get("license") or {}
    raw_resources = (resource_payload or {}).get("data") or item.get("resources") or []
    for resource in raw_resources:
        if not isinstance(resource, dict):
            continue
        resources.append({
            "id": resource.get("id"),
            "name": resource.get("name") or "",
            "format": resource.get("format") or resource.get("type") or "",
            "uploaded_at": resource.get("uploaded_at"),
            "has_license_document": bool(resource.get("has_license_document")),
            "download_url": _secure_portal_url(resource.get("download_url")),
            "resource_url": _secure_portal_url(resource.get("url")),
        })
    return {
        "id": did,
        "name_ar": _localized(item.get("name")),
        "name_en": _localized(item.get("name"), "en"),
        "description_ar": _localized(item.get("description")),
        "organization_id": org.get("id"),
        "organization_ar": _localized(org.get("name")),
        "organization_en": _localized(org.get("name"), "en"),
        "category_ar": _localized(category.get("name")),
        "updated_at": item.get("updated_at"),
        "resource_count": item.get("resource_count", len(resources)),
        "landing_page": _secure_portal_url(item.get("landing_page")),
        "resources_url": _secure_portal_url(item.get("resources_url")),
        "resources": resources,
        "license": {
            "name": license_info.get("name"),
            "url": _secure_portal_url(license_info.get("url")),
        },
        "domain": detail.get("domain", "other"),
        "recommended_use": detail.get("use", "بيانات عامة منشورة؛ يلزم فحص محتواها وملاءمتها قبل الاستخدام."),
        "eligible_for_alerts": bool(detail.get("alert_eligible", False)),
        "metadata_only": True,
    }


def _build_catalog() -> dict:
    datasets, ds_meta = _fetch_paginated("datasets")
    organizations, org_meta = _fetch_paginated("organizations")
    dataset_by_id = {int(x["id"]): x for x in datasets if x.get("id") is not None}

    focus = []
    for did in FOCUS_DATASETS:
        item = dataset_by_id.get(did)
        if not item:
            continue
        resource_payload = None
        resources_error = None
        try:
            resource_payload = _curl_json(f"datasets/{did}/resources")
        except NOGPError as exc:
            resources_error = str(exc)
        normalized = _normalize_dataset(item, resource_payload)
        normalized["resources_error"] = resources_error
        focus.append(normalized)

    # Keep only useful, non-sensitive public organization metadata in the dashboard.
    institution_names = (
        "وزارة البيئة", "وزارة النقل", "وزارة الصحة", "وزارة الموارد المائية",
        "وزارة الزراعة", "هيأة الاحصاء", "وزارة التخطيط",
    )
    relevant_orgs = []
    for org in organizations:
        name = _localized(org.get("name"))
        if any(term in name for term in institution_names):
            relevant_orgs.append({
                "id": org.get("id"),
                "name_ar": name,
                "name_en": _localized(org.get("name"), "en"),
                "dataset_count": org.get("dataset_count", 0),
                "datasets_url": _secure_portal_url(org.get("datasets_url")),
            })

    return {
        "success": True,
        "source": "بوابة البيانات الحكومية المفتوحة العراقية (NOGP)",
        "api_base": API_BASE,
        "last_synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset_total": int(ds_meta.get("total") or len(datasets)),
        "organization_total": int(org_meta.get("total") or len(organizations)),
        "public_catalog": True,
        "datasets": focus,
        "relevant_organizations": relevant_orgs,
        "catalog_scope_note": (
            "هذا فهرس للبيانات العامة المنشورة فقط. وجود مجموعة بيانات لا يعني أنها بث مباشر؛ "
            "تاريخ تحديث الفهرس أو الملف لا يساوي تاريخ القياس."
        ),
        "integration_note": (
            "لا تُغذّي الملفات المؤرشفة قواعد الإنذار تلقائياً. يلزم تنزيل المورد، وفحص مخططه ووحداته "
            "وتواريخه ومواقعه، ثم اعتماده من الجهة المختصة قبل تحويله إلى observations."
        ),
    }


def sync(cache_path: Path | None = None) -> tuple[dict, dict]:
    """Refresh the public catalogue; preserve a cache if the portal is unavailable."""
    cache_path = cache_path or (ROOT / "data" / "external" / "nogp_catalog.json")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        catalog = _build_catalog()
        cache_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        status = {
            "id": "nogp_open_data_catalog",
            "provider": "بوابة البيانات الحكومية المفتوحة العراقية (NOGP)",
            "purpose": "catalog",
            "type": "rest_json",
            "enabled": True,
            "state": "ناجح",
            "records": catalog["dataset_total"],
            "written": len(catalog["datasets"]),
            "note": f"تم تحديث الفهرس العام؛ {catalog['dataset_total']} مجموعة بيانات و{catalog['organization_total']} جهة مسجلة. لم تُدمج ملفات الأرشيف في قواعد الإنذار.",
            "when": catalog["last_synced_at"],
        }
        return catalog, status
    except Exception as exc:
        if cache_path.exists():
            try:
                catalog = json.loads(cache_path.read_text(encoding="utf-8"))
                catalog["stale"] = True
                catalog["refresh_error"] = str(exc)
                return catalog, {
                    "id": "nogp_open_data_catalog",
                    "provider": "بوابة البيانات الحكومية المفتوحة العراقية (NOGP)",
                    "purpose": "catalog",
                    "type": "rest_json",
                    "enabled": True,
                    "state": "نسخة مخزنة",
                    "records": catalog.get("dataset_total", 0),
                    "written": len(catalog.get("datasets", [])),
                    "error": str(exc),
                    "note": "تعذّر تحديث البوابة؛ عُرضت آخر نسخة محفوظة.",
                    "when": catalog.get("last_synced_at"),
                }
            except (OSError, json.JSONDecodeError):
                pass
        return {}, {
            "id": "nogp_open_data_catalog",
            "provider": "بوابة البيانات الحكومية المفتوحة العراقية (NOGP)",
            "purpose": "catalog",
            "type": "rest_json",
            "enabled": True,
            "state": "فشل",
            "records": 0,
            "written": 0,
            "error": str(exc),
            "note": "لم تتوفر نسخة محفوظة من الفهرس.",
            "when": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }


def load_cached(cache_path: Path | None = None) -> tuple[dict, dict]:
    cache_path = cache_path or (ROOT / "data" / "external" / "nogp_catalog.json")
    try:
        catalog = json.loads(cache_path.read_text(encoding="utf-8"))
        catalog["stale"] = True
        return catalog, {
            "id": "nogp_open_data_catalog",
            "provider": "بوابة البيانات الحكومية المفتوحة العراقية (NOGP)",
            "purpose": "catalog",
            "type": "rest_json",
            "enabled": True,
            "state": "نسخة مخزنة",
            "records": catalog.get("dataset_total", 0),
            "written": len(catalog.get("datasets", [])),
            "note": "وضع عدم الاتصال: آخر نسخة محفوظة من فهرس البيانات الحكومية.",
            "when": catalog.get("last_synced_at"),
        }
    except (OSError, json.JSONDecodeError):
        return {}, {
            "id": "nogp_open_data_catalog",
            "provider": "بوابة البيانات الحكومية المفتوحة العراقية (NOGP)",
            "purpose": "catalog",
            "type": "rest_json",
            "enabled": True,
            "state": "غير متاح",
            "records": 0,
            "written": 0,
            "note": "لا توجد نسخة محفوظة من فهرس NOGP بعد.",
        }
