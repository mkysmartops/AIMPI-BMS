# Delivery 1: newest first, customer private link (Stage 3A), feature cards

## Audit of the project you sent (part 1 + part 2)
- Stage 1 and Stage 2 are in the code (requests, negotiation, quotations, history, staff discount limit).
- Nothing of Stage 3 was in the code: no private link, no Cancelled status, no feature cards, no delivery charge on sales, no order confirmation. The "earlier Stage 3 work" mentioned in the plan was not in these zips, so everything was built fresh on top of Stage 2.
- Part 1 contained an old second copy of the project inside `kwari_market/kwari_market/`. It was ignored (it is out of date and not used). You can delete it from your folder.
- Returns, stock movements, VIP/regular rules and reports were read and found consistent.
- IMPORTANT: the workspace used to write this could not download Django, so the tests were NOT run here. All Python files compile and the page scripts were syntax-checked, but you must run the tests on your side (commands below).

## What changed
- Newest first: customer requests, customers and staff lists (sales, expenses, payments already were). Products stay alphabetical on purpose.
- Every request (old ones too) gets a random private code. Page: /offer/<code>/. A wrong or replaced code shows "not found".
- Customer can accept (only the current, unexpired quotation version; pressing twice does nothing), decline with an optional reason (new status Cancelled) and message the shop (shown in History, max 20 messages per request).
- The customer sees: shop name and WhatsApp, product, quantity, status, latest quotation, note about orders outside Nigeria. Never: cost price, profit, stock, history, other customers or shops.
- Dashboard: link box with Copy and "Make a new link" on each request; the WhatsApp quotation message includes the link; the Requests badge counts new + accepted.
- Feature cards at the bottom of the Dashboard home (follow the same permissions as the tabs; 3 / 2 / 1 per row). Hausa wording added (please have a Hausa speaker check it).
- Migrations: orders 0003-0005 (link code added in 3 safe steps, Cancelled status, newest-first), customers 0003. Existing records are kept.

## Files in this zip
See the zip itself; copy everything over your project folder (the one with manage.py), keeping the folder names.

## Commands (Windows, in the project folder)
1. Stop the server (Ctrl+C). Copy your database file somewhere safe first.
2. Copy the files from the zip over the project.
3. python manage.py migrate
4. python manage.py makemigrations --check --dry-run      (must say "No changes detected")
5. python manage.py test                                   (all tests must pass; the new ones are in shops/test_offer_link.py)
6. python manage.py runserver, then press Ctrl+F5 in the browser.
