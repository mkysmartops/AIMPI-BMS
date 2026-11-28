AIMPI Kwari BMS - Request ordering fix

This patch replaces orders/views.py only.
It adds stable newest-first ordering to PurchaseRequestViewSet.get_queryset():
    order_by("-created_at", "-pk")
This is intended to fix the newest-first test failure and Django's unordered pagination warning for the purchase-request list.

Apply by extracting this ZIP into the project root, allowing it to replace orders/views.py.
No database migration is required.
Validation performed here: Python syntax compilation only. The Django test suite was not run in this environment.
