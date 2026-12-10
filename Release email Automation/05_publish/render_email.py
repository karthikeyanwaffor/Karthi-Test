#!/usr/bin/env python3
"""
Render validated 04_output/release_email_draft.md into:
- 04_output/release_email_draft.html (local browser preview HTML)
- 04_output/release_email_cid.html   (email-ready HTML with cid: inline image refs)
- 04_output/inline_assets/           (staged RFC-safe inline screenshot files)
- 04_output/release_email_draft.txt  (clean plain-text alternative)
- 04_output/publish_payload.json     (structured payload for SMTP / Gmail plugin)
"""

import argparse
import html
import json
import mimetypes
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "03_validation"))

import validate_DO_NOT_TOUCH as validator  # noqa: E402


INLINE_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
INLINE_CODE_RE = re.compile(r"`([^`]+?)`")
BULLET_RE = re.compile(r"^\s*[-*]\s+(.+)$")
NUMBERED_RE = re.compile(r"^\s*\d+\.\s+(.+)$")


def _format_inline_html(text: str) -> str:
    """Escape HTML and convert **bold** and `code` spans safely."""
    escaped = html.escape(text, quote=True)
    escaped = INLINE_CODE_RE.sub(
        r'<code style="background:#f1f5f9;color:#0f172a;padding:1px 5px;border-radius:4px;font-family:Menlo,Monaco,monospace;font-size:13px;">\1</code>',
        escaped,
    )
    escaped = INLINE_BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    return escaped


def markdown_block_to_html(md_text: str) -> str:
    """Convert lightweight Markdown (paragraphs, bullets, numbered lists) to inline-styled HTML."""
    lines = md_text.strip().splitlines()
    chunks: List[str] = []
    para_buf: List[str] = []
    list_type: Optional[str] = None
    list_items: List[str] = []

    def flush_para() -> None:
        if para_buf:
            joined = " ".join(para_buf).strip()
            chunks.append(
                f'<p style="margin:0 0 10px 0;line-height:1.6;color:#334155;font-size:14px;">{_format_inline_html(joined)}</p>'
            )
            para_buf.clear()

    def flush_list() -> None:
        nonlocal list_type
        if list_items and list_type:
            tag = list_type
            items_html = "".join(
                f'<li style="margin:0 0 6px 0;line-height:1.55;color:#334155;font-size:14px;">{_format_inline_html(item)}</li>'
                for item in list_items
            )
            chunks.append(f'<{tag} style="margin:0 0 10px 0;padding-left:20px;">{items_html}</{tag}>')
            list_items.clear()
            list_type = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            flush_para()
            flush_list()
            continue

        b_match = BULLET_RE.match(raw_line)
        n_match = NUMBERED_RE.match(raw_line)

        if b_match:
            flush_para()
            if list_type == "ol":
                flush_list()
            list_type = "ul"
            list_items.append(b_match.group(1).strip())
        elif n_match:
            flush_para()
            if list_type == "ul":
                flush_list()
            list_type = "ol"
            list_items.append(n_match.group(1).strip())
        else:
            flush_list()
            para_buf.append(stripped)

    flush_para()
    flush_list()
    return "\n".join(chunks)


def stage_inline_assets(
    sections: Dict[str, str],
    config: Dict[str, Any],
) -> Tuple[Dict[str, Dict[str, str]], List[Dict[str, Any]]]:
    """Copy referenced screenshots into 04_output/inline_assets/ and return src maps + metadata."""
    paths_cfg = config.get("paths", {})
    assets_dir = ROOT_DIR / paths_cfg.get("inline_assets_dir", "04_output/inline_assets")
    if assets_dir.exists():
        shutil.rmtree(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)

    asset_map: Dict[str, Dict[str, str]] = {}
    inline_images: List[Dict[str, Any]] = []
    copied_cids: Dict[str, str] = {}

    for heading in validator.REQUIRED_OUTPUT_HEADINGS:
        body = sections.get(heading, "")
        for caption, raw_path in validator.extract_section_images(body):
            resolved = validator.resolve_screenshot_path(raw_path, config, ROOT_DIR)
            if resolved is None or not resolved.exists():
                continue
            safe_name = validator.make_safe_cid_filename(resolved.name)
            if safe_name in copied_cids and copied_cids[safe_name] != resolved.name:
                stem = Path(safe_name).stem
                suffix = Path(safe_name).suffix
                safe_name = f"{stem}_{len(copied_cids)}{suffix}"
            copied_cids[safe_name] = resolved.name

            staged_path = assets_dir / safe_name
            if not staged_path.exists():
                shutil.copy2(resolved, staged_path)

            mime_type, _ = mimetypes.guess_type(staged_path.name)
            mime_type = mime_type or "image/png"

            key = f"{heading}::{raw_path}"
            asset_map[key] = {
                "preview_src": f"inline_assets/{safe_name}",
                "cid_src": f"cid:{safe_name}",
                "safe_filename": safe_name,
                "original_filename": resolved.name,
            }
            inline_images.append(
                {
                    "section": heading,
                    "caption": caption,
                    "original_filename": resolved.name,
                    "safe_filename": safe_name,
                    "cid": safe_name,
                    "mime_type": mime_type,
                    "asset_path": str(staged_path),
                    "sha256": validator.compute_sha256(staged_path),
                }
            )
    return asset_map, inline_images


def _render_section_with_images(
    section_heading: str,
    md_text: str,
    asset_map: Dict[str, Dict[str, str]],
    use_cid: bool,
) -> str:
    """Render prose HTML plus any inline screenshots placed at the end of the section."""
    prose = validator.strip_image_tags(md_text)
    prose_html = markdown_block_to_html(prose)
    images = validator.extract_section_images(md_text)
    if not images:
        return prose_html

    blocks = [prose_html] if prose_html else []
    for caption, raw_path in images:
        info = asset_map.get(f"{section_heading}::{raw_path}")
        if not info:
            continue
        src = info["cid_src"] if use_cid else info["preview_src"]
        escaped_cap = html.escape(caption, quote=True)
        escaped_src = html.escape(src, quote=True)
        blocks.append(
            f'<div style="margin-top:12px;background-color:#ffffff;border:1px solid #cbd5e1;border-radius:6px;padding:8px;">'
            f'<img src="{escaped_src}" alt="{escaped_cap}" style="display:block;max-width:100%;height:auto;border-radius:4px;border:1px solid #e2e8f0;" />'
            f'<div style="margin-top:6px;font-size:12px;color:#475569;font-style:italic;">{escaped_cap}</div>'
            f"</div>"
        )
    return "\n".join(blocks)


def build_html_email(
    parsed: Dict[str, Any],
    asset_map: Dict[str, Dict[str, str]],
    use_cid: bool = False,
) -> str:
    """Build executive-grade MioSalon release email HTML from the 11 canonical sections."""
    sections = parsed["sections"]
    release_type = parsed.get("release_type", "Enhancement")
    profile = validator.get_release_type_profile(release_type)
    s4_label = html.escape(profile["section4_label"])
    s4_style = profile["section4_style"]
    s5_label = html.escape(profile["section5_label"])
    s5_style = profile["section5_style"]
    escaped_rt = html.escape(release_type)

    subject = html.escape(sections.get("1. Release Subject", "").strip())
    release_date = html.escape(parsed.get("release_date", "").strip())
    greeting = _format_inline_html(sections.get("2. Greeting", "").strip())

    overview_html = _render_section_with_images("3. Enhancement Overview", sections.get("3. Enhancement Overview", ""), asset_map, use_cid)
    previous_html = _render_section_with_images("4. Previous Functionality", sections.get("4. Previous Functionality", ""), asset_map, use_cid)
    enhanced_html = _render_section_with_images("5. Enhanced Functionality", sections.get("5. Enhanced Functionality", ""), asset_map, use_cid)
    permission_html = _render_section_with_images("6. Staff Permission", sections.get("6. Staff Permission", ""), asset_map, use_cid)
    plans_html = _render_section_with_images("7. MioSalon Package (Plans)", sections.get("7. MioSalon Package (Plans)", ""), asset_map, use_cid)
    note_html = _render_section_with_images("8. Important Note", sections.get("8. Important Note", ""), asset_map, use_cid)
    action_html = _render_section_with_images("9. Action", sections.get("9. Action", ""), asset_map, use_cid)
    closing_html = markdown_block_to_html(sections.get("10. Closing", ""))

    footer_signoff = html.escape(parsed.get("footer_signoff", "").strip())
    footer_name = html.escape(parsed.get("footer_name", "").strip())
    footer_role = html.escape(parsed.get("footer_role", "").strip())
    footer_org = html.escape(parsed.get("footer_org", "").strip())

    signoff_html = (
        f'<div style="color:#475569;margin-bottom:6px;">{footer_signoff}</div>'
        if footer_signoff
        else ""
    )
    org_html = (
        f'<div style="color:#64748b;font-size:13px;">{footer_org}</div>'
        if footer_org
        else ""
    )

    has_perm = not validator.is_section_omitted(sections.get("6. Staff Permission", ""))
    has_plans = not validator.is_section_omitted(sections.get("7. MioSalon Package (Plans)", ""))
    has_note = not validator.is_section_omitted(sections.get("8. Important Note", ""))

    perm_has_img = bool(validator.extract_section_images(sections.get("6. Staff Permission", "")))
    plans_has_img = bool(validator.extract_section_images(sections.get("7. MioSalon Package (Plans)", "")))

    def _card(title: str, inner_html: str) -> str:
        return (
            f'<div style="background-color:#ffffff;border:1px solid #e2e8f0;border-radius:6px;padding:14px 16px;margin-bottom:14px;">'
            f'<div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;color:#334155;margin-bottom:6px;">{title}</div>'
            f"{inner_html}</div>"
        )

    if has_perm and has_plans and not perm_has_img and not plans_has_img:
        access_cards_html = f"""
              <!-- Staff Permission & MioSalon Package -->
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:18px;">
                <tr>
                  <td width="50%" valign="top" style="padding-right:7px;">
                    <div style="background-color:#ffffff;border:1px solid #e2e8f0;border-radius:6px;padding:12px 14px;">
                      <div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;color:#334155;margin-bottom:6px;">
                        Staff Permission
                      </div>
                      {permission_html}
                    </div>
                  </td>
                  <td width="50%" valign="top" style="padding-left:7px;">
                    <div style="background-color:#ffffff;border:1px solid #e2e8f0;border-radius:6px;padding:12px 14px;">
                      <div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;color:#334155;margin-bottom:6px;">
                        MioSalon Package (Plans)
                      </div>
                      {plans_html}
                    </div>
                  </td>
                </tr>
              </table>"""
    else:
        cards: List[str] = []
        if has_perm:
            cards.append(_card("Staff Permission", permission_html))
        if has_plans:
            cards.append(_card("MioSalon Package (Plans)", plans_html))
        access_cards_html = "\n              ".join(cards)

    note_card_html = (
        f"""<!-- Important Note -->
              <div style="background-color:#fffbeb;border:1px solid #fde68a;border-left:4px solid #d97706;border-radius:6px;padding:14px 16px;margin-bottom:14px;">
                <div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;color:#b45309;margin-bottom:6px;">
                  Important Note
                </div>
                {note_html}
              </div>"""
        if has_note
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{subject}</title>
</head>
<body style="margin:0;padding:0;background-color:#f8fafc;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#f8fafc;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="660" cellspacing="0" cellpadding="0" style="max-width:660px;width:100%;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
          <!-- Header -->
          <tr>
            <td style="background-color:#1e1b4b;padding:20px 28px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td style="color:#ffffff;font-size:18px;font-weight:700;letter-spacing:0.2px;">
                    MioSalon &middot; Daily Release Update
                  </td>
                  <td align="right" style="color:#c7d2fe;font-size:12px;font-weight:600;">
                    {escaped_rt} &middot; {release_date}
                  </td>
                </tr>
              </table>
              <div style="margin-top:8px;color:#e0e7ff;font-size:15px;font-weight:600;line-height:1.4;">
                {subject}
              </div>
            </td>
          </tr>

          <!-- Body -->
          <tr>
            <td style="padding:28px;">
              <!-- Greeting -->
              <p style="margin:0 0 14px 0;font-size:15px;font-weight:600;color:#0f172a;">
                {greeting}
              </p>

              <!-- Enhancement Overview -->
              <div style="margin-bottom:20px;">
                {overview_html}
              </div>

              <!-- Section 4 (Previous Behavior / Reported Issue) -->
              <div style="background-color:{s4_style['bg']};border:1px solid {s4_style['border']};border-left:4px solid {s4_style['accent']};border-radius:6px;padding:14px 16px;margin-bottom:14px;">
                <div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;color:{s4_style['title']};margin-bottom:8px;">
                  {s4_label}
                </div>
                {previous_html}
              </div>

              <!-- Section 5 (Enhanced / Fixed Behavior) -->
              <div style="background-color:{s5_style['bg']};border:1px solid {s5_style['border']};border-left:4px solid {s5_style['accent']};border-radius:6px;padding:14px 16px;margin-bottom:18px;">
                <div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;color:{s5_style['title']};margin-bottom:8px;">
                  {s5_label}
                </div>
                {enhanced_html}
              </div>

              {access_cards_html}

              {note_card_html}

              <!-- Action -->
              <div style="background-color:#eff6ff;border:1px solid #bfdbfe;border-left:4px solid #2563eb;border-radius:6px;padding:14px 16px;margin-bottom:20px;">
                <div style="font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:0.5px;color:#1d4ed8;margin-bottom:6px;">
                  Action Required
                </div>
                {action_html}
              </div>

              <!-- Closing -->
              <div style="margin-bottom:20px;">
                {closing_html}
              </div>

              <!-- Footer -->
              <div style="border-top:1px solid #cbd5e1;padding-top:14px;font-size:14px;line-height:1.55;color:#0f172a;">
                {signoff_html}
                <div style="font-weight:700;">{footer_name}</div>
                <div style="color:#475569;">{footer_role}</div>
                {org_html}
              </div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def _strip_markdown_emphasis(text: str) -> str:
    """Remove **bold** markers for clean plain-text email rendering."""
    return INLINE_BOLD_RE.sub(r"\1", text.strip())


def _render_section_plain_text(
    heading: str,
    md_text: str,
    asset_map: Dict[str, Dict[str, str]],
) -> str:
    """Render prose plus clean screenshot placeholders for plain-text fallback."""
    prose = _strip_markdown_emphasis(validator.strip_image_tags(md_text))
    imgs = validator.extract_section_images(md_text)
    if not imgs:
        return prose
    notes = []
    for caption, raw_path in imgs:
        info = asset_map.get(f"{heading}::{raw_path}")
        fname = info["original_filename"] if info else Path(raw_path).name
        notes.append(f"[Screenshot: {caption} ({fname})]")
    return f"{prose}\n\n" + "\n".join(notes)


def build_plain_text_email(
    parsed: Dict[str, Any],
    asset_map: Dict[str, Dict[str, str]],
) -> str:
    """Build clean plain-text email fallback from the 11 canonical sections."""
    sections = parsed["sections"]
    release_type = parsed.get("release_type", "Enhancement")
    profile = validator.get_release_type_profile(release_type)
    s4_heading = profile["section4_label"].upper()
    s5_heading = profile["section5_label"].upper()

    footer_lines = [
        parsed.get("footer_signoff", "").strip(),
        parsed.get("footer_name", "").strip(),
        parsed.get("footer_role", "").strip(),
        parsed.get("footer_org", "").strip(),
    ]

    parts = [
        f"Subject: {_strip_markdown_emphasis(sections.get('1. Release Subject', ''))}",
        f"Release Type: {release_type}",
        f"Release Date: {parsed.get('release_date', '').strip()}",
        "",
        _strip_markdown_emphasis(sections.get("2. Greeting", "")),
        "",
        _render_section_plain_text("3. Enhancement Overview", sections.get("3. Enhancement Overview", ""), asset_map),
        "",
        s4_heading,
        "-" * len(s4_heading),
        _render_section_plain_text("4. Previous Functionality", sections.get("4. Previous Functionality", ""), asset_map),
        "",
        s5_heading,
        "-" * len(s5_heading),
        _render_section_plain_text("5. Enhanced Functionality", sections.get("5. Enhanced Functionality", ""), asset_map),
        "",
        "STAFF PERMISSION",
        "----------------",
        _render_section_plain_text("6. Staff Permission", sections.get("6. Staff Permission", ""), asset_map),
    ]
    if not validator.is_section_omitted(sections.get("7. MioSalon Package (Plans)", "")):
        parts.extend([
            "",
            "MIOSALON PACKAGE (PLANS)",
            "------------------------",
            _render_section_plain_text("7. MioSalon Package (Plans)", sections.get("7. MioSalon Package (Plans)", ""), asset_map),
        ])
    if not validator.is_section_omitted(sections.get("8. Important Note", "")):
        parts.extend([
            "",
            "IMPORTANT NOTE",
            "--------------",
            _render_section_plain_text("8. Important Note", sections.get("8. Important Note", ""), asset_map),
        ])
    parts.extend([
        "",
        "ACTION REQUIRED",
        "---------------",
        _render_section_plain_text("9. Action", sections.get("9. Action", ""), asset_map),
        "",
        _strip_markdown_emphasis(sections.get("10. Closing", "")),
        "",
        "---------------------------",
        "\n".join(line for line in footer_lines if line),
    ])
    return "\n".join(parts).strip() + "\n"


def render_all(draft_override: Optional[Path] = None) -> Dict[str, Any]:
    """Render HTML, CID HTML, plain text, inline assets, and publish payload JSON."""
    config = validator.load_config(ROOT_DIR)
    paths_cfg = config.get("paths", {})

    draft_path = draft_override or (ROOT_DIR / paths_cfg.get("draft_markdown", "04_output/release_email_draft.md"))
    html_path = ROOT_DIR / paths_cfg.get("draft_html", "04_output/release_email_draft.html")
    cid_html_path = ROOT_DIR / paths_cfg.get("draft_cid_html", "04_output/release_email_cid.html")
    txt_path = ROOT_DIR / paths_cfg.get("draft_text", "04_output/release_email_draft.txt")
    payload_path = ROOT_DIR / paths_cfg.get("publish_payload", "04_output/publish_payload.json")

    if not draft_path.exists():
        raise FileNotFoundError(f"Draft markdown not found: {draft_path}")

    parsed = validator.parse_output_document(draft_path)
    defaults = config.get("email_defaults", {})
    if not parsed.get("footer_signoff"):
        parsed["footer_signoff"] = defaults.get("default_footer_signoff", "").strip()
    if not parsed.get("footer_org"):
        parsed["footer_org"] = defaults.get("default_footer_org", "").strip()

    asset_map, inline_images = stage_inline_assets(parsed["sections"], config)

    preview_html = build_html_email(parsed, asset_map, use_cid=False)
    cid_html = build_html_email(parsed, asset_map, use_cid=True)
    txt_content = build_plain_text_email(parsed, asset_map)

    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(preview_html, encoding="utf-8")
    cid_html_path.write_text(cid_html, encoding="utf-8")
    txt_path.write_text(txt_content, encoding="utf-8")

    subject = parsed["sections"].get("1. Release Subject", "").strip()
    payload = {
        "to": parsed["to"],
        "cc": parsed["cc"],
        "subject": subject,
        "release_date": parsed["release_date"],
        "text_body": txt_content,
        "html_body": preview_html,
        "cid_html_body": cid_html,
        "cid_html_path": str(cid_html_path),
        "inline_images": inline_images,
        "source_input_hash": parsed["source_input_hash"],
        "draft_hash": parsed["draft_hash"],
        "html_hash": validator.compute_sha256(html_path),
    }
    payload_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return {
        "html_path": str(html_path),
        "cid_html_path": str(cid_html_path),
        "txt_path": str(txt_path),
        "payload_path": str(payload_path),
        "inline_images_count": len(inline_images),
        "payload": payload,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render MioSalon release email draft to HTML, CID HTML, text, and payload JSON.")
    parser.add_argument("--draft", type=Path, default=None, help="Optional path to draft markdown.")
    args = parser.parse_args()

    result = render_all(args.draft)
    print(f"Rendered HTML:      {result['html_path']}")
    print(f"Rendered CID HTML:  {result['cid_html_path']}")
    print(f"Rendered Text:      {result['txt_path']}")
    print(f"Inline Images:      {result['inline_images_count']}")
    print(f"Publish Payload:    {result['payload_path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
