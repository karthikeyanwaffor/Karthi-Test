# MioSalon Daily Release Email — Input Form

> **Instructions for Daily Filling:**
> 1. Fill in the details below for today's MioSalon enhancement release.
> 2. Keep all `##` headings unchanged so the Validation Layer can parse every field.
> 3. Fields set to `USE_DEFAULT` automatically pull from `config/email_config.json`.
> 4. Replace every `<...>` placeholder before running validation/generation.

## To Email
pravin@waffor.com

## CC Email
None

## Release Date
TODAY

## Enhancement Key
<!-- Short module, feature keyword, or release tag (e.g., "Appointment Booking", "POS Billing", or "AUTO"). Used to auto-generate the Release Subject. -->
Staff Online Booking Visibility Permission

## 1. Release Subject
<!-- Keep AUTO to generate the Release Subject automatically from Enhancement Key + your input, or enter a custom subject override. -->
AUTO

## 2. Greeting
<!-- Keep USE_DEFAULT ("Hi Team,") or write a custom team greeting. -->
USE_DEFAULT

## 3. Enhancement Overview
<!-- Briefly describe what enhancement is included in today's MioSalon release and its user benefit. -->
A new permission, "Option to Show Staff for Online Booking," has been introduced under Settings → Staff → Permissions and Roles & Permissions to control access to the staff online booking visibility setting.

## 4. Previous Functionality
<!-- Describe how this feature or screen behaved before today's release. -->
Previously, there was no dedicated permission control under Settings → Staff → Permissions and Roles & Permissions to restrict access to the "Show this staff for online booking" option while adding or editing staff details.

## 5. Enhanced Functionality
<!-- Describe the new or improved behavior in detail. Bullet points (- ) are recommended. -->
- Introduced a new permission, "Option to Show Staff for Online Booking," under Settings → Staff → Permissions and Roles & Permissions (disabled by default for staff members).
- When the permission is enabled for a staff member, users can access and manage the "Show this staff for online booking" option while adding or editing staff details.
- When the permission is not granted, the option remains inaccessible and a "Permission Required" message is displayed.
- Users without the required permission cannot enable or modify the staff visibility setting for online booking.

## 6. Staff Permission
<!-- Specify required staff roles/permissions or state "No staff permission changes; existing permissions apply." -->
Option to Show Staff for Online Booking (Settings → Staff → Permissions and Roles & Permissions). Disabled by default for staff members.

## 7. MioSalon Package (Plans)
<!-- Specify applicable MioSalon plans/packages (e.g., All Plans, or specific plan names). -->
Premium

## 8. Important Note
<!-- Mention prerequisites, browser cache refresh, edge cases, or "No special notes or prerequisites." -->
This permission is disabled by default for staff members. Without this permission, the "Show this staff for online booking" option remains inaccessible with a "Permission Required" message.

## 9. Action
<!-- Specify any action needed from the recipient/team/users, or "No manual action required." -->
Enable the "Option to Show Staff for Online Booking" permission for authorized staff roles under Settings → Staff → Permissions and Roles & Permissions.

## 10. Closing (Thank You)
<!-- Keep USE_DEFAULT or provide a custom closing containing "Thank you". -->
USE_DEFAULT

## 11. Footer Name / Role
<!-- Fill your personal signature details below (each team member updates their own Name & Role here). -->
Sign-off: Thanks & Regards,
Name: Vinoth Pandian S
Role: Quality Assurance Executive
