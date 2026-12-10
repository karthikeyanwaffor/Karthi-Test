# UI Screenshots Folder (`ui_screenshots/`)

Drop your daily MioSalon release UI screenshots into this folder before generating the release email.

## Supported Formats
- `.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`

## How Screenshots Are Placed Automatically
1. **Inside Antigravity Chat**: Antigravity visually reads every screenshot in this folder and places each one **at the end of the most suitable email section** (`Enhancement Overview`, `Previous Functionality`, `Enhanced Functionality`, `Staff Permission`, `MioSalon Package (Plans)`, `Important Note`, or `Action`) with a clear caption.
2. **In Email Delivery**: Screenshots are rendered **inline between sections** in both the HTML preview and delivered email (SMTP & Gmail inline `cid:` attachments).
3. **Optional Placement Hints (for CLI `--mode structured`)**:
   - Prefix filenames with a section hint (`4_old_ui.png`, `5_new_toggle.png`, `6_permission_screen.png`, `8_warning.png`, `9_action_step.png`), **or** add an optional `placement.json` mapping filenames to section numbers (`"3"`–`"9"`).
   - Unmatched screenshots default to Section `5. Enhanced Functionality`.

> **Tip:** Leave this folder empty (except `README.md` and `.gitkeep`) when a release has no screenshots. Remove or archive old screenshots before starting a new release.
