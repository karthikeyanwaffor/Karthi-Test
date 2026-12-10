# MioSalon Daily Release Email Automation

Automated, validation-gated pipeline for generating, verifying, and publishing daily **MioSalon** release update emails to **`pravin@waffor.com`**.

---

## Architecture & Directory Structure

```text
Release email Automation/
├── config/
│   ├── email_config.json                 # Default recipient (pravin@waffor.com), "Hi Team," greeting, closing, footer defaults
│   └── release_input.template.md         # Clean blank template used by `init-input`
├── 01_prompt/
│   └── PROMPT_DO_NOT_TOUCH.md            # [LOCKED] Master prompt & 11-section output contract
├── 02_input/
│   ├── release_input form.md             # [EDIT DAILY] Active daily input form (Enhancement / Bug Fix / Customer Requirement / Mixed)
│   ├── release_input.example.md          # Complete MioSalon Enhancement example
│   └── bug_fix_input.example.md          # Complete MioSalon Bug Fix example
├── ui_screenshots/
│   └── README.md                         # [DROP DAILY] UI screenshots placed automatically at the end of matching sections
├── 03_validation/
│   ├── VALIDATION_RULES_DO_NOT_TOUCH.md  # [LOCKED] Specification of all input, output, & verification gates
│   └── validate_DO_NOT_TOUCH.py          # [LOCKED] Deterministic Python validation engine
├── 04_output/
│   ├── release_email_draft.md            # Generated 11-section release email draft
│   ├── release_email_draft.html          # Local browser preview HTML
│   ├── release_email_cid.html            # Email-ready HTML using cid: inline images
│   ├── inline_assets/                    # Staged inline screenshot assets
│   ├── release_email_draft.txt           # Clean plain-text alternative
│   ├── publish_payload.json              # Ready-to-send envelope (SMTP or Gmail plugin)
│   └── verification_status.json          # Hash-locked verification sign-off state
├── 05_publish/
│   ├── render_email.py                   # Converts validated draft markdown into HTML/CID-HTML/TXT/JSON
│   └── publish_email.py                  # Enforces all gates, sends via SMTP or Gmail (--inline), and archives release
├── scripts/
│   └── release_pipeline.py               # Unified CLI orchestrating the full release lifecycle
├── archive/                              # Timestamped history of published releases
├── .env.example                          # SMTP / optional LLM API configuration template
└── README.md
```

---

## 11 Mandatory Email Sections Enforced by Validation

Every generated release email must contain all 11 sections in strict order:

1. **Release Subject**
2. **Greeting**
3. **Enhancement Overview**
4. **Previous Functionality**
5. **Enhanced Functionality**
6. **Staff Permission**
7. **MioSalon Package (Plans)**
8. **Important Note**
9. **Action**
10. **Closing (with Thank You)**
11. **Footer (Name & Role)**

---

## One-Time Setup

1. **Fill your personal Signature in the Input Form**: Each team member enters their own `Sign-off`, `Name`, and `Role` in Section 11 of `02_input/release_input form.md` so any team member can reuse the same framework dynamically.
2. **Choose how you send emails**:
   - **Option A — SMTP (Automated CLI)**: Copy `.env.example` to `.env` and fill in `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, and `SMTP_FROM`.
   - **Option B — Gmail Plugin inside Antigravity**: Install & sign in to the official Gmail plugin, then run `python3 scripts/release_pipeline.py publish --transport gmail` (sends inline CID screenshots automatically) or let Antigravity send and archive.

---

## Daily Usage

### Method A: Inside Antigravity Chat (Recommended)

1. Fill in today's release notes in `02_input/release_input form.md` and drop any UI screenshots into `ui_screenshots/`.
2. Ask Antigravity:
   > *"Read `01_prompt/PROMPT_DO_NOT_TOUCH.md`, `02_input/release_input form.md`, and inspect all screenshots in `ui_screenshots/`. Validate the input, generate the release email draft placing each screenshot at the end of the suitable section, validate the output, and show me the preview to verify before publishing."*
3. Review the preview. Once satisfied, reply **"Verified, publish"** to send to `pravin@waffor.com` and archive.

### Method B: Command-Line Pipeline (Zero external dependencies)

```bash
# 1. Reset input form for a new release (optional)
python3 scripts/release_pipeline.py init-input --force

# 2. Validate filled input (02_input/release_input form.md)
python3 scripts/release_pipeline.py validate-input

# 3. Generate draft, render HTML/TXT/JSON, and validate output
#    Uses AI automatically if GEMINI_API_KEY/OPENAI_API_KEY is set, otherwise structured mode
python3 scripts/release_pipeline.py generate

# 4. Preview email in terminal (add --open to preview HTML in browser)
python3 scripts/release_pipeline.py preview --open

# 5. Mark content verified (locks SHA-256 hashes)
python3 scripts/release_pipeline.py verify --by "Your Name"

# 6. Test publish gates (dry run) or send email & archive
python3 scripts/release_pipeline.py publish --dry-run
python3 scripts/release_pipeline.py publish --transport gmail   # or --transport smtp
```

Or run the entire interactive flow in one command:

```bash
python3 scripts/release_pipeline.py run
```

---

## Safety Guarantees

- **Locked Prompt & Validator**: `01_prompt/PROMPT_DO_NOT_TOUCH.md` and `03_validation/*_DO_NOT_TOUCH.*` protect structure and quality rules.
- **No Unverified Publishing**: `publish_email.py` refuses to send unless Input Validation, Output Validation, and `verification_status.json` SHA-256 hash checks all pass.
- **Tamper Protection**: Editing either `release_input form.md` or `release_email_draft.md` after verification immediately invalidates verification hashes and blocks publishing until re-validated and re-verified.
- **Duplicate Send Guard**: Already-published releases cannot be accidentally resent without generating a fresh draft.
