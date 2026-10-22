# Integrations and CSV import

Fictional demo documentation. Version: 2026-10-14.
Status: current

## CSV task import

Owners and editors can import UTF-8 CSV files up to 5 MB on either plan. Required column: title. Optional columns: status, assignee_email, due_date. Dates use YYYY-MM-DD. Invalid rows are skipped with a row-level error report; valid rows are imported. Importing the same file twice creates duplicate tasks.

## Integration boundaries

There is no public API, Slack integration, Salesforce connector, or external webhook support in this documented release. Native automations are task rules inside Fern, not external integrations. Roadmap availability and enterprise connectors are undocumented.
