# Tasks, automations, and audit logs

Fictional demo documentation. Version: 2026-10-14.
Status: current

## Tasks and comments

Both plans provide task assignments, due dates, comments, and file attachments. Mention a teammate with @name to notify them. Archived projects remain searchable but cannot receive new tasks. Restore a project to add a task, provided the active-project limit allows it.

## Automations

Automations are Pro-only. Owners and editors can create a rule that moves a task when its status changes. A workspace can have up to 50 enabled automation rules. Automations do not send external webhooks or execute custom scripts. When downgraded to Basic, rules remain saved but stop running.

## Audit logs

Pro audit logs record membership changes, plan changes, and project deletion for 90 days. Only owners can view audit logs. Task comments are not a complete audit trail. Basic has no audit-log access; upgrading cannot reconstruct events that occurred before audit logging was enabled.
