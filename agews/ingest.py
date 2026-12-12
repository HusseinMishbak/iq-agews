"""Validate and stage station-level observations without feeding alert rules automatically.

The station feed is the canonical institutional contract. Promotion to the existing
governorate-level alert engine requires a separately reviewed aggregation and mapping.
"""
from __future__ import annotations

import csv
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

from agews import csvsafe

ROOT = Path(__file__).resolve().parent.parent
IRAQ_TIMEZONE = ZoneInfo("Asia/Baghdad")
REQUIRED = (
    "observed_at", "source_org", "source_system", "station_id",
    "governorate_id", "variable", "value", "unit", "quality_flag",
    "license", "source_record_id",
)
QUALITY_FLAGS = {"GOOD", "SUSPECT", "BAD", "MISSING"}


class IngestError(ValueError):
    """Raised when a source file cannot be interpreted safely."""


def parse_timestamp(value: str) -> datetime:
    raw = (value or "").strip()
    if not raw:
        raise ValueError("وقت الرصد مفقود")
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError("وقت الرصد يجب أن يكون ISO-8601") from exc
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("يجب أن يتضمن الوقت منطقة زمنية (مثل +03:00 أو Z)")
    return dt.astimezone(timezone.utc)


def load_config(
    variables_path: Path | None = None,
    governorates_path: Path | None = None,
) -> tuple[dict, set[str]]:
    variables_path = variables_path or ROOT / "config" / "data_variables.json"
    governorates_path = governorates_path or ROOT / "config" / "governorates.json"
    variables = json.loads(variables_path.read_text(encoding="utf-8"))
    govs = json.loads(governorates_path.read_text(encoding="utf-8"))
    return variables["variables"], {g["id"] for g in govs["governorates"]}


def validate_rows(
    rows: Iterable[dict],
    variables: dict,
    governorate_ids: set[str],
    now: datetime | None = None,
    stations: Iterable[dict] | None = None,
) -> tuple[list[dict], list[dict]]:
    """Return normalized records and rejected rows with human-readable reasons."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    now = now.astimezone(timezone.utc)
    accepted: list[dict] = []
    rejected: list[dict] = []
    seen: set[tuple[str, str, str, str]] = set()
    station_index = None
    if stations is not None:
        station_index = {
            (str(x.get("source_system") or "").strip(), str(x.get("station_id") or "").strip()): x
            for x in stations
        }

    for line_no, row in enumerate(rows, start=2):
        reasons: list[str] = []
        source_row = dict(row)
        missing = [field for field in REQUIRED if not str(row.get(field) or "").strip()]
        flag = str(row.get("quality_flag") or "").strip().upper()
        if missing:
            # Empty numeric values are permitted only when explicitly flagged MISSING.
            if not (missing == ["value"] and flag == "MISSING"):
                reasons.append("حقول إلزامية مفقودة: " + ", ".join(missing))

        gov = str(row.get("governorate_id") or "").strip()
        if gov and gov not in governorate_ids:
            reasons.append("معرّف محافظة غير معروف")

        variable_code = str(row.get("variable") or "").strip()
        if station_index is not None:
            station_key = (
                str(row.get("source_system") or "").strip(),
                str(row.get("station_id") or "").strip(),
            )
            station = station_index.get(station_key)
            station_for_row = station
            if station is None:
                reasons.append("المحطة غير موجودة في سجل المحطات المعتمد لهذا النظام المصدر")
            else:
                if station.get("source_org") != str(row.get("source_org") or "").strip():
                    reasons.append("الجهة المالكة الواردة لا تطابق سجل المحطة")
                if station.get("governorate_id") != gov:
                    reasons.append("المحافظة الواردة لا تطابق سجل المحطة")
                if station.get("status") != "ACTIVE":
                    reasons.append("المحطة ليست في حالة ACTIVE")
                allowed_variables = set((station.get("variables") or "").split(";"))
                if variable_code and variable_code not in allowed_variables:
                    reasons.append("المتغير غير مسجل ضمن متغيرات هذه المحطة")
        spec = variables.get(variable_code)
        if variable_code and not spec:
            reasons.append("رمز متغير غير موجود في القاموس الوطني")

        if flag not in QUALITY_FLAGS:
            reasons.append("quality_flag يجب أن يكون GOOD أو SUSPECT أو BAD أو MISSING")

        observed = None
        try:
            observed = parse_timestamp(str(row.get("observed_at") or ""))
            if observed > now + timedelta(minutes=5):
                reasons.append("وقت الرصد يقع في المستقبل")
        except ValueError as exc:
            reasons.append(str(exc))

        if station_index is not None and station_for_row is not None and observed is not None:
            try:
                active_from = datetime.fromisoformat(station_for_row["active_from"]).date() if station_for_row.get("active_from") else None
                active_to = datetime.fromisoformat(station_for_row["active_to"]).date() if station_for_row.get("active_to") else None
                # Station inventory dates are Iraqi local dates, whereas observations
                # are normalized to UTC. Compare in Asia/Baghdad to avoid rejecting
                # valid readings around midnight UTC.
                observed_local_date = observed.astimezone(IRAQ_TIMEZONE).date()
                if active_from and observed_local_date < active_from:
                    reasons.append("وقت الرصد يسبق تاريخ بدء تشغيل المحطة (بتوقيت العراق)")
                if active_to and observed_local_date > active_to:
                    reasons.append("وقت الرصد يتجاوز تاريخ إيقاف المحطة (بتوقيت العراق)")
            except ValueError:
                reasons.append("تواريخ نشاط المحطة في السجل غير صالحة")

        received_raw = str(row.get("received_at") or "").strip()
        if received_raw:
            try:
                received = parse_timestamp(received_raw)
                if received > now + timedelta(minutes=5):
                    reasons.append("وقت الاستلام يقع في المستقبل")
                if observed and observed > received + timedelta(minutes=5):
                    reasons.append("وقت الرصد لاحق لوقت الاستلام")
            except ValueError as exc:
                reasons.append("وقت الاستلام غير صالح: " + str(exc))
        else:
            received = now

        unit = str(row.get("unit") or "").strip()
        if spec and unit and unit not in spec.get("units", []):
            reasons.append("الوحدة لا تطابق قاموس المتغير: " + ", ".join(spec.get("units", [])))

        value = None
        raw_value = str(row.get("value") or "").strip()
        if raw_value:
            try:
                value = float(raw_value.replace(",", "."))
                if not math.isfinite(value):
                    raise ValueError
            except ValueError:
                reasons.append("القيمة ليست رقماً محدوداً صالحاً")
            else:
                if spec and (value < spec.get("min", -math.inf) or value > spec.get("max", math.inf)):
                    reasons.append("القيمة خارج المجال التقريبي المسموح به في قاموس المتغير")
        elif flag != "MISSING":
            reasons.append("القيمة مفقودة دون quality_flag=MISSING")

        if reasons:
            rejected.append({"line": line_no, "row": source_row, "reasons": reasons})
            continue

        key = (
            str(row["source_system"]).strip(),
            str(row["station_id"]).strip(),
            str(row["source_record_id"]).strip(),
            variable_code,
            observed.isoformat() if observed else "",
        )
        if key in seen:
            rejected.append({
                "line": line_no,
                "row": source_row,
                "reasons": ["سجل مكرر وفق المصدر ومعرف السجل والمتغير ووقت الرصد"],
            })
            continue
        seen.add(key)

        accepted.append({
            "observed_at": observed.isoformat().replace("+00:00", "Z"),
            "received_at": received.isoformat().replace("+00:00", "Z"),
            "source_org": str(row["source_org"]).strip(),
            "source_system": str(row["source_system"]).strip(),
            "station_id": str(row["station_id"]).strip(),
            "governorate_id": gov,
            "district": str(row.get("district") or "").strip(),
            "variable": variable_code,
            "value": value,
            "unit": unit,
            "quality_flag": flag,
            "license": str(row["license"]).strip(),
            "source_record_id": str(row["source_record_id"]).strip(),
            "eligible_for_indicator_review": flag == "GOOD" and value is not None,
            "engine_indicator": spec.get("engine_indicator") if spec else None,
        })

    return accepted, rejected


def validate_file(
    input_path: Path,
    variables_path: Path | None = None,
    governorates_path: Path | None = None,
    now: datetime | None = None,
    station_registry_path: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    input_path = Path(input_path)
    if not input_path.is_file():
        raise IngestError("ملف الإدخال غير موجود: " + str(input_path))
    variables, gov_ids = load_config(variables_path, governorates_path)
    approved_stations = None
    if station_registry_path is not None:
        approved_stations, station_issues = validate_station_registry_file(
            station_registry_path, variables_path, governorates_path
        )
        if station_issues:
            raise IngestError("سجل المحطات يحتوي سجلات غير صالحة؛ أصلحها قبل التحقق من القراءات")
    try:
        with input_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames or []
            absent = [field for field in REQUIRED if field not in headers]
            if absent:
                raise IngestError("أعمدة العقد الوطني ناقصة: " + ", ".join(absent))
            return validate_rows(reader, variables, gov_ids, now=now, stations=approved_stations)
    except UnicodeDecodeError as exc:
        raise IngestError("يجب حفظ الملف بصيغة CSV UTF-8") from exc


def stage_result(input_path: Path, accepted: list[dict], rejected: list[dict], output_dir: Path | None = None) -> dict:
    """Write quarantined staging outputs; never writes into inputs/observations.csv."""
    output_dir = output_dir or ROOT / "data" / "staging"
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(input_path).stem)[:64] or "source"
    fields = [
        "observed_at", "received_at", "source_org", "source_system", "station_id",
        "governorate_id", "district", "variable", "value", "unit", "quality_flag",
        "license", "source_record_id", "eligible_for_indicator_review", "engine_indicator",
    ]
    accepted_path = output_dir / (stem + "_accepted.csv")
    rejected_path = output_dir / (stem + "_rejected.json")
    with accepted_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(csvsafe.row(r) for r in accepted)
    rejected_path.write_text(json.dumps(rejected, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "input_file": Path(input_path).name,
        "accepted": len(accepted),
        "rejected": len(rejected),
        "eligible_for_indicator_review": sum(x["eligible_for_indicator_review"] for x in accepted),
        "staged_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "alert_engine_updated": False,
        "note_ar": "تم حفظ السجلات في منطقة عزل/تجهيز فقط؛ لم تدخل محرك الإنذار ولم تُعتمد كمؤشرات تشغيلية.",
        "accepted_file": accepted_path.name,
        "rejected_file": rejected_path.name,
    }
    summary_path = output_dir / (stem + "_summary.json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


STATION_REGISTRY_REQUIRED = (
    "station_id", "source_org", "source_system", "station_name",
    "governorate_id", "latitude", "longitude", "variables", "status", "license",
)
STATION_STATUSES = {"ACTIVE", "INACTIVE", "MAINTENANCE"}


def validate_station_registry_rows(
    rows: Iterable[dict],
    variable_codes: set[str],
    governorate_ids: set[str],
) -> tuple[list[dict], list[dict]]:
    """Validate a station inventory independently of time-series observations."""
    accepted: list[dict] = []
    rejected: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for line_no, row in enumerate(rows, start=2):
        reasons: list[str] = []
        source_row = dict(row)
        missing = [field for field in STATION_REGISTRY_REQUIRED if not str(row.get(field) or "").strip()]
        if missing:
            reasons.append("حقول تعريف المحطة مفقودة: " + ", ".join(missing))

        station_id = str(row.get("station_id") or "").strip()
        source_system = str(row.get("source_system") or "").strip()
        gov = str(row.get("governorate_id") or "").strip()
        if gov and gov not in governorate_ids:
            reasons.append("معرّف محافظة غير معروف")

        coordinates = {}
        for field in ("latitude", "longitude"):
            raw = str(row.get(field) or "").strip()
            try:
                value = float(raw)
                if not math.isfinite(value):
                    raise ValueError
                low, high = (26.0, 40.0) if field == "latitude" else (37.0, 51.0)
                if not low <= value <= high:
                    reasons.append(field + " خارج النطاق الجغرافي التقريبي للعراق")
                coordinates[field] = value
            except ValueError:
                reasons.append(field + " يجب أن تكون قيمة رقمية صالحة")

        variables = [x.strip() for x in re.split(r"[;,]", str(row.get("variables") or "")) if x.strip()]
        unknown = [x for x in variables if x not in variable_codes]
        if unknown:
            reasons.append("متغيرات غير موجودة في القاموس الوطني: " + ", ".join(unknown))
        if not variables and "variables" not in missing:
            reasons.append("يجب تحديد متغير واحد على الأقل للمحطة")

        status = str(row.get("status") or "").strip().upper()
        if status and status not in STATION_STATUSES:
            reasons.append("حالة المحطة يجب أن تكون ACTIVE أو INACTIVE أو MAINTENANCE")

        elevation = None
        raw_elevation = str(row.get("elevation_m") or "").strip()
        if raw_elevation:
            try:
                elevation = float(raw_elevation)
                if not math.isfinite(elevation) or not -500 <= elevation <= 5000:
                    raise ValueError
            except ValueError:
                reasons.append("elevation_m خارج المجال المقبول")

        active_from = str(row.get("active_from") or "").strip()
        active_to = str(row.get("active_to") or "").strip()
        try:
            start_date = datetime.fromisoformat(active_from).date() if active_from else None
        except ValueError:
            start_date = None
            reasons.append("active_from يجب أن يكون YYYY-MM-DD")
        try:
            end_date = datetime.fromisoformat(active_to).date() if active_to else None
        except ValueError:
            end_date = None
            reasons.append("active_to يجب أن يكون YYYY-MM-DD")
        if start_date and end_date and end_date < start_date:
            reasons.append("active_to يسبق active_from")

        duplicate_key = (source_system, station_id)
        if station_id and source_system and duplicate_key in seen:
            reasons.append("معرّف المحطة مكرر داخل النظام المصدر")
        if reasons:
            rejected.append({"line": line_no, "row": source_row, "reasons": reasons})
            continue
        seen.add(duplicate_key)
        accepted.append({
            "station_id": station_id,
            "source_org": str(row["source_org"]).strip(),
            "source_system": source_system,
            "station_name": str(row["station_name"]).strip(),
            "governorate_id": gov,
            "district": str(row.get("district") or "").strip(),
            "latitude": coordinates["latitude"],
            "longitude": coordinates["longitude"],
            "elevation_m": elevation,
            "variables": ";".join(variables),
            "status": status,
            "license": str(row["license"]).strip(),
            "active_from": active_from,
            "active_to": active_to,
        })
    return accepted, rejected


def validate_station_registry_file(
    input_path: Path,
    variables_path: Path | None = None,
    governorates_path: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    input_path = Path(input_path)
    if not input_path.is_file():
        raise IngestError("ملف سجل المحطات غير موجود: " + str(input_path))
    variables, gov_ids = load_config(variables_path, governorates_path)
    try:
        with input_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames or []
            absent = [field for field in STATION_REGISTRY_REQUIRED if field not in headers]
            if absent:
                raise IngestError("أعمدة سجل المحطات ناقصة: " + ", ".join(absent))
            return validate_station_registry_rows(reader, set(variables), gov_ids)
    except UnicodeDecodeError as exc:
        raise IngestError("يجب حفظ سجل المحطات بصيغة CSV UTF-8") from exc


def stage_station_registry_result(
    input_path: Path,
    accepted: list[dict],
    rejected: list[dict],
    output_dir: Path | None = None,
) -> dict:
    """Stage an inventory snapshot; no observations or alerts are generated."""
    output_dir = output_dir or ROOT / "data" / "staging"
    output_dir.mkdir(parents=True, exist_ok=True)
    fields = [
        "station_id", "source_org", "source_system", "station_name",
        "governorate_id", "district", "latitude", "longitude", "elevation_m",
        "variables", "status", "license", "active_from", "active_to",
    ]
    accepted_path = output_dir / "station_registry_accepted.csv"
    rejected_path = output_dir / "station_registry_rejected.json"
    with accepted_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(csvsafe.row(r) for r in accepted)
    rejected_path.write_text(json.dumps(rejected, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "accepted": len(accepted),
        "rejected": len(rejected),
        "staged_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "alert_engine_updated": False,
        "observations_created": False,
        "note_ar": "سجل المحطات في منطقة تجهيز فقط؛ لم تُنشأ قياسات ولم يُحدّث محرك الإنذار.",
    }
    (output_dir / "station_registry_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary
