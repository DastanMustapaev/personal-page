import asyncio
import copy
import html
import json
import os
import re
import sys

import requests
from dotenv import load_dotenv
from flask import Flask, redirect, render_template, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Load local .env file for development.
# Never commit .env or hardcode credentials in source files.
load_dotenv(os.path.join(BASE_DIR, ".env"))

DATA_FILE = os.path.join(BASE_DIR, "cms_data.json")
INDEX_FILE = os.path.join(BASE_DIR, "index.html")
IMAGES_DIR = os.path.join(BASE_DIR, "images")
TEAM_IMAGES_DIR = os.path.realpath(os.path.join(IMAGES_DIR, "team"))

AI_MODEL = "gemini-3.8-flash"
OFFLINE_MODE = "--offline" in sys.argv
SUPABASE_TABLE = "cms_state"
SUPABASE_ROW_ID = "mercymed"
SUPABASE_TIMEOUT = 10

app = Flask(__name__, template_folder=BASE_DIR)

# Temporary in-memory state for Preview -> Approve & Save / Cancel.
# Pending changes are NEVER written to cms_data.json until Approve & Save.
PENDING_DRAFT = None
PENDING_SUMMARY = ""
LAST_MESSAGE = ""
LAST_MESSAGE_TYPE = "info"


# ---------------------------------------------------------------------------
# 1. Default MercyMed data (copied from index.html)
# ---------------------------------------------------------------------------

def default_opening_hours():
    return {
        "title": "Doctor availability",
        "notice": "Monday–Thursday, 09:00–17:00. Friday, 08:30–17:00. Closed weekends.",
        "strip_note": "See weekly doctor schedule below",
        "rows": [
            {"id": "mon-thu", "label": "Monday–Thursday", "hours": "09:00–17:00"},
            {"id": "fri", "label": "Friday", "hours": "08:30–17:00"},
            {"id": "sat-sun", "label": "Saturday–Sunday", "hours": "Closed"},
        ],
    }


def default_team_cards():
    return [
        {
            "id": "mahabat",
            "name": "Mahabat Alieva",
            "role": "Nurse / Director / Doula",
            "bio": "Kyrgyz nurse, clinic director and doula. Helped start MercyMed’s mobile-clinic work with Jonathan over 10 years ago.",
            "languages": "Languages: Kyrgyz · Russian",
            "extra_languages": "",
            "image": "images/team/mahabat-alieva.jpg",
        },
        {
            "id": "jonathan",
            "name": "Jonathan Williams",
            "role": "Chief Doctor / Pediatrics",
            "bio": "Care for children and their families.",
            "languages": "Languages: Russian · English",
            "extra_languages": "",
            "image": "images/team/jonathan-williams.jpg",
        },
        {
            "id": "irina",
            "name": "Irina Pak",
            "role": "Pediatrics / Family Medicine",
            "bio": "Whole-family care across every stage.",
            "languages": "Languages: Kyrgyz · Russian",
            "extra_languages": "",
            "image": "images/team/irina-pak.jpg",
        },
        {
            "id": "nasyikat",
            "name": "Nasyikat Dononbaeva",
            "role": "Internal Medicine / Pulmonology",
            "bio": "Thoughtful care for lasting health.",
            "languages": "Languages: Kyrgyz · Russian",
            "extra_languages": "",
            "image": "images/team/nasyikat-dononbaeva.jpg",
        },
        {
            "id": "nabat",
            "name": "Nabat Gasimova",
            "role": "Pediatric / Intensivist",
            "bio": "Calm, attentive pediatric expertise.",
            "languages": "Languages: Kyrgyz · Russian",
            "extra_languages": "",
            "image": "images/team/nabat-gasimova.jpg",
        },
        {
            "id": "nancy",
            "name": "Nancy Yau",
            "role": "Pediatrics",
            "bio": "Helping young patients feel at ease.",
            "languages": "Languages: English",
            "extra_languages": "Also speaks Chinese",
            "image": "images/team/nancy-yau.jpg",
        },
        {
            "id": "lukas",
            "name": "Lukas Meyer-Landholt",
            "role": "Pediatrics / Oncology",
            "bio": "International experience, close to home.",
            "languages": "Languages: Russian · English",
            "extra_languages": "Also speaks German · French",
            "image": "images/team/lukas-meyer-landholt.jpg",
        },
        {
            "id": "madison",
            "name": "Madison Smith",
            "role": "Physical Therapist",
            "bio": "Supporting movement and recovery.",
            "languages": "Languages: English",
            "extra_languages": "",
            "image": "images/team/madison-smith.jpg",
        },
        {
            "id": "simbat",
            "name": "Simbat Sadyrbaeva",
            "role": "Gynecology",
            "bio": "Respectful care for women's health.",
            "languages": "Languages: Kyrgyz · Russian",
            "extra_languages": "",
            "image": "images/team/simbat-sadyrbaeva.jpg",
        },
        {
            "id": "nargiza",
            "name": "Nargiza Islamova",
            "role": "Ultrasound",
            "bio": "Clear imaging for confident next steps.",
            "languages": "Languages: Kyrgyz · Russian",
            "extra_languages": "",
            "image": "",
        },
    ]


def default_services():
    return {
        "items": [
            {
                "id": "daily-consultations",
                "title": "Daily consultations",
                "description": "Adult and pediatric consultations in one centre.",
                "routing_note": "Choose a specialist to preselect them in your appointment request.",
            },
            {
                "id": "preventive-checkups",
                "title": "Preventive check-ups",
                "description": "Growth and development, vision screening, EKG, anemia and diabetes screening, and laboratory tests.",
                "routing_note": "For growth and development checks, start with a pediatric consultation; for adult check-ups, choose family medicine or internal medicine. The team will advise which tests are right for you.",
            },
            {
                "id": "additional-services",
                "title": "Additional services",
                "description": "Ultrasound, EKG, vision testing, audiometry and birth preparation courses by a certified doula.",
                "routing_note": "Additional services are not booked directly. First request a doctor consultation; the doctor will advise you and help arrange the appropriate service.",
            },
        ],
        "language_note_title": "Care in your language",
        "language_note_text": "Consultations and medical reports are available in Kyrgyz, Russian, English, Chinese, German and French.",
    }


def default_faq():
    return [
        {
            "id": "faq-1",
            "question": "Do I need to see a doctor before an ultrasound or laboratory test?",
            "answer": "Yes. Ultrasound and other additional services are not booked directly. First request a doctor consultation; the doctor can advise you and help arrange the appropriate service. The team can also advise which laboratory tests are right for you.",
        },
        {
            "id": "faq-2",
            "question": "Can I receive treatment or medication at MercyMed?",
            "answer": "MercyMed provides doctor consultations and treatment. The available information does not specify whether medication is dispensed at the clinic, so contact the team to ask about your needs.",
        },
        {
            "id": "faq-3",
            "question": "Which languages do the doctors speak?",
            "answer": "Consultations and medical reports are available in Kyrgyz, Russian, English, Chinese, German and French.",
        },
        {
            "id": "faq-4",
            "question": "Do you provide consultations for both children and adults?",
            "answer": "Yes. MercyMed provides pediatric and adult consultations at one centre.",
        },
        {
            "id": "faq-5",
            "question": "How do I request an appointment?",
            "answer": "Complete the appointment request form on this website. WhatsApp will open with your prepared request. Sending a request does not confirm an appointment.",
        },
        {
            "id": "faq-6",
            "question": "Do you provide medical certificates and documents?",
            "answer": "MercyMed lists medical documents and certificates for schools, flights, travel, employment and insurance. Contact the clinic to ask about the document you need.",
        },
        {
            "id": "faq-7",
            "question": "How can I contact the clinic?",
            "answer": "Call or WhatsApp MercyMed at +996 770 231 813, or email medicalcenter@mercymed.kg.",
        },
    ]


def default_contact():
    return {
        "clinic_name": "MercyMed medical centre",
        "address": "Tunguch microdistrict, near Ayu Grand, Bishkek.",
        "phone": "+996 770 231 813",
        "whatsapp_url": "https://wa.me/996770231813",
        "email": "medicalcenter@mercymed.kg",
        "instagram_handle": "@mercymed.kg",
        "instagram_url": "https://www.instagram.com/mercymed.kg/",
        "odoctor_url": "https://odoctor.kg/clinics/bishkek/mercymed",
        "maps_url": "https://maps.app.goo.gl/g4cA853LitdBhtzN9",
        "twogis_url": "https://2gis.kg/bishkek/firm/70000001080819179",
    }


def default_data():
    """Return the complete default MercyMed CMS data covering all 5 sections."""
    return {
        "opening_hours": default_opening_hours(),
        "team_cards": default_team_cards(),
        "services": default_services(),
        "faq": default_faq(),
        "contact_address": default_contact(),
    }


# ---------------------------------------------------------------------------
# 2. Storage layer: Supabase REST API (online) + local JSON backup (offline)
# ---------------------------------------------------------------------------

def get_supabase_config():
    """Read SUPABASE_URL and SUPABASE_KEY from environment variables."""
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_KEY", "").strip()
    return url, key


def is_supabase_online():
    """Return True when --offline is not set and Supabase credentials exist."""
    if OFFLINE_MODE:
        return False
    url, key = get_supabase_config()
    return bool(url and key)


def supabase_headers(key, include_upsert_prefer=False):
    """Build headers for the Supabase REST API using apikey only (not Bearer JWT)."""
    headers = {
        "apikey": key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if include_upsert_prefer:
        headers["Prefer"] = "resolution=merge-duplicates,return=representation"
    return headers


def sanitize_error_text(text, secret):
    """Make sure the Supabase secret key never appears in error messages or logs."""
    cleaned = str(text or "")
    if secret:
        cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def supabase_fetch_state():
    """Fetch the mercymed row from public.cms_state.

    Returns (row_data, found, error_message).
    """
    url, key = get_supabase_config()
    if not url or not key:
        return None, False, "Supabase credentials (SUPABASE_URL / SUPABASE_KEY) are not configured."

    endpoint = f"{url}/rest/v1/{SUPABASE_TABLE}?id=eq.{SUPABASE_ROW_ID}&select=data"
    try:
        response = requests.get(
            endpoint,
            headers=supabase_headers(key),
            timeout=SUPABASE_TIMEOUT,
        )
    except requests.RequestException as error:
        return None, False, f"Network error while reading Supabase: {sanitize_error_text(error, key)}"

    if response.status_code >= 400:
        return (
            None,
            False,
            f"Supabase read failed with HTTP {response.status_code}. Check table access and SUPABASE_KEY.",
        )

    try:
        rows = response.json()
    except ValueError:
        return None, False, "Supabase returned invalid JSON when loading CMS data."

    if not isinstance(rows, list):
        return None, False, "Supabase returned an unexpected response format."

    if len(rows) == 0:
        return None, False, None

    row_data = rows[0].get("data") if isinstance(rows[0], dict) else None
    if not isinstance(row_data, dict):
        return None, True, "Supabase row 'mercymed' exists, but its 'data' column is not a JSON object."

    return row_data, True, None


def supabase_upsert_state(data):
    """Create or update the mercymed row in public.cms_state.

    Returns (success, error_message).
    """
    url, key = get_supabase_config()
    if not url or not key:
        return False, "Supabase credentials (SUPABASE_URL / SUPABASE_KEY) are not configured."

    endpoint = f"{url}/rest/v1/{SUPABASE_TABLE}?on_conflict=id"
    payload = {"id": SUPABASE_ROW_ID, "data": data}
    try:
        response = requests.post(
            endpoint,
            headers=supabase_headers(key, include_upsert_prefer=True),
            json=payload,
            timeout=SUPABASE_TIMEOUT,
        )
    except requests.RequestException as error:
        return False, f"Network error while saving to Supabase: {sanitize_error_text(error, key)}"

    if response.status_code >= 400:
        return (
            False,
            f"Supabase save failed with HTTP {response.status_code}. Cloud data was NOT updated.",
        )

    try:
        response.json()
    except ValueError:
        return False, "Supabase returned invalid JSON after save. Please verify the cloud row."

    return True, None


def read_local_json():
    """Read cms_data.json from disk without modifying it.

    Returns (raw_data, exists, error_message).
    """
    if not os.path.exists(DATA_FILE):
        return None, False, None
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as file:
            return json.load(file), True, None
    except (OSError, json.JSONDecodeError) as error:
        return None, True, f"Could not read local cms_data.json: {error}"


def save_data(data):
    """Save the complete approved CMS JSON state to the local cms_data.json backup."""
    with open(DATA_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def read_validated_local_state():
    """Read local data and validate it without changing the source file."""
    raw_local, exists, error = read_local_json()
    if error:
        return None, exists, error

    if not exists:
        raw_local = default_data()

    validated, validation_error = validate_full_state(raw_local)
    if validation_error:
        return None, exists, f"Local cms_data.json is invalid: {validation_error}"
    return validated, exists, None


def load_local_data_for_display():
    """Load local data for display, keeping invalid source files untouched."""
    data, _, error = read_validated_local_state()
    if error:
        fallback, fallback_error = validate_full_state(default_data())
        if fallback_error:
            raise RuntimeError(f"Built-in CMS defaults are invalid: {fallback_error}")
        return fallback, error
    return data, None


def load_saved_data_with_status():
    """Load approved CMS data from Supabase (online) or cms_data.json (offline).

    Returns (data, error_message).
    """
    if not is_supabase_online():
        return load_local_data_for_display()

    # ONLINE MODE: Supabase row id='mercymed' is the source of truth if it exists.
    cloud_data, found, error = supabase_fetch_state()
    if error:
        fallback, local_error = load_local_data_for_display()
        if local_error:
            error = f"{error} Local backup issue: {local_error}"
        return fallback, error

    if found:
        validated_cloud, validation_error = validate_full_state(cloud_data)
        if validation_error:
            fallback, local_error = load_local_data_for_display()
            error = f"Supabase row 'mercymed' is invalid: {validation_error}"
            if local_error:
                error = f"{error} Local backup issue: {local_error}"
            return fallback, error
        _, _, local_error = read_validated_local_state()
        if local_error:
            return validated_cloud, f"Loaded from Supabase, but the invalid local backup was not overwritten: {local_error}"
        try:
            save_data(validated_cloud)
        except OSError as save_error:
            return validated_cloud, f"Loaded from Supabase, but the local backup could not be updated: {save_error}"
        return validated_cloud, None

    # First-time setup: no cloud row exists yet.
    # Validate local cms_data.json before creating the first row in Supabase.
    initial_data, local_error = load_local_data_for_display()
    if local_error:
        return initial_data, f"Cannot migrate local data to Supabase: {local_error}"

    saved_ok, save_error = supabase_upsert_state(initial_data)
    if not saved_ok:
        return initial_data, f"Could not create initial Supabase row: {save_error}"

    try:
        save_data(initial_data)
    except OSError as save_error:
        return initial_data, f"Created the Supabase row, but the local backup could not be updated: {save_error}"
    return initial_data, None


def load_saved_data():
    """Return approved CMS data (convenience wrapper around load_saved_data_with_status)."""
    data, _ = load_saved_data_with_status()
    return data


# ---------------------------------------------------------------------------
# 3. Draft and message helpers
# ---------------------------------------------------------------------------

def set_message(text, message_type="info"):
    global LAST_MESSAGE, LAST_MESSAGE_TYPE
    LAST_MESSAGE = text
    LAST_MESSAGE_TYPE = message_type


def set_pending_draft(new_data, summary):
    global PENDING_DRAFT, PENDING_SUMMARY
    PENDING_DRAFT = new_data
    PENDING_SUMMARY = summary


def clear_pending_draft():
    global PENDING_DRAFT, PENDING_SUMMARY
    PENDING_DRAFT = None
    PENDING_SUMMARY = ""


def working_data():
    """Return the pending draft if one is active; otherwise return saved data."""
    if PENDING_DRAFT is not None:
        return copy.deepcopy(PENDING_DRAFT)
    return copy.deepcopy(load_saved_data())


def make_unique_id(label, existing_ids, fallback="item"):
    """Build a simple lowercase unique ID from a name or title."""
    label = localized_text(label) if isinstance(label, dict) else label
    base_id = re.sub(r"[^a-z0-9]+", "-", (label or "").lower()).strip("-")[:40]
    if not base_id:
        base_id = fallback
    candidate = base_id
    counter = 2
    while candidate in existing_ids:
        candidate = f"{base_id}-{counter}"
        counter += 1
    return candidate


LANGUAGES = ("EN", "RU", "KG")


def localized_text(value):
    """Return the English value from a localized field or a legacy plain string."""
    if isinstance(value, dict):
        return str(value.get("EN") or "").strip()
    return str(value or "").strip()


def localized_values(value):
    """Normalize legacy strings and localized maps to the three supported languages."""
    if isinstance(value, dict):
        values = {language: str(value.get(language) or "").strip() for language in LANGUAGES}
        if value.get("__legacy_translation"):
            values["__legacy_translation"] = True
        return values
    text = str(value or "").strip()
    return {**{language: text for language in LANGUAGES}, "__legacy_translation": True}


def localized_form_value(field_name):
    """Read the three language-specific values submitted by a CMS form."""
    return {
        language: request.form.get(f"{field_name}_{language.lower()}", "")
        for language in LANGUAGES
    }


def validate_localized(value, field_name, max_length):
    values = localized_values(value)
    if any(not values[language] for language in LANGUAGES):
        return None, f"{field_name} is required in English, Russian, and Kyrgyz."
    if any(len(values[language]) > max_length for language in LANGUAGES):
        return None, f"{field_name} is too long."
    return values, None


def localized_html(value, fallback_keys=None, fallback_values=None):
    values = localized_values(value)
    parts = []
    for language in LANGUAGES:
        fallback_key = (fallback_keys or {}).get(language) if values.get("__legacy_translation") else None
        translation_attr = f' data-i18n="{esc(fallback_key)}"' if fallback_key else ""
        text = (fallback_values or {}).get(language, values[language]) if values.get("__legacy_translation") else values[language]
        parts.append(
            f'<span data-cms-language="{language}"{translation_attr}'
            f'{" hidden" if language != "EN" else ""}>{esc(text)}</span>'
        )
    return "".join(parts)


def translated_legacy_hours(text, language):
    replacements = {
        "RU": {
            "Monday–Thursday": "Понедельник–четверг",
            "Monday-Thursday": "Понедельник–четверг",
            "Friday": "Пятница",
            "Closed weekends": "В выходные закрыто",
            "Closed weekend": "В выходные закрыто",
        },
        "KG": {
            "Monday–Thursday": "Дүйшөмбү–бейшемби",
            "Monday-Thursday": "Дүйшөмбү–бейшемби",
            "Friday": "Жума",
            "Closed weekends": "Дем алышта жабык",
            "Closed weekend": "Дем алышта жабык",
        },
    }
    translated = text
    for source, target in replacements[language].items():
        translated = translated.replace(source, target)
    return translated


# ---------------------------------------------------------------------------
# 4. Python validation (shared by manual edits and AI-proposed edits)
# ---------------------------------------------------------------------------

def validate_times_in_text(text):
    """Validate all opening/closing times and ranges inside an Opening Hours string."""
    negative_match = re.search(r"(?:^|[\s,(])-\d+:\d+", text)
    if negative_match:
        bad_time = negative_match.group(0).lstrip(" ,(")
        return f"Invalid time '{bad_time}'. Times cannot be negative. Use a format like 09:00–17:00."

    bad_colon = re.search(r"(?:\b\d+:(?!\d{2}\b)|(?<!\d):\d+\b)", text)
    if bad_colon:
        return "Incomplete or malformed time found. Please use HH:MM format (for example, 09:00–17:00)."

    if re.search(r"\b\d{1,2}:\d{2}\s*[–—-]\s*(?!\d{1,2}:\d{2}\b)", text) or re.search(
        r"(?:^|[\s,(])[–—-]\s*\d{1,2}:\d{2}", text
    ):
        return "Incomplete time range found. Include both an opening time and a closing time (for example, 09:00–17:00)."

    for hour_str, minute_str in re.findall(r"\b(\d+):(\d{2})\b", text):
        hour = int(hour_str)
        minute = int(minute_str)
        if len(hour_str) > 2 or hour < 0 or hour > 23 or minute < 0 or minute > 59:
            return (
                f"Invalid time '{hour_str}:{minute_str}'. Hours must be 00–23 and minutes must be 00–59 "
                "(for example, 09:00–17:00)."
            )

    range_pattern = r"\b(\d{1,2}):(\d{2})\s*[–—-]\s*(\d{1,2}):(\d{2})\b"
    for sh, sm, eh, em in re.findall(range_pattern, text):
        start_total = int(sh) * 60 + int(sm)
        end_total = int(eh) * 60 + int(em)
        if end_total <= start_total:
            return f"Invalid time range '{sh}:{sm}–{eh}:{em}'. Closing time must be later than opening time."

    return None


def validate_opening_hours(title, notice, strip_note, rows):
    """Validate Opening Hours heading, notice, strip note, and schedule rows."""
    localized_fields = {}
    for field_name, value, limit in (
        ("Opening Hours heading", title, 100),
        ("Availability notice", notice, 400),
        ("Info strip note", strip_note, 200),
    ):
        cleaned, error = validate_localized(value, field_name, limit)
        if error:
            return None, error
        localized_fields[field_name] = cleaned

    for field_text in localized_fields.values():
        for language in LANGUAGES:
            text = field_text[language]
            time_error = validate_times_in_text(text)
            if time_error:
                return None, time_error

    if not isinstance(rows, list):
        return None, "Opening Hours schedule rows must be a list."

    clean_rows = []
    seen_ids = set()
    for row in rows:
        if not isinstance(row, dict):
            return None, "Invalid schedule row."
        label, error = validate_localized(row.get("label"), "Schedule row day label", 80)
        if error:
            return None, error
        hours, error = validate_localized(row.get("hours"), "Schedule row hours", 80)
        if error:
            return None, error
        for language in LANGUAGES:
            text = hours[language]
            time_error = validate_times_in_text(text)
            if time_error:
                return None, f"Row '{localized_text(label)}': {time_error}"
        row_id = str(row.get("id", "")).strip()
        if not row_id or row_id in seen_ids:
            row_id = make_unique_id(label, seen_ids, "row")
        seen_ids.add(row_id)
        clean_rows.append({"id": row_id, "label": label, "hours": hours})

    return {
        "title": localized_fields["Opening Hours heading"],
        "notice": localized_fields["Availability notice"],
        "strip_note": localized_fields["Info strip note"],
        "rows": clean_rows,
    }, None


def team_image_exists(image_path):
    """Return True only if image_path matches images/team/<file> and exists on disk."""
    if not image_path or "\\" in image_path or ".." in image_path:
        return False
    if image_path.startswith("/") or "images/images/" in image_path:
        return False
    if not image_path.startswith("images/team/"):
        return False

    filename = image_path[len("images/team/"):]
    if not filename or "/" in filename:
        return False

    full_path = os.path.realpath(os.path.join(TEAM_IMAGES_DIR, filename))
    return os.path.commonpath([TEAM_IMAGES_DIR, full_path]) == TEAM_IMAGES_DIR and os.path.isfile(full_path)


def validate_team_member(name, role, bio, languages, extra_languages, image):
    """Validate a single Team Card."""
    name = (name or "").strip()
    image = (image or "").strip()
    localized_fields = {}
    for field_name, value, limit, required in (
        ("role", role, 120, True),
        ("bio", bio, 500, True),
        ("languages", languages, 120, True),
        ("extra_languages", extra_languages, 120, False),
    ):
        values = localized_values(value)
        if required and any(not values[language] for language in LANGUAGES):
            return None, f"Team Card {field_name.replace('_', ' ')} is required in English, Russian, and Kyrgyz."
        if any(len(values[language]) > limit for language in LANGUAGES):
            return None, "One of the Team Card text fields is too long."
        localized_fields[field_name] = values

    if not name:
        return None, "Team Card name is required."
    if len(name) > 100:
        return None, "One of the short Team Card fields is too long."
    if image:
        if ".." in image or "\\" in image or not image.startswith("images/team/") or "images/images/" in image:
            return None, (
                "Invalid image path. Use the format images/team/name-surname.jpg "
                "(for example: images/team/nargiza-islamova.jpg)."
            )
        if not team_image_exists(image):
            return None, (
                f"Image file '{image}' was not found inside images/team/. "
                "Enter an existing filename like images/team/nargiza-islamova.jpg, or leave it blank."
            )

    return {
        "name": name,
        **localized_fields,
        "image": image,
    }, None


def validate_service_item(title, description, routing_note):
    """Validate a single service entry."""
    localized_fields = {}
    for field_name, value, limit, required in (
        ("title", title, 120, True),
        ("description", description, 600, True),
        ("routing_note", routing_note, 600, False),
    ):
        values = localized_values(value)
        if required and any(not values[language] for language in LANGUAGES):
            return None, f"Service {field_name} is required in English, Russian, and Kyrgyz."
        if any(len(values[language]) > limit for language in LANGUAGES):
            return None, "Service text is too long."
        localized_fields[field_name] = values

    return localized_fields, None


def validate_services(services_dict):
    """Validate the full Services section including the Care in Your Language note."""
    if not isinstance(services_dict, dict) or not isinstance(services_dict.get("items"), list):
        return None, "Services data is invalid."

    lang_title, error = validate_localized(
        services_dict.get("language_note_title"), "Care in Your Language title", 120
    )
    if error:
        return None, error
    lang_text, error = validate_localized(
        services_dict.get("language_note_text"), "Care in Your Language text", 500
    )
    if error:
        return None, error

    clean_items = []
    seen_ids = set()
    for item in services_dict["items"]:
        if not isinstance(item, dict):
            return None, "Invalid service item."
        cleaned, error = validate_service_item(
            item.get("title"), item.get("description"), item.get("routing_note", "")
        )
        if error:
            return None, error
        item_id = str(item.get("id", "")).strip()
        if not item_id or item_id in seen_ids:
            item_id = make_unique_id(cleaned["title"], seen_ids, "service")
        seen_ids.add(item_id)
        cleaned["id"] = item_id
        clean_items.append(cleaned)

    return {
        "items": clean_items,
        "language_note_title": lang_title,
        "language_note_text": lang_text,
    }, None


def validate_faq_item(question, answer):
    """Validate a single FAQ question and answer."""
    question, error = validate_localized(question, "FAQ question", 300)
    if error:
        return None, error
    answer, error = validate_localized(answer, "FAQ answer", 1000)
    if error:
        return None, error
    return {"question": question, "answer": answer}, None


def validate_faq(faq_list):
    """Validate the full FAQ list."""
    if not isinstance(faq_list, list):
        return None, "FAQ data must be a list."

    clean_faq = []
    seen_ids = set()
    for item in faq_list:
        if not isinstance(item, dict):
            return None, "Invalid FAQ item."
        cleaned, error = validate_faq_item(item.get("question"), item.get("answer"))
        if error:
            return None, error
        item_id = str(item.get("id", "")).strip()
        if not item_id or item_id in seen_ids:
            item_id = make_unique_id(cleaned["question"], seen_ids, "faq")
        seen_ids.add(item_id)
        cleaned["id"] = item_id
        clean_faq.append(cleaned)

    return clean_faq, None


def is_valid_url(url):
    """Allow only http:// or https:// URLs."""
    return bool(re.match(r"^https?://[^\s]+$", url))


def validate_contact(contact_dict):
    """Validate Contact & Address fields including phone, email, and URLs."""
    if not isinstance(contact_dict, dict):
        return None, "Contact data is invalid."

    fields = {}
    for key in ("clinic_name", "address"):
        values, error = validate_localized(contact_dict.get(key), key.replace("_", " "), 300)
        if error:
            return None, f"Contact field error: {error}"
        fields[key] = values
    for key in (
        "phone",
        "whatsapp_url",
        "email",
        "instagram_handle",
        "instagram_url",
        "odoctor_url",
        "maps_url",
        "twogis_url",
    ):
        value = (contact_dict.get(key) or "").strip()
        if not value:
            return None, f"Contact field '{key.replace('_', ' ')}' cannot be empty."
        if len(value) > 300:
            return None, f"Contact field '{key.replace('_', ' ')}' is too long."
        fields[key] = value

    digits = re.sub(r"\D", "", fields["phone"])
    if not re.match(r"^[+0-9()\-\s]+$", fields["phone"]) or len(digits) < 9 or len(digits) > 15:
        return None, "Please enter a valid phone number (for example, +996 770 231 813)."

    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", fields["email"]):
        return None, "Please enter a valid email address (for example, medicalcenter@mercymed.kg)."

    for url_key in ("whatsapp_url", "instagram_url", "odoctor_url", "maps_url", "twogis_url"):
        if not is_valid_url(fields[url_key]):
            return None, f"'{url_key.replace('_', ' ')}' must start with https:// or http://."

    return fields, None


def validate_full_state(state):
    """Validate all 5 CMS sections together before Approve & Save or AI preview."""
    if not isinstance(state, dict):
        return None, "CMS data must be a JSON object."

    raw_hours = state.get("opening_hours", {})
    if not isinstance(raw_hours, dict):
        return None, "Opening Hours section is invalid."
    hours, error = validate_opening_hours(
        raw_hours.get("title"),
        raw_hours.get("notice"),
        raw_hours.get("strip_note"),
        raw_hours.get("rows", []),
    )
    if error:
        return None, f"Opening Hours error: {error}"

    raw_team = state.get("team_cards", [])
    if not isinstance(raw_team, list):
        return None, "Team Cards section must be a list."
    clean_team = []
    seen_ids = set()
    for item in raw_team:
        if not isinstance(item, dict):
            return None, "Invalid Team Card entry."
        member, error = validate_team_member(
            item.get("name"),
            item.get("role"),
            item.get("bio"),
            item.get("languages"),
            item.get("extra_languages", ""),
            item.get("image", ""),
        )
        if error:
            return None, f"Team Card error: {error}"
        member_id = str(item.get("id", "")).strip()
        if not member_id or member_id in seen_ids:
            member_id = make_unique_id(member["name"], seen_ids, "member")
        seen_ids.add(member_id)
        member["id"] = member_id
        clean_team.append(member)

    services, error = validate_services(state.get("services"))
    if error:
        return None, f"Services error: {error}"

    faq, error = validate_faq(state.get("faq"))
    if error:
        return None, f"FAQ error: {error}"

    contact, error = validate_contact(state.get("contact_address"))
    if error:
        return None, f"Contact error: {error}"

    return {
        "opening_hours": hours,
        "team_cards": clean_team,
        "services": services,
        "faq": faq,
        "contact_address": contact,
    }, None


# ---------------------------------------------------------------------------
# 5. Antigravity SDK helper (used ONLY for plain-English AI requests)
# ---------------------------------------------------------------------------

def ai_is_available():
    """Return True when online mode is active and GEMINI_API_KEY is configured."""
    if OFFLINE_MODE:
        return False
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def run_ai_request(user_prompt, current_data):
    """Send a plain-English edit request to Antigravity SDK using AI_MODEL."""
    if OFFLINE_MODE:
        return None, "AI helper is disabled in --offline mode. Direct editing works normally with 0 AI tokens."

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None, "AI helper is offline: GEMINI_API_KEY is not set. Direct editing works normally with 0 AI tokens."

    try:
        from google.antigravity import Agent, LocalAgentConfig
    except ImportError:
        return None, "AI helper is unavailable because google-antigravity is not installed. Direct editing still works."

    instructions = (
        "You are a safe JSON editor for the MercyMed Staff CMS. "
        "Return ONLY valid JSON containing the keys 'opening_hours', 'team_cards', 'services', "
        "'faq', 'contact_address', and 'summary'. Preserve all sections you were not asked to change. "
        "Translatable text fields are objects with EN, RU, and KG values. When editing public-facing text, "
        "provide the change in all three languages and preserve all other language values. "
        "Do not invent image files or fake times. Do not write prose outside the JSON."
    )
    prompt = (
        f"Current CMS JSON:\n{json.dumps(current_data, ensure_ascii=False)}\n\n"
        f"Staff request:\n{user_prompt}\n\n"
        "Return the complete updated JSON object plus a short 'summary'."
    )

    async def ask_agent():
        # Read-only by default (no write tools passed to LocalAgentConfig).
        config = LocalAgentConfig(system_instructions=instructions, model=AI_MODEL)
        chunks = []
        async with Agent(config) as agent:
            response = await agent.chat(prompt)
            async for token in response:
                chunks.append(token)
        return "".join(chunks)

    try:
        return asyncio.run(ask_agent()), None
    except Exception as error:
        return None, f"Could not reach the AI helper ({error}). Direct editing still works offline."


def parse_and_validate_ai_reply(raw_reply):
    """Parse JSON returned by the AI helper and validate all 5 sections."""
    text = (raw_reply or "").strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None, None, "AI response did not contain valid JSON."

    try:
        parsed = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None, None, "AI response JSON could not be read."

    summary = str(parsed.get("summary", "AI-proposed update")).strip()
    validated, error = validate_full_state(parsed)
    if error:
        return None, None, f"AI proposal rejected: {error}"

    return validated, summary, None


# ---------------------------------------------------------------------------
# 6. HTML builders that inject CMS data into index.html IN MEMORY ONLY
# ---------------------------------------------------------------------------

def esc(value):
    return html.escape(str(value or ""), quote=True)


def build_team_grid_html(team_cards):
    parts = ['<div class="team-grid">']
    translation_fields = {
        "mahabat": {"role": "m1Role", "bio": "m1Bio", "languages": "m1Languages"},
        "jonathan": {"role": "m2Role", "bio": "m2Bio", "languages": "m2Languages"},
        "irina": {"role": "m3Role", "bio": "m3Bio", "languages": "m3Languages"},
        "nasyikat": {"role": "m4Role", "bio": "m4Bio", "languages": "m4Languages"},
        "nabat": {"role": "m5Role", "bio": "m5Bio", "languages": "m5Languages"},
        "nancy": {"role": "m6Role", "bio": "m6Bio", "languages": "m6Languages", "extra_languages": "m6ExtraLanguages"},
        "lukas": {"role": "m7Role", "bio": "m7Bio", "languages": "m7Languages", "extra_languages": "m7ExtraLanguages"},
        "madison": {"role": "m8Role", "bio": "m8Bio", "languages": "m8Languages"},
        "simbat": {"role": "m9Role", "bio": "m9Bio", "languages": "m9Languages"},
        "nargiza": {"role": "m10Role", "bio": "m10Bio", "languages": "m10Languages"},
    }
    for member in team_cards:
        member_translations = translation_fields.get(member["id"], {})
        fallback = lambda field: {
            language: f'team.{member_translations[field]}'
            for language in ("RU", "KG")
        } if field in member_translations else None
        anchor_attr = ""
        if member["id"] in ("mahabat", "madison", "nargiza"):
            anchor_attr = f' id="team-{esc(member["id"])}"'

        image_path = member.get("image", "")
        if team_image_exists(image_path):
            portrait_html = f'<div class="portrait-art"><img src="/{esc(image_path)}" alt="{esc(member["name"])}" /></div>'
        else:
            portrait_html = '<div class="portrait-art cms-site-no-photo"><span>No Photo</span></div>'

        extra_html = ""
        if member.get("extra_languages"):
            extra_html = (
                f'<small class="team-extra-languages">'
                f'{localized_html(member["extra_languages"], fallback("extra_languages"))}</small>'
            )

        parts.append(
            f'<article class="team-card"{anchor_attr}>'
            f'{portrait_html}'
            f'<div class="team-card-info">'
            f'<h3>{esc(member["name"])}</h3>'
            f'<p>{localized_html(member["role"], fallback("role"))}</p>'
            f'<small class="team-bio">{localized_html(member["bio"], fallback("bio"))}</small>'
            f'<small class="team-languages">{localized_html(member["languages"], fallback("languages"))}</small>'
            f'{extra_html}'
            f'<a class="team-booking-link" href="#appointment" data-booking-doctor="{esc(member["id"])}" data-i18n="form.requestDoctor">Request appointment</a>'
            f'</div></article>'
        )
    parts.append("</div>")
    return "\n".join(parts)


def build_services_list_html(items):
    parts = ['<div class="services-list">']
    translation_fields = {
        "daily-consultations": {
            "title": "services.daily", "description": "services.dailyText", "routing_note": "services.specialists"
        },
        "preventive-checkups": {
            "title": "services.preventive",
            "description": "services.preventiveText",
            "routing_note": "services.preventiveSpecialists",
        },
        "additional-services": {
            "title": "services.additional",
            "description": "services.additionalText",
            "routing_note": "services.additionalRouting",
        },
    }
    for idx, item in enumerate(items, start=1):
        number = f"{idx:02d}"
        fallback = {
            field: {language: key for language in ("RU", "KG")}
            for field, key in translation_fields.get(item["id"], {}).items()
        }
        routing_html = ""
        if item.get("routing_note"):
            routing_html = (
                f'<p class="service-specialists-label">'
                f'{localized_html(item["routing_note"], fallback.get("routing_note"))}</p>'
            )
        parts.append(
            f'<details>'
            f'<summary><span>{number}</span><strong>{localized_html(item["title"], fallback.get("title"))}</strong><span class="plus" aria-hidden="true">+</span></summary>'
            f'<div class="details-content"><p>{localized_html(item["description"], fallback.get("description"))}</p>{routing_html}</div>'
            f'</details>'
        )
    parts.append("</div>")
    return "\n".join(parts)


def build_faq_list_html(faq_items):
    parts = ['<div class="faq-list">']
    for item in faq_items:
        number = item["id"].removeprefix("faq-")
        question_fallback = {language: f"faq.q{number}" for language in ("RU", "KG")}
        answer_fallback = {language: f"faq.a{number}" for language in ("RU", "KG")}
        parts.append(
            f'<details>'
            f'<summary><span>{localized_html(item["question"], question_fallback)}</span><span class="faq-toggle" aria-hidden="true">+</span></summary>'
            f'<div class="faq-answer"><p>{localized_html(item["answer"], answer_fallback)}</p></div>'
            f'</details>'
        )
    parts.append("</div>")
    return "\n".join(parts)


def build_hours_rows_html(rows):
    if not rows:
        return ""
    fallback_labels = {
        "mon-thu": "hours.rowMonday",
        "fri": "hours.rowFriday",
        "sat-sun": "hours.rowWeekend",
    }
    items = []
    for row in rows:
        label_fallback = {
            language: fallback_labels[row["id"]]
            for language in ("RU", "KG")
        } if row["id"] in fallback_labels else None
        hours_fallback = (
            {language: "hours.closed" for language in ("RU", "KG")}
            if localized_text(row["hours"]).lower() == "closed"
            else None
        )
        items.append(
            f'<li class="cms-hours-row"><span class="cms-hours-day">'
            f'{localized_html(row["label"], label_fallback)}</span>'
            f'<span class="cms-hours-time">{localized_html(row["hours"], hours_fallback)}</span></li>'
        )
    return '<ul class="cms-hours-rows">' + "".join(items) + "</ul>"


def apply_data_to_index_html(raw_html, data):
    """Apply saved or pending CMS data to the in-memory copy of index.html.

    Matching data-i18n attributes are stripped ONLY on CMS-managed elements
    so script.js keeps translating the rest of the website without overwriting
    staff edits.
    """
    hours = data["opening_hours"]
    services = data["services"]
    contact = data["contact_address"]
    phone_digits = re.sub(r"[^+\d]", "", contact["phone"])

    # 1. Inject cms.css right before </head>.
    page = raw_html.replace("</head>", '    <link rel="stylesheet" href="/cms.css" />\n  </head>', 1)

    # 2. Clinic info strip: Address, Opening Hours, Phone/WhatsApp (remove data-i18n).
    page = re.sub(
        r'<p data-i18n="info\.addressValue">.*?</p>',
        lambda _: (
            f'<p>{localized_html(contact["address"], {language: "info.addressValue" for language in ("RU", "KG")})}</p>'
        ),
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<h3 data-i18n="info\.openingHours">.*?</h3>\s*<p data-i18n="info\.availabilityNote">.*?</p>',
        lambda _: f'<h3>{localized_html(hours["title"], {language: "info.openingHours" for language in ("RU", "KG")})}</h3>'
        f'<p>{localized_html(hours["strip_note"], {language: "hours.stripNote" for language in ("RU", "KG")})}</p>',
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<p class="clinic-info-contacts">.*?</p>',
        lambda _: (
            f'<p class="clinic-info-contacts">'
            f'<a href="tel:{esc(phone_digits)}"><span data-i18n="info.call">Call</span> {esc(contact["phone"])}</a>'
            f'<a href="{esc(contact["whatsapp_url"])}" target="_blank" rel="noopener" data-i18n="info.whatsapp">WhatsApp</a>'
            f"</p>"
        ),
        page,
        count=1,
        flags=re.DOTALL,
    )

    # 3. Services list + Care in Your Language note (remove data-i18n).
    page = re.sub(
        r'<div class="services-list">.*?</div>\s*<div class="language-note">.*?</div></div>',
        lambda _: (
            build_services_list_html(services["items"])
            + '\n          <div class="language-note"><span class="globe" aria-hidden="true">◎</span><div>'
            + f'<strong>{localized_html(services["language_note_title"], {language: "language.title" for language in ("RU", "KG")})}</strong>'
            + f'<p>{localized_html(services["language_note_text"], {language: "language.text" for language in ("RU", "KG")})}</p>'
            + "</div></div>"
        ),
        page,
        count=1,
        flags=re.DOTALL,
    )

    # 4. Team Cards grid (remove data-i18n on card fields).
    page = re.sub(
        r'<div class="team-grid">.*?</div>\s*</div>\s*</section>',
        lambda _: build_team_grid_html(data["team_cards"]) + "\n        </div>\n      </section>",
        page,
        count=1,
        flags=re.DOTALL,
    )

    # 5. FAQ list (remove data-i18n on Q&A).
    page = re.sub(
        r'<div class="faq-list">.*?</div>\s*</div>\s*</section>',
        lambda _: build_faq_list_html(data["faq"]) + "\n        </div>\n      </section>",
        page,
        count=1,
        flags=re.DOTALL,
    )

    # 6. Contact & Address section (remove data-i18n on managed values).
    page = re.sub(
        r'<p data-i18n="contact\.clinic">.*?</p>',
        lambda _: (
            f'<p>{localized_html(contact["clinic_name"], {language: "contact.clinic" for language in ("RU", "KG")})}</p>'
        ),
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<p data-i18n="contact\.location">.*?</p>',
        lambda _: (
            f'<p>{localized_html(contact["address"], {language: "contact.addressOnly" for language in ("RU", "KG")})}'
            '<br /><small data-i18n="contact.locationNote">Approximate location</small></p>'
        ),
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<a class="contact-phone" href="tel:[^"]*" data-i18n="contact\.phone">.*?</a>',
        lambda _: f'<a class="contact-phone" href="tel:{esc(phone_digits)}">{esc(contact["phone"])}</a>',
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<a class="contact-card" href="https://wa\.me/[^"]*" target="_blank" rel="noopener">',
        lambda _: f'<a class="contact-card" href="{esc(contact["whatsapp_url"])}" target="_blank" rel="noopener">',
        page,
        count=1,
    )
    page = re.sub(
        r'<a class="contact-card" href="https://www\.instagram\.com/[^"]*" target="_blank" rel="noopener">',
        lambda _: f'<a class="contact-card" href="{esc(contact["instagram_url"])}" target="_blank" rel="noopener">',
        page,
        count=1,
    )
    page = re.sub(
        r'<span class="contact-card-detail" data-i18n="contact\.instagram">.*?</span>',
        lambda _: f'<span class="contact-card-detail">{esc(contact["instagram_handle"])}</span>',
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<a class="contact-card" href="mailto:[^"]*">',
        lambda _: f'<a class="contact-card" href="mailto:{esc(contact["email"])}">',
        page,
        count=1,
    )
    page = re.sub(
        r'<span class="contact-card-detail contact-email" data-i18n="contact\.email">.*?</span>',
        lambda _: f'<span class="contact-card-detail contact-email">{esc(contact["email"])}</span>',
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<a class="contact-card" href="https://odoctor\.kg/[^"]*" target="_blank" rel="noopener">',
        lambda _: f'<a class="contact-card" href="{esc(contact["odoctor_url"])}" target="_blank" rel="noopener">',
        page,
        count=1,
    )
    page = re.sub(
        r'<div class="map-links">.*?</div>',
        lambda _: (
            '<div class="map-links">'
            f'<a class="map-link" href="{esc(contact["maps_url"])}" target="_blank" rel="noopener"><span data-i18n="contact.openGoogle">Open Google Maps ↗</span></a>'
            f'<a class="map-link" href="{esc(contact["twogis_url"])}" target="_blank" rel="noopener"><span data-i18n="contact.open2gis">Open 2GIS ↗</span></a>'
            "</div>"
        ),
        page,
        count=1,
        flags=re.DOTALL,
    )

    # 7. Opening Hours card inside #contact (remove data-i18n).
    page = re.sub(
        r'<h3 id="opening-hours-title" data-i18n="info\.openingHours">.*?</h3>',
        lambda _: f'<h3 id="opening-hours-title">{localized_html(hours["title"], {language: "info.openingHours" for language in ("RU", "KG")})}</h3>',
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<p class="opening-hours-notice" data-i18n="info\.availabilityNote">.*?</p>',
        lambda _: build_hours_rows_html(hours.get("rows", []))
        + f'<p class="opening-hours-notice">{localized_html(hours["notice"], fallback_values={language: translated_legacy_hours(hours["notice"][language], language) for language in ("RU", "KG")})}</p>',
        page,
        count=1,
        flags=re.DOTALL,
    )

    # 8. Footer repeated contact links.
    page = re.sub(
        r'<a href="tel:[^"]*"><span data-i18n="footer\.phone">Phone</span><small>.*?</small></a>',
        lambda _: f'<a href="tel:{esc(phone_digits)}"><span data-i18n="footer.phone">Phone</span><small>{esc(contact["phone"])}</small></a>',
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<a href="https://wa\.me/[^"]*" target="_blank" rel="noopener" data-i18n="footer\.whatsapp">WhatsApp</a>',
        lambda _: f'<a href="{esc(contact["whatsapp_url"])}" target="_blank" rel="noopener" data-i18n="footer.whatsapp">WhatsApp</a>',
        page,
        count=1,
    )
    page = re.sub(
        r'<a href="https://www\.instagram\.com/[^"]*" target="_blank" rel="noopener" data-i18n="footer\.instagram">Instagram</a>',
        lambda _: f'<a href="{esc(contact["instagram_url"])}" target="_blank" rel="noopener" data-i18n="footer.instagram">Instagram</a>',
        page,
        count=1,
    )
    page = re.sub(
        r'<a href="mailto:[^"]*"><span data-i18n="footer\.email">Email</span><small>.*?</small></a>',
        lambda _: f'<a href="mailto:{esc(contact["email"])}"><span data-i18n="footer.email">Email</span><small>{esc(contact["email"])}</small></a>',
        page,
        count=1,
        flags=re.DOTALL,
    )
    page = re.sub(
        r'<a href="https://odoctor\.kg/[^"]*" target="_blank" rel="noopener" data-i18n="footer\.odoctor">Odoctor</a>',
        lambda _: f'<a href="{esc(contact["odoctor_url"])}" target="_blank" rel="noopener" data-i18n="footer.odoctor">Odoctor</a>',
        page,
        count=1,
    )

    return page


def render_site(drawer_open=False, show_closed_bar=False):
    """Build the full HTML response from index.html (+ cms.html drawer if open)."""
    with open(INDEX_FILE, "r", encoding="utf-8") as file:
        raw_html = file.read()

    saved_data, storage_error = load_saved_data_with_status()
    # Visitors on "/" ONLY see approved saved data.
    # Staff on "/cms.html" see PENDING_DRAFT on the actual website when previewing.
    display_data = PENDING_DRAFT if (drawer_open and PENDING_DRAFT is not None) else saved_data
    site_html = apply_data_to_index_html(raw_html, display_data)

    if not drawer_open:
        if show_closed_bar:
            toggle_bar = (
                '<div class="cms-toggle-bar">'
                '<span class="cms-toggle-label">MercyMed Staff CMS is closed</span>'
                '<a class="cms-toggle-link" href="/cms.html">Open Staff CMS</a>'
                "</div>"
            )
            site_html = site_html.replace("<body>", f"<body>\n{toggle_bar}", 1)
        return site_html

    valid_images = {
        member.get("image", "")
        for member in display_data.get("team_cards", [])
        if team_image_exists(member.get("image", ""))
    }
    if is_supabase_online():
        mode_label = "Supabase Online + AI Ready" if ai_is_available() else "Supabase Online"
    else:
        mode_label = "Offline (Local JSON)"

    shown_message = LAST_MESSAGE
    shown_type = LAST_MESSAGE_TYPE
    if not shown_message and storage_error:
        shown_message = storage_error
        shown_type = "error"

    drawer_html = render_template(
        "cms.html",
        display_data=display_data,
        valid_images=valid_images,
        pending_draft=PENDING_DRAFT is not None,
        pending_summary=PENDING_SUMMARY,
        storage_mode=mode_label,
        ai_model=AI_MODEL,
        message=shown_message,
        message_type=shown_type,
        languages={"EN": "English", "RU": "Russian", "KG": "Kyrgyz"},
    )

    # Wrap original <body> content + CMS drawer side-by-side using Flexbox.
    # Keep <script src="script.js"></script> untouched outside the pane wrappers.
    script_tag = '<script src="script.js"></script>'
    body_match = re.search(r"<body>(.*?)</body>", site_html, flags=re.DOTALL)
    if not body_match:
        return site_html

    body_content = body_match.group(1).replace(script_tag, "")
    preview_strip = ""
    if PENDING_DRAFT is not None:
        preview_strip = (
            '<div class="cms-preview-strip">'
            '<span>Preview Mode — showing pending changes on the live website (not saved yet).</span>'
            "</div>"
        )

    shell_html = (
        '<div class="cms-shell">'
        f'<div class="cms-site-pane">{preview_strip}{body_content}</div>'
        f'<div class="cms-drawer-pane">{drawer_html}</div>'
        "</div>\n"
        f"{script_tag}"
    )
    return site_html[:body_match.start()] + f"<body>\n{shell_html}\n</body>" + site_html[body_match.end():]


# ---------------------------------------------------------------------------
# 7. Read-only routes for the website & integrated CMS
# ---------------------------------------------------------------------------

@app.route("/", methods=["GET"])
def visitor_site():
    """Normal MercyMed visitor website with approved CMS data applied (no drawer)."""
    return render_site(drawer_open=False, show_closed_bar=False)


@app.route("/cms.html", methods=["GET"])
def cms_view():
    """Actual MercyMed website on the left + toggleable Staff CMS drawer on the right."""
    if request.args.get("drawer") == "closed":
        return render_site(drawer_open=False, show_closed_bar=True)
    return render_site(drawer_open=True)


@app.route("/styles.css", methods=["GET"])
def serve_styles():
    return send_from_directory(BASE_DIR, "styles.css")


@app.route("/script.js", methods=["GET"])
def serve_script():
    return send_from_directory(BASE_DIR, "script.js")


@app.route("/cms.css", methods=["GET"])
def serve_cms_css():
    return send_from_directory(BASE_DIR, "cms.css")


@app.route("/images/<path:filename>", methods=["GET"])
def serve_images(filename):
    return send_from_directory(IMAGES_DIR, filename)


# ---------------------------------------------------------------------------
# 8. Section 1 — Opening Hours routes (0 AI tokens)
# ---------------------------------------------------------------------------

@app.route("/hours/preview", methods=["POST"])
def preview_hours():
    draft = working_data()
    cleaned, error = validate_opening_hours(
        localized_form_value("title"),
        localized_form_value("notice"),
        localized_form_value("strip_note"),
        draft["opening_hours"].get("rows", []),
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-hours")

    draft["opening_hours"] = cleaned
    set_pending_draft(draft, "Updated Opening Hours text.")
    set_message("Preview ready for Opening Hours (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-hours")


@app.route("/hours/row/add/preview", methods=["POST"])
def preview_hours_row_add():
    draft = working_data()
    rows = list(draft["opening_hours"].get("rows", []))
    rows.append({
        "id": "",
        "label": localized_form_value("label"),
        "hours": localized_form_value("hours"),
    })
    cleaned, error = validate_opening_hours(
        draft["opening_hours"]["title"],
        draft["opening_hours"]["notice"],
        draft["opening_hours"]["strip_note"],
        rows,
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-hours")

    draft["opening_hours"] = cleaned
    set_pending_draft(draft, f"Added schedule row: {localized_text(rows[-1]['label'])}.")
    set_message("Preview ready for new schedule row (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-hours")


@app.route("/hours/row/update/<row_id>/preview", methods=["POST"])
def preview_hours_row_update(row_id):
    draft = working_data()
    rows = list(draft["opening_hours"].get("rows", []))
    found = False
    for row in rows:
        if row["id"] == row_id:
            row["label"] = localized_form_value("label")
            row["hours"] = localized_form_value("hours")
            found = True
            break
    if not found:
        set_message("Could not find that schedule row.", "error")
        return redirect("/cms.html#cms-hours")

    cleaned, error = validate_opening_hours(
        draft["opening_hours"]["title"],
        draft["opening_hours"]["notice"],
        draft["opening_hours"]["strip_note"],
        rows,
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-hours")

    draft["opening_hours"] = cleaned
    set_pending_draft(draft, f"Updated schedule row: {localized_text(localized_form_value('label'))}.")
    set_message("Preview ready for schedule row update (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-hours")


@app.route("/hours/row/delete/<row_id>/preview", methods=["POST"])
def preview_hours_row_delete(row_id):
    draft = working_data()
    removed_label = ""
    kept = []
    for row in draft["opening_hours"].get("rows", []):
        if row["id"] == row_id:
            removed_label = localized_text(row["label"])
        else:
            kept.append(row)
    if not removed_label:
        set_message("Could not find that schedule row.", "error")
        return redirect("/cms.html#cms-hours")

    draft["opening_hours"]["rows"] = kept
    set_pending_draft(draft, f"Removed schedule row: {removed_label}.")
    set_message("Preview ready for schedule row removal (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-hours")


# ---------------------------------------------------------------------------
# 9. Section 2 — Team Cards routes (0 AI tokens)
# ---------------------------------------------------------------------------

@app.route("/team/add/preview", methods=["POST"])
def preview_team_add():
    cleaned, error = validate_team_member(
        request.form.get("name"),
        localized_form_value("role"),
        localized_form_value("bio"),
        localized_form_value("languages"),
        localized_form_value("extra_languages"),
        request.form.get("image"),
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-team")

    draft = working_data()
    existing_ids = {member["id"] for member in draft["team_cards"]}
    cleaned["id"] = make_unique_id(cleaned["name"], existing_ids, "member")
    draft["team_cards"].append(cleaned)
    set_pending_draft(draft, f"Added team member: {cleaned['name']}.")
    set_message("Preview ready for new team member (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-team")


@app.route("/team/update/<member_id>/preview", methods=["POST"])
def preview_team_update(member_id):
    cleaned, error = validate_team_member(
        request.form.get("name"),
        localized_form_value("role"),
        localized_form_value("bio"),
        localized_form_value("languages"),
        localized_form_value("extra_languages"),
        request.form.get("image"),
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-team")

    draft = working_data()
    found = False
    for member in draft["team_cards"]:
        if member["id"] == member_id:
            cleaned["id"] = member_id
            member.update(cleaned)
            found = True
            break
    if not found:
        set_message("Could not find that team member.", "error")
        return redirect("/cms.html#cms-team")

    set_pending_draft(draft, f"Updated team member: {cleaned['name']}.")
    set_message("Preview ready for team member update (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-team")


@app.route("/team/delete/<member_id>/preview", methods=["POST"])
def preview_team_delete(member_id):
    draft = working_data()
    removed_name = ""
    kept = []
    for member in draft["team_cards"]:
        if member["id"] == member_id:
            removed_name = member["name"]
        else:
            kept.append(member)
    if not removed_name:
        set_message("Could not find that team member.", "error")
        return redirect("/cms.html#cms-team")

    draft["team_cards"] = kept
    set_pending_draft(draft, f"Removed team member: {removed_name}.")
    set_message("Preview ready for team member removal (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-team")


# ---------------------------------------------------------------------------
# 10. Section 3 — Services routes (0 AI tokens)
# ---------------------------------------------------------------------------

@app.route("/services/add/preview", methods=["POST"])
def preview_service_add():
    cleaned, error = validate_service_item(
        localized_form_value("title"),
        localized_form_value("description"),
        localized_form_value("routing_note"),
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-services")

    draft = working_data()
    existing_ids = {item["id"] for item in draft["services"]["items"]}
    cleaned["id"] = make_unique_id(cleaned["title"], existing_ids, "service")
    draft["services"]["items"].append(cleaned)
    set_pending_draft(draft, f"Added service: {localized_text(cleaned['title'])}.")
    set_message("Preview ready for new service (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-services")


@app.route("/services/update/<service_id>/preview", methods=["POST"])
def preview_service_update(service_id):
    cleaned, error = validate_service_item(
        localized_form_value("title"),
        localized_form_value("description"),
        localized_form_value("routing_note"),
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-services")

    draft = working_data()
    found = False
    for item in draft["services"]["items"]:
        if item["id"] == service_id:
            cleaned["id"] = service_id
            item.update(cleaned)
            found = True
            break
    if not found:
        set_message("Could not find that service.", "error")
        return redirect("/cms.html#cms-services")

    set_pending_draft(draft, f"Updated service: {localized_text(cleaned['title'])}.")
    set_message("Preview ready for service update (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-services")


@app.route("/services/delete/<service_id>/preview", methods=["POST"])
def preview_service_delete(service_id):
    draft = working_data()
    removed_title = ""
    kept = []
    for item in draft["services"]["items"]:
        if item["id"] == service_id:
            removed_title = localized_text(item["title"])
        else:
            kept.append(item)
    if not removed_title:
        set_message("Could not find that service.", "error")
        return redirect("/cms.html#cms-services")

    draft["services"]["items"] = kept
    set_pending_draft(draft, f"Removed service: {removed_title}.")
    set_message("Preview ready for service removal (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-services")


@app.route("/services/language/preview", methods=["POST"])
def preview_services_language():
    draft = working_data()
    updated = dict(draft["services"])
    updated["language_note_title"] = localized_form_value("language_note_title")
    updated["language_note_text"] = localized_form_value("language_note_text")
    cleaned, error = validate_services(updated)
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-services")

    draft["services"] = cleaned
    set_pending_draft(draft, "Updated Care in Your Language note.")
    set_message("Preview ready for language note (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-services")


# ---------------------------------------------------------------------------
# 11. Section 4 — FAQ routes (0 AI tokens)
# ---------------------------------------------------------------------------

@app.route("/faq/add/preview", methods=["POST"])
def preview_faq_add():
    cleaned, error = validate_faq_item(
        localized_form_value("question"),
        localized_form_value("answer"),
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-faq")

    draft = working_data()
    existing_ids = {item["id"] for item in draft["faq"]}
    cleaned["id"] = make_unique_id(cleaned["question"], existing_ids, "faq")
    draft["faq"].append(cleaned)
    set_pending_draft(draft, f"Added FAQ: {localized_text(cleaned['question'])[:60]}.")
    set_message("Preview ready for new FAQ (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-faq")


@app.route("/faq/update/<faq_id>/preview", methods=["POST"])
def preview_faq_update(faq_id):
    cleaned, error = validate_faq_item(
        localized_form_value("question"),
        localized_form_value("answer"),
    )
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-faq")

    draft = working_data()
    found = False
    for item in draft["faq"]:
        if item["id"] == faq_id:
            cleaned["id"] = faq_id
            item.update(cleaned)
            found = True
            break
    if not found:
        set_message("Could not find that FAQ item.", "error")
        return redirect("/cms.html#cms-faq")

    set_pending_draft(draft, f"Updated FAQ: {localized_text(cleaned['question'])[:60]}.")
    set_message("Preview ready for FAQ update (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-faq")


@app.route("/faq/delete/<faq_id>/preview", methods=["POST"])
def preview_faq_delete(faq_id):
    draft = working_data()
    removed_q = ""
    kept = []
    for item in draft["faq"]:
        if item["id"] == faq_id:
            removed_q = localized_text(item["question"])
        else:
            kept.append(item)
    if not removed_q:
        set_message("Could not find that FAQ item.", "error")
        return redirect("/cms.html#cms-faq")

    draft["faq"] = kept
    set_pending_draft(draft, f"Removed FAQ: {removed_q[:60]}.")
    set_message("Preview ready for FAQ removal (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-faq")


# ---------------------------------------------------------------------------
# 12. Section 5 — Contact & Address route (0 AI tokens)
# ---------------------------------------------------------------------------

@app.route("/contact/preview", methods=["POST"])
def preview_contact():
    raw_contact = {
        "clinic_name": localized_form_value("clinic_name"),
        "address": localized_form_value("address"),
        "phone": request.form.get("phone"),
        "whatsapp_url": request.form.get("whatsapp_url"),
        "email": request.form.get("email"),
        "instagram_handle": request.form.get("instagram_handle"),
        "instagram_url": request.form.get("instagram_url"),
        "odoctor_url": request.form.get("odoctor_url"),
        "maps_url": request.form.get("maps_url"),
        "twogis_url": request.form.get("twogis_url"),
    }
    cleaned, error = validate_contact(raw_contact)
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-contact")

    draft = working_data()
    draft["contact_address"] = cleaned
    set_pending_draft(draft, "Updated Contact & Address details.")
    set_message("Preview ready for Contact & Address (0 AI tokens used).", "info")
    return redirect("/cms.html#cms-contact")


# ---------------------------------------------------------------------------
# 13. AI helper & Approve / Cancel routes
# ---------------------------------------------------------------------------

@app.route("/ai/preview", methods=["POST"])
def preview_ai():
    user_prompt = (request.form.get("prompt") or "").strip()
    if not user_prompt:
        set_message("Please enter a plain-English instruction first.", "error")
        return redirect("/cms.html#cms-ai")

    current_data = working_data()
    raw_reply, error = run_ai_request(user_prompt, current_data)
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-ai")

    draft, summary, error = parse_and_validate_ai_reply(raw_reply)
    if error:
        set_message(error, "error")
        return redirect("/cms.html#cms-ai")

    set_pending_draft(draft, summary)
    set_message("AI suggestion validated and ready to preview on the website.", "info")
    return redirect("/cms.html")


@app.route("/draft/approve", methods=["POST"])
def approve_draft():
    if PENDING_DRAFT is None:
        set_message("There are no pending changes to save.", "error")
        return redirect("/cms.html")

    validated, error = validate_full_state(PENDING_DRAFT)
    if error:
        set_message(f"Cannot save invalid data: {error}", "error")
        return redirect("/cms.html")

    _, storage_error = load_saved_data_with_status()
    if storage_error:
        set_message(
            f"Cannot save until the current CMS data loads successfully: {storage_error}",
            "error",
        )
        return redirect("/cms.html")

    if is_supabase_online():
        saved_ok, save_error = supabase_upsert_state(validated)
        if not saved_ok:
            # Do NOT claim success and do NOT overwrite local backup when cloud save fails.
            set_message(f"Save failed: {save_error} Your pending draft is still open.", "error")
            return redirect("/cms.html")
        try:
            save_data(validated)
        except OSError as local_error:
            clear_pending_draft()
            set_message(
                f"Saved to Supabase, but local backup cms_data.json could not be updated ({local_error}).",
                "error",
            )
            return redirect("/cms.html")
        clear_pending_draft()
        set_message("Approved and saved to Supabase (cms_state) and local backup (cms_data.json).", "info")
        return redirect("/cms.html")

    save_data(validated)
    clear_pending_draft()
    set_message("Offline mode: approved and saved to local cms_data.json.", "info")
    return redirect("/cms.html")


@app.route("/draft/cancel", methods=["POST"])
def cancel_draft():
    if PENDING_DRAFT is None:
        set_message("There are no pending changes to cancel.", "info")
        return redirect("/cms.html")

    clear_pending_draft()
    set_message("Pending changes cancelled. Previously approved data is unchanged.", "info")
    return redirect("/cms.html")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port, debug=False)
