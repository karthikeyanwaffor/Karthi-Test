#!/usr/bin/env python3
"""
LOCKED SYSTEM FILE — DO NOT TOUCH DURING DAILY RELEASES
=======================================================
Input, Output, and Verification Validation Engine for MioSalon Release Emails.

Exits with code 0 when all checks pass, or non-zero (1) on validation failure.
"""

import argparse
import datetime
import hashlib
import json
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
COMMENT_RE = re.compile(r"<!--.*?-->", flags=re.DOTALL)
META_BLOCK_RE = re.compile(
    r"<!--\s*EMAIL_META_START\s*\n(.*?)\n\s*EMAIL_META_END\s*-->",
    flags=re.DOTALL,
)
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$", flags=re.MULTILINE)
IMAGE_TAG_RE = re.compile(r"!\[([^\]]*)\]\((?:<([^>]+)>|([^)\n]+))\)")

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
SCREENSHOT_IGNORED_FILES = {".gitkeep", ".ds_store", "readme.md", "placement.json"}
SCREENSHOT_ALLOWED_SECTIONS = {
    "3. Enhancement Overview",
    "4. Previous Functionality",
    "5. Enhanced Functionality",
    "6. Staff Permission",
    "7. MioSalon Package (Plans)",
    "8. Important Note",
    "9. Action",
}

PLACEHOLDER_PATTERNS = [
    re.compile(r"<<.*?>>"),
    re.compile(r"\{\{.*?\}\}"),
    re.compile(r"<(?:Enter|Insert|YOUR_|TODO|TBD|Concise|Specify|Optional)[^>]*>", re.IGNORECASE),
    re.compile(r"\[(?:TODO|TBD|FIXME|INSERT[^\]]*)\]", re.IGNORECASE),
    re.compile(r"\b(?:TODO|TBD|FIXME)\b"),
]

THANK_YOU_RE = re.compile(r"\b(thank|thanks|appreciate|grateful)\b", re.IGNORECASE)
GREETING_START_RE = re.compile(r"^(hi|hello|dear|greetings|good\s+(?:morning|afternoon|evening))\b", re.IGNORECASE)
OPTIONAL_OMIT_TOKENS = {"", "none", "n/a", "na", "skip", "no need", "nil", "-"}
OPTIONAL_OUTPUT_HEADINGS = {"7. MioSalon Package (Plans)", "8. Important Note"}

REQUIRED_INPUT_HEADINGS = [
    "To Email",
    "CC Email",
    "Release Date",
    "Release Type",
    "Enhancement / Issue Key",
    "1. Release Subject",
    "2. Greeting",
    "3. Overview (Enhancement / Bug)",
    "4. Previous Behavior / Reported Issue",
    "5. Enhanced / Fixed Behavior",
    "6. Staff Permission",
    "7. MioSalon Package (Plans)",
    "8. Important Note",
    "9. Action",
    "10. Closing (Thank You)",
    "11. Footer Name / Role",
]

INPUT_HEADING_ALIASES = {
    "Enhancement Key": "Enhancement / Issue Key",
    "3. Enhancement Overview": "3. Overview (Enhancement / Bug)",
    "4. Previous Functionality": "4. Previous Behavior / Reported Issue",
    "5. Enhanced Functionality": "5. Enhanced / Fixed Behavior",
}

RELEASE_TYPE_PROFILES: Dict[str, Dict[str, Any]] = {
    "Enhancement": {
        "subject_prefix": "MioSalon Release Update -",
        "section3_label": "Enhancement Overview",
        "section4_label": "Previous Functionality",
        "section4_style": {"bg": "#f8fafc", "border": "#e2e8f0", "accent": "#64748b", "title": "#475569"},
        "section5_label": "Enhanced Functionality",
        "section5_style": {"bg": "#f0fdf4", "border": "#bbf7d0", "accent": "#16a34a", "title": "#15803d"},
    },
    "Bug Fix": {
        "subject_prefix": "MioSalon Release Update - Bug Fix:",
        "section3_label": "Bug / Issue Summary",
        "section4_label": "Reported Issue (Before Fix)",
        "section4_style": {"bg": "#fef2f2", "border": "#fecaca", "accent": "#dc2626", "title": "#b91c1c"},
        "section5_label": "Resolution / Fixed Behavior",
        "section5_style": {"bg": "#f0fdf4", "border": "#bbf7d0", "accent": "#16a34a", "title": "#15803d"},
    },
    "Enhancement & Bug Fix": {
        "subject_prefix": "MioSalon Release Update -",
        "section3_label": "Release Summary (Enhancements & Bug Fixes)",
        "section4_label": "Previous Behavior / Reported Issues",
        "section4_style": {"bg": "#f8fafc", "border": "#e2e8f0", "accent": "#64748b", "title": "#475569"},
        "section5_label": "Enhanced & Fixed Behavior",
        "section5_style": {"bg": "#f0fdf4", "border": "#bbf7d0", "accent": "#16a34a", "title": "#15803d"},
    },
    "Customer Requirement": {
        "subject_prefix": "MioSalon Release Update - Customer Requirement:",
        "section3_label": "Customer Requirement Overview",
        "section4_label": "Previous Functionality",
        "section4_style": {"bg": "#f8fafc", "border": "#e2e8f0", "accent": "#64748b", "title": "#475569"},
        "section5_label": "Implemented Functionality",
        "section5_style": {"bg": "#f0fdf4", "border": "#bbf7d0", "accent": "#16a34a", "title": "#15803d"},
    },
}

RELEASE_TYPE_ALIASES = {
    "enhancement": "Enhancement",
    "enhancements": "Enhancement",
    "feature": "Enhancement",
    "bug": "Bug Fix",
    "bug fix": "Bug Fix",
    "bugfix": "Bug Fix",
    "bug fixes": "Bug Fix",
    "fix": "Bug Fix",
    "customer requirement": "Customer Requirement",
    "customer_requirement": "Customer Requirement",
    "requirement": "Customer Requirement",
    "cr": "Customer Requirement",
    "both": "Enhancement & Bug Fix",
    "enhancement & bug fix": "Enhancement & Bug Fix",
    "enhancement and bug fix": "Enhancement & Bug Fix",
    "enhancements & bug fixes": "Enhancement & Bug Fix",
    "enhancement + bug fix": "Enhancement & Bug Fix",
}

REQUIRED_OUTPUT_HEADINGS = [
    "1. Release Subject",
    "2. Greeting",
    "3. Enhancement Overview",
    "4. Previous Functionality",
    "5. Enhanced Functionality",
    "6. Staff Permission",
    "7. MioSalon Package (Plans)",
    "8. Important Note",
    "9. Action",
    "10. Closing",
    "11. Footer",
]


def get_project_root() -> Path:
    """Resolve repository root relative to this locked script."""
    return Path(__file__).resolve().parent.parent


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def load_config(root: Optional[Path] = None) -> Dict[str, Any]:
    """Load config/email_config.json."""
    base = root or get_project_root()
    config_path = base / "config" / "email_config.json"
    if not config_path.exists():
        raise FileNotFoundError(f"Missing configuration file: {config_path}")
    with config_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_screenshots_dir(config: Dict[str, Any], root: Optional[Path] = None) -> Path:
    """Return configured ui_screenshots directory path."""
    base = root or get_project_root()
    rel = config.get("paths", {}).get("screenshots_dir", "ui_screenshots")
    return base / rel


def list_screenshot_entries(config: Dict[str, Any], root: Optional[Path] = None) -> Tuple[List[Path], List[Path]]:
    """Return (valid_images, invalid_entries) inside ui_screenshots directory."""
    shots_dir = get_screenshots_dir(config, root)
    valid: List[Path] = []
    invalid: List[Path] = []
    if not shots_dir.exists():
        return valid, invalid
    for entry in sorted(shots_dir.iterdir()):
        if entry.name.startswith(".") or entry.name.lower() in SCREENSHOT_IGNORED_FILES:
            continue
        if entry.is_file() and entry.suffix.lower() in SUPPORTED_IMAGE_EXTS:
            valid.append(entry)
        else:
            invalid.append(entry)
    return valid, invalid


def extract_section_images(section_body: str) -> List[Tuple[str, str]]:
    """Return list of (caption, raw_path) for Markdown image tags in a section."""
    results: List[Tuple[str, str]] = []
    for match in IMAGE_TAG_RE.finditer(section_body):
        caption = match.group(1).strip()
        raw_path = (match.group(2) or match.group(3) or "").strip()
        results.append((caption, raw_path))
    return results


def strip_image_tags(section_body: str) -> str:
    """Remove Markdown image tags so text checks inspect only prose."""
    return IMAGE_TAG_RE.sub("", section_body).strip()


def make_safe_cid_filename(filename: str) -> str:
    """Sanitize image filename into an RFC-safe Content-ID / asset filename."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", filename)


def resolve_screenshot_path(
    raw_path: str,
    config: Dict[str, Any],
    root: Optional[Path] = None,
) -> Optional[Path]:
    """Resolve Markdown image reference strictly inside ui_screenshots/."""
    base = root or get_project_root()
    shots_dir = get_screenshots_dir(config, base).resolve()
    if not shots_dir.exists():
        return None

    decoded = urllib.parse.unquote(raw_path.strip())
    if not decoded:
        return None

    rel_name = config.get("paths", {}).get("screenshots_dir", "ui_screenshots").strip("/")
    candidates = [
        (base / "04_output" / decoded).resolve(),
        (base / decoded).resolve(),
        (shots_dir / Path(decoded).name).resolve() if "/" not in decoded.lstrip("./") else (base / decoded).resolve(),
    ]
    if decoded.startswith(f"../{rel_name}/"):
        candidates.insert(0, (shots_dir / decoded[len(f"../{rel_name}/"):]).resolve())
    elif decoded.startswith(f"{rel_name}/"):
        candidates.insert(0, (shots_dir / decoded[len(f"{rel_name}/"):]).resolve())

    for cand in candidates:
        try:
            cand.relative_to(shots_dir)
            if cand.is_file():
                return cand
        except ValueError:
            continue
    return None


def collect_referenced_screenshots(
    sections: Dict[str, str],
    config: Dict[str, Any],
    root: Optional[Path] = None,
) -> Dict[str, str]:
    """Return {resolved_filename: sha256} for all valid screenshots referenced in output."""
    hashes: Dict[str, str] = {}
    for heading in REQUIRED_OUTPUT_HEADINGS:
        body = sections.get(heading, "")
        for _, raw_path in extract_section_images(body):
            resolved = resolve_screenshot_path(raw_path, config, root)
            if resolved is not None and resolved.exists():
                hashes[resolved.name] = compute_sha256(resolved)
    return hashes


def parse_markdown_sections(raw_text: str, strip_comments: bool = True) -> Tuple[List[str], Dict[str, str]]:
    """Parse level-2 Markdown headings (## Heading) preserving appearance order."""
    cleaned = COMMENT_RE.sub("", raw_text) if strip_comments else raw_text
    matches = list(HEADING_RE.finditer(cleaned))
    order: List[str] = []
    sections: Dict[str, str] = {}
    for idx, match in enumerate(matches):
        heading = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(cleaned)
        body = cleaned[start:end].strip()
        order.append(heading)
        sections[heading] = body
    return order, sections


def parse_email_list(raw_value: str) -> List[str]:
    """Split comma/semicolon-separated email addresses, ignoring 'None'."""
    val = raw_value.strip()
    if not val or val.lower() in {"none", "n/a", "na", "-"}:
        return []
    parts = [p.strip() for p in re.split(r"[,;\n]+", val) if p.strip()]
    return parts


def find_placeholders(text: str) -> List[str]:
    """Return any matched placeholder strings in text."""
    hits: List[str] = []
    for pattern in PLACEHOLDER_PATTERNS:
        hits.extend(pattern.findall(text))
    return hits


def resolve_default(value: str, default_value: str) -> str:
    """Resolve USE_DEFAULT token to configured default."""
    if value.strip().upper() == "USE_DEFAULT":
        return default_value.strip()
    return value.strip()


SIGNOFF_LINE_RE = re.compile(r"\b(regards|thanks|thank|sincerely|best|warmly|cheers)\b", re.IGNORECASE)


def parse_footer_input(raw_footer: str, defaults: Dict[str, Any]) -> Tuple[str, str, str, str]:
    """Extract Sign-off, Name, Role, and optional Organization from Input Section 11."""
    signoff = ""
    name = ""
    role = ""
    org = ""
    for line in raw_footer.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        low = stripped.lower()
        if low.startswith("sign-off:") or low.startswith("signoff:"):
            signoff = stripped.split(":", 1)[1].strip()
        elif low.startswith("name:"):
            name = stripped.split(":", 1)[1].strip()
        elif low.startswith("role:"):
            role = stripped.split(":", 1)[1].strip()
        elif low.startswith("organization:") or low.startswith("team:"):
            org = stripped.split(":", 1)[1].strip()

    resolved_signoff = resolve_default(
        signoff or "USE_DEFAULT",
        defaults.get("default_footer_signoff", "Thanks & Regards,"),
    )
    resolved_name = resolve_default(name or "USE_DEFAULT", defaults.get("default_footer_name", ""))
    resolved_role = resolve_default(role or "USE_DEFAULT", defaults.get("default_footer_role", ""))
    resolved_org = resolve_default(org or "USE_DEFAULT", defaults.get("default_footer_org", ""))
    return resolved_signoff, resolved_name, resolved_role, resolved_org


def is_section_omitted(section_body: str) -> bool:
    """Return True if an optional section is blank or explicitly marked None/Skip."""
    if extract_section_images(section_body):
        return False
    return strip_image_tags(section_body).strip().lower() in OPTIONAL_OMIT_TOKENS


def normalize_release_type(raw_value: str) -> Optional[str]:
    """Normalize Release Type string to canonical key, or return None if invalid."""
    key = " ".join(raw_value.strip().lower().split())
    return RELEASE_TYPE_ALIASES.get(key)


def get_release_type_profile(release_type: Optional[str]) -> Dict[str, Any]:
    """Return rendering/subject profile for a canonical release type."""
    canonical = normalize_release_type(release_type or "") or "Enhancement"
    return RELEASE_TYPE_PROFILES[canonical]


def parse_input_document(input_path: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    """Parse and resolve 02_input/release_input form.md against email_config.json."""
    raw_text = input_path.read_text(encoding="utf-8")
    raw_order, raw_sections = parse_markdown_sections(raw_text, strip_comments=True)
    order = [INPUT_HEADING_ALIASES.get(h, h) for h in raw_order]
    sections: Dict[str, str] = {}
    for h, body in raw_sections.items():
        sections[INPUT_HEADING_ALIASES.get(h, h)] = body
    defaults = config.get("email_defaults", {})

    raw_to = sections.get("To Email", "")
    to_list = parse_email_list(raw_to) if raw_to.strip().upper() != "USE_DEFAULT" else list(defaults.get("to", []))

    raw_cc = sections.get("CC Email", "")
    cc_list = list(defaults.get("cc", [])) if raw_cc.strip().upper() == "USE_DEFAULT" else parse_email_list(raw_cc)

    raw_date = sections.get("Release Date", "").strip()
    resolved_date = datetime.date.today().strftime("%d/%m/%Y") if raw_date.upper() == "TODAY" else raw_date

    raw_release_type = sections.get("Release Type", "").strip()
    if not raw_release_type and "Release Type" not in sections:
        raw_release_type = defaults.get("default_release_type", "Enhancement")
    resolved_release_type = (
        defaults.get("default_release_type", "Enhancement")
        if raw_release_type.upper() == "USE_DEFAULT"
        else raw_release_type
    )
    canonical_release_type = normalize_release_type(resolved_release_type)

    greeting = resolve_default(sections.get("2. Greeting", ""), defaults.get("default_greeting", ""))
    closing = resolve_default(sections.get("10. Closing (Thank You)", ""), defaults.get("default_closing", ""))
    footer_signoff, footer_name, footer_role, footer_org = parse_footer_input(
        sections.get("11. Footer Name / Role", ""), defaults
    )

    return {
        "order": order,
        "sections": sections,
        "to": to_list,
        "cc": cc_list,
        "release_date": resolved_date,
        "raw_release_date": raw_date,
        "raw_release_type": resolved_release_type,
        "release_type": canonical_release_type,
        "enhancement_key": sections.get("Enhancement / Issue Key", "").strip(),
        "subject": sections.get("1. Release Subject", "").strip(),
        "greeting": greeting,
        "overview": sections.get("3. Overview (Enhancement / Bug)", "").strip(),
        "previous": sections.get("4. Previous Behavior / Reported Issue", "").strip(),
        "enhanced": sections.get("5. Enhanced / Fixed Behavior", "").strip(),
        "staff_permission": sections.get("6. Staff Permission", "").strip(),
        "package_plans": sections.get("7. MioSalon Package (Plans)", "").strip(),
        "important_note": sections.get("8. Important Note", "").strip(),
        "action": sections.get("9. Action", "").strip(),
        "closing": closing,
        "footer_signoff": footer_signoff,
        "footer_name": footer_name,
        "footer_role": footer_role,
        "footer_org": footer_org,
        "input_hash": compute_sha256(input_path),
    }


def parse_output_metadata(raw_text: str) -> Dict[str, str]:
    """Extract key: value pairs from <!-- EMAIL_META_START ... EMAIL_META_END -->."""
    match = META_BLOCK_RE.search(raw_text)
    if not match:
        return {}
    meta: Dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        meta[key.strip().lower()] = val.strip()
    return meta


def parse_output_footer(footer_text: str) -> Tuple[str, str, str, str]:
    """Parse Footer Sign-off, Name, Role, and optional Organization from Section 11 output."""
    lines = [re.sub(r"^\*\*|\*\*$", "", ln.strip()).strip() for ln in footer_text.splitlines() if ln.strip()]
    signoff = ""
    name = ""
    role = ""
    org = ""
    remaining: List[str] = []
    for ln in lines:
        low = ln.lower()
        if low.startswith("sign-off:") or low.startswith("signoff:"):
            signoff = re.sub(r"^\*\*|\*\*$", "", ln.split(":", 1)[1].strip()).strip()
        elif low.startswith("name:"):
            name = re.sub(r"^\*\*|\*\*$", "", ln.split(":", 1)[1].strip()).strip()
        elif low.startswith("role:"):
            role = re.sub(r"^\*\*|\*\*$", "", ln.split(":", 1)[1].strip()).strip()
        elif low.startswith("organization:") or low.startswith("team:"):
            org = re.sub(r"^\*\*|\*\*$", "", ln.split(":", 1)[1].strip()).strip()
        else:
            remaining.append(ln)

    if not name and remaining:
        if len(remaining) >= 3 and (not signoff) and SIGNOFF_LINE_RE.search(remaining[0]):
            signoff = remaining[0]
            name = remaining[1]
            role = remaining[2]
            if len(remaining) >= 4 and not org:
                org = remaining[3]
        else:
            name = remaining[0]
            if len(remaining) >= 2 and not role:
                role = remaining[1]
            if len(remaining) >= 3 and not org:
                org = remaining[2]

    return signoff, name, role, org


def parse_output_document(output_path: Path) -> Dict[str, Any]:
    """Parse metadata and 11 canonical sections from 04_output/release_email_draft.md."""
    raw_text = output_path.read_text(encoding="utf-8")
    meta = parse_output_metadata(raw_text)
    order, sections = parse_markdown_sections(raw_text, strip_comments=True)
    footer_signoff, footer_name, footer_role, footer_org = parse_output_footer(sections.get("11. Footer", ""))
    return {
        "raw_text": raw_text,
        "meta": meta,
        "order": order,
        "sections": sections,
        "to": parse_email_list(meta.get("to", "")),
        "cc": parse_email_list(meta.get("cc", "")),
        "release_date": meta.get("release_date", ""),
        "release_type": normalize_release_type(meta.get("release_type", "Enhancement")) or meta.get("release_type", "Enhancement"),
        "subject_meta": meta.get("subject", ""),
        "source_input_hash": meta.get("source_input_hash", ""),
        "footer_signoff": footer_signoff,
        "footer_name": footer_name,
        "footer_role": footer_role,
        "footer_org": footer_org,
        "draft_hash": compute_sha256(output_path),
    }


def _check_email_list(emails: List[str], field_label: str, errors: List[str]) -> None:
    for addr in emails:
        if not EMAIL_RE.match(addr):
            errors.append(f"{field_label}: invalid email format '{addr}'.")


def _check_placeholders(text: str, field_label: str, errors: List[str]) -> None:
    hits = find_placeholders(text)
    if hits:
        errors.append(f"{field_label}: contains unfilled placeholder(s): {', '.join(hits)}.")


def validate_input(input_path: Path, config: Dict[str, Any]) -> Tuple[bool, List[str], List[str]]:
    """Validate 02_input/release_input form.md. Returns (passed, errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not input_path.exists():
        return False, [f"Input file not found: {input_path}"], warnings

    parsed = parse_input_document(input_path, config)
    sections = parsed["sections"]
    order = parsed["order"]

    for heading in REQUIRED_INPUT_HEADINGS:
        if heading not in sections:
            errors.append(f"Missing required input section heading: '## {heading}'.")

    if order == REQUIRED_INPUT_HEADINGS:
        pass
    elif all(h in order for h in REQUIRED_INPUT_HEADINGS):
        actual_filtered = [h for h in order if h in REQUIRED_INPUT_HEADINGS]
        if actual_filtered != REQUIRED_INPUT_HEADINGS:
            errors.append("Input sections are out of canonical order.")

    if not parsed["to"]:
        errors.append("To Email: must resolve to at least one recipient email address.")
    else:
        _check_email_list(parsed["to"], "To Email", errors)

    _check_email_list(parsed["cc"], "CC Email", errors)

    try:
        datetime.datetime.strptime(parsed["release_date"], "%d/%m/%Y")
    except ValueError:
        errors.append(
            f"Release Date: '{parsed['raw_release_date']}' must be 'TODAY' or 'DD/MM/YYYY' (e.g., 02/12/2026)."
        )

    if not parsed.get("release_type"):
        errors.append(
            f"Release Type: '{parsed.get('raw_release_type', '')}' must be one of: Enhancement, Bug Fix, Customer Requirement, or Enhancement & Bug Fix."
        )

    enh_key = parsed.get("enhancement_key", "")
    if not enh_key:
        errors.append("Enhancement / Issue Key: cannot be empty (enter a module/feature/bug key or 'AUTO').")
    else:
        _check_placeholders(enh_key, "Enhancement / Issue Key", errors)
        if enh_key.upper() != "AUTO" and len(enh_key) < 2:
            errors.append("Enhancement / Issue Key: must be 'AUTO' or at least 2 characters.")

    required_min_lengths = [
        ("2. Greeting", parsed["greeting"], 3),
        ("3. Overview (Enhancement / Bug)", parsed["overview"], 10),
        ("4. Previous Behavior / Reported Issue", parsed["previous"], 10),
        ("5. Enhanced / Fixed Behavior", parsed["enhanced"], 10),
        ("6. Staff Permission", parsed["staff_permission"], 4),
        ("9. Action", parsed["action"], 4),
        ("10. Closing (Thank You)", parsed["closing"], 5),
    ]
    optional_min_lengths = [
        ("7. MioSalon Package (Plans)", parsed["package_plans"], 3),
        ("8. Important Note", parsed["important_note"], 4),
    ]

    raw_subject = parsed["subject"]
    if not raw_subject:
        errors.append("1. Release Subject: cannot be empty (keep 'AUTO' to auto-generate).")
    elif raw_subject.upper() != "AUTO":
        _check_placeholders(raw_subject, "1. Release Subject", errors)
        if len(raw_subject) < 5:
            errors.append(f"1. Release Subject: too short ({len(raw_subject)} chars; minimum 5 or 'AUTO').")
        if len(raw_subject) > 150:
            errors.append(f"1. Release Subject: exceeds 150 chars ({len(raw_subject)}).")

    for label, value, min_len in required_min_lengths:
        if not value:
            errors.append(f"{label}: cannot be empty.")
            continue
        _check_placeholders(value, label, errors)
        if len(value) < min_len:
            errors.append(f"{label}: too short ({len(value)} chars; minimum {min_len}).")

    for label, value, min_len in optional_min_lengths:
        if is_section_omitted(value):
            continue
        _check_placeholders(value, label, errors)
        if len(value) < min_len:
            errors.append(f"{label}: too short ({len(value)} chars; minimum {min_len}, or set to 'None' to omit).")

    if (
        parsed["previous"]
        and parsed["enhanced"]
        and parsed["previous"].strip().lower() == parsed["enhanced"].strip().lower()
    ):
        errors.append("4. Previous Functionality and 5. Enhanced Functionality cannot be identical.")

    if parsed["closing"] and not THANK_YOU_RE.search(parsed["closing"]):
        errors.append("10. Closing (Thank You): must include a thank-you phrase (e.g., 'Thank you').")

    if parsed["greeting"] and "pravin" in parsed["greeting"].lower():
        errors.append("2. Greeting: should address the team (e.g., 'Hi Team,'), not an individual name.")

    if parsed.get("footer_signoff"):
        _check_placeholders(parsed["footer_signoff"], "11. Footer Sign-off", errors)

    if not parsed["footer_name"]:
        errors.append("11. Footer Name / Role: Footer Name is missing.")
    else:
        _check_placeholders(parsed["footer_name"], "11. Footer Name", errors)
        if len(parsed["footer_name"]) < 2:
            errors.append("11. Footer Name: must be at least 2 characters.")

    if not parsed["footer_role"]:
        errors.append("11. Footer Name / Role: Footer Role is missing.")
    else:
        _check_placeholders(parsed["footer_role"], "11. Footer Role", errors)
        if len(parsed["footer_role"]) < 2:
            errors.append("11. Footer Role: must be at least 2 characters.")

    valid_shots, invalid_entries = list_screenshot_entries(config, input_path.parent.parent if input_path.parent.name == "02_input" else None)
    for bad in invalid_entries:
        errors.append(
            f"UI Screenshots: unsupported file or directory '{bad.name}' in ui_screenshots/ "
            f"(supported: {', '.join(sorted(SUPPORTED_IMAGE_EXTS))})."
        )
    for shot in valid_shots:
        if shot.stat().st_size == 0:
            errors.append(f"UI Screenshots: empty image file '{shot.name}'.")

    return len(errors) == 0, errors, warnings


def validate_output(
    output_path: Path,
    input_path: Path,
    config: Dict[str, Any],
    root: Optional[Path] = None,
) -> Tuple[bool, List[str], List[str]]:
    """Validate 04_output/release_email_draft.md and rendered artifacts."""
    errors: List[str] = []
    warnings: List[str] = []
    base = root or get_project_root()

    if not output_path.exists():
        return False, [f"Draft output file not found: {output_path}"], warnings

    if not input_path.exists():
        return False, [f"Input file not found for output cross-check: {input_path}"], warnings

    parsed_in = parse_input_document(input_path, config)
    parsed_out = parse_output_document(output_path)
    meta = parsed_out["meta"]
    sections = parsed_out["sections"]
    order = parsed_out["order"]

    if not meta:
        errors.append("Missing <!-- EMAIL_META_START ... EMAIL_META_END --> metadata block.")
    else:
        if not parsed_out["to"]:
            errors.append("Output metadata 'to' is empty.")
        else:
            _check_email_list(parsed_out["to"], "Output metadata 'to'", errors)
            if sorted(e.lower() for e in parsed_out["to"]) != sorted(e.lower() for e in parsed_in["to"]):
                errors.append(
                    f"Output metadata 'to' ({parsed_out['to']}) does not match Input To Email ({parsed_in['to']})."
                )

        if sorted(e.lower() for e in parsed_out["cc"]) != sorted(e.lower() for e in parsed_in["cc"]):
            errors.append(
                f"Output metadata 'cc' ({parsed_out['cc']}) does not match Input CC Email ({parsed_in['cc']})."
            )

        if not parsed_out["source_input_hash"]:
            errors.append("Output metadata missing 'source_input_hash'.")
        elif parsed_out["source_input_hash"] != parsed_in["input_hash"]:
            errors.append(
                "Output draft is stale: 'source_input_hash' does not match current input form. Regenerate the draft."
            )

        try:
            datetime.datetime.strptime(parsed_out["release_date"], "%d/%m/%Y")
        except ValueError:
            errors.append(
                f"Output metadata 'release_date' invalid: '{parsed_out['release_date']}' (expected DD/MM/YYYY)."
            )

        out_rt = normalize_release_type(meta.get("release_type", "") or "Enhancement")
        if meta.get("release_type") and not out_rt:
            errors.append(
                f"Output metadata 'release_type' invalid: '{meta.get('release_type')}'."
            )
        elif parsed_in.get("release_type") and out_rt and out_rt != parsed_in["release_type"]:
            errors.append(
                f"Output metadata 'release_type' ({out_rt}) does not match Input Release Type ({parsed_in['release_type']})."
            )

    omitted_in_input = set()
    if is_section_omitted(parsed_in.get("package_plans", "")):
        omitted_in_input.add("7. MioSalon Package (Plans)")
    if is_section_omitted(parsed_in.get("important_note", "")):
        omitted_in_input.add("8. Important Note")

    expected_headings = [h for h in REQUIRED_OUTPUT_HEADINGS if h not in omitted_in_input]
    for heading in expected_headings:
        if heading not in sections:
            errors.append(f"Missing required output section: '## {heading}'.")

    actual_filtered = [h for h in order if h in REQUIRED_OUTPUT_HEADINGS]
    expected_present = [h for h in REQUIRED_OUTPUT_HEADINGS if h in sections]
    if actual_filtered != expected_present:
        errors.append("Output sections are out of exact required sequential order.")

    if "USE_DEFAULT" in parsed_out["raw_text"]:
        errors.append("Output contains unresolved 'USE_DEFAULT' token.")

    _check_placeholders(parsed_out["raw_text"], "Output Draft", errors)

    subj = sections.get("1. Release Subject", "").strip()
    if not subj:
        errors.append("1. Release Subject: cannot be empty.")
    else:
        if "\n" in subj:
            errors.append("1. Release Subject: must be a single line.")
        if subj.upper() == "AUTO" or subj.upper().endswith(" AUTO"):
            errors.append("1. Release Subject: unresolved 'AUTO' token — must be generated from input.")
        if len(subj) < 10 or len(subj) > 140:
            errors.append(f"1. Release Subject: length {len(subj)} must be between 10 and 140 characters.")
        if parsed_out["subject_meta"] and parsed_out["subject_meta"] != subj:
            errors.append("Output metadata 'subject' does not match Section 1 ('1. Release Subject').")
        enh_key = parsed_in.get("enhancement_key", "").strip()
        if enh_key and enh_key.upper() != "AUTO":
            key_tokens = re.findall(r"[a-z0-9]{3,}", enh_key.lower()) or [enh_key.lower()]
            if not any(tok in subj.lower() for tok in key_tokens):
                errors.append(
                    f"1. Release Subject: must reflect Enhancement / Issue Key '{enh_key}'."
                )
        if parsed_in.get("release_type") == "Bug Fix" and "bug fix" not in subj.lower():
            errors.append(
                "1. Release Subject: must include 'Bug Fix' prefix when Release Type is 'Bug Fix'."
            )
        if parsed_in.get("release_type") == "Customer Requirement" and "customer requirement" not in subj.lower():
            errors.append(
                "1. Release Subject: must include 'Customer Requirement' prefix when Release Type is 'Customer Requirement'."
            )

    greeting = sections.get("2. Greeting", "").strip()
    if not greeting:
        errors.append("2. Greeting: cannot be empty.")
    elif not GREETING_START_RE.match(greeting):
        errors.append("2. Greeting: must start with a polite greeting (e.g., Hi, Hello, Dear, Greetings).")
    elif "pravin" in greeting.lower():
        errors.append("2. Greeting: should address the team (e.g., 'Hi Team,'), not an individual name.")

    section_mins = [
        ("3. Enhancement Overview", 20),
        ("4. Previous Functionality", 15),
        ("5. Enhanced Functionality", 15),
        ("6. Staff Permission", 5),
        ("7. MioSalon Package (Plans)", 3),
        ("8. Important Note", 5),
        ("9. Action", 5),
        ("10. Closing", 10),
    ]
    for heading, min_len in section_mins:
        if heading in omitted_in_input and heading not in sections:
            continue
        raw_val = sections.get(heading, "").strip()
        if heading in omitted_in_input and is_section_omitted(raw_val):
            continue
        text_only = strip_image_tags(raw_val)
        if not text_only:
            errors.append(f"{heading}: text content cannot be empty.")
        elif len(text_only) < min_len:
            errors.append(f"{heading}: text too short ({len(text_only)} chars; minimum {min_len}).")

    prev_txt = strip_image_tags(sections.get("4. Previous Functionality", "")).lower()
    enh_txt = strip_image_tags(sections.get("5. Enhanced Functionality", "")).lower()
    if prev_txt and enh_txt and prev_txt == enh_txt:
        errors.append("4. Previous Functionality and 5. Enhanced Functionality cannot be identical.")

    closing = sections.get("10. Closing", "").strip()
    if closing and not THANK_YOU_RE.search(closing):
        errors.append("10. Closing: must contain an explicit thank-you statement (e.g., 'Thank you').")

    if not parsed_out["footer_name"] or len(parsed_out["footer_name"]) < 2:
        errors.append("11. Footer: missing valid sender Name.")
    if not parsed_out["footer_role"] or len(parsed_out["footer_role"]) < 2:
        errors.append("11. Footer: missing valid sender Role.")

    paths_cfg = config.get("paths", {})
    html_path = base / paths_cfg.get("draft_html", "04_output/release_email_draft.html")
    cid_html_path = base / paths_cfg.get("draft_cid_html", "04_output/release_email_cid.html")
    assets_dir = base / paths_cfg.get("inline_assets_dir", "04_output/inline_assets")
    txt_path = base / paths_cfg.get("draft_text", "04_output/release_email_draft.txt")

    if not html_path.exists() or html_path.stat().st_size == 0:
        errors.append(f"Rendered HTML file missing or empty: {html_path}. Run render_email.py.")
    if not cid_html_path.exists() or cid_html_path.stat().st_size == 0:
        errors.append(f"Rendered CID HTML file missing or empty: {cid_html_path}. Run render_email.py.")
    if not txt_path.exists() or txt_path.stat().st_size == 0:
        errors.append(f"Rendered plain-text file missing or empty: {txt_path}. Run render_email.py.")

    referenced_files = set()
    used_cids: Dict[str, str] = {}
    for heading in REQUIRED_OUTPUT_HEADINGS:
        imgs = extract_section_images(sections.get(heading, ""))
        if imgs and heading not in SCREENSHOT_ALLOWED_SECTIONS:
            errors.append(f"{heading}: screenshots are not permitted in this section.")
        for caption, raw_path in imgs:
            if len(caption) < 3:
                errors.append(f"{heading}: screenshot '{raw_path}' must have a descriptive caption (min 3 chars).")
            resolved = resolve_screenshot_path(raw_path, config, base)
            if resolved is None:
                errors.append(f"{heading}: screenshot '{raw_path}' not found inside ui_screenshots/.")
                continue
            if resolved.stat().st_size == 0:
                errors.append(f"{heading}: screenshot '{resolved.name}' is an empty file.")
                continue
            referenced_files.add(resolved.name)
            safe_cid = make_safe_cid_filename(resolved.name)
            if safe_cid in used_cids and used_cids[safe_cid] != resolved.name:
                errors.append(
                    f"{heading}: screenshot CID filename collision between '{used_cids[safe_cid]}' and '{resolved.name}'."
                )
            used_cids[safe_cid] = resolved.name
            staged_asset = assets_dir / safe_cid
            if not staged_asset.exists() or staged_asset.stat().st_size == 0:
                errors.append(
                    f"{heading}: rendered inline asset missing ({staged_asset}). Run render_email.py."
                )

    available_shots, _ = list_screenshot_entries(config, base)
    for shot in available_shots:
        if shot.name not in referenced_files:
            warnings.append(f"Screenshot '{shot.name}' in ui_screenshots/ is not attached to any email section.")

    return len(errors) == 0, errors, warnings


def validate_verification(
    config: Dict[str, Any],
    input_path: Optional[Path] = None,
    root: Optional[Path] = None,
) -> Tuple[bool, List[str], List[str]]:
    """Validate that 04_output/verification_status.json matches current file hashes."""
    errors: List[str] = []
    warnings: List[str] = []
    base = root or get_project_root()
    paths_cfg = config.get("paths", {})

    in_path = input_path or (base / paths_cfg.get("input_file", "02_input/release_input form.md"))
    draft_path = base / paths_cfg.get("draft_markdown", "04_output/release_email_draft.md")
    html_path = base / paths_cfg.get("draft_html", "04_output/release_email_draft.html")
    status_path = base / paths_cfg.get("verification_status", "04_output/verification_status.json")

    if not status_path.exists():
        return False, [f"Verification status file missing: {status_path}. Run verification first."], warnings

    try:
        status = json.loads(status_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, [f"Invalid JSON in verification_status.json: {exc}"], warnings

    if not status.get("verified"):
        errors.append("Content has NOT been verified yet (verified != true). Verify content before publishing.")
    if not str(status.get("verified_by", "")).strip():
        errors.append("Verification record missing 'verified_by'.")
    if not str(status.get("verified_at", "")).strip():
        errors.append("Verification record missing 'verified_at'.")

    if config.get("publishing", {}).get("prevent_duplicate_publish", True) and status.get("published") is True:
        errors.append("This release draft was already published. Generate a new release or reset output before sending again.")

    if in_path.exists() and status.get("input_hash") != compute_sha256(in_path):
        errors.append("Input file changed after verification. Re-generate, validate, and re-verify.")
    if draft_path.exists() and status.get("draft_hash") != compute_sha256(draft_path):
        errors.append("Draft Markdown changed after verification. Re-validate and re-verify.")
    if html_path.exists() and status.get("html_hash") != compute_sha256(html_path):
        errors.append("Draft HTML changed after verification. Re-render, re-validate, and re-verify.")
    if draft_path.exists():
        parsed_out = parse_output_document(draft_path)
        current_shot_hashes = collect_referenced_screenshots(parsed_out["sections"], config, base)
        recorded_shot_hashes = status.get("screenshot_hashes") or {}
        if current_shot_hashes != recorded_shot_hashes:
            errors.append("Referenced UI screenshot(s) changed after verification. Re-render and re-verify.")

    return len(errors) == 0, errors, warnings


def run_validation(
    stage: str,
    input_override: Optional[Path] = None,
    output_override: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run requested validation stage ('input', 'output', or 'all')."""
    root = get_project_root()
    config = load_config(root)
    paths_cfg = config.get("paths", {})

    input_path = input_override or (root / paths_cfg.get("input_file", "02_input/release_input form.md"))
    output_path = output_override or (root / paths_cfg.get("draft_markdown", "04_output/release_email_draft.md"))
    prompt_path = root / paths_cfg.get("prompt_file", "01_prompt/PROMPT_DO_NOT_TOUCH.md")

    results: Dict[str, Any] = {"stage": stage, "passed": True, "checks": {}}

    if not prompt_path.exists() or prompt_path.stat().st_size == 0:
        results["passed"] = False
        results["checks"]["prompt_integrity"] = {
            "passed": False,
            "errors": [f"Locked prompt file missing or empty: {prompt_path}"],
            "warnings": [],
        }

    if stage in {"input", "all"}:
        ok, errs, warns = validate_input(input_path, config)
        results["checks"]["input"] = {"passed": ok, "errors": errs, "warnings": warns}
        if not ok:
            results["passed"] = False

    if stage in {"output", "all"}:
        ok, errs, warns = validate_output(output_path, input_path, config, root)
        results["checks"]["output"] = {"passed": ok, "errors": errs, "warnings": warns}
        if not ok:
            results["passed"] = False

    if stage == "all":
        ok, errs, warns = validate_verification(config, input_path, root)
        results["checks"]["verification"] = {"passed": ok, "errors": errs, "warnings": warns}
        if not ok:
            results["passed"] = False

    return results


def main() -> int:
    parser = argparse.ArgumentParser(
        description="MioSalon Release Email — Locked Input/Output Validation Layer"
    )
    parser.add_argument(
        "--stage",
        choices=["input", "output", "all"],
        required=True,
        help="Validation gate to run: input, output, or all (includes verification gate).",
    )
    parser.add_argument("--input", type=Path, default=None, help="Optional override path for release input markdown.")
    parser.add_argument("--output", type=Path, default=None, help="Optional override path for draft output markdown.")
    parser.add_argument("--json", action="store_true", help="Print structured JSON output.")
    args = parser.parse_args()

    res = run_validation(args.stage, args.input, args.output)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        status_label = "PASSED" if res["passed"] else "FAILED"
        print(f"=== Validation Stage '{args.stage}': {status_label} ===")
        for check_name, check_data in res["checks"].items():
            mark = "PASS" if check_data["passed"] else "FAIL"
            print(f"\n[{mark}] {check_name.upper()}")
            for err in check_data["errors"]:
                print(f"  - ERROR: {err}")
            for warn in check_data["warnings"]:
                print(f"  - WARN: {warn}")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
