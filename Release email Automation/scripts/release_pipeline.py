#!/usr/bin/env python3
"""
MioSalon Release Email Automation — Unified Pipeline CLI
========================================================
Orchestrates:
1. init-input       Reset 02_input/release_input form.md from template
2. validate-input   Run locked input validation
3. generate         Generate 11-section draft (AI or structured) + render + validate output
4. validate-output  Run locked output validation
5. render           Render HTML / plain-text / payload JSON from draft markdown
6. preview          Display formatted draft summary and optional browser preview
7. verify           Sign off content verification with tamper-proof file hashes
8. publish          Enforce all gates, send email, and archive release bundle
9. run              Interactive end-to-end flow (generate -> preview -> verify -> publish)
"""

import argparse
import base64
import datetime
import getpass
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "03_validation"))
sys.path.insert(0, str(ROOT_DIR / "05_publish"))

import publish_email  # noqa: E402
import render_email  # noqa: E402
import validate_DO_NOT_TOUCH as validator  # noqa: E402


CODE_FENCE_RE = re.compile(r"^```(?:markdown|md)?\s*\n(.*?)\n```\s*$", flags=re.DOTALL)


def _write_unverified_status(config: Dict[str, Any], input_path: Path) -> None:
    """Reset verification_status.json whenever a fresh draft is generated."""
    paths_cfg = config.get("paths", {})
    status_path = ROOT_DIR / paths_cfg.get("verification_status", "04_output/verification_status.json")
    draft_path = ROOT_DIR / paths_cfg.get("draft_markdown", "04_output/release_email_draft.md")
    html_path = ROOT_DIR / paths_cfg.get("draft_html", "04_output/release_email_draft.html")

    shot_hashes: Dict[str, str] = {}
    if draft_path.exists():
        parsed_out = validator.parse_output_document(draft_path)
        shot_hashes = validator.collect_referenced_screenshots(parsed_out["sections"], config, ROOT_DIR)

    status_data = {
        "verified": False,
        "verified_by": None,
        "verified_at": None,
        "published": False,
        "published_at": None,
        "input_hash": validator.compute_sha256(input_path) if input_path.exists() else None,
        "draft_hash": validator.compute_sha256(draft_path) if draft_path.exists() else None,
        "html_hash": validator.compute_sha256(html_path) if html_path.exists() else None,
        "screenshot_hashes": shot_hashes,
    }
    status_path.parent.mkdir(parents=True, exist_ok=True)
    status_path.write_text(json.dumps(status_data, indent=2), encoding="utf-8")


LEADIN_RE = re.compile(
    r"^(?:in\s+miosalon,\s*)?(?:we\s+have\s+|we\s+|this\s+(?:release|update)\s+)?"
    r"(?:(?:resolved|fixed)\s+(?:an?|the)\s+(?:bug|issue)\s+(?:in|where|with|on)\s+|"
    r"(?:enhanced|updated|improved|added|introduced|enabled|fixed|resolved)\s+(?:the\s+)?(?:miosalon\s+)?)",
    flags=re.IGNORECASE,
)
TRAILING_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "by", "for", "from", "in",
    "is", "of", "on", "or", "so", "that", "the", "to", "when", "which", "with",
}


def _trim_headline(text: str, max_len: int) -> str:
    """Shorten headline cleanly on a clause or word boundary without dangling fragments."""
    clean = " ".join(text.split()).rstrip(".")
    if len(clean) <= max_len:
        return clean
    sliced = clean[: max_len + 1].rsplit(" ", 1)[0]
    for sep in (" — ", "; ", ", ", " and ", " which "):
        idx = sliced.rfind(sep)
        if idx >= max(35, int(max_len * 0.5)):
            sliced = sliced[:idx]
            break
    words = sliced.split()
    while len(words) > 3 and words[-1].lower().strip(",;:-") in TRAILING_STOPWORDS:
        words.pop()
    return " ".join(words).rstrip(",;:-")


def _auto_generate_subject(enhancement_key: str, overview: str, enhanced: str, prefix: str) -> str:
    """Synthesize a concise Release Subject from Enhancement Key and input overview/details."""
    first_sentence = re.split(r"[.!?\n]", overview.strip(), maxsplit=1)[0].strip()
    stripped = LEADIN_RE.sub("", first_sentence).strip()
    candidate = stripped if len(stripped) >= 15 else first_sentence

    if not candidate and enhanced.strip():
        first_bullet = re.sub(r"^\s*[-*]\s*", "", enhanced.strip().splitlines()[0]).strip()
        candidate = first_bullet

    if candidate:
        candidate = candidate[0].upper() + candidate[1:]

    key = enhancement_key.strip()
    has_key = bool(key and key.upper() != "AUTO")
    prefix_part = f"{prefix} " if prefix else ""
    max_total = 135

    if has_key:
        if key.lower() in candidate.lower():
            body = _trim_headline(candidate, max_total - len(prefix_part))
        else:
            budget = max(25, max_total - len(prefix_part) - len(key) - 2)
            summary = _trim_headline(candidate, budget)
            body = f"{key}: {summary}" if summary else key
    else:
        body = _trim_headline(candidate, max_total - len(prefix_part))

    return f"{prefix_part}{body}".strip()


def _normalize_subject(raw_subject: str, prefix: str) -> str:
    subj = " ".join(raw_subject.splitlines()).strip()
    if prefix and not subj.lower().startswith(prefix.lower()):
        return f"{prefix} {subj}"
    return subj


SECTION_BY_NUM = {
    "3": "3. Enhancement Overview",
    "4": "4. Previous Functionality",
    "5": "5. Enhanced Functionality",
    "6": "6. Staff Permission",
    "7": "7. MioSalon Package (Plans)",
    "8": "8. Important Note",
    "9": "9. Action",
}


def _load_placement_map(shots_dir: Path) -> Dict[str, str]:
    map_file = shots_dir / "placement.json"
    if not map_file.exists():
        return {}
    try:
        data = json.loads(map_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _guess_screenshot_section(filename: str, placement_map: Dict[str, str]) -> str:
    """Choose target email section for a screenshot in structured CLI mode."""
    mapped = str(placement_map.get(filename, "")).strip()
    if mapped in SECTION_BY_NUM:
        return SECTION_BY_NUM[mapped]
    if mapped in validator.SCREENSHOT_ALLOWED_SECTIONS:
        return mapped

    low = filename.lower()
    prefix_match = re.match(r"^([3-9])[_.\-\s]", low)
    if prefix_match:
        return SECTION_BY_NUM[prefix_match.group(1)]
    if any(tok in low for tok in ("prev", "before", "old", "bug", "issue", "error")):
        return "4. Previous Functionality"
    if any(tok in low for tok in ("fix", "fixed", "resolved", "enh", "after")):
        return "5. Enhanced Functionality"
    if any(tok in low for tok in ("perm", "role", "access")):
        return "6. Staff Permission"
    if any(tok in low for tok in ("plan", "package", "pricing")):
        return "7. MioSalon Package (Plans)"
    if any(tok in low for tok in ("note", "warn", "alert", "required")):
        return "8. Important Note"
    if any(tok in low for tok in ("action", "step", "enable", "config")):
        return "9. Action"
    if any(tok in low for tok in ("overview", "summary")):
        return "3. Enhancement Overview"
    return "5. Enhanced Functionality"


def _format_screenshot_caption(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"^[3-9][_.\-\s]+", "", stem)
    cleaned = re.sub(r"[_-]+", " ", stem).strip()
    return (cleaned[0].upper() + cleaned[1:]) if len(cleaned) >= 3 else f"UI Reference ({filename})"


def _collect_structured_screenshots(config: Dict[str, Any]) -> Dict[str, List[str]]:
    """Build {section_heading: [markdown image lines]} from ui_screenshots/."""
    shots_dir = validator.get_screenshots_dir(config, ROOT_DIR)
    shots, _ = validator.list_screenshot_entries(config, ROOT_DIR)
    if not shots:
        return {}

    rel_dir = config.get("paths", {}).get("screenshots_dir", "ui_screenshots").strip("/")
    placement_map = _load_placement_map(shots_dir)
    grouped: Dict[str, List[str]] = {}
    for shot in shots:
        target_sec = _guess_screenshot_section(shot.name, placement_map)
        caption = _format_screenshot_caption(shot.name)
        encoded_name = urllib.parse.quote(shot.name)
        grouped.setdefault(target_sec, []).append(f"![{caption}](../{rel_dir}/{encoded_name})")
    return grouped


def _with_screenshots(body: str, heading: str, grouped: Dict[str, List[str]]) -> str:
    tags = grouped.get(heading, [])
    if not tags:
        return body
    return f"{body.rstrip()}\n\n" + "\n\n".join(tags)


def _generate_structured_draft(parsed_in: Dict[str, Any], config: Dict[str, Any]) -> str:
    """Build deterministic 11-section canonical draft directly from validated input."""
    defaults = config.get("email_defaults", {})
    release_type = parsed_in.get("release_type") or defaults.get("default_release_type", "Enhancement")
    profile = validator.get_release_type_profile(release_type)
    prefix = profile["subject_prefix"]
    raw_subject = parsed_in["subject"].strip()
    if raw_subject.upper() == "AUTO":
        subject = _auto_generate_subject(
            parsed_in.get("enhancement_key", "AUTO"),
            parsed_in.get("overview", ""),
            parsed_in.get("enhanced", ""),
            prefix,
        )
    else:
        subject = _normalize_subject(raw_subject, prefix)
    now_iso = datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat()
    to_str = ", ".join(parsed_in["to"])
    cc_str = ", ".join(parsed_in["cc"])

    grouped_shots = _collect_structured_screenshots(config)

    footer_lines = []
    if parsed_in.get("footer_signoff"):
        footer_lines.append(parsed_in["footer_signoff"])
    footer_lines.append(f"**{parsed_in['footer_name']}**")
    footer_lines.append(parsed_in["footer_role"])
    if parsed_in.get("footer_org"):
        footer_lines.append(parsed_in["footer_org"])
    footer_block = "\n".join(footer_lines)

    optional_blocks = []
    if not validator.is_section_omitted(parsed_in["package_plans"]) or grouped_shots.get("7. MioSalon Package (Plans)"):
        optional_blocks.append(
            f"## 7. MioSalon Package (Plans)\n{_with_screenshots(parsed_in['package_plans'], '7. MioSalon Package (Plans)', grouped_shots)}\n"
        )
    if not validator.is_section_omitted(parsed_in["important_note"]) or grouped_shots.get("8. Important Note"):
        optional_blocks.append(
            f"## 8. Important Note\n{_with_screenshots(parsed_in['important_note'], '8. Important Note', grouped_shots)}\n"
        )
    optional_section_text = "\n" + "\n".join(optional_blocks) if optional_blocks else ""

    return f"""<!-- EMAIL_META_START
to: {to_str}
cc: {cc_str}
release_date: {parsed_in['release_date']}
release_type: {release_type}
subject: {subject}
source_input_hash: {parsed_in['input_hash']}
generated_at: {now_iso}
generator_mode: structured
EMAIL_META_END -->

## 1. Release Subject
{subject}

## 2. Greeting
{parsed_in['greeting']}

## 3. Enhancement Overview
{_with_screenshots(parsed_in['overview'], '3. Enhancement Overview', grouped_shots)}

## 4. Previous Functionality
{_with_screenshots(parsed_in['previous'], '4. Previous Functionality', grouped_shots)}

## 5. Enhanced Functionality
{_with_screenshots(parsed_in['enhanced'], '5. Enhanced Functionality', grouped_shots)}

## 6. Staff Permission
{_with_screenshots(parsed_in['staff_permission'], '6. Staff Permission', grouped_shots)}
{optional_section_text}
## 9. Action
{_with_screenshots(parsed_in['action'], '9. Action', grouped_shots)}

## 10. Closing
{parsed_in['closing']}

## 11. Footer
{footer_block}
"""


def _build_ai_prompt_payload(prompt_text: str, parsed_in: Dict[str, Any], config: Dict[str, Any]) -> str:
    """Assemble strict user message containing resolved input + exact metadata values."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat()
    defaults = config.get("email_defaults", {})
    release_type = parsed_in.get("release_type") or defaults.get("default_release_type", "Enhancement")
    profile = validator.get_release_type_profile(release_type)
    shots, _ = validator.list_screenshot_entries(config, ROOT_DIR)
    rel_dir = config.get("paths", {}).get("screenshots_dir", "ui_screenshots").strip("/")
    resolved_payload = {
        "to": parsed_in["to"],
        "cc": parsed_in["cc"],
        "release_date": parsed_in["release_date"],
        "release_type": release_type,
        "subject_prefix": profile["subject_prefix"],
        "section_framing": {
            "section_3": profile["section3_label"],
            "section_4": profile["section4_label"],
            "section_5": profile["section5_label"],
        },
        "source_input_hash": parsed_in["input_hash"],
        "generated_at": now_iso,
        "available_screenshots": [
            {
                "filename": s.name,
                "markdown_ref": f"../{rel_dir}/{urllib.parse.quote(s.name)}",
            }
            for s in shots
        ],
        "sections": {
            "enhancement_or_issue_key": parsed_in.get("enhancement_key", "AUTO"),
            "1_release_subject": (
                "AUTO (generate concisely from enhancement_key + enhancement_overview + enhanced_functionality)"
                if parsed_in["subject"].strip().upper() == "AUTO"
                else parsed_in["subject"]
            ),
            "2_greeting": parsed_in["greeting"],
            "3_enhancement_overview": parsed_in["overview"],
            "4_previous_functionality": parsed_in["previous"],
            "5_enhanced_functionality": parsed_in["enhanced"],
            "6_staff_permission": parsed_in["staff_permission"],
            "7_miosalon_package_plans": (
                "OMIT_SECTION" if validator.is_section_omitted(parsed_in["package_plans"]) else parsed_in["package_plans"]
            ),
            "8_important_note": (
                "OMIT_SECTION" if validator.is_section_omitted(parsed_in["important_note"]) else parsed_in["important_note"]
            ),
            "9_action": parsed_in["action"],
            "10_closing": parsed_in["closing"],
            "11_footer_signoff": parsed_in.get("footer_signoff", ""),
            "11_footer_name": parsed_in["footer_name"],
            "11_footer_role": parsed_in["footer_role"],
            "11_footer_org": parsed_in.get("footer_org", ""),
        },
    }
    return (
        f"{prompt_text}\n\n"
        "---\n"
        "## Resolved Input Data (Use ONLY these facts and metadata values verbatim for hashes/emails):\n"
        f"```json\n{json.dumps(resolved_payload, indent=2)}\n```\n"
    )


def _call_gemini(full_prompt: str, api_key: str, image_paths: Optional[List[Path]] = None) -> str:
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    parts: List[Dict[str, Any]] = [{"text": full_prompt}]
    for img_path in image_paths or []:
        mime_type, _ = mimetypes.guess_type(img_path.name)
        parts.append(
            {
                "inline_data": {
                    "mime_type": mime_type or "image/png",
                    "data": base64.b64encode(img_path.read_bytes()).decode("ascii"),
                }
            }
        )
    body = json.dumps({"contents": [{"parts": parts}]}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


def _call_openai(full_prompt: str, api_key: str) -> str:
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip()
    url = "https://api.openai.com/v1/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": full_prompt}],
            "temperature": 0.2,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


def _generate_ai_draft(parsed_in: Dict[str, Any], config: Dict[str, Any]) -> str:
    publish_email.load_dotenv(ROOT_DIR / ".env")
    prompt_path = ROOT_DIR / config["paths"]["prompt_file"]
    prompt_text = prompt_path.read_text(encoding="utf-8")
    full_prompt = _build_ai_prompt_payload(prompt_text, parsed_in, config)
    shots, _ = validator.list_screenshot_entries(config, ROOT_DIR)

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()

    if gemini_key:
        raw_out = _call_gemini(full_prompt, gemini_key, image_paths=shots)
    elif openai_key:
        raw_out = _call_openai(full_prompt, openai_key)
    else:
        raise RuntimeError("AI mode requested, but neither GEMINI_API_KEY nor OPENAI_API_KEY is configured.")

    fenced = CODE_FENCE_RE.match(raw_out.strip())
    return (fenced.group(1).strip() if fenced else raw_out.strip()) + "\n"


def cmd_init_input(force: bool) -> int:
    config = validator.load_config(ROOT_DIR)
    paths_cfg = config.get("paths", {})
    template_path = ROOT_DIR / paths_cfg.get("input_template_file", "config/release_input.template.md")
    target_path = ROOT_DIR / paths_cfg.get("input_file", "02_input/release_input form.md")
    if target_path.exists() and not force:
        print(f"Input file already exists: {target_path}. Pass --force to reset from template.")
        return 1
    shutil.copy2(template_path, target_path)
    print(f"Initialized clean input file: {target_path}")
    return 0


def cmd_generate(mode: str, input_override: Optional[Path] = None) -> int:
    config = validator.load_config(ROOT_DIR)
    paths_cfg = config.get("paths", {})
    input_path = input_override or (ROOT_DIR / paths_cfg["input_file"])
    draft_path = ROOT_DIR / paths_cfg["draft_markdown"]

    in_res = validator.run_validation("input", input_override=input_path)
    if not in_res["passed"]:
        print("GENERATION BLOCKED — Input validation failed:", file=sys.stderr)
        for err in in_res["checks"].get("input", {}).get("errors", []):
            print(f"  - {err}", file=sys.stderr)
        return 1

    parsed_in = validator.parse_input_document(input_path, config)
    publish_email.load_dotenv(ROOT_DIR / ".env")
    has_ai_key = bool(os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("OPENAI_API_KEY", "").strip())

    chosen_mode = mode
    if mode == "auto":
        chosen_mode = "ai" if has_ai_key else "structured"

    print(f"Generating release email draft (mode={chosen_mode})...")
    draft_content = _generate_ai_draft(parsed_in, config) if chosen_mode == "ai" else _generate_structured_draft(parsed_in, config)

    draft_path.parent.mkdir(parents=True, exist_ok=True)
    draft_path.write_text(draft_content, encoding="utf-8")

    render_email.render_all(draft_path)
    _write_unverified_status(config, input_path)

    out_res = validator.run_validation("output", input_override=input_path, output_override=draft_path)
    if not out_res["passed"]:
        print("GENERATED OUTPUT FAILED VALIDATION:", file=sys.stderr)
        for err in out_res["checks"].get("output", {}).get("errors", []):
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"Draft generated, rendered, and validated: {draft_path}")
    print("Next step: preview and verify content before publishing.")
    return 0


def cmd_preview(open_browser: bool = False) -> int:
    config = validator.load_config(ROOT_DIR)
    paths_cfg = config.get("paths", {})
    txt_path = ROOT_DIR / paths_cfg["draft_text"]
    html_path = ROOT_DIR / paths_cfg["draft_html"]
    payload_path = ROOT_DIR / paths_cfg["publish_payload"]

    if not txt_path.exists() or not payload_path.exists():
        print("No rendered email draft found. Run 'generate' first.", file=sys.stderr)
        return 1

    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    print("=" * 72)
    print(f"TO:      {', '.join(payload['to'])}")
    print(f"CC:      {', '.join(payload.get('cc', [])) or 'None'}")
    print(f"SUBJECT: {payload['subject']}")
    print("=" * 72)
    print(txt_path.read_text(encoding="utf-8"))
    print("=" * 72)
    print(f"HTML Preview File: {html_path}")

    if open_browser and html_path.exists():
        subprocess.run(["open", str(html_path)], check=False)
    return 0


def cmd_verify(verifier: Optional[str], input_override: Optional[Path] = None) -> int:
    config = validator.load_config(ROOT_DIR)
    paths_cfg = config.get("paths", {})
    input_path = input_override or (ROOT_DIR / paths_cfg["input_file"])
    draft_path = ROOT_DIR / paths_cfg["draft_markdown"]
    html_path = ROOT_DIR / paths_cfg["draft_html"]
    status_path = ROOT_DIR / paths_cfg["verification_status"]

    in_res = validator.run_validation("input", input_override=input_path)
    out_res = validator.run_validation("output", input_override=input_path, output_override=draft_path)
    if not in_res["passed"] or not out_res["passed"]:
        print("VERIFICATION BLOCKED — Validation failed:", file=sys.stderr)
        for res in (in_res, out_res):
            for check_data in res["checks"].values():
                for err in check_data["errors"]:
                    print(f"  - {err}", file=sys.stderr)
        return 1

    verifier_name = (verifier or "").strip() or getpass.getuser()
    now_iso = datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat()
    parsed_out = validator.parse_output_document(draft_path)
    shot_hashes = validator.collect_referenced_screenshots(parsed_out["sections"], config, ROOT_DIR)
    status_data = {
        "verified": True,
        "verified_by": verifier_name,
        "verified_at": now_iso,
        "published": False,
        "published_at": None,
        "input_hash": validator.compute_sha256(input_path),
        "draft_hash": validator.compute_sha256(draft_path),
        "html_hash": validator.compute_sha256(html_path),
        "screenshot_hashes": shot_hashes,
    }
    status_path.write_text(json.dumps(status_data, indent=2), encoding="utf-8")
    print(f"Content VERIFIED by '{verifier_name}' at {now_iso}.")
    print("You can now run 'publish' to send the email.")
    return 0


def cmd_run(mode: str, dry_run: bool, verifier: Optional[str], input_override: Optional[Path]) -> int:
    if cmd_generate(mode, input_override=input_override) != 0:
        return 1
    if cmd_preview(open_browser=False) != 0:
        return 1

    answer = input("\nHave you verified the email content above? Type 'YES' to verify and publish: ").strip()
    if answer != "YES":
        print("Publish cancelled. Draft remains unverified.")
        return 1

    if cmd_verify(verifier, input_override=input_override) != 0:
        return 1

    return publish_email.publish(dry_run=dry_run, transport="smtp", input_override=input_override)


def main() -> int:
    parser = argparse.ArgumentParser(description="MioSalon Release Email Automation Pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-input", help="Initialize clean 02_input/release_input form.md from template.")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing release_input form.md.")

    p_vi = sub.add_parser("validate-input", help="Run locked input validation.")
    p_vi.add_argument("--input", type=Path, default=None)

    p_gen = sub.add_parser("generate", help="Generate draft email, render HTML/TXT, and validate output.")
    p_gen.add_argument("--mode", choices=["auto", "structured", "ai"], default="auto")
    p_gen.add_argument("--input", type=Path, default=None)

    p_vo = sub.add_parser("validate-output", help="Run locked output validation.")
    p_vo.add_argument("--input", type=Path, default=None)

    sub.add_parser("render", help="Render HTML, plain text, and publish payload from draft markdown.")

    p_prev = sub.add_parser("preview", help="Preview generated release email in terminal (and optionally browser).")
    p_prev.add_argument("--open", action="store_true", help="Open HTML preview in default browser.")

    p_ver = sub.add_parser("verify", help="Mark validated content as verified for publishing.")
    p_ver.add_argument("--by", default=None, help="Name of verifier.")
    p_ver.add_argument("--input", type=Path, default=None)

    p_pub = sub.add_parser("publish", help="Verify gates and publish email.")
    p_pub.add_argument("--dry-run", action="store_true")
    p_pub.add_argument("--transport", choices=["smtp", "gmail", "mark-sent"], default="smtp")
    p_pub.add_argument("--input", type=Path, default=None)

    p_run = sub.add_parser("run", help="Interactive end-to-end pipeline: generate -> preview -> verify -> publish.")
    p_run.add_argument("--mode", choices=["auto", "structured", "ai"], default="auto")
    p_run.add_argument("--dry-run", action="store_true")
    p_run.add_argument("--by", default=None)
    p_run.add_argument("--input", type=Path, default=None)

    args = parser.parse_args()

    if args.command == "init-input":
        return cmd_init_input(args.force)
    if args.command == "validate-input":
        res = validator.run_validation("input", input_override=args.input)
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1
    if args.command == "generate":
        return cmd_generate(args.mode, input_override=args.input)
    if args.command == "validate-output":
        res = validator.run_validation("output", input_override=args.input)
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1
    if args.command == "render":
        render_email.render_all()
        return 0
    if args.command == "preview":
        return cmd_preview(open_browser=args.open)
    if args.command == "verify":
        return cmd_verify(args.by, input_override=args.input)
    if args.command == "publish":
        return publish_email.publish(dry_run=args.dry_run, transport=args.transport, input_override=args.input)
    if args.command == "run":
        return cmd_run(args.mode, args.dry_run, args.by, args.input)
    return 1


if __name__ == "__main__":
    sys.exit(main())
