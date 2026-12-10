#!/usr/bin/env python3
"""
MioSalon Release Email Publisher
================================
Enforces ALL locked validation gates (input, output, and human verification)
before sending via SMTP or Gmail plugin (with inline CID screenshots), then archives.
"""

import argparse
import datetime
import json
import os
import re
import shutil
import smtplib
import ssl
import subprocess
import sys
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "03_validation"))

import validate_DO_NOT_TOUCH as validator  # noqa: E402


def load_dotenv(env_path: Path) -> None:
    """Load KEY=VALUE pairs from .env without overriding existing environment variables."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        if key and key not in os.environ:
            os.environ[key] = val


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (slug[:max_len].strip("-")) or "release"


def _send_smtp(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Send multipart email (with inline CID screenshots if present) via SMTP."""
    load_dotenv(ROOT_DIR / ".env")

    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587").strip())
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    smtp_from = os.environ.get("SMTP_FROM", "").strip() or smtp_user
    use_ssl = os.environ.get("SMTP_USE_SSL", "false").strip().lower() == "true"
    use_tls = os.environ.get("SMTP_USE_TLS", "true").strip().lower() == "true"

    missing = [name for name, val in [("SMTP_HOST", smtp_host), ("SMTP_USER", smtp_user), ("SMTP_PASS", smtp_pass)] if not val]
    if missing:
        raise RuntimeError(
            f"Missing SMTP configuration in environment/.env: {', '.join(missing)}. "
            "Copy .env.example to .env and fill your SMTP credentials (or use --transport gmail)."
        )

    inline_images: List[Dict[str, Any]] = payload.get("inline_images", [])
    html_to_send = payload.get("cid_html_body") or payload["html_body"]

    msg = EmailMessage()
    msg["Subject"] = payload["subject"]
    msg["From"] = smtp_from
    msg["To"] = ", ".join(payload["to"])
    if payload.get("cc"):
        msg["Cc"] = ", ".join(payload["cc"])

    msg.set_content(payload["text_body"])
    msg.add_alternative(html_to_send, subtype="html")

    if inline_images:
        html_part = msg.get_payload()[1]
        seen_cids = set()
        for img in inline_images:
            cid = img["cid"]
            if cid in seen_cids:
                continue
            seen_cids.add(cid)
            asset_path = Path(img["asset_path"])
            maintype, subtype = img["mime_type"].split("/", 1)
            html_part.add_related(
                asset_path.read_bytes(),
                maintype=maintype,
                subtype=subtype,
                cid=f"<{cid}>",
                filename=img["safe_filename"],
                disposition="inline",
            )

    all_recipients = list(payload["to"]) + list(payload.get("cc", []))
    context = ssl.create_default_context()

    if use_ssl:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, context=context, timeout=30) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg, to_addrs=all_recipients)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.ehlo()
            if use_tls:
                server.starttls(context=context)
                server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg, to_addrs=all_recipients)

    return {
        "transport": "smtp",
        "smtp_host": smtp_host,
        "from": smtp_from,
        "to": payload["to"],
        "cc": payload.get("cc", []),
        "subject": payload["subject"],
        "inline_images_count": len(inline_images),
    }


def _send_gmail_cli(payload: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """Send verified email (with inline CID screenshots) via Antigravity Gmail CLI."""
    load_dotenv(ROOT_DIR / ".env")
    gmail_bin = shutil.which("gmail") or str(Path.home() / ".gemini" / "antigravity" / "bin" / "gmail")
    if not Path(gmail_bin).exists() and shutil.which("gmail") is None:
        raise RuntimeError(
            "Gmail CLI not initialized. Ask Antigravity to send via Gmail plugin or use --transport smtp."
        )

    pub_cfg = config.get("publishing", {})
    gmail_account = os.environ.get("GMAIL_ACCOUNT", "").strip() or str(pub_cfg.get("gmail_account", "")).strip()
    gmail_from = os.environ.get("GMAIL_FROM", "").strip() or str(pub_cfg.get("gmail_from", "")).strip()

    cmd_env = os.environ.copy()
    if gmail_account:
        cmd_env["AGY_ACCOUNT"] = gmail_account

    paths_cfg = config.get("paths", {})
    cid_html_path = Path(payload.get("cid_html_path") or (ROOT_DIR / paths_cfg.get("draft_cid_html", "04_output/release_email_cid.html")))
    inline_images: List[Dict[str, Any]] = payload.get("inline_images", [])

    cmd = [
        gmail_bin,
        "mutate",
        "create-draft",
        "--to",
        ",".join(payload["to"]),
        "--subject",
        payload["subject"],
        "--html",
        "--body-file",
        str(cid_html_path),
    ]
    if gmail_from:
        cmd.extend(["--from", gmail_from])
    if payload.get("cc"):
        cmd.extend(["--cc", ",".join(payload["cc"])])

    if inline_images:
        seen_paths = set()
        for img in inline_images:
            ap = str(img["asset_path"])
            if ap not in seen_paths:
                seen_paths.add(ap)
                cmd.extend(["--file", ap])
        cmd.append("--inline")

    draft_res = subprocess.run(cmd, env=cmd_env, capture_output=True, text=True, check=False)
    if draft_res.returncode != 0:
        raise RuntimeError(f"Gmail create-draft failed: {(draft_res.stderr or draft_res.stdout).strip()}")

    match = re.search(r"ID=([A-Za-z0-9_-]+)", draft_res.stdout)
    if not match:
        raise RuntimeError(f"Could not parse Gmail draft ID from output: {draft_res.stdout.strip()}")
    draft_id = match.group(1)

    send_res = subprocess.run([gmail_bin, "mutate", "send-draft", draft_id], env=cmd_env, capture_output=True, text=True, check=False)
    if send_res.returncode != 0:
        raise RuntimeError(
            f"Gmail send-draft failed for draft {draft_id}: {(send_res.stderr or send_res.stdout).strip()}"
        )

    receipt_info: Dict[str, Any] = {
        "transport": "gmail",
        "draft_id": draft_id,
        "gmail_response": send_res.stdout.strip(),
        "to": payload["to"],
        "cc": payload.get("cc", []),
        "subject": payload["subject"],
        "inline_images_count": len(inline_images),
    }
    if gmail_account:
        receipt_info["gmail_account"] = gmail_account
    if gmail_from or gmail_account:
        receipt_info["from"] = gmail_from or gmail_account
    return receipt_info


def _archive_release(config: Dict[str, Any], payload: Dict[str, Any], receipt: Dict[str, Any]) -> Path:
    """Archive input, output drafts, inline screenshots, verification, and receipt."""
    paths_cfg = config.get("paths", {})
    archive_root = ROOT_DIR / paths_cfg.get("archive_dir", "archive")
    stamp = datetime.datetime.now().strftime("%H%M%S")
    raw_date = payload.get("release_date") or datetime.date.today().strftime("%d/%m/%Y")
    try:
        folder_date = datetime.datetime.strptime(raw_date, "%d/%m/%Y").strftime("%Y-%m-%d")
    except ValueError:
        folder_date = raw_date.replace("/", "-")
    slug = _slugify(payload.get("subject", "release"))
    bundle_dir = archive_root / f"{folder_date}_{stamp}_{slug}"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    files_to_copy = [
        ("input_file", "release_input form.md"),
        ("draft_markdown", "release_email_draft.md"),
        ("draft_html", "release_email_draft.html"),
        ("draft_cid_html", "release_email_cid.html"),
        ("draft_text", "release_email_draft.txt"),
        ("publish_payload", "publish_payload.json"),
        ("verification_status", "verification_status.json"),
    ]
    for cfg_key, target_name in files_to_copy:
        rel = paths_cfg.get(cfg_key)
        if not rel:
            continue
        src = ROOT_DIR / rel
        if src.exists():
            shutil.copy2(src, bundle_dir / target_name)

    assets_dir = ROOT_DIR / paths_cfg.get("inline_assets_dir", "04_output/inline_assets")
    if assets_dir.exists() and any(assets_dir.iterdir()):
        shutil.copytree(assets_dir, bundle_dir / "inline_assets", dirs_exist_ok=True)

    (bundle_dir / "send_receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return bundle_dir


def publish(
    dry_run: bool = False,
    transport: str = "smtp",
    input_override: Optional[Path] = None,
) -> int:
    """Validate everything, check verification gate, publish, and archive."""
    config = validator.load_config(ROOT_DIR)
    paths_cfg = config.get("paths", {})

    validation = validator.run_validation("all", input_override=input_override)
    if not validation["passed"]:
        print("PUBLISH BLOCKED — Validation or verification gate failed:", file=sys.stderr)
        for check_name, check_data in validation["checks"].items():
            if not check_data["passed"]:
                print(f"\n[{check_name.upper()}]", file=sys.stderr)
                for err in check_data["errors"]:
                    print(f"  - {err}", file=sys.stderr)
        return 1

    payload_path = ROOT_DIR / paths_cfg.get("publish_payload", "04_output/publish_payload.json")
    status_path = ROOT_DIR / paths_cfg.get("verification_status", "04_output/verification_status.json")

    if not payload_path.exists():
        print(f"PUBLISH BLOCKED — Missing {payload_path}. Run render_email.py first.", file=sys.stderr)
        return 1

    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    status = json.loads(status_path.read_text(encoding="utf-8"))

    if dry_run:
        pub_cfg = config.get("publishing", {})
        print("=== DRY RUN — ALL PRE-FLIGHT GATES PASSED ===")
        print(f"Transport:      {transport}")
        if transport == "gmail":
            acct = os.environ.get("GMAIL_ACCOUNT", "").strip() or str(pub_cfg.get("gmail_account", "")).strip()
            gfrom = os.environ.get("GMAIL_FROM", "").strip() or str(pub_cfg.get("gmail_from", "")).strip()
            if acct:
                print(f"Gmail Account:  {acct}")
            if gfrom:
                print(f"From Alias:     {gfrom}")
        print(f"To:             {', '.join(payload['to'])}")
        print(f"CC:             {', '.join(payload.get('cc', [])) or 'None'}")
        print(f"Subject:        {payload['subject']}")
        print(f"Release Date:   {payload['release_date']}")
        print(f"Inline Images:  {len(payload.get('inline_images', []))}")
        print(f"Verified By:    {status.get('verified_by')} at {status.get('verified_at')}")
        print("No email was transmitted (--dry-run).")
        return 0

    now_iso = datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat()
    if transport == "smtp":
        delivery_info = _send_smtp(payload)
    elif transport == "gmail":
        delivery_info = _send_gmail_cli(payload, config)
    elif transport == "mark-sent":
        delivery_info = {
            "transport": "external_verified",
            "to": payload["to"],
            "cc": payload.get("cc", []),
            "subject": payload["subject"],
            "inline_images_count": len(payload.get("inline_images", [])),
        }
    else:
        raise ValueError(f"Unsupported transport: {transport}")

    receipt = {
        **delivery_info,
        "published_at": now_iso,
        "verified_by": status.get("verified_by"),
        "verified_at": status.get("verified_at"),
        "input_hash": payload.get("source_input_hash"),
        "draft_hash": payload.get("draft_hash"),
    }

    status["published"] = True
    status["published_at"] = now_iso
    status["transport"] = receipt["transport"]
    status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")

    archive_dir = _archive_release(config, payload, receipt)
    print(f"PUBLISHED SUCCESSFULLY to: {', '.join(payload['to'])}")
    print(f"Archived release bundle: {archive_dir}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish verified MioSalon release email.")
    parser.add_argument("--dry-run", action="store_true", help="Run all gates and preview dispatch without sending.")
    parser.add_argument(
        "--transport",
        choices=["smtp", "gmail", "mark-sent"],
        default="smtp",
        help="Delivery transport: smtp (default), gmail (Gmail CLI with inline CID), or mark-sent.",
    )
    parser.add_argument("--input", type=Path, default=None, help="Optional override path for release input markdown.")
    args = parser.parse_args()

    try:
        return publish(dry_run=args.dry_run, transport=args.transport, input_override=args.input)
    except Exception as exc:
        print(f"PUBLISH ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
