# Interior Home Decor admin

## Start locally

Use PowerShell from the project root. For the existing installation, run the last two commands only. Configure the existing environment variables for the intended database first. Django uses PostgreSQL when DB_NAME is set and SQLite otherwise.

```powershell
py -3.13 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py runserver
```

Open [the dashboard](http://127.0.0.1:8000/admin/) with an active Django staff account. The website role called admin is separate. For a fresh installation only, apply the project's existing migrations and create a superuser before starting the server.

```powershell
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py createsuperuser
```

No schema change, npm installation or frontend build is needed for this redesign. For deployment, run the project's usual static file collection and serve STATIC_ROOT.

```powershell
.\venv\Scripts\python.exe manage.py collectstatic --noinput
```

## Files and responsibilities

```text
ADMIN_PANEL.md                              Setup, behavior and test guide
myproject/
  settings.py                               Selects the project admin configuration
  admin_config.py                           Installs ProjectAdminSite as the default admin
  admin_site.py                             Navigation, dashboard, activity, profile, settings and search views
  admin_analytics.py                        Date ranges, grouped data, comparisons, INR and booking pages
  urls.py                                   Existing admin/ mount, unchanged
myapp/
  admin.py                                  Account, catalog, booking, payment and AI admin forms and permissions
  admin_reports.py                          Filtered CSV exports and payment summaries
  test_admin_panel.py                        Analytics, exports, permissions, workspace and cancellation tests
  tests.py                                  Existing ProjectAdminTests and site regression tests
  templates/admin/
    base_site.html                          Common shell and top bar, inherits Django admin
    login.html                              Staff login introduction and native authentication form
    sidebar.html                            Grouped links and profile
    logout_button.html                      Shared POST logout with CSRF protection
    project_dashboard.html                  Date controls, statistics, charts and quick actions
    orders.html                             Recent booking filters, sorting and pagination
    activity.html                           Django admin log timeline
    workspace.html                          Search, profile, preferences and activity pages
    report_list.html                        Booking and payment export links and payment summary
    appointment.html                        Booking form with authorized payment history
    design_list.html                        AI image cards and native table
    design_detail.html                      Design details and authorized versions
    comparison.html                         Shared before and after images
    inbox.html                              Conversation navigation, history and related designs
  static/
    css/project-admin.css                   Colors, themes, responsive shell, forms, tables and dialogs
    admin_custom/
      panel.js                              Sidebar, theme, grid, dates, previews and deletion review
      charts.js                             Chart.js plots, theme updates and currency tooltips
      vendor/
        bootstrap-grid.min.css              Bootstrap 5.3.3 responsive grid
        chart.umd.js                        Chart.js 4.4.9
        lucide.min.js                       Lucide 0.468.0 SVG icons
        inter-latin-wght-normal.woff2       Inter variable font from Fontsource 5.2.5
        *-LICENSE.txt                       License notices for the four bundled packages
chatbot/
  admin.py                                  Permission-filtered inbox, message history and design details
```

The project keeps its existing Django Admin URL mount. ProjectAdminSite.get_urls adds staff-only search, activity, profile and settings routes. ReportAdminMixin adds export endpoints inside the booking and payment admins. These views use admin_view and existing model permissions. Customer views, checkout, chat generation and AI services need no changes for the redesign.

## Reporting rules

- All time is the default. Today, the previous 7 or 30 calendar days including today, month to date, year to date and inclusive custom dates use Django's configured timezone. The booking date is the appointment. Payment and design dates are creation times.
- Completed payment amounts are recorded receipts, which can be deposits. They do not represent full booking values or net revenue after refunds. The payment method is unavailable. The gateway is identified only when a Razorpay reference exists.
- A percentage compares the selected range with the immediately preceding range of equal length. It is omitted for all time or a zero baseline. Monthly plots use months with recorded data. Sparklines use up to 12 recorded months.
- Website accounts and contact messages have no creation timestamp. Their totals always cover all time. Registration trends use Django user creation dates. A website account may acquire a linked Django user at first login. Staff account activation, permissions, join dates and last login are managed under Django users and staff.
- AI design styles come from room designs. Most booked packages use the package ID and recorded package type. Booking statuses reflect stored values. Only pending or confirmed bookings can be canceled from the admin. Cancellation does not refund or change payments. Confirmations stay in the verified checkout flow.
- Payments are read-only. Superusers can export the filtered booking and transaction lists. Exports exclude signatures, credentials and private images. Exports contain customer data and should be handled accordingly.
- Global search shows up to five matches per permitted searchable model. The bell opens the admin log. Superusers see all admin entries and other staff see their own. No unread counter, failure explanations, AI retry, booking notes or website-account activation were invented for unsupported data.
- The AI grid opens image previews and fullscreen where supported. Use table view for standard admin actions. Version links require design-version access. Conversation text and room images require separate message and design permissions.
- Dashboard content renders server-side. Filters and paging use regular GET requests. The theme, menu collapse and grid preference are local to the browser.

## Verify

Use a database role allowed to create a separate test database. Keep credentials outside source control.

```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py test myapp.test_admin_panel myapp.tests.ProjectAdminTests myapp.tests.SiteRegressionTests
.\venv\Scripts\python.exe manage.py test
node --check myapp/static/admin_custom/panel.js
node --check myapp/static/admin_custom/charts.js
```

Check a staff account with review-only access and a superuser separately. Verify that dashboard counts follow permissions, chart labels match date filters, filtered CSVs contain only permitted fields, payments cannot be changed and messages require their own access. Use test records for cancellation and deletion checks. At phone width, open the menu, switch themes, scroll the tables, preview an image and inspect the permission selector.
