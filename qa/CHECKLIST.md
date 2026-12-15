# Admin QA checklist

1. Inventory templates, scripts, dependencies, models, URLs, permissions and workflows. Check migrations.
2. Create synthetic records and local media in isolation. Capture baseline layout and accessibility evidence.
3. Check role boundaries, read-only records, uploads, CSRF, credentials, payment integrity and version history.
4. Exercise registered lists, search, sort, filters, add and change forms, confirmations, navigation and dashboard links.
5. Compare ORM results with cards, charts, date ranges and exports. Exercise empty, missing, long and paginated records.
6. Exercise logged-in and anonymous flows, theme persistence, chart lifecycle, keyboard navigation and modal interaction.
7. Measure responsive overflow and Axe findings at desktop and mobile sizes. Inspect screenshots. Test Chrome, Edge and Firefox.
8. Fix verified issues in severity order. Repeat PostgreSQL tests, checks, browser runs and document gaps.
