NOTE: superseded by FINAL_SUPERUSER_DASHBOARD_README.txt (final dashboard update). Steps below still apply.

AIMPI KWARI BMS — INTEGRATED SOURCE UPDATE

This ZIP combines the original project source with Deliveries 1, 2, 3, the superuser dashboard patch, and the newest-first request ordering fix.

IMPORTANT: This is a SOURCE PROJECT ZIP, not a database backup. It intentionally does not include db.sqlite3, your .env, venv, media uploads, or generated staticfiles. Keep those from your existing working project.

SAFEST INSTALL
1. Stop Django with Ctrl+C.
2. Make a backup copy of your whole current project folder, especially db.sqlite3, .env, and media.
3. Extract this ZIP into a NEW folder first (recommended), not directly over your current folder.
4. Copy your existing .env, db.sqlite3, and media folder into that new folder if you want to preserve them. Do not overwrite the new source files with an older project copy.
5. From the new folder, activate your existing compatible virtual environment or create/install dependencies from requirements.txt.
6. Run: python manage.py check
7. Run: python manage.py migrate
8. Run: python manage.py makemigrations --check --dry-run
9. Run: python manage.py test
10. Only if those checks succeed, run: python manage.py runserver
11. Sign in as a Django superuser and open http://127.0.0.1:8000/platform/

Dashboard route: /platform/
Django admin remains at /admin/.

SUBSCRIPTION SAFETY
SUBSCRIPTIONS_ENFORCED remains False by default. Do not enable it until plans and trials/subscriptions are configured for existing shops. Paid activations/renewals should only be recorded after you independently verify payment. The reminder management command is send_subscription_reminders; scheduling it daily still requires Windows Task Scheduler and configured email.

VERIFICATION LIMITATION
The builder could verify ZIP contents and Python syntax only. Django and Django REST Framework are not installed in the build environment, so manage.py check, migrations checks, and Django tests have NOT been run here. Please run the commands above in your project environment before relying on the update.
