# Delivery 3: superuser dashboard, trials, subscriptions, suspension and reminders

This is a PATCH ZIP, not a complete Django project. Apply it to the project folder that contains `manage.py`, after Delivery 1 and Delivery 2.

## What is included
- A `subscriptions` Django app with configurable plans, trial/subscription records, audit history and reminder logs.
- Default plans: 3-day, 5-day and 7-day trials, Monthly, Quarterly and Yearly. Configure the paid plan prices in the admin before using them.
- Superuser dashboard cards and a refreshed AIMPI-branded Django admin appearance.
- Shop admin actions to approve, suspend, reactivate, and grant 3-, 5- or 7-day trials.
- Subscription admin actions to extend/end trials, cancel subscriptions, and renew paid subscriptions for 30/90/365 days.
- Server-side expiry enforcement for shop APIs, private customer offer links and new public purchase requests.
- A shop-owner/staff access notice when subscription enforcement is enabled.
- A daily management command for email reminders and status updates.
- Automated tests for subscription access and reminders.

## Important rollout safety
`SUBSCRIPTIONS_ENFORCED` defaults to `False` so existing shops are not unexpectedly locked out immediately after migration.

1. Apply migrations and run the tests.
2. Open `/admin/`, configure the Monthly/Quarterly/Yearly prices under Plans.
3. Grant trials or activate subscriptions for shops that should be allowed to work.
4. Only then set `SUBSCRIPTIONS_ENFORCED=True` in the project's `.env` file and restart Django.

When enforcement is enabled, a shop without a currently valid trial or confirmed paid subscription cannot use protected shop operations. Manual suspension blocks access regardless of the enforcement setting. Shop data is not deleted on expiry. Login and the superuser admin remain available so access can be restored.

## Apply all three deliveries together
1. Stop the server with `Ctrl+C`.
2. Back up `db.sqlite3`, `.env`, and the `media` folder.
3. Extract Delivery 1 into the project root first.
4. Extract Delivery 2 into the same project root second, allowing its newer overlapping files to replace Delivery 1 files.
5. Extract Delivery 3 into the same project root third, allowing Delivery 3's updated files to replace earlier versions.
6. From the directory containing `manage.py`, run:
   ```bat
   python manage.py migrate
   python manage.py makemigrations --check --dry-run
   python manage.py test
   python manage.py runserver
   ```
7. If any command fails, stop and keep the error output. Do not delete the database or run `makemigrations` without reviewing the changes.

## Superuser workflow
- Visit `/admin/` and sign in with the Django superuser account.
- Under Shops, select one or more shops and use the action menu to grant a 3-, 5- or 7-day trial.
- For a custom trial duration, add a Subscription record, choose the shop, set Kind to Free trial, leave Plan blank, enter the duration and start date, and save.
- Under Plans, set the actual prices for paid plans.
- To activate a paid subscription manually, add a Subscription record, select the shop and paid plan, set payment status to Confirmed, set status to Active, and provide a payment reference if available.
- Use renewal actions only after you have actually verified payment. Renewals start at the current subscription's expiry if it is still in the future, otherwise they start now.
- Use Shops actions to suspend or reactivate access. Reactivation does not bypass trial/subscription expiry.

## Email reminders
The command is:
```bat
python manage.py send_subscription_reminders
```
Schedule it to run daily in Windows Task Scheduler if you want automatic daily reminders and expiry-status updates. Email reminders require a configured email sender and an email address for the shop or owner. This delivery does not send WhatsApp reminders; those require a configured WhatsApp Business API integration.

## Test status
The current build environment did not have Django/DRF installed, so the Django test suite and migration checks could not be executed here. Python compilation and the updated inline JavaScript syntax checks were run successfully. Run the commands above in your configured project environment before enabling subscription enforcement.
