# Delivery 2: Stage 3B, order confirmation, delivery charge, payment, stock, returns, reports

Needs Delivery 1 (from this chat) applied first. The tests were NOT run in the workspace that wrote this (Django could not be installed there). Run them on your side before using it.

## How it works
- On an accepted request, the shop sees "Confirm the order": amount received now + how paid. One press records the sale at the AGREED quotation price, discount and delivery charge (never today's catalogue price), takes the payment and deducts the stock, once.
- Same rules as a counter sale (one shared function): regular customers pay in full; VIP customers (existing customers marked VIP) can part-pay or pay nothing now and owe the rest; money entered needs a way of payment; not enough stock blocks everything and nothing is saved.
- Double confirm is refused (a request can only ever link to one sale; the request row is locked while confirming).
- The customer is found by phone in your customer list (0801..., 234801... forms); otherwise a new regular customer is created from the request.
- Status steps after confirming: Confirmed, Processing, Dispatched, Completed (buttons on the request). Payment status is read from the sale (Paid in full / Part paid / Not paid yet) and shown to the customer on their page.
- Cancelling an order = Cancel order button (owner) = voids the sale: stock goes back, revenue is removed, the request becomes Cancelled. A confirmed order cannot be rejected or renegotiated.
- Delivery charge: optional (empty = 0). It is part of the sale total, so it counts as income in revenue and cash. The day and month reports show "delivery charges"; the sales CSV has a delivery column. Counter sales also accept an optional delivery_charge through the API. Delivery costs you pay yourself: record them in Expenses (Transport); they lower net profit.
- Returns: goods value is worked out without the delivery charge; the delivery charge is not given back. A full return leaves only the delivery charge as income. Cancelling a return restores stock and figures exactly. No money refunds (existing rule): the value becomes credit.
- A request that is pending, in negotiation, quoted or only accepted is never revenue, cash or profit.

## Migrations
sales 0006 (delivery_charge, existing sales get 0, no figure changes), orders 0006 (link to the sale, new statuses).

## Commands (Windows, in the project folder)
1. Stop the server (Ctrl+C). Copy your database file somewhere safe first.
2. Copy the files from the zip over the project.
3. python manage.py migrate
4. python manage.py makemigrations --check --dry-run      (must say "No changes detected")
5. python manage.py test                                   (new tests: shops/test_order_confirm.py; all earlier tests must still pass)
6. python manage.py runserver, then press Ctrl+F5.

## Limits
- Stock is not reserved for unpaid orders (as you decided).
- Counter-sale screen has no delivery box yet (API only).
- If a test fails on your side, send me the failure text and I will fix it as Delivery 4.
