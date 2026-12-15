# Interior Home Decor admin QA report

The final test set has **5,070 passing checks, zero failing checks, one blocked environment and six untested areas**. The suite covers all 17 registered models and 86 distinct page states. The 21 defect records are cross-references to the checks, counted separately. This is an automated test result for the specified fixtures and environments. It does not certify production readiness or full WCAG compliance.

## Evidence

- [Test cases and defect ledger](test-cases.csv) provides IDs, module, feature, scenario, reproduction steps, expected and actual results, status, severity, cause, file, solution and retest. Rows prefixed FIX describe resolved findings and reference supporting regression coverage.
- [Local screenshot gallery](screenshots.html) compares 24 baseline captures with matching final captures and shows additional final pages. Open locally with the evidence folder alongside it. There are 58 distinct Chrome screenshot views in the main capture set, including desktop and phone views of all 17 lists. The gallery prefers the latest retest when available.
- [PostgreSQL test results](evidence/backend.json) and [source inventory](evidence/inventory.json).
- Full browser evidence for [Chrome](evidence/after/chrome/results.json), [Edge](evidence/after/msedge/results.json) and [Firefox](evidence/after/firefox/results.json).
- [Initial Chrome sample](evidence/before/chrome/results.json) and targeted retests for [Chrome](evidence/retest/chrome/results.json), [Edge](evidence/retest/msedge/results.json) and [Firefox](evidence/retest/firefox/results.json).

## Counting method

| Evidence | Checks | PASS | FAIL |
|---|---:|---:|---:|
| PostgreSQL Django cases | 55 | 55 | 0 |
| Responsive layout and initialized chart checks, 86 routes × 9 widths × 2 themes × 3 engines | 4,644 | 4,644 | 0 |
| Chrome Axe scans, 86 routes × 2 widths × 2 themes | 344 | 344 | 0 |
| Playwright workflow checkpoints, 9 per engine | 27 | 27 | 0 |
| Executed checks | 5,070 | 5,070 | 0 |

The planned total including the seven coverage gaps is 5,077. The CSV includes 5,098 rows excluding its header because it also records 21 findings. Layout checks measure document overflow and canvas initialization, not individual business workflows. The latest targeted result replaces the earlier result for the same route, theme and width. Retests are not added as additional passes. The baseline sample is excluded from final totals.

## Scope and environment

- Compiled 60 Django templates, checked literal static references and parsed 13 standalone JavaScript files with Node. Inventoried six stylesheets. Django system checks passed, pip reported no broken requirements, and the migration dry run reported no changes.
- The backend tests created a uniquely named PostgreSQL test database and destroyed it on completion. Browser runs used a local WSGI server bound to loopback with disposable SQLite data, synthetic accounts and temporary media. No production records were used for comparisons. Provider calls were mocked. No live payments or paid AI generation were requested.
- Tested Google Chrome 158.0.8127.108, Microsoft Edge 159.0.4402.55 and Playwright Firefox 142.0.1 with light and dark modes at 320, 375, 390, 425, 768, 1024, 1280, 1440 and 1920 CSS pixels. Emulated widths do not substitute for real touch devices.
- Checked login, dashboard, settings, activity, profile, password change and completion, global search, all 17 model lists, record details and history, plus applicable add and deletion pages. Mutations took place on test records only. Built-in admin app indexes, every popup, every permission permutation and every possible validation message were not individually browser-tested.
- The browser suite exercised login, persisted theme changes, collapse/expand and mobile Escape, date controls and paging, AI grid/table preview, deletion review cancellation, category creation and duplicate rejection, upload preview, global search and POST logout. The bell is an activity link because there is no unread notification source.
- Axe used the WCAG A and AA rule tags through 2.2 at 390px and 1440px in Chrome. The first sample returned violations on 19 of 22 scans. After the first fixes, 18 of the expanded 344 scans still flagged settings targets or catalog file labels. The targeted run repeated 64 scans, including all 18 affected states, with no detected violations. Only the automated subset of WCAG is covered. All final browser runs recorded zero page exceptions and zero HTTP responses at or above 400. The first sample included two stylesheet requests from the password page during Axe analysis. They did not recur after disabling scanner preloading. This was not counted as a product fix.
- Initial screenshots were taken for a representative sample before fixes. The comparison shows the new heading scale, stronger table and badge contrast and revised control spacing. Some short pages changed little. Wide tables intentionally scroll in their own region. No final document exceeded the 1px tolerance.

## Module results

| Area | Coverage and outcome |
|---|---|
| Website accounts, staff and groups | Creation, edit, activation and deactivation for Django users, staff password change and login, groups, deletion, validation, website role restrictions, masked secrets and permission-based visibility passed. |
| Packages, portfolio, package types, styles and categories | CRUD, real test image uploads, invalid and oversized files, negative prices, duplicate names, browser previews, image links and bounded list query growth passed. |
| Bookings and payments | Mocked checkout, deposit rounding, invalid input, capture verification, repeat callback handling, recovery, ownership, malformed responses, cancellation, staff restrictions, filtered CSV and read-only payment access passed. Cancellation does not refund a payment. |
| Contact and reviews | Create, update, history, delete, bulk confirmation, long text and escaped special characters passed. |
| AI rooms and versions | Mocked success, malformed image rejection, missing configuration, timeout and failure state, owner-only media checks, grid/table display, preview, history, authorized design edits, restoration and denied version mutations passed. |
| Conversations, messages and chat design details | CRUD, guest and signed-in chat, scoped history, provider errors and permission-filtered design references passed. |
| Dashboard | Compared linked card counts with test queries, verified completed payments only, INR formatting, previous-period growth, inclusive custom ranges and all presets. Tested empty bookings, 1,000 generated bookings, pagination, sorting and filtered results. Eight charts initialized in the populated fixture. No audit of production revenue was performed. |
| System | CSRF-enforced form tests, unauthenticated redirects, unassigned staff restrictions, invalid route, profile, preferences, activity, navigation, search, logout, password flows and model links passed. |

## Findings and changes

**21 tracked findings, 21 resolved, zero known open failures in the tested scope.** There were no P0 findings, three P1 findings, 15 P2 findings and three P3 findings. Severity reflects impact in this project. Several findings came from code inspection and were validated after repair, so a failing baseline test is not claimed for every item.

- **P1**. The version admin inherited deletion even though its records were intended to be read-only. Creation and verification of payment orders could fail on incomplete provider data. The new checks protect the original records and return recoverable responses before changing payment state.
- **P2**. Corrected duplicate catalog entries, website account validation, image limits, missing AI configuration handling, nullable relationship loading, accessible file names, mobile focus handling, filter targets and light-theme contrast. The original homepage cart failure came from a session-only test fixture. The test now supplies the Django identity as well and retains the same three-link assertion. No homepage markup changed.
- **P3**. Improved chart access with expandable text values, clarified breadcrumbs and distinguished creation guidance from password-change guidance.
- Additional hardening includes secure cookies when DEBUG is false, less sensitive AI error logging, repeat-submit protection, keyboard image controls and missing-image fallback. Production deployments must terminate HTTPS correctly. Debug remains configurable and the existing local-development default requires explicit production configuration.

## Performance and accessibility

Median recorded local page-load event times for the main 86-page run were about 161 ms in Chrome, 230 ms in Edge and 304 ms in Firefox. These are single local navigations under variable machine load. They are not Lighthouse scores, production latency or evidence of a measured speedup. The package list regression compares one and 24 rows and permits at most one additional query. Search and lists explicitly join applicable relationships. Charts destroy previous instances on theme updates and present values independently of colors. Large data was exercised on bookings, not every table.

## Files changed during this audit

| File | Purpose |
|---|---|
| myapp/admin.py | Account and upload validation, catalog duplicate handling, list joins, currency and version permissions |
| myapp/views.py | Defensive payment response checks and reduced AI logging |
| myapp/ai_service.py | Missing configuration guard and removal of an obsolete commented implementation |
| myproject/admin_site.py | Reuse related-object joins in scoped global search |
| myproject/settings.py | Secure session and CSRF cookies outside debug mode |
| myapp/templates/admin/base_site.html, sidebar.html, orders.html, workspace.html | Breadcrumbs, drawer controls, reset action and responsive action grouping |
| myapp/static/css/project-admin.css | Design tokens, typography, tables, forms, focus, touch targets, themes and spacing |
| myapp/static/admin_custom/panel.js, charts.js | Theme and navigation state, control labels, preview behavior, busy state, chart colors and data alternatives |
| myapp/tests.py, myapp/test_admin_qa.py | Improved cart fixture, checkout failure coverage and additional admin tests |
| qa/ and .gitignore | Reproducible checks, browser tooling, dependency lock, evidence and reports. Installed node_modules is excluded. |

## Coverage gaps and recommendations

| Status | Area | Follow-up |
|---|---|---|
| BLOCKED | Native Safari | Run on macOS or iOS. No Safari browser was available on this Windows host. |
| NOT TESTED | Physical screen reader testing | Walk through keyboard-only and screen-reader workflows with NVDA or VoiceOver. |
| NOT TESTED | Infrastructure failure injection | Exercise database disconnects and service crashes in a disposable staging stack. |
| NOT TESTED | Lighthouse and long-session memory | Record performance traces and longer browsing sessions on representative hardware. |
| NOT TESTED | Browser network disruption | Exercise slow and disconnected sessions. Mocked provider failures were covered separately. |
| NOT TESTED | Live providers | Confirm real delivery only in a separately authorized provider sandbox. |
| NOT TESTED | Production configuration | Verify HTTPS, cookie scope, allowed hosts, environment secrets and debug settings before release. |

## Reproduce

From the project root in PowerShell, use the existing Django environment and a database role allowed to create isolated test databases. The browser harness uses locally installed Chrome and Edge and the Playwright Firefox build. The full suite may take several minutes. The checked-in baseline records the earlier implementation. Running a new baseline on updated code would overwrite that historical comparison.

```powershell
npm.cmd ci --prefix qa --ignore-scripts
qa/node_modules/.bin/playwright.cmd install firefox
venv/Scripts/python.exe manage.py check
venv/Scripts/python.exe manage.py makemigrations --check --dry-run
venv/Scripts/python.exe -m pip check
venv/Scripts/python.exe qa/inventory.py
venv/Scripts/python.exe qa/regression.py
foreach ($engine in 'chrome','msedge','firefox') {
    venv/Scripts/python.exe qa/browser.py after $engine
    venv/Scripts/python.exe qa/browser.py retest $engine settings profile index myapp_packages_change myapp_packages_add myapp_portfolio_add myapp_portfolio_change myapp_payment myapp_booking myapp_designversion chatbot_chatconversation myapp_registermodel_add auth_group_add password_change search
}
venv/Scripts/python.exe qa/report.py
```

The browser harness records measurements and the report compiler evaluates them. Review the resulting CSV and raw evidence when rerunning against a different build. The defect ledger is a historical record of this audit.
