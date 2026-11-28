# Kwari Market Business Management System (core API)

Django + Django REST Framework. Multi-shop (tenant-isolated). SQLite locally, PostgreSQL in production.

## Run it
1. Install Python 3.11+ (https://python.org). Windows: tick "Add Python to PATH".
2. In this folder:
   ```
   python -m venv venv
   venv\Scripts\activate          # Windows   (Mac/Linux: source venv/bin/activate)
   pip install -r requirements.txt
   copy .env.example .env         # Mac/Linux: cp .env.example .env   (then edit SECRET_KEY)
   python manage.py makemigrations accounts shops catalogue inventory sales
   python manage.py migrate
   python manage.py test          # run the automated tests
   python manage.py createsuperuser   # this is the Platform Admin (phone + password)
   python manage.py runserver
   ```
3. Open http://127.0.0.1:8000/api/docs/ (interactive API docs) and http://127.0.0.1:8000/admin/ (approve shops).

## PostgreSQL (optional)
Create a database, then set DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT in `.env`.

## API (all under /api/v1/)
| Endpoint | Who |
|---|---|
| POST auth/register/ (phone, password, first_name, shop_name) | public, creates owner + pending shop |
| POST auth/login/ ({"username": phone, "password"}) -> token | public |
| GET auth/me/, POST auth/logout/ | logged in |
| shops/{id}/products/ (CRUD, DELETE archives) | read: members; write: owner or `manage_products` |
| shops/{id}/stock/ (GET, POST restock/adjustment) | write: owner or `adjust_stock` |
| shops/{id}/sales/ (GET, POST), POST sales/{n}/void/ | `record_sales`; void: owner only |
| shops/{id}/staff/ (GET, POST), POST staff/{n}/deactivate/ | owner only |
| GET shops/{id}/reports/summary/ | owner or `view_reports` |

Send the token as header `Authorization: Token <token>`.
Staff permissions: manage_products, adjust_stock, record_sales, view_reports.

## Not built yet
Frontend, customers/debt payments, suppliers, orders and enquiries, expenses, audit log,
shop-profile editing, password reset, public storefront, AI integration endpoints.

## Addresses
- `/` the public marketplace: anyone can search every approved shop's published products. The shop login panel is on the right.
- `/app/` the shop dashboard (owners and staff). `/app/#register` opens the registration form.
- `/admin/` platform admin (approve shops).
