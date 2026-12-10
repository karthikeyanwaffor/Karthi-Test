# MioSalon Daily Release Email — Input Form

> **Instructions for Daily Filling:**
> 1. Fill in the details below for today's MioSalon Enhancement, Bug Fix, or Customer Requirement release.
> 2. Set `## Release Type` to `Enhancement`, `Bug Fix`, `Customer Requirement`, or `Enhancement & Bug Fix`.
> 3. Keep all `##` headings unchanged so the Validation Layer can parse every field.
> 4. Fields set to `USE_DEFAULT` automatically pull from `config/email_config.json`.
> 5. Replace every `<...>` placeholder before running validation/generation.

## To Email
updates@miosalon.com

## CC Email
None

## Release Date
03/12/2026

## Release Type
<!-- Choose one: Enhancement | Bug Fix | Customer Requirement | Enhancement & Bug Fix -->
Customer Requirement

## Enhancement / Issue Key
<!-- Short module, feature, or bug keyword (e.g., "Appointment Booking", "POS Tax Rounding", or "AUTO"). Used to auto-generate the Release Subject. -->
Invoice Date Column in Payment Mode Report (UI, Excel & PDF)

## 1. Release Subject
<!-- Keep AUTO to generate the Release Subject automatically from Release Type + Key + your input, or enter a custom subject override. -->
AUTO

## 2. Greeting
<!-- Keep USE_DEFAULT ("Hi Team,") or write a custom team greeting. -->
USE_DEFAULT

## 3. Overview (Enhancement / Bug)
<!-- For Enhancement: describe what was improved and why. For Bug Fix: summarize the reported issue and fix. -->
Introduced the Invoice Date column in the Payment Mode Report UI as well as in the Excel and PDF exports based on customer requirement.

## 4. Previous Behavior / Reported Issue
<!-- For Enhancement: how it worked before. For Bug Fix: describe the buggy/incorrect behavior users observed. -->
Previously, the Invoice Date column was not available in the Payment Mode Report UI or in the exported Excel and PDF reports.

## 5. Enhanced / Fixed Behavior
<!-- For Enhancement: describe the new functionality. For Bug Fix: describe the resolution and fixed behavior. Bullet points (- ) are recommended. -->
- Added the Invoice Date column to the Appointment & Sales → Payment Mode Report UI table.
- Included the Invoice Date column in both Excel and PDF report exports.

## 6. Staff Permission
<!-- Specify required staff roles/permissions or state "No staff permission changes; existing permissions apply." -->
No staff permission changes; applies to existing Reports / Payment Mode Report permissions.

## 7. MioSalon Package (Plans)
<!-- Optional: specify applicable MioSalon plans/packages, or keep None / blank to omit from the email. -->
None

## 8. Important Note
<!-- Optional: mention prerequisites or caveats, or keep None / blank to omit from the email. -->
None

## 9. Action
<!-- Specify any action needed from the recipient/team/users, or "No manual action required." -->
Please verify the Payment Mode Report UI and Excel/PDF exports on the release environment and confirm closure.

## 10. Closing (Thank You)
<!-- Keep USE_DEFAULT or provide a custom closing containing "Thank you". -->
USE_DEFAULT

## 11. Footer Name / Role
<!-- Fill your personal signature details below (each team member updates their own Name & Role here). -->
Sign-off: Thanks & Regards,
Name: Vinoth Pandian S
Role: Quality Assurance Executive
