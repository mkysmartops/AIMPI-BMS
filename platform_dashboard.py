"""AIMPI Kwari BMS - platform (superuser) dashboard, served at /platform/.

Everything here is protected on the server: the view itself refuses anyone who is not an active superuser, and every
action (all of them POST + CSRF) is checked again inside the handler. Hiding a button in the template is never the
protection. The dashboard reuses the existing models (Shop, Membership, User, Plan, Subscription, SubscriptionEvent,
ReminderLog, PurchaseRequest, Sale); the only new table is PlatformAuditLog for platform-level actions that do not
belong to one shop.
"""
import logging
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from io import StringIO
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.paginator import Paginator
from django.core.management import call_command
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from accounts.models import User
from orders.models import PurchaseRequest
from sales.models import Sale
from shops.models import PERMISSIONS, Membership, Shop
from subscriptions.models import Plan, PlatformAuditLog, ReminderLog, Subscription, SubscriptionEvent
from subscriptions.services import (
    EXPIRING_SOON_DAYS, activate_paid_subscription, coverage_map, current_q, days_left, expired_q, grant_trial,
    latest_records, record_audit, record_event, record_state, renew_paid_subscription, shop_state,
    sync_expired_subscriptions,
)

logger = logging.getLogger(__name__)

LIMIT = 100
PAGE_SIZE = 25
EXTENSION_DAYS = (3, 5, 7)

TABS = (
    ("overview", "Overview", "grid"),
    ("shops", "Shops", "store"),
    ("subscriptions", "Trials and Subscriptions", "clock"),
    ("plans", "Plans and Prices", "tag"),
    ("requests", "Customer Requests and Sales", "cart"),
    ("users", "Users and Staff", "users"),
    ("history", "History and Audit", "list"),
)
TAB_KEYS = [t[0] for t in TABS]
TAB_TITLES = {t[0]: t[1] for t in TABS}


class ActionError(Exception):
    """A refused action. The message is shown to the superuser."""


# ----------------------------------------------------------------------------- access control

def superuser_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            return redirect_to_login(request.get_full_path(), "/admin/login/")
        if not (user.is_active and user.is_superuser):
            return HttpResponseForbidden("This area is restricted to the AIMPI platform superuser.")
        return view(request, *args, **kwargs)
    return wrapper


# ----------------------------------------------------------------------------- small helpers

def _int(post, key, label="record"):
    try:
        return int(str(post.get(key, "")).strip())
    except (TypeError, ValueError):
        raise ActionError(f"Choose a valid {label}.")


def _money(raw, label="amount"):
    try:
        value = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError):
        raise ActionError(f"The {label} is not a valid number.")
    if not value.is_finite() or value < 0 or value >= Decimal("10000000000"):
        raise ActionError(f"The {label} is out of range.")
    return value.quantize(Decimal("0.01"))


def _actor_label(user):
    if not user:
        return "System"
    return f"{user.first_name} ({user.phone})" if user.first_name else user.phone


def _tone(kind):
    k = (kind or "").lower()
    if any(w in k for w in ("expired", "ended", "cancel", "suspend", "deactivat", "failed")):
        return "red"
    if any(w in k for w in ("grant", "approv", "renew", "confirm", "reactivat", "creat", "extend", "updated")):
        return "green"
    return "neutral"


def _nice(code):
    return (code or "").replace("_", " ").capitalize()


def trial_day_options():
    days = sorted(set(Plan.objects.filter(kind=Plan.Kind.TRIAL, is_active=True).values_list("duration_days", flat=True)))
    return days or [3, 5, 7]


def paginate(items, f, per=PAGE_SIZE):
    """Returns (items_on_this_page, pager). Works for lists and querysets. A bad page number falls back safely."""
    paginator = Paginator(items, per)
    page = paginator.get_page(f.get("page") or 1)
    keep = {k: v for k, v in f.items() if v and k != "page"}
    return list(page.object_list), {
        "number": page.number, "num_pages": paginator.num_pages, "total": paginator.count,
        "has_prev": page.has_previous(), "has_next": page.has_next(),
        "prev": page.number - 1, "next": page.number + 1,
        "first": (page.number - 1) * per + 1 if paginator.count else 0,
        "last": min(page.number * per, paginator.count),
        "qs": urlencode(keep),
    }


def _enforced():
    return bool(getattr(settings, "SUBSCRIPTIONS_ENFORCED", False))


# ----------------------------------------------------------------------------- actions (all POST)

def act_approve_shop(request, post):
    with transaction.atomic():
        shop = Shop.objects.select_for_update().get(pk=_int(post, "shop_id", "shop"))
        if shop.status != Shop.Status.PENDING:
            raise ActionError(f"{shop.name} is not waiting for approval.")
        shop.status = Shop.Status.APPROVED
        shop.save(update_fields=["status"])
        record_event(shop, "shop_approved", "Shop approved by platform superuser.", request.user)
    return f"{shop.name} has been approved."


def act_suspend_shop(request, post):
    with transaction.atomic():
        shop = Shop.objects.select_for_update().get(pk=_int(post, "shop_id", "shop"))
        if shop.status == Shop.Status.SUSPENDED:
            raise ActionError(f"{shop.name} is already suspended.")
        shop.status = Shop.Status.SUSPENDED
        shop.save(update_fields=["status"])
        record_event(shop, "shop_suspended", "Shop access manually suspended by platform superuser.", request.user)
    return f"{shop.name} is suspended."


def act_reactivate_shop(request, post):
    with transaction.atomic():
        shop = Shop.objects.select_for_update().get(pk=_int(post, "shop_id", "shop"))
        if shop.status != Shop.Status.SUSPENDED:
            raise ActionError(f"{shop.name} is not suspended.")
        shop.status = Shop.Status.APPROVED
        shop.save(update_fields=["status"])
        record_event(shop, "shop_reactivated", "Shop reactivated; trial/subscription expiry still applies.", request.user)
    return f"{shop.name} has been reactivated."


def act_grant_trial(request, post):
    shop = Shop.objects.get(pk=_int(post, "shop_id", "shop"))
    days = _int(post, "days", "trial length")
    if days not in trial_day_options():
        raise ActionError("Choose one of the available trial lengths.")
    sub = grant_trial(shop, days, request.user)
    return f"{days}-day trial granted to {shop.name}; it expires {timezone.localtime(sub.ends_at):%d %b %Y, %H:%M}."


def act_create_paid_subscription(request, post):
    if post.get("payment_verified") != "yes":
        raise ActionError("Confirm that you have independently verified the payment first.")
    shop = Shop.objects.get(pk=_int(post, "shop_id", "shop"))
    plan = Plan.objects.get(pk=_int(post, "plan_id", "plan"), kind=Plan.Kind.PAID, is_active=True)
    raw = (post.get("amount") or "").strip()
    amount = _money(raw, "amount received") if raw else None
    sub = activate_paid_subscription(shop, plan, post.get("payment_reference"), request.user, amount)
    return f"{plan.name} activated for {shop.name} until {timezone.localtime(sub.ends_at):%d %b %Y}."


def act_renew_subscription(request, post):
    if post.get("payment_verified") != "yes":
        raise ActionError("Confirm that you have independently verified the payment first.")
    previous = Subscription.objects.select_related("shop").get(pk=_int(post, "subscription_id", "subscription"))
    if previous.status == Subscription.Status.CANCELLED:
        raise ActionError("A cancelled subscription cannot be renewed. Activate a new paid subscription instead.")
    plan = Plan.objects.get(pk=_int(post, "plan_id", "plan"), kind=Plan.Kind.PAID, is_active=True)
    reference = (post.get("payment_reference") or "").strip()
    if not reference:
        raise ActionError("Enter the verified payment reference before renewing.")
    new = renew_paid_subscription(previous, actor=request.user, plan=plan, payment_reference=reference)
    return f"{plan.name} renewal recorded for {previous.shop.name}; it runs to {timezone.localtime(new.ends_at):%d %b %Y}."


def act_extend_trial(request, post):
    days = _int(post, "days", "extension")
    if days not in EXTENSION_DAYS:
        raise ActionError("Choose a 3-, 5- or 7-day extension.")
    now = timezone.now()
    with transaction.atomic():
        sub = Subscription.objects.select_for_update().select_related("shop").get(pk=_int(post, "subscription_id", "trial"))
        if sub.kind != Subscription.Kind.TRIAL or sub.status != Subscription.Status.ACTIVE:
            raise ActionError("Only an active free trial can be extended. For an expired trial, grant a new one.")
        if SubscriptionEvent.objects.filter(subscription=sub, event_type="trial_extended",
                                            created_at__gte=now - timedelta(seconds=10)).exists():
            raise ActionError("This trial was only just extended. Check the record before extending again.")
        base = sub.ends_at if sub.ends_at and sub.ends_at > now else now
        sub.ends_at = base + timedelta(days=days)
        sub.duration_days += days
        sub.save(update_fields=["ends_at", "duration_days"])
        record_event(sub.shop, "trial_extended", f"Trial extended by {days} days; new expiry {sub.ends_at}.", request.user, sub)
    return f"{sub.shop.name}: trial extended by {days} days."


def act_end_trial(request, post):
    with transaction.atomic():
        sub = Subscription.objects.select_for_update().select_related("shop").get(pk=_int(post, "subscription_id", "trial"))
        if sub.kind != Subscription.Kind.TRIAL or sub.status != Subscription.Status.ACTIVE:
            raise ActionError("Only an active free trial can be ended.")
        sub.status = Subscription.Status.CANCELLED
        sub.ends_at = timezone.now()
        sub.save(update_fields=["status", "ends_at"])
        record_event(sub.shop, "trial_ended", "Free trial ended early by platform superuser.", request.user, sub)
    return f"{sub.shop.name}: trial ended."


def act_cancel_subscription(request, post):
    with transaction.atomic():
        sub = Subscription.objects.select_for_update().select_related("shop").get(pk=_int(post, "subscription_id", "subscription"))
        if sub.status not in (Subscription.Status.ACTIVE, Subscription.Status.PENDING):
            raise ActionError("Only an active or pending record can be cancelled.")
        sub.status = Subscription.Status.CANCELLED
        sub.save(update_fields=["status"])
        record_event(sub.shop, "subscription_cancelled", "Subscription cancelled by platform superuser.", request.user, sub)
    return f"{sub.shop.name}: record cancelled."


def _plan_values(post, kind, plan=None):
    name = (post.get("name") or "").strip()[:100]
    if not name:
        raise ActionError("Give the plan a name.")
    clash = Plan.objects.filter(name__iexact=name)
    if plan:
        clash = clash.exclude(pk=plan.pk)
    if clash.exists():
        raise ActionError(f"A plan named '{name}' already exists.")
    duration = _int(post, "duration_days", "duration")
    if not 1 <= duration <= 3650:
        raise ActionError("Duration must be between 1 and 3650 days.")
    price = Decimal("0.00") if kind == Plan.Kind.TRIAL else _money(post.get("price", ""), "price")
    active = post.get("is_active") == "on"
    if kind == Plan.Kind.PAID and active and price <= 0:
        raise ActionError("An active paid plan needs a price above zero. Set the price or untick 'Available'.")
    return {"name": name, "duration_days": duration, "price": price, "is_active": active,
            "description": (post.get("description") or "").strip()[:255]}


def act_save_plan(request, post):
    with transaction.atomic():
        plan = Plan.objects.select_for_update().get(pk=_int(post, "plan_id", "plan"))
        values = _plan_values(post, plan.kind, plan)
        changes = []
        for field, new in values.items():
            old = getattr(plan, field)
            if old != new:
                changes.append(f"{field}: {old} -> {new}")
                setattr(plan, field, new)
        if not changes:
            raise ActionError("Nothing changed on this plan.")
        plan.full_clean()
        plan.save()
        record_audit(request.user, "plan_updated", "plan", plan.pk, plan.name, "; ".join(changes))
    existing = plan.subscriptions.count()
    note = f" {existing} existing record(s) keep their recorded dates and amounts." if existing else ""
    return f"Plan '{plan.name}' saved.{note}"


def act_create_plan(request, post):
    kind = post.get("kind")
    if kind not in (Plan.Kind.TRIAL, Plan.Kind.PAID):
        raise ActionError("Choose the plan type.")
    values = _plan_values(post, kind)
    with transaction.atomic():
        plan = Plan(kind=kind, **values)
        plan.full_clean()
        plan.save()
        record_audit(request.user, "plan_created", "plan", plan.pk, plan.name,
                     f"{kind}, {plan.duration_days} days, price {plan.price}")
    return f"Plan '{plan.name}' created."


def act_run_reminders(request, post):
    out, err = StringIO(), StringIO()
    call_command("send_subscription_reminders", stdout=out, stderr=err)
    summary = (out.getvalue().strip().splitlines() or ["Reminder run finished."])[-1]
    record_audit(request.user, "reminders_run", "reminders", "", "Subscription reminders", summary[:255])
    return summary


def act_toggle_user_active(request, post):
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=_int(post, "user_id", "user"))
        if user.pk == request.user.pk:
            raise ActionError("You cannot change your own account here.")
        if user.is_superuser or user.is_staff:
            raise ActionError("Platform accounts are managed only in Django admin, never from here.")
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        record_audit(request.user, "user_reactivated" if user.is_active else "user_deactivated",
                     "user", user.pk, user.phone, "Account " + ("reactivated." if user.is_active else "deactivated; sign-in blocked."))
    return f"{user.phone} is now {'active' if user.is_active else 'deactivated'}."


def act_toggle_membership(request, post):
    with transaction.atomic():
        m = Membership.objects.select_for_update().select_related("user", "shop").get(pk=_int(post, "membership_id", "membership"))
        m.is_active = not m.is_active
        m.save(update_fields=["is_active"])
        record_audit(request.user, "membership_activated" if m.is_active else "membership_deactivated", "membership", m.pk,
                     f"{m.user.phone} @ {m.shop.name}", f"{m.get_role_display()} access " + ("restored." if m.is_active else "switched off."))
    return f"{m.user.phone} at {m.shop.name}: access {'restored' if m.is_active else 'switched off'}."


def act_set_staff_permissions(request, post):
    chosen = post.getlist("permissions")
    bad = [p for p in chosen if p not in PERMISSIONS]
    if bad:
        raise ActionError("Unknown permission selected.")
    with transaction.atomic():
        m = Membership.objects.select_for_update().select_related("user", "shop").get(pk=_int(post, "membership_id", "membership"))
        if m.role != Membership.STAFF:
            raise ActionError("Only staff permissions can be edited. Owners always have every shop permission.")
        new = [p for p in PERMISSIONS if p in chosen]
        if sorted(new) == sorted(m.permissions or []):
            raise ActionError("Nothing changed.")
        old = list(m.permissions or [])
        m.permissions = new
        m.save(update_fields=["permissions"])
        record_audit(request.user, "permissions_updated", "membership", m.pk, f"{m.user.phone} @ {m.shop.name}",
                     f"{', '.join(old) or 'none'} -> {', '.join(new) or 'none'}")
    return f"Permissions updated for {m.user.phone} at {m.shop.name}."


ACTIONS = {
    "approve_shop": act_approve_shop, "suspend_shop": act_suspend_shop, "reactivate_shop": act_reactivate_shop,
    "grant_trial": act_grant_trial, "create_paid_subscription": act_create_paid_subscription,
    "renew_subscription": act_renew_subscription, "extend_trial": act_extend_trial, "end_trial": act_end_trial,
    "cancel_subscription": act_cancel_subscription, "save_plan": act_save_plan, "create_plan": act_create_plan,
    "run_reminders": act_run_reminders, "toggle_user_active": act_toggle_user_active,
    "toggle_membership": act_toggle_membership, "set_staff_permissions": act_set_staff_permissions,
}


# ----------------------------------------------------------------------------- page data

def activity_feed(limit=LIMIT, q="", source="all"):
    """Shop/subscription events and platform audit entries, newest first. Nothing here is ever edited or deleted."""
    items = []
    if source in ("all", "subscription"):
        qs = SubscriptionEvent.objects.select_related("shop", "actor")
        if q:
            qs = qs.filter(Q(shop__name__icontains=q) | Q(event_type__icontains=q) | Q(details__icontains=q)
                           | Q(actor__phone__icontains=q))
        for e in qs[:limit]:
            items.append({"at": e.created_at, "source": "Shop / subscription", "title": _nice(e.event_type),
                          "target": e.shop.name, "details": e.details, "actor": _actor_label(e.actor),
                          "tone": _tone(e.event_type)})
    if source in ("all", "platform"):
        qs = PlatformAuditLog.objects.select_related("actor")
        if q:
            qs = qs.filter(Q(target_label__icontains=q) | Q(action__icontains=q) | Q(details__icontains=q)
                           | Q(actor__phone__icontains=q))
        for a in qs[:limit]:
            items.append({"at": a.created_at, "source": "Platform", "title": _nice(a.action),
                          "target": a.target_label, "details": a.details, "actor": _actor_label(a.actor),
                          "tone": _tone(a.action)})
    items.sort(key=lambda i: i["at"], reverse=True)
    return items[:limit]


def build_overview(now):
    agg = Shop.objects.aggregate(
        total=Count("pk"),
        pending=Count("pk", filter=Q(status=Shop.Status.PENDING)),
        approved=Count("pk", filter=Q(status=Shop.Status.APPROVED)),
        suspended=Count("pk", filter=Q(status=Shop.Status.SUSPENDED)),
    )
    cover = coverage_map(now)
    soon = now + timedelta(days=EXPIRING_SOON_DAYS)
    current_ids = {sid for sid, row in cover.items() if row["current"]}
    expiring_ids = {sid for sid in current_ids if cover[sid]["ends_at"] <= soon}
    trial_ids = {sid for sid in current_ids if cover[sid]["kind"] == Subscription.Kind.TRIAL}
    ended_ids = set(Subscription.objects.filter(expired_q(now) | Q(status=Subscription.Status.CANCELLED))
                    .values_list("shop_id", flat=True)) - current_ids
    approved_ids = set(Shop.objects.filter(status=Shop.Status.APPROVED).values_list("pk", flat=True))
    no_plan_ids = approved_ids - current_ids - ended_ids
    metrics = {
        "shops_total": agg["total"], "shops_pending": agg["pending"], "shops_approved": agg["approved"],
        "shops_suspended": agg["suspended"],
        "trials_active": len(trial_ids), "subs_active": len(current_ids - trial_ids),
        "expiring_soon": len(expiring_ids), "expired": len(ended_ids), "no_plan": len(no_plan_ids),
    }
    names = dict(Shop.objects.filter(pk__in=expiring_ids | ended_ids | no_plan_ids).values_list("pk", "name"))
    expiring = sorted(({"name": names.get(sid, "?"), "pk": sid, "days": days_left(cover[sid]["ends_at"], now),
                        "ends_at": cover[sid]["ends_at"]} for sid in expiring_ids), key=lambda r: r["ends_at"])
    alerts = []
    if agg["pending"]:
        alerts.append({"level": "amber", "tab": "shops", "text": f"{agg['pending']} shop(s) are waiting for approval."})
    if expiring:
        alerts.append({"level": "amber", "tab": "subscriptions",
                       "text": f"{len(expiring)} shop(s) expire within {EXPIRING_SOON_DAYS} days: "
                               + ", ".join(f"{r['name']} ({r['days']}d)" for r in expiring[:4]) + ("…" if len(expiring) > 4 else "")})
    if ended_ids:
        alerts.append({"level": "red", "tab": "subscriptions",
                       "text": f"{len(ended_ids)} shop(s) have an expired or ended trial/subscription and no running cover."})
    if no_plan_ids:
        alerts.append({"level": "amber", "tab": "subscriptions",
                       "text": f"{len(no_plan_ids)} approved shop(s) have never been given a trial or subscription."})
    failed = ReminderLog.objects.filter(status=ReminderLog.Status.FAILED).count()
    if failed:
        alerts.append({"level": "red", "tab": "history", "text": f"{failed} reminder email(s) failed to send."})
    if not _enforced():
        alerts.append({"level": "amber", "tab": "subscriptions",
                       "text": "Subscription enforcement is OFF: expired shops can still use the system until SUBSCRIPTIONS_ENFORCED=True is set."})
    return metrics, alerts, expiring[:6]


def _shop_search(qs, q):
    """Matches shop name/phone/address/email, and also the phone or name of any owner or staff member of the shop."""
    if not q:
        return qs
    people = Membership.objects.filter(
        Q(user__phone__icontains=q) | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)).values("shop_id")
    return qs.filter(Q(name__icontains=q) | Q(phone__icontains=q) | Q(email__icontains=q)
                     | Q(address__icontains=q) | Q(pk__in=people))


def shop_rows(now, f):
    qs = Shop.objects.annotate(
        staff_count=Count("memberships", filter=Q(memberships__role=Membership.STAFF), distinct=True),
    ).order_by("-created_at", "-pk")
    qs = _shop_search(qs, f["q"])
    if f["status"] in (Shop.Status.PENDING, Shop.Status.APPROVED, Shop.Status.SUSPENDED):
        qs = qs.filter(status=f["status"])
    shops = list(qs[:2000])
    ids = [s.pk for s in shops]
    cover, latest = coverage_map(now, ids), latest_records(ids)
    owners = {}
    for m in Membership.objects.filter(shop_id__in=ids, role=Membership.OWNER).select_related("user").order_by("pk"):
        owners.setdefault(m.shop_id, m.user)
    rows = []
    for s in shops:
        code, label, colour = shop_state(s, cover.get(s.pk), latest.get(s.pk), now)
        if f["state"] and f["state"] != code:
            continue
        cv = cover.get(s.pk)
        allowed = code != "suspended" and (not _enforced() or code in ("active", "expiring"))
        rows.append({"shop": s, "owner": owners.get(s.pk), "state": code, "label": label, "colour": colour,
                     "ends_at": cv["ends_at"] if cv else (latest[s.pk].ends_at if s.pk in latest else None),
                     "days": days_left(cv["ends_at"], now) if cv and cv["current"] else None,
                     "allowed": allowed})
    return rows


def subscription_rows(now, f):
    qs = Subscription.objects.select_related("shop", "plan", "created_by").order_by("-created_at", "-pk")
    if f["q"]:
        qs = qs.filter(Q(shop__name__icontains=f["q"]) | Q(payment_reference__icontains=f["q"]) | Q(plan__name__icontains=f["q"]))
    if f["kind"] in (Subscription.Kind.TRIAL, Subscription.Kind.PAID):
        qs = qs.filter(kind=f["kind"])
    soon = now + timedelta(days=EXPIRING_SOON_DAYS)
    state = f["state"]
    if state == "active":
        qs = qs.filter(current_q(now), ends_at__gt=soon)
    elif state == "expiring":
        qs = qs.filter(current_q(now), ends_at__lte=soon)
    elif state == "expired":
        qs = qs.filter(expired_q(now))
    elif state == "ended":
        qs = qs.filter(status=Subscription.Status.CANCELLED)
    elif state == "pending":
        qs = qs.filter(status=Subscription.Status.PENDING)
    total = qs.count()
    subs = list(qs[:LIMIT])
    reminders = {}
    for log in ReminderLog.objects.filter(subscription_id__in=[s.pk for s in subs]).order_by("updated_at"):
        reminders[log.subscription_id] = log
    rows = []
    for s in subs:
        code, label, colour = record_state(s, now)
        rows.append({"sub": s, "state": code, "label": label, "colour": colour,
                     "days": days_left(s.ends_at, now) if code in ("active", "expiring") else None,
                     "reminder": reminders.get(s.pk)})
    return rows, total


def request_and_sale_data(now, f):
    reqs = PurchaseRequest.objects.select_related("shop", "sale").order_by("-created_at", "-pk")
    sales = Sale.objects.select_related("shop").order_by("-created_at", "-pk")
    if f["q"]:
        reqs = reqs.filter(Q(reference__icontains=f["q"]) | Q(customer_name__icontains=f["q"]) | Q(customer_phone__icontains=f["q"])
                           | Q(product_name__icontains=f["q"]) | Q(shop__name__icontains=f["q"]))
        sf = Q(customer_name__icontains=f["q"]) | Q(customer_phone__icontains=f["q"]) | Q(shop__name__icontains=f["q"])
        if f["q"].isdigit():
            sf |= Q(receipt_no=int(f["q"]))
        sales = sales.filter(sf)
    if f["shop"].isdigit():
        reqs, sales = reqs.filter(shop_id=int(f["shop"])), sales.filter(shop_id=int(f["shop"]))
    if f["status"] in PurchaseRequest.Status.values:
        reqs = reqs.filter(status=f["status"])
    if f["sale_status"] in Sale.Status.values:
        sales = sales.filter(status=f["sale_status"])
    pay = f["payment"]
    if pay == "paid":
        sales = sales.filter(amount_paid__gte=F("total"))
    elif pay == "partial":
        sales = sales.filter(amount_paid__gt=0, amount_paid__lt=F("total"))
    elif pay == "unpaid":
        sales = sales.filter(amount_paid=0)
    done = Sale.objects.filter(status=Sale.Status.COMPLETED).aggregate(total=Sum("total"), paid=Sum("amount_paid"), n=Count("pk"))
    S = PurchaseRequest.Status
    summary = {
        "requests_total": PurchaseRequest.objects.count(),
        "requests_open": PurchaseRequest.objects.filter(status__in=PurchaseRequest.OPEN).count(),
        "requests_accepted": PurchaseRequest.objects.filter(status=S.ACCEPTED).count(),
        "requests_fulfilment": PurchaseRequest.objects.filter(status__in=PurchaseRequest.FULFILMENT).count(),
        "sales_completed": done["n"], "sales_total": done["total"] or 0, "sales_paid": done["paid"] or 0,
        "sales_void": Sale.objects.filter(status=Sale.Status.VOID).count(),
    }
    return list(reqs[:LIMIT]), reqs.count(), list(sales[:LIMIT]), sales.count(), summary


def user_data(f):
    """The flat list of accounts (for deactivating a person)."""
    qs = User.objects.annotate(shop_count=Count("memberships", distinct=True)).order_by("-date_joined", "-pk")
    if f["q"]:
        qs = qs.filter(Q(phone__icontains=f["q"]) | Q(first_name__icontains=f["q"]) | Q(last_name__icontains=f["q"])
                       | Q(email__icontains=f["q"]))
    role = f["role"]
    if role == "superuser":
        qs = qs.filter(is_superuser=True)
    elif role == "platform_staff":
        qs = qs.filter(is_staff=True, is_superuser=False)
    elif role == "owner":
        qs = qs.filter(memberships__role=Membership.OWNER).distinct()
    elif role == "staff":
        qs = qs.filter(memberships__role=Membership.STAFF).distinct()
    elif role == "inactive":
        qs = qs.filter(is_active=False)
    return list(qs[:LIMIT]), qs.count()


def shop_groups(f):
    """One entry per shop, with its owner(s) and its staff underneath. Paginated, searchable."""
    qs = _shop_search(Shop.objects.order_by("name"), f["q"])
    if f["status"] in (Shop.Status.PENDING, Shop.Status.APPROVED, Shop.Status.SUSPENDED):
        qs = qs.filter(status=f["status"])
    shops, pager = paginate(qs, f)
    members = {}
    for m in (Membership.objects.filter(shop_id__in=[s.pk for s in shops]).select_related("user")
              .order_by("user__first_name", "user__phone")):
        members.setdefault(m.shop_id, []).append(m)
    groups = []
    for s in shops:
        ms = members.get(s.pk, [])
        owners = [m for m in ms if m.role == Membership.OWNER]
        staff = [m for m in ms if m.role == Membership.STAFF]
        groups.append({"shop": s, "owners": owners, "staff": staff,
                       "staff_active": sum(1 for m in staff if m.is_active)})
    return groups, pager


def _filters(request):
    g = request.GET
    return {k: (g.get(k) or "").strip()[:100] for k in
            ("q", "status", "state", "kind", "shop", "sale_status", "payment", "role", "source", "page")}


# ----------------------------------------------------------------------------- the view

@superuser_required
@never_cache
@require_http_methods(["GET", "POST"])
def platform_dashboard(request):
    if request.method == "POST":
        action = request.POST.get("action", "")
        tab = request.POST.get("tab", "overview")
        tab = tab if tab in TAB_KEYS else "overview"
        if action == "logout":
            logout(request)
            return redirect("/admin/login/")
        handler = ACTIONS.get(action)
        if handler is None:
            messages.warning(request, "No action was performed.")
        else:
            try:
                messages.success(request, handler(request, request.POST))
            except ActionError as exc:
                messages.error(request, str(exc))
            except ValidationError as exc:
                messages.error(request, "; ".join(exc.messages))
            except ValueError as exc:
                messages.error(request, str(exc) or "The action could not be completed.")
            except ObjectDoesNotExist:
                messages.error(request, "That record no longer exists. Refresh and try again.")
        return redirect(f"{reverse('platform-dashboard')}?tab={tab}")

    tab = request.GET.get("tab", "overview")
    tab = tab if tab in TAB_KEYS else "overview"
    now = timezone.now()
    try:
        sync_expired_subscriptions(now=now)  # idempotent: labels + one history event per expired record
    except Exception:  # never let a labelling problem stop the superuser from opening the dashboard
        logger.exception("Expiry sync failed")
    f = _filters(request)
    ctx = {
        "tabs": [{"key": k, "label": l, "icon": i, "active": k == tab} for k, l, i in TABS],
        "active_tab": tab, "active_title": TAB_TITLES[tab], "f": f, "now": now,
        "admin_name": getattr(settings, "PLATFORM_ADMIN_NAME", "Engineer Aminu"),
        "enforcement_enabled": _enforced(), "soon_days": EXPIRING_SOON_DAYS, "limit": LIMIT,
        "nav_pending": Shop.objects.filter(status=Shop.Status.PENDING).count(),
        "nav_open_requests": PurchaseRequest.objects.filter(status__in=PurchaseRequest.OPEN).count(),
    }
    if tab == "overview":
        ctx["metrics"], ctx["alerts"], ctx["expiring"] = build_overview(now)
        ctx["recent"] = activity_feed(8)
    elif tab == "shops":
        ctx["rows"], ctx["pager"] = paginate(shop_rows(now, f), f)
        ctx["total"] = ctx["pager"]["total"]
        ctx["trial_days"] = trial_day_options()
    elif tab == "subscriptions":
        ctx["rows"], ctx["total"] = subscription_rows(now, f)
        ctx["trial_days"] = trial_day_options()
        ctx["paid_plans"] = Plan.objects.filter(kind=Plan.Kind.PAID, is_active=True).order_by("duration_days", "name")
        ctx["all_shops"] = Shop.objects.exclude(status=Shop.Status.SUSPENDED).order_by("name")[:500]
        ctx["metrics"], _, ctx["expiring"] = build_overview(now)
    elif tab == "plans":
        ctx["plans"] = Plan.objects.annotate(record_count=Count("subscriptions")).order_by("kind", "duration_days", "name")
    elif tab == "requests":
        (ctx["requests"], ctx["requests_total"], ctx["sales"], ctx["sales_total"], ctx["summary"]) = request_and_sale_data(now, f)
        ctx["all_shops"] = Shop.objects.order_by("name")[:500]
        ctx["request_statuses"] = PurchaseRequest.Status.choices
    elif tab == "users":
        ctx["groups"], ctx["pager"] = shop_groups(f)
        ctx["users"], ctx["users_total"] = user_data(f)
        ctx["permission_choices"] = [(p, _nice(p)) for p in PERMISSIONS]
    elif tab == "history":
        ctx["feed"] = activity_feed(150, f["q"], f["source"] if f["source"] in ("subscription", "platform") else "all")
        ctx["reminders"] = ReminderLog.objects.select_related("subscription__shop").order_by("-updated_at")[:50]
    return render(request, "platform_dashboard.html", ctx)
