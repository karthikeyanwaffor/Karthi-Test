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
07/12/2026

## Release Type
<!-- Choose one: Enhancement | Bug Fix | Customer Requirement | Enhancement & Bug Fix -->
Customer Requirement

## Enhancement / Issue Key
<!-- Short module, feature, or bug keyword (e.g., "Appointment Booking", "POS Tax Rounding", or "AUTO"). Used to auto-generate the Release Subject. -->
Settings Navigation Widgets for Relocated SMS Recharge & Miscellaneous Charges

## 1. Release Subject
<!-- Keep AUTO to generate the Release Subject automatically from Release Type + Key + your input, or enter a custom subject override. -->
AUTO

## 2. Greeting
<!-- Keep USE_DEFAULT ("Hi Team,") or write a custom team greeting. -->
USE_DEFAULT

## 3. Overview (Enhancement / Bug)
<!-- For Enhancement: describe what was improved and why. For Bug Fix: summarize the reported issue and fix. -->
As part of the MioSalon Module Rearrangement task, the SMS Recharge and Miscellaneous Charges modules were moved from Settings into SMS Recharge & Integration (SMS Integration) and Point of Sale settings, respectively. Based on customer feedback, we have reintroduced both module options on the Settings page with quick navigation widgets that guide users directly to their new locations.

## 4. Previous Behavior / Reported Issue
<!-- For Enhancement: how it worked before. For Bug Fix: describe the buggy/incorrect behavior users observed. -->
Previously, as part of the MioSalon Module Rearrangement task, the SMS Recharge and Miscellaneous Charges modules were removed from the Settings page and moved under SMS Recharge & Integration and Point of Sale settings, leaving customers without an easy way to locate their new places from Settings.

## 5. Enhanced / Fixed Behavior
<!-- For Enhancement: describe the new functionality. For Bug Fix: describe the resolution and fixed behavior. Bullet points (- ) are recommended. -->
- Reintroduced the SMS Recharge and Miscellaneous Charges module options on the Settings page.
- Clicking SMS Recharge in Settings now displays a navigation widget ("SMS Recharge has moved to SMS Recharge & Integration") with a "Continue to SMS Recharge & Integration" button for direct access to the new location.
- Clicking Miscellaneous Charges in Settings now displays a navigation widget ("Miscellaneous Charges has moved to Point of Sale") with a "Continue to Point of Sale" button for direct access to the new location.
- Helps customers quickly discover and navigate to the updated settings locations for both modules.

## 6. Staff Permission
<!-- Specify required staff roles/permissions or state "No staff permission changes; existing permissions apply." -->
No additional staff permissions are required; existing permissions apply.

## 7. MioSalon Package (Plans)
<!-- Optional: specify applicable MioSalon plans/packages, or keep None / blank to omit from the email. -->
None

## 8. Important Note
<!-- Optional: mention prerequisites or caveats, or keep None / blank to omit from the email. -->
None

## 9. Action
<!-- Specify any action needed from the recipient/team/users, or "No manual action required." -->
Please verify the SMS Recharge and Miscellaneous Charges navigation widgets on the Settings page in the release environment and confirm closure.

## 10. Closing (Thank You)
<!-- Keep USE_DEFAULT or provide a custom closing containing "Thank you". -->
USE_DEFAULT

## 11. Footer Name / Role
<!-- Fill your personal signature details below (each team member updates their own Name & Role here). -->
Sign-off: Thanks & Regards,
Name: Vinoth Pandian S
Role: Quality Assurance Executive
