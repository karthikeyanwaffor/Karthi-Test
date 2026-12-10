<!-- =========================================================================
LOCKED SYSTEM FILE — DO NOT TOUCH DURING DAILY RELEASES
File: 03_validation/VALIDATION_RULES_DO_NOT_TOUCH.md
Purpose: Immutable specification for Input, Output, and Verification gates.
========================================================================= -->

# MioSalon Release Email — Validation Layer Rules (DO NOT TOUCH)

This document defines the strict validation gates enforced by `03_validation/validate_DO_NOT_TOUCH.py`. Publishing is **hard-blocked** unless every applicable gate passes with exit code `0`.

---

## Gate 1: Input Validation (`--stage input`)

Validates `02_input/release_input form.md` combined with `config/email_config.json`:

1. **Structural Completeness**: All metadata and numbered sections (`To Email`, `CC Email`, `Release Date`, `Release Type`, `Enhancement / Issue Key`, and `1` through `11`) must exist with exact headings (legacy `Enhancement Key` and sections `3`–`5` aliases also accepted).
2. **Recipient Integrity**:
   - `To Email` must resolve to at least one valid email address (default: `pravin@waffor.com`).
   - `CC Email`, if provided (anything other than `None` or empty), must contain valid email addresses.
3. **Date Validity**: `Release Date` must be `TODAY` or a valid `DD/MM/YYYY` date (e.g., `02/12/2026`).
4. **Release Type Validity**: `Release Type` must be one of `Enhancement`, `Bug Fix`, `Customer Requirement`, or `Enhancement & Bug Fix`.
5. **No Empty or Placeholder Fields**:
   - None of `Enhancement / Issue Key` or sections `1`–`11` may be empty after stripping guidance comments.
   - Placeholder markers (`<Enter ...>`, `<YOUR_NAME>`, `<YOUR_ROLE>`, `{{...}}`, `[TODO]`, `TBD`, `FIXME`) are strictly rejected.
6. **Content Sanity**:
   - `Enhancement / Issue Key`: `AUTO` or at least 2 characters.
   - `1. Release Subject`: `AUTO` (auto-generated during generation) or 5–150 characters.
   - `3. Overview`, `4. Previous Behavior / Reported Issue`, `5. Enhanced / Fixed Behavior`: at least 10 characters each.
   - Section `4` and Section `5` must not be identical.
   - `7. MioSalon Package (Plans)` and `8. Important Note`: optional — may be blank or `None` / `N/A` to omit from the email.
   - `10. Closing (Thank You)`: resolved closing must contain a thank-you expression (`thank`, `thanks`, `appreciate`, `grateful`).
   - `11. Footer Name / Role`: both `Name` and `Role` must resolve to non-empty, non-placeholder values.
7. **UI Screenshots Folder (`ui_screenshots/`)**:
   - Optional; if non-empty, every file (excluding `README.md`, `placement.json`, `.gitkeep`) must be a non-empty `.png`, `.jpg`, `.jpeg`, `.webp`, or `.gif` image.

---

## Gate 2: Output Validation (`--stage output`)

Validates `04_output/release_email_draft.md` (and cross-checks against the input & rendered artifacts):

1. **Metadata Block (`EMAIL_META_START` ... `EMAIL_META_END`)**:
   - Must include `to`, `release_date`, `release_type`, `subject`, and `source_input_hash`.
   - `to` and `release_type` must match the resolved values from Input + Config.
   - `source_input_hash` must match the current SHA-256 hash of the input file (prevents stale drafts after input edits).
2. **Exact 11-Section Canonical Structure (Strict Sequential Order)**:
   1. `## 1. Release Subject`
   2. `## 2. Greeting`
   3. `## 3. Enhancement Overview`
   4. `## 4. Previous Functionality`
   5. `## 5. Enhanced Functionality`
   6. `## 6. Staff Permission`
   7. `## 7. MioSalon Package (Plans)`
   8. `## 8. Important Note`
   9. `## 9. Action`
   10. `## 10. Closing`
   11. `## 11. Footer`
3. **Section-Level Quality Checks**:
   - `1. Release Subject`: single line, 10–140 chars, matches `subject` metadata.
   - `2. Greeting`: starts with a standard salutation (`Hi`, `Hello`, `Dear`, `Greetings`, `Good`).
   - `3. Enhancement Overview`: >= 20 chars.
   - `4. Previous Functionality` & `5. Enhanced Functionality`: >= 15 chars each and must differ.
   - `6. Staff Permission`, `7. MioSalon Package (Plans)`, `8. Important Note`, `9. Action`: non-empty and meaningful.
   - `10. Closing`: explicitly contains a thank-you phrase (`thank`, `thanks`, `appreciate`, `grateful`).
   - `11. Footer`: at least 2 non-empty lines providing both Name and Role.
4. **Zero Unresolved Tokens**: Output must not contain `USE_DEFAULT`, unresolved `AUTO`, `<...>`, `{{...}}`, `[TODO]`, or `TBD`.
5. **Rendered Artifacts Presence**: `04_output/release_email_draft.html`, `04_output/release_email_cid.html`, and `04_output/release_email_draft.txt` must exist and be non-empty.
6. **Inline UI Screenshots**:
   - Screenshots may only appear inside content sections `3`–`9` using `![caption](../ui_screenshots/<filename>)`.
   - Every referenced screenshot must have a descriptive caption (>= 3 chars), resolve inside `ui_screenshots/`, exist as a non-empty supported image, and have its rendered inline asset in `04_output/inline_assets/`.

---

## Gate 3: Human Verification & Pre-Publish Gate (`--stage all`)

Validates `04_output/verification_status.json` before `publish_email.py` is permitted to send:

1. `verified` must be `true`, with non-empty `verified_by` and `verified_at`.
2. `input_hash` must match the current SHA-256 of the input file.
3. `draft_hash` must match the current SHA-256 of `04_output/release_email_draft.md`.
4. `html_hash` must match the current SHA-256 of `04_output/release_email_draft.html`.
5. `screenshot_hashes` must match the current SHA-256 hashes of all referenced UI screenshots.
6. If `prevent_duplicate_publish` is enabled in config, `published` must not already be `true`.
