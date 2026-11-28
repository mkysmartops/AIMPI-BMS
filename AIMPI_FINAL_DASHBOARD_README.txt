AIMPI KWARI BMS — FINAL SUPERUSER DASHBOARD PATCH

What this patch adds
- A custom AIMPI platform control centre at /platform/ (not the default Django admin UI).
- The seven requested sections: Overview; Shops; Trials and Subscriptions; Plans and Prices;
  Customer Requests and Sales; Users and Staff; History and Audit.
- AIMPI / Engineer Aminu branding, navy/blue-black theme, subtle web-pattern background,
  green/amber/red status indicators, responsive layout, and a light/dark theme switch.
- Superuser-only access using the existing Django session; non-superusers are denied.
- Dashboard actions for shop approval/suspension/reactivation, 3/5/7-day trial grants,
  trial extension/end, paid subscription activation after an explicit payment verification,
  subscription cancellation/renewal, plan price/availability updates, and reminder command.
- Read-only views of requests, sales, users/memberships, audit events, and reminder logs.

Compatibility
- This is an add-on patch for the existing AIMPI Kwari BMS project after Deliveries 1, 2, and 3.
- It uses the existing Shop, Membership, User, PurchaseRequest, Sale, Plan, Subscription,
  SubscriptionEvent and ReminderLog models. It does not add or alter database models.
- No new migrations are required for this dashboard patch.
- The existing /admin/ remains available for Django's built-in admin and any operations not
  exposed in the custom dashboard.

Install on Windows
1. Stop the development server with Ctrl+C.
2. Make a backup copy of your project folder and db.sqlite3.
3. Extract this ZIP into the project root — the folder containing manage.py — and allow the
   files to merge/replace the matching config files.
4. Do NOT delete or replace your existing database, media folder, .env file, or migrations.
5. From the project root, run:
       python manage.py check
       python manage.py runserver
6. Open:
       http://127.0.0.1:8000/platform/
   If asked to sign in, use the existing Django superuser account. If already signed into /admin/,
   the same session should be used.
7. If the page styling does not refresh, hard-refresh the browser with Ctrl+F5.

Subscriptions and reminders
- Set paid plan prices in Plans and Prices before activating or renewing those plans.
- The dashboard asks for an explicit confirmation and payment reference before activating or
  renewing a paid subscription. Only do this after independently verifying the payment.
- The "Run reminder check" button executes the existing send_subscription_reminders management
  command. If email is configured, this may send email reminders. Automatic daily execution still
  needs to be scheduled separately in Windows Task Scheduler.
- The existing SUBSCRIPTIONS_ENFORCED setting remains unchanged. Follow Delivery 3's rollout
  instructions before enabling enforcement, so legitimate shops are not accidentally locked out.

Verification note
- Python syntax compilation was checked for platform_dashboard.py, config/urls.py and config/settings.py.
- Django is not installed in the build environment used to prepare this patch, so I could not run
  manage.py check, the migrations check, or the project's Django test suite here. Please run the
  commands above in the project's existing virtual environment and keep any error output for repair.
