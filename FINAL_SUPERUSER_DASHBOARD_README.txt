AIMPI KWARI BMS - FINAL SUPERUSER DASHBOARD (integrated source update)
======================================================================

This ZIP is the complete project source (Deliveries 1, 2 and 3 plus the final dashboard). It does NOT contain
db.sqlite3, .env, media/, venv/ or staticfiles/ - keep your own.

WHAT CHANGED
- Users and Staff now lists ONE LINE PER SHOP; open a shop to see its owner and staff, switch any person or the whole
  shop off, and edit staff permissions. Shops and Users tabs have a big search box (shop name/phone, or owner/staff name/
  phone) and 25-per-page paging. The shop drop-downs in Trials and Subscriptions have a type-to-find box.
- ALSO RESTYLED: the Django admin at /admin/ (templates/admin/base_site.html, templates/admin/subscriptions_index.html,
  static/admin_aimpi.css): same navy/blue-black/black/white + dark-green accent, spider-web background, light and dark
  mode (uses Django's own theme switch), green/amber/red summary cards, header "AIMPI Kwari BMS · Engineer Aminu",
  account "Engineer Aminu · Super user", and a "Platform dashboard" link. Not run in a real Django admin here.
- /platform/ is now a full custom dashboard (navy / blue-black / black / white, small dark-green accent, CSS
  spider-web background, light + dark mode, responsive down to phones). Header: "AIMPI Kwari BMS · Engineer Aminu".
  Account: "Engineer Aminu · Super user". (Override the name with PLATFORM_ADMIN_NAME in settings if ever needed.)
- Seven sections: Overview, Shops, Trials and Subscriptions, Plans and Prices, Customer Requests and Sales,
  Users and Staff, History and Audit.
- BUG FIXED: the previous /platform/ patch queried memberships under the wrong name (Count("membership")) and would
  have crashed on every page load. Replaced entirely.
- Subscriptions: green = active, amber = ends within 7 days, red = expired/ended. Expired records are labelled
  "expired" once, with one history event each (on dashboard load and by the reminder command).
- Duplicate protection: a payment reference can be used once; a shop with a running paid plan must be Renewed, not
  re-activated; renewals queue after current cover and never overlap; repeated clicks do not repeat actions.
- Plans: edit name, price, duration, features, availability; create plans. Existing subscription records keep their
  own dates and amounts. Plan edits are audited.
- Users: deactivate/reactivate shop users, switch a shop membership on/off, edit staff permissions. Superuser rights
  cannot be granted from the dashboard, registration or staff management; platform accounts are managed in /admin/.
- History: shop approvals, trials, subscriptions, renewals, expiries (SubscriptionEvent) plus platform actions
  (new table PlatformAuditLog). Nothing is back-filled; old records are untouched.
- /admin/ approve action now also writes a history event.

INSTALL / UPDATE (Windows)
1. Stop the server (Ctrl+C). Back up db.sqlite3, .env and media\.
2. Extract this ZIP into a NEW folder. Copy your db.sqlite3, .env and media\ into it.
3. Activate your virtual environment (or create one) and run: pip install -r requirements.txt
4. python manage.py check
5. python manage.py migrate            (one new migration: subscriptions 0003_platformauditlog - adds one table)
6. python manage.py makemigrations --check --dry-run     (should report "No changes detected")
7. python manage.py test > test_result.txt 2>&1          (open the file; the last lines must say OK)
8. python manage.py runserver, sign in at /admin/login/ with your superuser, then open /platform/ (Ctrl+F5).
   In production run python manage.py collectstatic so the dashboard CSS/JS are served.

SUBSCRIPTION ENFORCEMENT
SUBSCRIPTIONS_ENFORCED still defaults to False so no shop is locked out by surprise. The dashboard shows a clear
banner while it is off. Give every legitimate shop a trial or subscription first, then set
SUBSCRIPTIONS_ENFORCED=True in .env and restart. Schedule  python manage.py send_subscription_reminders  daily
(Windows Task Scheduler) for automatic reminders and expiry labelling.

HONEST VERIFICATION REPORT
The build environment had no Django/DRF and no internet, so these were NOT run here: manage.py check, migrate,
makemigrations --check, and the Django test suite (existing 54 tests + the new tests in
subscriptions/test_platform_dashboard.py). The migration was written by hand to match the model; the test
MigrationTests will tell you if it differs. What WAS done: Python compilation of every changed file, tag-balance
check of every template, JavaScript syntax check, and a visual check of all seven sections in headless Chromium
(dark, light, desktop/tablet/phone widths, no horizontal overflow) using a stand-in renderer with sample data - not
the real Django template engine. Please run steps 4-7 above and send me test_result.txt if anything fails.
