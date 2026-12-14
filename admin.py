"""Token-protected, privacy-minimised operational metrics blueprint."""

from __future__ import annotations

import hmac
import json
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from threading import Lock

from flask import (
    Blueprint,
    current_app,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy import String, and_, cast, func, or_
from sqlalchemy.exc import IntegrityError

from config import (
    ADMIN_MFA_ENCRYPTION_KEY,
    ADMIN_PASSWORD,
    ADMIN_TOKEN,
    ENV,
)
from db import SessionLocal
from models import (
    AdminAuditEvent,
    AdminOperator,
    Advocate,
    AnalyticsEvent,
    Booking,
    BookingBlackout,
    BookingCapacityOverride,
    BookingFulfillment,
    BookingStatus,
    CaseBrief,
    DocumentAuditEvent,
    DocumentOrder,
    DocumentTemplateApproval,
    Feedback,
    InboundMessageEvent,
    ManualContactEvent,
    OutboxJob,
    PaymentReconciliation,
    SupportRequest,
    User,
    WebhookEvent,
    utc_now,
)
from services.booking_service import SLOT_MAP, reschedule_paid_booking
from services.fulfillment_service import (
    ensure_booking_fulfillment,
    scheduled_end_utc,
)
from services.payment_reconciliation_service import (
    lock_matching_payment_reconciliations,
)
from services.document_catalogue import (
    PRODUCT_CODE,
    catalogue_configuration,
    customer_visible,
    registered_product_codes,
    resolve_product,
)
from services.document_capacity_service import capacity_snapshot
from services.document_operations_service import (
    queue_final_redelivery,
    reconcile_document_order,
    request_refund_review,
)
from services.admin_identity_service import authenticate_operator
from services.document_release_service import (
    approval_for_product,
    record_approval,
    release_gate,
    release_manifest,
    release_readiness,
)


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
_OPERATOR_PATTERN = re.compile(r"^[A-Za-z0-9._@+-]{2,120}$")
_NAMED_ROLES = frozenset({"ADMIN", "OPERATOR", "VIEWER", "ADVOCATE"})
_DOCUMENT_APPROVAL_VALIDATION_ERRORS = frozenset(
    {
        "approval_identity_fields_required",
        "invalid_approval_decision",
        "invalid_approval_timestamp",
        "approval_authentication_date_cannot_be_future",
        "approval_review_date_must_be_future",
        "template_aggregate_hash_mismatch",
        "invalid_golden_artifact_hashes",
        "invalid_golden_hash",
    }
)
_ADVOCATE_ENDPOINTS = frozenset({"admin.logout"})
_LOGIN_ATTEMPT_LIMIT = 5
_LOGIN_ATTEMPT_WINDOW_SECONDS = 15 * 60
_login_attempts: dict[str, deque[float]] = defaultdict(deque)
_login_attempts_guard = Lock()
_ADMIN_ONLY_MUTATIONS = frozenset(
    {
        "admin.create_advocate",
        "admin.verify_advocate",
        "admin.create_blackout",
        "admin.create_capacity_override",
        "admin.deactivate_blackout",
        "admin.deactivate_capacity_override",
        "admin.retry_outbox_job",
        "admin.revoke_document_template_release",
    }
)


def _provided_token() -> str:
    authorization = request.headers.get("Authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return request.headers.get("X-Admin-Token", "").strip()


def _token_authorized() -> bool:
    provided = _provided_token()
    return bool(
        ADMIN_TOKEN
        and provided
        and hmac.compare_digest(provided, ADMIN_TOKEN)
    )


def _session_authorized() -> bool:
    if session.get("admin_authenticated") is not True:
        return False
    if session.get("admin_auth_mode") == "named_mfa":
        return _session_operator() is not None
    return bool(
        session.get("admin_auth_mode") == "legacy_bootstrap"
        and ENV != "production"
        and _named_operator_count() == 0
        and _OPERATOR_PATTERN.fullmatch(
            str(session.get("operator_id") or "")
        )
    )


def _authorized() -> bool:
    return _token_authorized() or _session_authorized()


def _operator_id() -> str:
    if (
        not _token_authorized()
        and session.get("admin_auth_mode") == "named_mfa"
    ):
        identity = _session_operator()
        value = str((identity or {}).get("operator_id") or "").strip()
        return value if _OPERATOR_PATTERN.fullmatch(value) else ""

    value = request.headers.get("X-Operator-ID", "").strip()
    if not value and _session_authorized():
        value = str(session.get("operator_id") or "").strip()
    return value if _OPERATOR_PATTERN.fullmatch(value) else ""


def _named_operator_count() -> int:
    cached = getattr(g, "admin_named_operator_count", None)
    if cached is not None:
        return int(cached)
    db = SessionLocal()
    try:
        count = int(db.query(func.count(AdminOperator.id)).scalar() or 0)
    finally:
        db.close()
    g.admin_named_operator_count = count
    return count


def _session_operator() -> dict[str, object] | None:
    cached = getattr(g, "admin_session_identity", None)
    if cached is not None:
        return cached or None
    if (
        session.get("admin_auth_mode") != "named_mfa"
        or session.get("admin_mfa_authenticated") is not True
    ):
        g.admin_session_identity = {}
        return None
    try:
        operator_db_id = int(session.get("admin_operator_db_id"))
    except (TypeError, ValueError):
        g.admin_session_identity = {}
        return None
    db = SessionLocal()
    try:
        operator = db.get(AdminOperator, operator_db_id)
        if (
            operator is None
            or not operator.active
            or not operator.mfa_enrolled_at
            or operator.role not in _NAMED_ROLES
            or operator.operator_id != session.get("operator_id")
            or int(operator.session_version or 0)
            != session.get("admin_session_version")
        ):
            identity = {}
        else:
            identity = {
                "operator_db_id": operator.id,
                "operator_id": operator.operator_id,
                "display_name": operator.display_name,
                "role": operator.role,
            }
    finally:
        db.close()
    g.admin_session_identity = identity
    return identity or None


def _browser_admin_available() -> bool:
    if not ADMIN_TOKEN or not current_app.secret_key:
        return False
    if _named_operator_count() > 0:
        return bool(ADMIN_MFA_ENCRYPTION_KEY)
    return bool(
        ENV != "production"
        and ADMIN_PASSWORD
        and len(ADMIN_PASSWORD) >= 16
    )


def _csrf_token() -> str:
    token = str(session.get("admin_csrf_token") or "")
    if len(token) < 32:
        token = secrets.token_urlsafe(32)
        session["admin_csrf_token"] = token
    return token


def _csrf_authorized() -> bool:
    expected = str(session.get("admin_csrf_token") or "")
    provided = (
        request.headers.get("X-CSRF-Token", "").strip()
        or request.form.get("csrf_token", "").strip()
    )
    return bool(
        expected
        and provided
        and hmac.compare_digest(expected, provided)
    )


def _login_client_key() -> str:
    return str(request.remote_addr or "unknown")[:128]


def _prune_login_attempts(attempts: deque[float], now: float) -> None:
    cutoff = now - _LOGIN_ATTEMPT_WINDOW_SECONDS
    while attempts and attempts[0] <= cutoff:
        attempts.popleft()


def _login_rate_limited(client_key: str) -> bool:
    now = time.monotonic()
    with _login_attempts_guard:
        attempts = _login_attempts[client_key]
        _prune_login_attempts(attempts, now)
        return len(attempts) >= _LOGIN_ATTEMPT_LIMIT


def _record_failed_login(client_key: str) -> None:
    now = time.monotonic()
    with _login_attempts_guard:
        attempts = _login_attempts[client_key]
        _prune_login_attempts(attempts, now)
        attempts.append(now)


def _clear_failed_logins(client_key: str) -> None:
    with _login_attempts_guard:
        _login_attempts.pop(client_key, None)


def _json_body() -> dict:
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


def _registered_product_filter():
    product_code = str(request.args.get("product_code") or "").strip()
    if not product_code:
        return "", None
    try:
        resolve_product(product_code)
    except KeyError:
        return "", (jsonify({"error": "unknown_document_product"}), 404)
    return product_code, None


def _masked_contact(value: str | None) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if not digits:
        return "Not available"
    return f"••••••{digits[-4:]}"


def _is_verified_advocate(advocate: Advocate) -> bool:
    return bool(
        advocate.verification_status == "VERIFIED"
        and advocate.verification_ref
        and advocate.verified_at is not None
    )


def _advocate_verification_issues(advocate: Advocate) -> list[str]:
    """Check registration fields; this does not authenticate credentials."""
    required = ("name", "email", "phone", "bar_registration_number", "category", "district")
    issues = [field for field in required if not str(getattr(advocate, field) or "").strip()]
    email = str(advocate.email or "").strip()
    phone = str(advocate.phone or "").strip()
    if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        issues.append("email")
    if phone and not re.fullmatch(r"\+?[0-9]{8,16}", phone):
        issues.append("phone")
    return issues


def _normalized_scope_value(value: str | None) -> str:
    return " ".join(str(value or "").split()).casefold()


def _parse_optional_timestamp(value) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise ValueError("invalid_follow_up_due_at") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _audit(
    db,
    *,
    action: str,
    target_type: str,
    target_id: str | int,
    before: dict,
    after: dict,
) -> None:
    db.add(
        AdminAuditEvent(
            operator_id=_operator_id(),
            action=action[:100],
            target_type=target_type[:80],
            target_id=str(target_id)[:120],
            before_json=json.dumps(before, sort_keys=True, default=str),
            after_json=json.dumps(after, sort_keys=True, default=str),
            request_id=request.headers.get("X-Request-ID", "")[:128] or None,
        )
    )


@admin_bp.before_request
def protect_admin_routes():
    if request.endpoint == "admin.login":
        if not _browser_admin_available():
            return jsonify({"error": "not_found"}), 404
        return None
    if not ADMIN_TOKEN:
        return jsonify({"error": "not_found"}), 404
    if not _authorized():
        if request.endpoint == "admin.appointments":
            return redirect(url_for("admin.login"))
        return (
            jsonify({"error": "unauthorized"}),
            401,
            {"WWW-Authenticate": "Bearer"},
        )
    if _session_authorized() and not _token_authorized():
        identity = _session_operator() or {}
        if (
            identity.get("role") == "ADVOCATE"
            and request.endpoint not in _ADVOCATE_ENDPOINTS
        ):
            return jsonify({"error": "insufficient_role"}), 403
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if not _operator_id():
            error = (
                "valid_x_operator_id_required"
                if _token_authorized()
                else "valid_operator_id_required"
            )
            return jsonify({"error": error}), 400
        if _session_authorized() and not _token_authorized():
            identity = _session_operator() or {}
            role = str(identity.get("role") or "")
            admin_only = bool(
                request.endpoint in _ADMIN_ONLY_MUTATIONS
                or (
                    request.endpoint == "admin.document_template_release"
                    and request.method == "POST"
                )
            )
            if role == "VIEWER" or (admin_only and role != "ADMIN"):
                return jsonify({"error": "insufficient_role"}), 403
            if not _csrf_authorized():
                return jsonify({"error": "invalid_csrf_token"}), 403
    return None


@admin_bp.after_request
def prevent_sensitive_caching(response):
    response.headers["Cache-Control"] = "no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=(), payment=()"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    )
    return response


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if _session_authorized():
        return redirect(url_for("admin.appointments"))

    error = ""
    csrf_token = _csrf_token()
    named_authentication = _named_operator_count() > 0
    if request.method == "POST":
        client_key = _login_client_key()
        if _login_rate_limited(client_key):
            return (
                render_template(
                    "admin_login.html",
                    csrf_token=csrf_token,
                    error="Too many attempts. Please wait 15 minutes.",
                    mfa_required=named_authentication,
                ),
                429,
            )

        operator_id = request.form.get("operator_id", "").strip()
        password = request.form.get("password", "")
        authentication = None
        credentials_valid = False
        if named_authentication and _csrf_authorized():
            db = SessionLocal()
            try:
                authentication = authenticate_operator(
                    db,
                    operator_id=operator_id,
                    password=password,
                    second_factor=request.form.get(
                        "verification_code",
                        "",
                    ),
                    encryption_key=ADMIN_MFA_ENCRYPTION_KEY,
                )
                if authentication.authenticated:
                    db.add(
                        AdminAuditEvent(
                            operator_id=authentication.operator_id,
                            action="admin.login",
                            target_type="admin_operator",
                            target_id=str(authentication.operator_db_id),
                            before_json="{}",
                            after_json=json.dumps(
                                {"method": authentication.method},
                                sort_keys=True,
                            ),
                            request_id=request.headers.get(
                                "X-Request-ID",
                                "",
                            )[:128]
                            or None,
                        )
                    )
                db.commit()
                credentials_valid = authentication.authenticated
            except Exception:
                db.rollback()
                current_app.logger.exception(
                    "Named administrator authentication failed safely"
                )
            finally:
                db.close()
        elif not named_authentication:
            credentials_valid = bool(
                ENV != "production"
                and _OPERATOR_PATTERN.fullmatch(operator_id)
                and password
                and hmac.compare_digest(password, ADMIN_PASSWORD)
                and _csrf_authorized()
            )
        if credentials_valid:
            _clear_failed_logins(client_key)
            session.clear()
            session.permanent = True
            session["admin_authenticated"] = True
            if authentication is not None:
                session["admin_auth_mode"] = "named_mfa"
                session["admin_operator_db_id"] = (
                    authentication.operator_db_id
                )
                session["operator_id"] = authentication.operator_id
                session["admin_role"] = authentication.role
                session["admin_session_version"] = (
                    authentication.session_version
                )
                session["admin_mfa_authenticated"] = True
            else:
                session["admin_auth_mode"] = "legacy_bootstrap"
                session["operator_id"] = operator_id
            session["admin_csrf_token"] = secrets.token_urlsafe(32)
            return redirect(url_for("admin.appointments"))

        _record_failed_login(client_key)
        error = (
            "Invalid operator ID, password, or verification code."
            if named_authentication
            else "Invalid operator ID or password."
        )

    return render_template(
        "admin_login.html",
        csrf_token=csrf_token,
        error=error,
        mfa_required=named_authentication,
    )


@admin_bp.post("/logout")
def logout():
    session.clear()
    response = redirect(url_for("admin.login"))
    response.delete_cookie(
        current_app.config.get(
            "SESSION_COOKIE_NAME",
            "nyaysetu_admin_session",
        ),
        path="/",
    )
    return response


@admin_bp.get("/appointments")
def appointments():
    return render_template(
        "admin_appointments.html",
        operator_id=_operator_id(),
        csrf_token=_csrf_token(),
        booking_slots=tuple(SLOT_MAP.items()),
    )


@admin_bp.get("/metrics")
def metrics():
    """Return aggregate operating metrics without contact or legal-message data."""

    product_code_filter, product_filter_error = _registered_product_filter()
    if product_filter_error is not None:
        return product_filter_error

    db = SessionLocal()
    try:
        since = utc_now() - timedelta(days=30)
        booking_status_counts = {
            (status.value if isinstance(status, BookingStatus) else str(status)): count
            for status, count in (
                db.query(Booking.status, func.count(Booking.id))
                .group_by(Booking.status)
                .all()
            )
        }
        category_counts = {
            (category or "unknown"): count
            for category, count in (
                db.query(Booking.category, func.count(Booking.id))
                .filter(Booking.created_at >= since)
                .group_by(Booking.category)
                .all()
            )
        }
        avg_rating = db.query(func.avg(Feedback.rating)).scalar()
        paid_total = (
            db.query(func.coalesce(func.sum(Booking.amount), 0))
            .filter(
                Booking.status.in_(
                    (BookingStatus.PAID, BookingStatus.COMPLETED)
                )
            )
            .scalar()
        )
        outbox_counts = {
            str(status): int(count)
            for status, count in (
                db.query(OutboxJob.status, func.count(OutboxJob.id))
                .group_by(OutboxJob.status)
                .all()
            )
        }
        webhook_counts = {
            str(status): int(count)
            for status, count in (
                db.query(WebhookEvent.status, func.count(WebhookEvent.id))
                .group_by(WebhookEvent.status)
                .all()
            )
        }
        fulfillment_counts = {
            str(status): int(count)
            for status, count in (
                db.query(
                    BookingFulfillment.status,
                    func.count(BookingFulfillment.id),
                )
                .group_by(BookingFulfillment.status)
                .all()
            )
        }
        document_count_query = db.query(
            DocumentOrder.state,
            func.count(DocumentOrder.id),
        )
        if product_code_filter:
            document_count_query = document_count_query.filter(
                DocumentOrder.product_code == product_code_filter
            )
        document_order_counts = {
            str(state): int(count)
            for state, count in (
                document_count_query
                .group_by(DocumentOrder.state)
                .all()
            )
        }
        product_state_query = db.query(
            DocumentOrder.product_code,
            DocumentOrder.state,
            func.count(DocumentOrder.id),
        )
        if product_code_filter:
            product_state_query = product_state_query.filter(
                DocumentOrder.product_code == product_code_filter
            )
        document_orders_by_product: dict[str, dict[str, int]] = {}
        for product_code, state, count in product_state_query.group_by(
            DocumentOrder.product_code,
            DocumentOrder.state,
        ).all():
            document_orders_by_product.setdefault(
                str(product_code),
                {},
            )[str(state)] = int(count)
        oldest_outbox = (
            db.query(func.min(OutboxJob.created_at))
            .filter(OutboxJob.status.in_(("PENDING", "RUNNING")))
            .scalar()
        )

        payload = {
            "generated_at": utc_now().isoformat(timespec="seconds") + "Z",
            "users": {
                "total": db.query(func.count(User.id)).scalar() or 0,
                "last_30_days": (
                    db.query(func.count(User.id))
                    .filter(User.created_at >= since)
                    .scalar()
                    or 0
                ),
            },
            "bookings": {
                "total": db.query(func.count(Booking.id)).scalar() or 0,
                "by_status": booking_status_counts,
                "last_30_days_by_category": category_counts,
                "recorded_paid_value_inr": int(paid_total or 0),
            },
            "support": {
                "open": (
                    db.query(func.count(SupportRequest.id))
                    .filter(SupportRequest.status == "OPEN")
                    .scalar()
                    or 0
                ),
            },
            "feedback": {
                "responses": db.query(func.count(Feedback.id)).scalar() or 0,
                "average_rating": (
                    round(float(avg_rating), 2) if avg_rating is not None else None
                ),
            },
            "analytics_events_last_30_days": (
                db.query(func.count(AnalyticsEvent.id))
                .filter(AnalyticsEvent.created_at >= since)
                .scalar()
                or 0
            ),
            "operations": {
                "outbox_by_status": outbox_counts,
                "oldest_active_outbox_at": (
                    oldest_outbox.isoformat() + "Z"
                    if oldest_outbox
                    else None
                ),
                "webhooks_by_status": webhook_counts,
                "fulfillments_by_status": fulfillment_counts,
                "open_payment_reconciliations": (
                    db.query(func.count(PaymentReconciliation.id))
                    .filter(PaymentReconciliation.status == "OPEN")
                    .scalar()
                    or 0
                ),
                "overdue_support": (
                    db.query(func.count(SupportRequest.id))
                    .filter(
                        SupportRequest.status.in_(
                            ("OPEN", "IN_PROGRESS", "WAITING_USER")
                        ),
                        SupportRequest.sla_due_at.is_not(None),
                        SupportRequest.sla_due_at < utc_now(),
                    )
                    .scalar()
                    or 0
                ),
                "active_inbound_claims": (
                    db.query(func.count(InboundMessageEvent.id))
                    .filter(InboundMessageEvent.status == "PROCESSING")
                    .scalar()
                    or 0
                ),
                "document_studio_capacity": capacity_snapshot(db),
                "document_product_scope": (
                    product_code_filter or "all"
                ),
                "document_orders_by_state": document_order_counts,
                "document_orders_by_product": document_orders_by_product,
            },
        }
        return jsonify(payload)
    finally:
        db.close()


@admin_bp.get("/document-products")
def document_products():
    """Expose non-secret catalogue and release state to operators."""

    db = SessionLocal()
    try:
        configuration = catalogue_configuration()
        readiness = release_readiness(db)
        return jsonify(
            {
                "configuration": {
                    "ok": configuration.ok,
                    "reason_code": configuration.reason_code,
                    "enabled_product_codes": list(
                        configuration.enabled_product_codes
                    ),
                },
                "release": readiness,
                "items": [
                    {
                        "product_code": product.code,
                        "display_name": product.display_name,
                        "language": product.language,
                        "jurisdiction": product.jurisdiction,
                        "output_classification": (
                            product.output_classification
                        ),
                        "template_version": product.template_version,
                        "schema_version": product.schema_version,
                        "price_model": product.price_model,
                        "price_minor": product.price_minor,
                        "currency": product.currency,
                        "turnaround_label": product.turnaround_label,
                        "customer_visible": customer_visible(product.code),
                        "release": readiness["products"].get(
                            product.code,
                            {
                                "ok": False,
                                "reason_code": "PRODUCT_NOT_ENABLED",
                            },
                        ),
                    }
                    for product in (
                        resolve_product(code)
                        for code in registered_product_codes()
                    )
                ],
            }
        )
    finally:
        db.close()


@admin_bp.get("/document-orders")
def document_orders():
    """Expose privacy-minimised Draft Studio state to operators.

    Draft answers and user contact data are intentionally excluded. This is
    an operational ledger, not a document download endpoint.
    """

    try:
        limit = max(1, min(int(request.args.get("limit", "50")), 100))
    except (TypeError, ValueError):
        return jsonify({"error": "invalid_limit"}), 400
    product_code_filter, product_filter_error = _registered_product_filter()
    if product_filter_error is not None:
        return product_filter_error

    db = SessionLocal()
    try:
        query = db.query(DocumentOrder)
        if product_code_filter:
            query = query.filter(
                DocumentOrder.product_code == product_code_filter
            )
        orders = query.order_by(DocumentOrder.id.desc()).limit(limit).all()
        return jsonify(
            {
                "scope": (
                    f"document_product:{product_code_filter}"
                    if product_code_filter
                    else "all_document_orders"
                ),
                "capacity": capacity_snapshot(db),
                "items": [
                    {
                        "reference": order.public_ref,
                        "product_code": order.product_code,
                        "template_version": order.template_version,
                        "state": order.state,
                        "current_step": order.current_step,
                        "output_classification": (
                            order.output_classification
                        ),
                        "release_status": order.release_status,
                        "exception_code": order.exception_code,
                        "payment_processed": bool(order.payment_processed),
                        "final_available_until": (
                            order.final_available_until.isoformat() + "Z"
                            if order.final_available_until
                            else None
                        ),
                        "created_at": (
                            order.created_at.isoformat()
                            if order.created_at
                            else None
                        ),
                        "updated_at": (
                            order.updated_at.isoformat()
                            if order.updated_at
                            else None
                        ),
                    }
                    for order in orders
                ],
            }
        )
    finally:
        db.close()


@admin_bp.get("/document-orders/<string:public_ref>")
def document_order_detail(public_ref: str):
    """Return one privacy-safe order and its recent operational audit."""

    db = SessionLocal()
    try:
        order = (
            db.query(DocumentOrder)
            .filter(DocumentOrder.public_ref == public_ref)
            .one_or_none()
        )
        if not order:
            return jsonify({"error": "document_order_not_found"}), 404
        events = (
            db.query(DocumentAuditEvent)
            .filter(DocumentAuditEvent.document_order_id == order.id)
            .order_by(DocumentAuditEvent.id.desc())
            .limit(50)
            .all()
        )
        return jsonify(
            {
                "reference": order.public_ref,
                "product_code": order.product_code,
                "template_version": order.template_version,
                "state": order.state,
                "release_status": order.release_status,
                "exception_code": order.exception_code,
                "payment_processed": bool(order.payment_processed),
                "payment_link_present": bool(order.razorpay_payment_link_id),
                "payment_id_present": bool(order.razorpay_payment_id),
                "final_available_until": (
                    order.final_available_until.isoformat() + "Z"
                    if order.final_available_until
                    else None
                ),
                "events": [
                    {
                        "event_type": event.event_type,
                        "actor_type": event.actor_type,
                        "from_state": event.from_state,
                        "to_state": event.to_state,
                        "details": json.loads(event.details_json or "{}"),
                        "created_at": event.created_at.isoformat() + "Z",
                    }
                    for event in events
                ],
            }
        )
    finally:
        db.close()


@admin_bp.post("/document-orders/<string:public_ref>/reconcile")
def reconcile_document_order_endpoint(public_ref: str):
    """Re-check current Razorpay evidence and recover only an exact capture."""

    db = SessionLocal()
    try:
        order_id = (
            db.query(DocumentOrder.id)
            .filter(DocumentOrder.public_ref == public_ref)
            .scalar()
        )
        if order_id is None:
            return jsonify({"error": "document_order_not_found"}), 404
        result = reconcile_document_order(
            db,
            order_id,
            actor_type="OPERATOR",
            actor_ref=_operator_id(),
        )
        _audit(
            db,
            action="document_order.reconcile",
            target_type="document_order",
            target_id=public_ref,
            before={},
            after={
                "outcome": result.outcome,
                "reason_code": result.reason_code,
                "delivery_job_id": result.job_id,
            },
        )
        db.commit()
        status = 200
        if result.outcome == "provider_error":
            status = 503
        elif result.outcome == "review_required":
            status = 409
        elif result.outcome in {"skipped", "release_failed"}:
            status = 409
        return jsonify(
            {
                "ok": result.ok,
                "reference": result.order_ref,
                "outcome": result.outcome,
                "reason_code": result.reason_code,
                "delivery_job_id": result.job_id,
            }
        ), status
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.post("/document-orders/<string:public_ref>/refund-review")
def document_order_refund_review(public_ref: str):
    """Record a complete-or-refund decision without claiming provider success."""

    reason = str(_json_body().get("reason") or "").strip()
    db = SessionLocal()
    try:
        order = (
            db.query(DocumentOrder)
            .filter(DocumentOrder.public_ref == public_ref)
            .with_for_update()
            .one_or_none()
        )
        if not order:
            return jsonify({"error": "document_order_not_found"}), 404
        before = {"state": order.state, "exception_code": order.exception_code}
        result = request_refund_review(
            db,
            order,
            actor_ref=_operator_id(),
            reason=reason,
        )
        if not result.ok:
            db.rollback()
            return jsonify({"error": result.reason_code.lower()}), 409
        _audit(
            db,
            action="document_order.refund_review",
            target_type="document_order",
            target_id=public_ref,
            before=before,
            after={"state": order.state, "reason": reason},
        )
        db.commit()
        return jsonify(
            {
                "ok": True,
                "reference": public_ref,
                "outcome": result.outcome,
                "reason_code": result.reason_code,
            }
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.post("/document-orders/<string:public_ref>/redeliver")
def redeliver_document_order(public_ref: str):
    """Queue retry-safe fresh-link delivery for an entitled customer."""

    body = _json_body()
    reason = str(body.get("reason") or "").strip()
    idempotency_key = str(body.get("idempotency_key") or "").strip()
    db = SessionLocal()
    try:
        order = (
            db.query(DocumentOrder)
            .filter(DocumentOrder.public_ref == public_ref)
            .with_for_update()
            .one_or_none()
        )
        if not order:
            return jsonify({"error": "document_order_not_found"}), 404
        result = queue_final_redelivery(
            db,
            order,
            actor_ref=_operator_id(),
            reason=reason,
            idempotency_key=idempotency_key,
        )
        if not result.ok:
            db.rollback()
            return jsonify({"error": result.reason_code.lower()}), 409
        _audit(
            db,
            action="document_order.redeliver",
            target_type="document_order",
            target_id=public_ref,
            before={},
            after={"delivery_job_id": result.job_id, "reason": reason},
        )
        db.commit()
        return jsonify(
            {
                "ok": True,
                "reference": public_ref,
                "delivery_job_id": result.job_id,
            }
        ), 202
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.route("/document-template-release", methods=["GET", "POST"])
def document_template_release():
    """Inspect or append the authenticated release decision for RC9."""

    db = SessionLocal()
    try:
        payload = None
        if request.method == "POST":
            payload = request.get_json(silent=True)
            if not isinstance(payload, dict):
                payload = request.form.to_dict()
        product_code = str(
            (
                payload.get("product_code")
                if payload is not None
                else request.args.get("product_code")
            )
            or PRODUCT_CODE
        ).strip()
        try:
            product = resolve_product(product_code)
        except KeyError:
            return jsonify({"error": "unknown_document_product"}), 404
        manifest = release_manifest(product.code)
        current = approval_for_product(db, product)
        if request.method == "GET":
            gate = release_gate(db, product.code)
            return jsonify(
                {
                    "manifest": manifest,
                    "gate": {
                        "allowed": gate.allowed,
                        "reason_code": gate.reason_code,
                    },
                    "approval": (
                        {
                            "id": current.id,
                            "reviewer_name": current.reviewer_name,
                            "reviewer_enrolment_ref": (
                                current.reviewer_enrolment_ref
                            ),
                            "decision": current.decision,
                            "conditions": current.conditions,
                            "authenticated_method": (
                                current.authenticated_method
                            ),
                            "authenticated_at": (
                                current.authenticated_at.isoformat() + "Z"
                            ),
                            "next_review_at": (
                                current.next_review_at.isoformat() + "Z"
                            ),
                        }
                        if current
                        else None
                    ),
                }
            )

        operator = _operator_id()
        try:
            approval = record_approval(
                db,
                payload,
                recorded_by=operator,
                product_code=product.code,
            )
        except ValueError as exc:
            db.rollback()
            error = next(
                (code for code in _DOCUMENT_APPROVAL_VALIDATION_ERRORS if code == str(exc)),
                "invalid_document_release_approval",
            )
            return jsonify({"error": error}), 400
        _audit(
            db,
            action="DOCUMENT_TEMPLATE_RELEASE_RECORDED",
            target_type="document_template_approval",
            target_id=approval.id,
            before={},
            after={
                "product_code": approval.product_code,
                "template_version": approval.template_version,
                "template_aggregate_hash": (
                    approval.template_aggregate_hash
                ),
                "decision": approval.decision,
                "authenticated_at": approval.authenticated_at,
                "next_review_at": approval.next_review_at,
            },
        )
        db.commit()
        gate = release_gate(db, product.code)
        return jsonify(
            {
                "ok": True,
                "approval_id": approval.id,
                "gate": {
                    "allowed": gate.allowed,
                    "reason_code": gate.reason_code,
                },
            }
        ), 201
    finally:
        db.close()


@admin_bp.post("/document-template-release/revoke")
def revoke_document_template_release():
    """Fail closed immediately; reactivation requires a new package."""

    db = SessionLocal()
    try:
        product_code = str(
            request.args.get("product_code") or PRODUCT_CODE
        ).strip()
        try:
            product = resolve_product(product_code)
        except KeyError:
            return jsonify({"error": "unknown_document_product"}), 404
        approval = approval_for_product(db, product)
        if (
            approval is None
            or approval.decision != "APPROVED"
            or approval.revoked_at is not None
        ):
            return jsonify({"error": "active_approval_not_found"}), 404
        before = {
            "decision": approval.decision,
            "revoked_at": approval.revoked_at,
        }
        approval.revoked_at = utc_now()
        _audit(
            db,
            action="DOCUMENT_TEMPLATE_RELEASE_REVOKED",
            target_type="document_template_approval",
            target_id=approval.id,
            before=before,
            after={"revoked_at": approval.revoked_at},
        )
        db.commit()
        return jsonify({"ok": True, "gate": "blocked"})
    finally:
        db.close()


@admin_bp.get("/support")
def support_queue():
    """Return the newest support tickets for authorised operations staff."""

    limit = min(max(request.args.get("limit", default=25, type=int), 1), 100)
    status_filter = request.args.get("status", "").strip().upper()
    db = SessionLocal()
    try:
        query = (
            db.query(SupportRequest, User)
            .outerjoin(User, User.id == SupportRequest.user_id)
            .order_by(SupportRequest.created_at.desc())
        )
        if status_filter:
            query = query.filter(SupportRequest.status == status_filter)
        rows = query.limit(limit).all()
        return jsonify(
            {
                "items": [
                    {
                        "ticket_id": f"NSH-{item.id:06d}",
                        "case_id": item.case_id,
                        "type": item.request_type,
                        "subject": item.subject,
                        "message": item.message,
                        "status": item.status,
                        "priority": item.priority,
                        "assigned_to": item.assigned_to,
                        "resolution_note": item.resolution_note,
                        "contact_masked": (
                            _masked_contact(user.whatsapp_id) if user else None
                        ),
                        "sla_due_at": (
                            item.sla_due_at.isoformat() + "Z"
                            if item.sla_due_at
                            else None
                        ),
                        "created_at": item.created_at.isoformat() + "Z",
                        "updated_at": item.updated_at.isoformat() + "Z",
                        "resolved_at": (
                            item.resolved_at.isoformat() + "Z"
                            if item.resolved_at
                            else None
                        ),
                    }
                    for item, user in rows
                ]
            }
        )
    finally:
        db.close()


@admin_bp.patch("/support/<int:ticket_id>")
def update_support_ticket(ticket_id: int):
    body = _json_body()
    allowed_statuses = {
        "OPEN",
        "IN_PROGRESS",
        "WAITING_USER",
        "RESOLVED",
        "CLOSED",
    }
    allowed_priorities = {"LOW", "NORMAL", "HIGH", "URGENT"}

    db = SessionLocal()
    try:
        ticket = db.get(SupportRequest, ticket_id)
        if not ticket:
            return jsonify({"error": "support_ticket_not_found"}), 404

        before = {
            "status": ticket.status,
            "priority": ticket.priority,
            "assigned_to": ticket.assigned_to,
            "resolution_note": ticket.resolution_note,
        }
        if "status" in body:
            status = str(body["status"]).strip().upper()
            if status not in allowed_statuses:
                return jsonify({"error": "invalid_support_status"}), 400
            ticket.status = status
            ticket.resolved_at = (
                utc_now() if status in {"RESOLVED", "CLOSED"} else None
            )
        if "priority" in body:
            priority = str(body["priority"]).strip().upper()
            if priority not in allowed_priorities:
                return jsonify({"error": "invalid_support_priority"}), 400
            ticket.priority = priority
        if "assigned_to" in body:
            ticket.assigned_to = (
                str(body["assigned_to"]).strip()[:120] or None
            )
        if "resolution_note" in body:
            ticket.resolution_note = (
                str(body["resolution_note"]).strip()[:4_000] or None
            )
        if (
            ticket.status in {"RESOLVED", "CLOSED"}
            and not ticket.resolution_note
        ):
            return jsonify({"error": "resolution_note_required"}), 400

        after = {
            "status": ticket.status,
            "priority": ticket.priority,
            "assigned_to": ticket.assigned_to,
            "resolution_note": ticket.resolution_note,
        }
        _audit(
            db,
            action="support.update",
            target_type="support_request",
            target_id=ticket.id,
            before=before,
            after=after,
        )
        db.commit()
        return jsonify({"ok": True, "ticket_id": f"NSH-{ticket.id:06d}", **after})
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _serialize_case_brief(brief: CaseBrief | None) -> dict | None:
    if not brief:
        return None
    try:
        documents = json.loads(brief.documents_json or "[]")
    except (TypeError, ValueError):
        documents = []
    if not isinstance(documents, list):
        documents = []
    return {
        "status": brief.status,
        "preparation_status": (
            "COMPLETE" if brief.status == "PREPARED" else "INCOMPLETE"
        ),
        "issue_summary": brief.issue_summary,
        "legal_stage": brief.legal_stage,
        "important_dates": brief.important_dates,
        "desired_outcome": brief.desired_outcome,
        "urgency": brief.urgency,
        "safety_concerns": brief.safety_concerns,
        "opposing_party": brief.opposing_party,
        "preferred_language": brief.preferred_language,
        "documents_available": documents,
        "consent_version": brief.consent_version,
        "consented_at": (
            brief.consented_at.isoformat() + "Z" if brief.consented_at else None
        ),
    }


def _serialize_contact_event(item: ManualContactEvent) -> dict:
    return {
        "id": item.id,
        "audience": item.audience,
        "channel": item.channel,
        "outcome": item.outcome,
        "operator_id": item.operator_id,
        "notes": item.notes,
        "contacted_at": item.contacted_at.isoformat() + "Z",
        "follow_up_due_at": (
            item.follow_up_due_at.isoformat() + "Z"
            if item.follow_up_due_at
            else None
        ),
    }


def _serialize_fulfillment(
    fulfillment,
    booking,
    user,
    brief=None,
    advocate=None,
    contact_events=None,
) -> dict:
    return {
        "booking_id": booking.id,
        "case_id": user.case_id if user else None,
        "contact_masked": _masked_contact(booking.whatsapp_id),
        "contact_available": bool(booking.whatsapp_id),
        "name": booking.name,
        "category": booking.category,
        "subcategory": booking.subcategory,
        "district": booking.district_name,
        "whatsapp_language": user.language if user else None,
        "date": booking.date.isoformat(),
        "slot_code": booking.slot_code,
        "slot": booking.slot_readable,
        "amount": booking.amount,
        "payment_status": (
            booking.status.value
            if isinstance(booking.status, BookingStatus)
            else str(booking.status)
        ),
        "fulfillment_status": (
            fulfillment.status if fulfillment else "MISSING"
        ),
        "advocate_id": fulfillment.advocate_id if fulfillment else None,
        "assigned_to": fulfillment.assigned_to if fulfillment else None,
        "advocate": (
            {
                "id": advocate.id,
                "name": advocate.name,
                "bar_registration_number": advocate.bar_registration_number,
                "district": advocate.district,
                "languages": advocate.languages,
                "contact_masked": _masked_contact(advocate.phone),
            }
            if advocate
            else None
        ),
        "case_brief": _serialize_case_brief(brief),
        "contact_events": [
            _serialize_contact_event(item) for item in (contact_events or [])
        ],
        "operator_notes": fulfillment.operator_notes if fulfillment else None,
        "sla_due_at": (
            fulfillment.sla_due_at.isoformat() + "Z"
            if fulfillment and fulfillment.sla_due_at
            else None
        ),
        "updated_at": (
            fulfillment.updated_at.isoformat() + "Z"
            if fulfillment
            else None
        ),
    }


@admin_bp.get("/fulfillments")
def fulfillment_queue():
    limit = min(max(request.args.get("limit", default=50, type=int), 1), 200)
    offset_text = request.args.get("offset", "0")
    if not re.fullmatch(r"[0-9]{1,9}", offset_text):
        return jsonify({"error": "invalid_offset"}), 400
    offset = int(offset_text)
    status_filter = request.args.get("status", "").strip().upper()
    db = SessionLocal()
    try:
        query = (
            db.query(BookingFulfillment, Booking, User, CaseBrief, Advocate)
            .join(Booking, Booking.id == BookingFulfillment.booking_id)
            .outerjoin(User, User.whatsapp_id == Booking.whatsapp_id)
            .outerjoin(CaseBrief, CaseBrief.booking_id == Booking.id)
            .outerjoin(Advocate, Advocate.id == BookingFulfillment.advocate_id)
            .order_by(
                BookingFulfillment.sla_due_at.is_(None).asc(),
                BookingFulfillment.sla_due_at.asc(),
                Booking.id.asc(),
            )
        )
        status_counts = {
            str(status): count
            for status, count in query.order_by(None).with_entities(
                BookingFulfillment.status, func.count(Booking.id)
            ).group_by(BookingFulfillment.status).all()
        }
        if status_filter == "ACTIVE":
            query = query.filter(BookingFulfillment.status.in_((
                "UNASSIGNED", "ASSIGNED", "CONFIRMED", "RESCHEDULE_REQUIRED",
                "REFUND_REVIEW", "NO_SHOW",
            )))
        elif status_filter and status_filter != "ALL":
            query = query.filter(
                BookingFulfillment.status == status_filter
            )
        search = request.args.get("search", "").strip()[:120]
        if search:
            query = query.filter(or_(
                cast(Booking.id, String).icontains(search, autoescape=True),
                User.case_id.icontains(search, autoescape=True),
                Booking.name.icontains(search, autoescape=True),
                Booking.category.icontains(search, autoescape=True),
                Booking.subcategory.icontains(search, autoescape=True),
                BookingFulfillment.assigned_to.icontains(search, autoescape=True),
                BookingFulfillment.status.icontains(search, autoescape=True),
            ))
        total = query.order_by(None).count()
        rows = query.offset(offset).limit(limit).all()
        booking_ids = [booking.id for _, booking, _, _, _ in rows]
        contact_events_by_booking: dict[int, list[ManualContactEvent]] = {
            booking_id: [] for booking_id in booking_ids
        }
        if booking_ids:
            for event in (
                db.query(ManualContactEvent)
                .filter(ManualContactEvent.booking_id.in_(booking_ids))
                .order_by(ManualContactEvent.created_at.desc())
                .all()
            ):
                contact_events_by_booking.setdefault(event.booking_id, []).append(
                    event
                )
        return jsonify(
            {
                "total": total,
                "offset": offset,
                "status_counts": status_counts,
                "items": [
                    _serialize_fulfillment(
                        fulfillment,
                        booking,
                        user,
                        brief,
                        advocate,
                        contact_events_by_booking.get(booking.id, [])[:10],
                    )
                    for fulfillment, booking, user, brief, advocate in rows
                ]
            }
        )
    finally:
        db.close()


_FULFILLMENT_TRANSITIONS = {
    "UNASSIGNED": {
        "ASSIGNED",
        "RESCHEDULE_REQUIRED",
        "REFUND_REVIEW",
    },
    "ASSIGNED": {
        "CONFIRMED",
        "COMPLETED",
        "NO_SHOW",
        "RESCHEDULE_REQUIRED",
        "REFUND_REVIEW",
    },
    "CONFIRMED": {
        "COMPLETED",
        "NO_SHOW",
        "RESCHEDULE_REQUIRED",
        "REFUND_REVIEW",
    },
    "RESCHEDULE_REQUIRED": {"ASSIGNED", "REFUND_REVIEW", "REFUNDED"},
    "REFUND_REVIEW": {"ASSIGNED", "REFUNDED"},
    "NO_SHOW": {"COMPLETED", "REFUND_REVIEW"},
    "COMPLETED": set(),
    "REFUNDED": set(),
    "CANCELLED": set(),
}


@admin_bp.get("/fulfillment-workflow")
def fulfillment_workflow():
    """Return the server-authoritative lifecycle used by the admin console."""

    return jsonify(
        {
            "transitions": {
                status: sorted(destinations)
                for status, destinations in _FULFILLMENT_TRANSITIONS.items()
            },
            "terminal_statuses": ["CANCELLED", "COMPLETED", "REFUNDED"],
        }
    )


@admin_bp.patch("/fulfillments/<int:booking_id>")
def update_fulfillment(booking_id: int):
    body = _json_body()
    requested_status = str(body.get("status") or "").strip().upper()
    if not requested_status:
        return jsonify({"error": "status_required"}), 400

    db = SessionLocal()
    try:
        # Lock booking first everywhere this workflow may mutate both rows.
        # Payment acceptance uses the same booking -> fulfillment order, which
        # prevents stale status writes and avoids a lock-order deadlock.
        booking = (
            db.query(Booking)
            .filter(Booking.id == booking_id)
            .with_for_update()
            .first()
        )
        if not booking:
            return jsonify({"error": "booking_not_found"}), 404
        locked_reconciliations = lock_matching_payment_reconciliations(
            db,
            payment_id=booking.razorpay_payment_id,
            payment_link_id=booking.razorpay_payment_link_id,
        )
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == booking_id)
            .with_for_update()
            .first()
        )
        if not fulfillment:
            if booking.status not in (
                BookingStatus.PAID,
                BookingStatus.COMPLETED,
            ):
                return jsonify({"error": "booking_is_not_paid"}), 409
            fulfillment = BookingFulfillment(
                booking_id=booking_id,
                status="UNASSIGNED",
            )
            db.add(fulfillment)
            db.flush()

        current_status = fulfillment.status or "UNASSIGNED"
        allowed = _FULFILLMENT_TRANSITIONS.get(current_status, set())
        if requested_status != current_status and requested_status not in allowed:
            return (
                jsonify(
                    {
                        "error": "invalid_fulfillment_transition",
                        "from": current_status,
                        "to": requested_status,
                    }
                ),
                409,
            )

        notes = str(body.get("operator_notes") or "").strip()
        if requested_status in {
            "COMPLETED",
            "NO_SHOW",
            "RESCHEDULE_REQUIRED",
            "REFUND_REVIEW",
            "REFUNDED",
            "CANCELLED",
        } and len(notes) < 5:
            return jsonify({"error": "operator_notes_required"}), 400
        early_completion_override = False
        if requested_status == "COMPLETED":
            scheduled_end = scheduled_end_utc(booking)
            if scheduled_end is None:
                return jsonify({"error": "consultation_schedule_invalid"}), 409
            if utc_now() < scheduled_end:
                if body.get("early_completion_override") is not True:
                    return jsonify({"error": "consultation_not_ended"}), 409
                identity = _session_operator() if not _token_authorized() else None
                if not identity or identity.get("role") not in {"ADMIN", "OPERATOR"}:
                    return jsonify({"error": "named_operator_required"}), 403
                early_completion_override = True

        before = {
            "status": current_status,
            "payment_status": (
                booking.status.value
                if isinstance(booking.status, BookingStatus)
                else str(booking.status)
            ),
            "advocate_id": fulfillment.advocate_id,
            "assigned_to": fulfillment.assigned_to,
            "date": booking.date.isoformat(),
            "slot_code": booking.slot_code,
        }

        reschedule_date = body.get("reschedule_date")
        reschedule_slot = body.get("reschedule_slot_code")
        if bool(reschedule_date) != bool(reschedule_slot):
            return (
                jsonify(
                    {
                        "error": (
                            "reschedule_date_and_slot_must_be_provided_together"
                        )
                    }
                ),
                400,
            )
        if reschedule_date and reschedule_slot:
            error = reschedule_paid_booking(
                db,
                booking,
                str(reschedule_date),
                str(reschedule_slot),
            )
            if error:
                db.rollback()
                return jsonify({"error": "reschedule_unavailable", "detail": error}), 409
            ensure_booking_fulfillment(db, booking)

        advocate_id = body.get("advocate_id")
        district_override = False
        if advocate_id is not None:
            try:
                advocate_id = int(advocate_id)
            except (TypeError, ValueError):
                return jsonify({"error": "invalid_advocate_id"}), 400
            advocate = db.get(Advocate, advocate_id)
            if not advocate or not advocate.active:
                return jsonify({"error": "active_advocate_not_found"}), 404
            if not _is_verified_advocate(advocate):
                return jsonify({"error": "advocate_not_verified"}), 409
            if _normalized_scope_value(advocate.category) != (
                _normalized_scope_value(booking.category)
            ):
                return jsonify({"error": "advocate_category_mismatch"}), 409
            district_override = (
                advocate.id != fulfillment.advocate_id
                and _normalized_scope_value(advocate.district)
                != _normalized_scope_value(booking.district_name)
            )
            if district_override and body.get("district_mismatch_confirmed") is not True:
                return jsonify({"error": "advocate_district_confirmation_required"}), 409
            fulfillment.advocate_id = advocate_id
            fulfillment.assigned_to = advocate.name
        if "assigned_to" in body and advocate_id is None:
            fulfillment.assigned_to = (
                str(body["assigned_to"]).strip()[:160] or None
            )
        if requested_status in {"ASSIGNED", "CONFIRMED"}:
            if current_status == "UNASSIGNED" and not fulfillment.advocate_id:
                return (
                    jsonify({"error": "registered_advocate_assignment_required"}),
                    400,
                )
            if not (fulfillment.advocate_id or fulfillment.assigned_to):
                return jsonify({"error": "assignment_required"}), 400

        user = (
            db.query(User)
            .filter(User.whatsapp_id == booking.whatsapp_id)
            .with_for_update()
            .first()
        )
        now = utc_now()
        fulfillment.status = requested_status
        if notes:
            fulfillment.operator_notes = notes[:4_000]
        if requested_status == "ASSIGNED":
            fulfillment.assigned_at = now
        elif requested_status == "CONFIRMED":
            fulfillment.confirmed_at = now
        elif requested_status == "COMPLETED":
            fulfillment.completed_at = now
            booking.status = BookingStatus.COMPLETED
        elif requested_status == "REFUNDED":
            # Keep immutable amount/provider/payment identifiers, but revoke
            # this booking's service entitlement using the existing non-paid
            # terminal state. Fulfillment remains the explicit refund truth.
            booking.status = BookingStatus.CANCELLED
            refund_reconciliations = list(locked_reconciliations)
            exact_reconciliation = next(
                (
                    item
                    for item in refund_reconciliations
                    if item.payment_id == booking.razorpay_payment_id
                ),
                None,
            )
            if booking.razorpay_payment_id and not exact_reconciliation:
                exact_reconciliation = PaymentReconciliation(
                    provider="razorpay",
                    payment_id=booking.razorpay_payment_id,
                    payment_link_id=booking.razorpay_payment_link_id,
                    booking_id=booking.id,
                    reason="FULFILLMENT_REFUNDED",
                    status="REFUNDED",
                    expected_amount=int(booking.amount) * 100,
                    received_amount=int(booking.amount) * 100,
                    currency="INR",
                )
                db.add(exact_reconciliation)
                refund_reconciliations.append(exact_reconciliation)
            for reconciliation in refund_reconciliations:
                reconciliation.status = "REFUNDED"
                reconciliation.resolved_at = now
                reconciliation.resolved_by = _operator_id()
                reconciliation.resolution_note = notes[:4_000]
                if reconciliation.booking_id is None:
                    reconciliation.booking_id = booking.id
                if not reconciliation.payment_link_id:
                    reconciliation.payment_link_id = (
                        booking.razorpay_payment_link_id
                    )
            other_paid_booking = (
                db.query(Booking.id)
                .filter(
                    Booking.whatsapp_id == booking.whatsapp_id,
                    Booking.id != booking.id,
                    Booking.status == BookingStatus.PAID,
                )
                .first()
            )
            if user and not other_paid_booking:
                user.flow_state = "NORMAL"
                user.ai_enabled = False
                user.temp_date = None
                user.temp_slot = None
                user.last_payment_link = None

        after = {
            "status": fulfillment.status,
            "payment_status": (
                booking.status.value
                if isinstance(booking.status, BookingStatus)
                else str(booking.status)
            ),
            "advocate_id": fulfillment.advocate_id,
            "assigned_to": fulfillment.assigned_to,
            "date": booking.date.isoformat(),
            "slot_code": booking.slot_code,
            "operator_notes": fulfillment.operator_notes,
        }
        if early_completion_override:
            after["early_completion_override"] = True
        if district_override:
            after["district_mismatch_confirmed"] = True
        _audit(
            db,
            action="fulfillment.update",
            target_type="booking",
            target_id=booking.id,
            before=before,
            after=after,
        )
        db.commit()
        return jsonify(
            {
                "ok": True,
                "item": _serialize_fulfillment(
                    fulfillment,
                    booking,
                    user,
                ),
            }
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.post("/fulfillments/<int:booking_id>/contact-reveal")
def reveal_client_contact(booking_id: int):
    """Reveal contact for a stated operational purpose and audit the access."""

    reason = str(_json_body().get("reason") or "").strip()
    if len(reason) < 10 or len(reason) > 300:
        return jsonify({"error": "contact_reveal_reason_required"}), 400
    db = SessionLocal()
    try:
        booking = db.get(Booking, booking_id)
        if not booking:
            return jsonify({"error": "booking_not_found"}), 404
        _audit(
            db,
            action="client_contact.reveal",
            target_type="booking",
            target_id=booking.id,
            before={},
            after={"reason": reason, "contact_type": "whatsapp"},
        )
        db.commit()
        return jsonify(
            {
                "booking_id": booking.id,
                "contact": booking.whatsapp_id,
                "expires_in_seconds": 300,
            }
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.post("/fulfillments/<int:booking_id>/contact-events")
def record_manual_contact(booking_id: int):
    body = _json_body()
    audience = str(body.get("audience") or "").strip().upper()
    channel = str(body.get("channel") or "").strip().upper()
    outcome = str(body.get("outcome") or "").strip().upper()
    notes = str(body.get("notes") or "").strip()
    if audience not in {"CLIENT", "ADVOCATE"}:
        return jsonify({"error": "invalid_contact_audience"}), 400
    if channel not in {"WHATSAPP", "PHONE", "EMAIL", "OTHER"}:
        return jsonify({"error": "invalid_contact_channel"}), 400
    if outcome not in {
        "CONFIRMED",
        "AWAITING_REPLY",
        "UNREACHABLE",
        "INFORMATION_SHARED",
        "HANDOVER_COMPLETE",
    }:
        return jsonify({"error": "invalid_contact_outcome"}), 400
    if len(notes) < 5 or len(notes) > 2_000:
        return jsonify({"error": "contact_notes_required"}), 400
    try:
        follow_up_due_at = _parse_optional_timestamp(body.get("follow_up_due_at"))
    except (ValueError, OverflowError):
        return jsonify({"error": "invalid_follow_up_due_at"}), 400

    db = SessionLocal()
    try:
        booking = db.get(Booking, booking_id)
        if not booking:
            return jsonify({"error": "booking_not_found"}), 404
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == booking_id)
            .first()
        )
        if audience == "ADVOCATE" and not (
            fulfillment and fulfillment.advocate_id
        ):
            return jsonify({"error": "registered_advocate_assignment_required"}), 409
        event = ManualContactEvent(
            booking_id=booking.id,
            audience=audience,
            channel=channel,
            outcome=outcome,
            operator_id=_operator_id(),
            notes=notes,
            follow_up_due_at=follow_up_due_at,
        )
        db.add(event)
        db.flush()
        _audit(
            db,
            action="manual_contact.record",
            target_type="booking",
            target_id=booking.id,
            before={},
            after={
                "event_id": event.id,
                "audience": audience,
                "channel": channel,
                "outcome": outcome,
                "follow_up_due_at": follow_up_due_at,
            },
        )
        db.commit()
        return jsonify({"ok": True, "event": _serialize_contact_event(event)}), 201
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.get("/advocates")
def advocates():
    db = SessionLocal()
    try:
        rows = db.query(Advocate).order_by(Advocate.active.desc(), Advocate.name).all()
        return jsonify(
            {
                "items": [
                    {
                        "id": item.id,
                        "name": item.name,
                        "bar_registration_number": item.bar_registration_number,
                        "category": item.category,
                        "district": item.district,
                        "languages": item.languages,
                        "active": bool(item.active),
                        "verification_status": item.verification_status,
                        "assignment_eligible": bool(
                            item.active and _is_verified_advocate(item)
                        ),
                    }
                    for item in rows
                ]
            }
        )
    finally:
        db.close()


@admin_bp.get("/advocate-directory")
def advocate_directory():
    """Restricted server-paginated management view, separate from assignment."""
    identity = _session_operator() if not _token_authorized() else None
    if not identity or identity.get("role") != "ADMIN":
        return jsonify({"error": "named_mfa_admin_required"}), 403
    try:
        offset = int(request.args.get("offset", "0"))
    except ValueError:
        return jsonify({"error": "invalid_offset"}), 400
    if offset < 0 or offset > 1_000_000:
        return jsonify({"error": "invalid_offset"}), 400
    status = request.args.get("status", "ALL").strip().upper()
    active = request.args.get("active", "ALL").strip().upper()
    if status not in {"ALL", "PENDING", "VERIFIED"} or active not in {"ALL", "ACTIVE", "INACTIVE"}:
        return jsonify({"error": "invalid_filter"}), 400
    db = SessionLocal()
    try:
        query = db.query(Advocate)
        if status != "ALL":
            query = query.filter(Advocate.verification_status == status)
        if active != "ALL":
            query = query.filter(Advocate.active.is_(active == "ACTIVE"))
        search = request.args.get("search", "").strip()[:120]
        if search:
            term = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            query = query.filter(or_(Advocate.name.ilike(term, escape="\\"), Advocate.bar_registration_number.ilike(term, escape="\\")))
        for field in ("category", "district", "languages"):
            value = request.args.get(field, "").strip()[:120]
            if value:
                term = "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
                query = query.filter(getattr(Advocate, field).ilike(term, escape="\\"))
        total = query.count()
        counts = {
            "total": db.query(Advocate).count(),
            "pending": db.query(Advocate).filter(Advocate.verification_status == "PENDING").count(),
            "verified": db.query(Advocate).filter(Advocate.verification_status == "VERIFIED").count(),
            "inactive": db.query(Advocate).filter(Advocate.active.is_(False)).count(),
        }
        rows = query.order_by(Advocate.id.asc()).offset(offset).limit(50).all()
        return jsonify({"total": total, "offset": offset, "counts": counts, "items": [{
            "id": item.id, "name": item.name, "email": item.email,
            "bar_registration_number": item.bar_registration_number,
            "category": item.category, "district": item.district,
            "languages": item.languages, "contact_masked": _masked_contact(item.phone),
            "active": bool(item.active), "verification_status": item.verification_status,
            "verification_reference": item.verification_ref,
            "verification_issues": _advocate_verification_issues(item),
            "verified_at": item.verified_at.isoformat() + "Z" if item.verified_at else None,
        } for item in rows]})
    finally:
        db.close()


def _valid_advocate_registration_email(value: str) -> bool:
    """Preserve the existing email shape check without regex backtracking."""
    if len(value) > 255 or any(character.isspace() for character in value):
        return False
    local, separator, domain = value.partition("@")
    return bool(separator and local and "@" not in domain and "." in domain[1:-1])


@admin_bp.post("/advocates")
def create_advocate():
    body = _json_body()
    values = {
        key: str(body.get(key) or "").strip()
        for key in (
            "name",
            "email",
            "phone",
            "bar_registration_number",
            "category",
            "district",
            "languages",
            "operator_notes",
        )
    }
    if not all(
        values[key]
        for key in (
            "name",
            "email",
            "phone",
            "bar_registration_number",
            "category",
            "district",
        )
    ):
        return jsonify({"error": "advocate_required_fields_missing"}), 400
    if not _valid_advocate_registration_email(values["email"]):
        return jsonify({"error": "invalid_advocate_email"}), 400
    if not re.fullmatch(r"\+?[0-9]{8,16}", values["phone"]):
        return jsonify({"error": "invalid_advocate_phone"}), 400

    db = SessionLocal()
    try:
        item = Advocate(
            name=values["name"][:160],
            email=values["email"][:255],
            phone=values["phone"][:32],
            bar_registration_number=values["bar_registration_number"][:120],
            category=values["category"][:120],
            district=values["district"][:120],
            languages=values["languages"][:255] or None,
            operator_notes=values["operator_notes"][:2_000] or None,
            active=True,
        )
        db.add(item)
        db.flush()
        _audit(
            db,
            action="advocate.create",
            target_type="advocate",
            target_id=item.id,
            before={},
            after={
                "name": item.name,
                "bar_registration_number": item.bar_registration_number,
                "category": item.category,
                "district": item.district,
            },
        )
        db.commit()
        return jsonify({"ok": True, "id": item.id}), 201
    except IntegrityError:
        db.rollback()
        return jsonify({"error": "advocate_registration_already_exists"}), 409
    finally:
        db.close()


@admin_bp.post("/advocates/<int:advocate_id>/verify")
def verify_advocate(advocate_id: int):
    """Record a human verification decision by a named MFA administrator."""
    identity = _session_operator() if not _token_authorized() else None
    if not identity or identity.get("role") != "ADMIN":
        return jsonify({"error": "named_mfa_admin_required"}), 403
    if not _csrf_authorized():
        return jsonify({"error": "invalid_csrf_token"}), 403
    body = _json_body()
    reference = str(body.get("verification_reference") or "").strip()
    if not 3 <= len(reference) <= 160:
        return jsonify({"error": "verification_reference_required"}), 400
    if body.get("independent_checks_confirmed") is not True:
        return jsonify({"error": "verification_confirmation_required"}), 400
    db = SessionLocal()
    try:
        advocate = db.query(Advocate).filter(Advocate.id == advocate_id).with_for_update().one_or_none()
        if advocate is None:
            return jsonify({"error": "advocate_not_found"}), 404
        if not advocate.active:
            return jsonify({"error": "advocate_inactive"}), 409
        if advocate.verification_status != "PENDING":
            return jsonify({"error": "advocate_not_pending"}), 409
        issues = _advocate_verification_issues(advocate)
        if issues:
            return jsonify({"error": "advocate_details_incomplete", "fields": issues}), 409
        advocate.verification_status = "VERIFIED"
        advocate.verification_ref = reference
        advocate.verified_at = utc_now()
        _audit(db, action="advocate.verify", target_type="advocate", target_id=advocate.id,
               before={"verification_status": "PENDING"},
               after={"verification_status": "VERIFIED", "verification_reference": reference})
        db.commit()
        return jsonify({"ok": True, "verification_status": "VERIFIED"})
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.get("/advocates/<int:advocate_id>/verification-history")
def advocate_verification_history(advocate_id: int):
    identity = _session_operator() if not _token_authorized() else None
    if not identity or identity.get("role") != "ADMIN":
        return jsonify({"error": "named_mfa_admin_required"}), 403
    db = SessionLocal()
    try:
        if db.get(Advocate, advocate_id) is None:
            return jsonify({"error": "advocate_not_found"}), 404
        events = (db.query(AdminAuditEvent)
                  .filter(AdminAuditEvent.target_type == "advocate",
                          AdminAuditEvent.target_id == str(advocate_id),
                          AdminAuditEvent.action.in_(("advocate.create", "advocate.verify")))
                  .order_by(AdminAuditEvent.created_at.desc(), AdminAuditEvent.id.desc())
                  .limit(25).all())
        return jsonify({"items": [{"action": event.action, "operator_id": event.operator_id,
                                   "created_at": event.created_at.isoformat() + "Z"} for event in events],
                        "limit": 25})
    finally:
        db.close()


@admin_bp.post("/advocates/<int:advocate_id>/contact-reveal")
def reveal_advocate_contact(advocate_id: int):
    reason = str(_json_body().get("reason") or "").strip()
    if len(reason) < 10 or len(reason) > 300:
        return jsonify({"error": "contact_reveal_reason_required"}), 400
    db = SessionLocal()
    try:
        item = db.get(Advocate, advocate_id)
        if not item or not item.active:
            return jsonify({"error": "active_advocate_not_found"}), 404
        if not _is_verified_advocate(item):
            return jsonify({"error": "advocate_not_verified"}), 409
        _audit(
            db,
            action="advocate_contact.reveal",
            target_type="advocate",
            target_id=item.id,
            before={},
            after={"reason": reason},
        )
        db.commit()
        return jsonify({"id": item.id, "phone": item.phone, "email": item.email})
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.get("/payment-reconciliations")
def payment_reconciliation_queue():
    limit = min(max(request.args.get("limit", default=50, type=int), 1), 200)
    status_filter = request.args.get("status", "OPEN").strip().upper()
    db = SessionLocal()
    try:
        query = db.query(PaymentReconciliation).order_by(
            PaymentReconciliation.created_at.asc()
        )
        if status_filter:
            query = query.filter(
                PaymentReconciliation.status == status_filter
            )
        rows = query.limit(limit).all()
        return jsonify(
            {
                "items": [
                    {
                        "id": item.id,
                        "payment_id": item.payment_id,
                        "payment_link_id": item.payment_link_id,
                        "booking_id": item.booking_id,
                        "reason": item.reason,
                        "status": item.status,
                        "expected_amount": item.expected_amount,
                        "received_amount": item.received_amount,
                        "currency": item.currency,
                        "created_at": item.created_at.isoformat() + "Z",
                    }
                    for item in rows
                ]
            }
        )
    finally:
        db.close()


@admin_bp.patch("/payment-reconciliations/<int:item_id>")
def resolve_payment_reconciliation(item_id: int):
    body = _json_body()
    status = str(body.get("status") or "").strip().upper()
    note = str(body.get("resolution_note") or "").strip()
    if status not in {"RESOLVED", "REFUND_INITIATED", "REFUNDED", "IGNORED"}:
        return jsonify({"error": "invalid_resolution_status"}), 400
    if len(note) < 5:
        return jsonify({"error": "resolution_note_required"}), 400

    db = SessionLocal()
    try:
        item = None
        associated_booking = None
        for _attempt in range(3):
            snapshot = (
                db.query(
                    PaymentReconciliation.booking_id,
                    PaymentReconciliation.payment_id,
                    PaymentReconciliation.payment_link_id,
                )
                .filter(PaymentReconciliation.id == item_id)
                .first()
            )
            if not snapshot:
                return (
                    jsonify(
                        {"error": "payment_reconciliation_not_found"}
                    ),
                    404,
                )

            booking_filters = []
            if snapshot.booking_id is not None:
                booking_filters.append(Booking.id == snapshot.booking_id)
            if snapshot.payment_id:
                booking_filters.append(
                    Booking.razorpay_payment_id == snapshot.payment_id
                )
            if snapshot.payment_link_id:
                booking_filters.append(
                    Booking.razorpay_payment_link_id
                    == snapshot.payment_link_id
                )
            if booking_filters:
                locked_bookings = (
                    db.query(Booking)
                    .filter(or_(*booking_filters))
                    .order_by(Booking.id.asc())
                    .with_for_update()
                    .all()
                )
            else:
                locked_bookings = []

            locked_items = lock_matching_payment_reconciliations(
                db,
                payment_id=snapshot.payment_id,
                payment_link_id=snapshot.payment_link_id,
            )
            item = next(
                (
                    candidate
                    for candidate in locked_items
                    if candidate.id == item_id
                ),
                None,
            )
            if not item:
                db.rollback()
                continue
            current_identity = (
                item.booking_id,
                item.payment_id,
                item.payment_link_id,
            )
            if current_identity == tuple(snapshot):
                associated_booking = next(
                    (
                        booking
                        for booking in locked_bookings
                        if item.booking_id is not None
                        and booking.id == item.booking_id
                    ),
                    None,
                )
                if associated_booking is None:
                    associated_booking = next(
                        (
                            booking
                            for booking in locked_bookings
                            if (
                                item.payment_id
                                and booking.razorpay_payment_id
                                == item.payment_id
                            )
                            or (
                                item.payment_link_id
                                and booking.razorpay_payment_link_id
                                == item.payment_link_id
                            )
                        ),
                        None,
                    )
                break
            # Its association changed before the row lock. Release every lock
            # and retry so the current booking is always locked first.
            db.rollback()
            item = None

        if item is None:
            return jsonify({"error": "reconciliation_changed_retry"}), 409

        fulfillment = None
        if associated_booking and status in {
            "REFUND_INITIATED",
            "REFUNDED",
        }:
            fulfillment = (
                db.query(BookingFulfillment)
                .filter(
                    BookingFulfillment.booking_id
                    == associated_booking.id
                )
                .with_for_update()
                .first()
            )

        accepted_payment = bool(
            associated_booking
            and (
                associated_booking.payment_processed
                or associated_booking.status
                in (BookingStatus.PAID, BookingStatus.COMPLETED)
            )
        )
        if (
            status == "REFUND_INITIATED"
            and associated_booking
            and accepted_payment
        ):
            if item.status == "REFUNDED":
                db.rollback()
                return jsonify({"error": "refund_already_completed"}), 409
            if not fulfillment or fulfillment.status != "REFUND_REVIEW":
                db.rollback()
                return (
                    jsonify(
                        {
                            "error": (
                                "fulfillment_refund_review_required"
                            ),
                            "required_status": "REFUND_REVIEW",
                        }
                    ),
                    409,
                )

        if (
            status == "REFUNDED"
            and associated_booking
            and accepted_payment
            and (
                not fulfillment
                or fulfillment.status != "REFUNDED"
                or associated_booking.status != BookingStatus.CANCELLED
            )
        ):
            db.rollback()
            return (
                jsonify(
                    {
                        "error": "fulfillment_refund_required",
                        "required_fulfillment_status": "REFUNDED",
                        "required_booking_status": "CANCELLED",
                    }
                ),
                409,
            )

        before = {"status": item.status}
        item.status = status
        item.resolution_note = note[:4_000]
        item.resolved_by = _operator_id()
        item.resolved_at = utc_now()
        _audit(
            db,
            action="payment_reconciliation.resolve",
            target_type="payment_reconciliation",
            target_id=item.id,
            before=before,
            after={"status": status, "resolution_note": item.resolution_note},
        )
        db.commit()
        return jsonify({"ok": True, "id": item.id, "status": item.status})
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.get("/outbox")
def outbox_queue():
    limit = min(max(request.args.get("limit", default=50, type=int), 1), 200)
    status_filter = request.args.get("status", "").strip().upper()
    db = SessionLocal()
    try:
        query = db.query(OutboxJob).order_by(OutboxJob.created_at.asc())
        if status_filter:
            query = query.filter(OutboxJob.status == status_filter)
        rows = query.limit(limit).all()
        return jsonify(
            {
                "items": [
                    {
                        "id": item.id,
                        "kind": item.kind,
                        "status": item.status,
                        "attempts": item.attempts,
                        "available_at": item.available_at.isoformat() + "Z",
                        "last_error": item.last_error,
                        "created_at": item.created_at.isoformat() + "Z",
                    }
                    for item in rows
                ]
            }
        )
    finally:
        db.close()


@admin_bp.post("/outbox/<int:job_id>/retry")
def retry_outbox_job(job_id: int):
    db = SessionLocal()
    try:
        job = db.get(OutboxJob, job_id)
        if not job:
            return jsonify({"error": "outbox_job_not_found"}), 404
        if job.status not in {"DEAD", "FAILED"}:
            return jsonify({"error": "outbox_job_not_retryable"}), 409
        before = {
            "status": job.status,
            "attempts": job.attempts,
            "last_error": job.last_error,
        }
        job.status = "PENDING"
        job.attempts = 0
        job.last_error = None
        job.available_at = utc_now()
        _audit(
            db,
            action="outbox.retry",
            target_type="outbox_job",
            target_id=job.id,
            before=before,
            after={"status": job.status, "attempts": job.attempts},
        )
        db.commit()
        return jsonify({"ok": True, "job_id": job.id})
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _parse_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


@admin_bp.get("/availability")
def availability():
    from_date = _parse_date(request.args.get("from")) or utc_now().date()
    to_date = _parse_date(request.args.get("to")) or (
        from_date + timedelta(days=90)
    )
    if to_date < from_date or (to_date - from_date).days > 366:
        return jsonify({"error": "invalid_availability_range"}), 400

    db = SessionLocal()
    try:
        blackouts = (
            db.query(BookingBlackout)
            .filter(
                BookingBlackout.date.between(from_date, to_date),
                BookingBlackout.active.is_(True),
            )
            .order_by(BookingBlackout.date.asc(), BookingBlackout.id.asc())
            .all()
        )
        overrides = (
            db.query(BookingCapacityOverride)
            .filter(
                BookingCapacityOverride.date.between(from_date, to_date),
                BookingCapacityOverride.active.is_(True),
            )
            .order_by(
                BookingCapacityOverride.date.asc(),
                BookingCapacityOverride.id.asc(),
            )
            .all()
        )
        return jsonify(
            {
                "blackouts": [
                    {
                        "id": item.id,
                        "date": item.date.isoformat(),
                        "slot_code": item.slot_code,
                        "reason": item.reason,
                    }
                    for item in blackouts
                ],
                "capacity_overrides": [
                    {
                        "id": item.id,
                        "date": item.date.isoformat(),
                        "slot_code": item.slot_code,
                        "capacity": item.capacity,
                    }
                    for item in overrides
                ],
            }
        )
    finally:
        db.close()


@admin_bp.post("/availability/blackouts")
def create_blackout():
    body = _json_body()
    blackout_date = _parse_date(body.get("date"))
    slot_code = str(body.get("slot_code") or "").strip() or None
    reason = str(body.get("reason") or "").strip()
    if not blackout_date or (slot_code and slot_code not in SLOT_MAP):
        return jsonify({"error": "invalid_blackout_date_or_slot"}), 400
    if len(reason) < 3:
        return jsonify({"error": "blackout_reason_required"}), 400

    db = SessionLocal()
    try:
        item = (
            db.query(BookingBlackout)
            .filter(
                BookingBlackout.date == blackout_date,
                BookingBlackout.slot_code == slot_code,
            )
            .order_by(BookingBlackout.id.desc())
            .first()
        )
        before = {}
        if not item:
            item = BookingBlackout(
                date=blackout_date,
                slot_code=slot_code,
                reason=reason[:255],
                created_by=_operator_id(),
            )
            db.add(item)
            db.flush()
        else:
            before = {
                "active": item.active,
                "reason": item.reason,
            }
            item.active = True
            item.reason = reason[:255]
            item.created_by = _operator_id()
        _audit(
            db,
            action="availability.blackout.create",
            target_type="booking_blackout",
            target_id=item.id,
            before=before,
            after={
                "date": item.date,
                "slot_code": item.slot_code,
                "reason": item.reason,
                "active": item.active,
            },
        )
        db.commit()
        return jsonify({"ok": True, "id": item.id}), 201
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.delete("/availability/blackouts/<int:item_id>")
def deactivate_blackout(item_id: int):
    db = SessionLocal()
    try:
        item = db.get(BookingBlackout, item_id)
        if not item:
            return jsonify({"error": "blackout_not_found"}), 404
        before = {"active": item.active}
        item.active = False
        _audit(
            db,
            action="availability.blackout.deactivate",
            target_type="booking_blackout",
            target_id=item.id,
            before=before,
            after={"active": False},
        )
        db.commit()
        return jsonify({"ok": True})
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.post("/availability/capacity")
def create_capacity_override():
    body = _json_body()
    override_date = _parse_date(body.get("date"))
    slot_code = str(body.get("slot_code") or "").strip() or None
    try:
        capacity = int(body.get("capacity"))
    except (TypeError, ValueError):
        capacity = -1
    if not override_date or (slot_code and slot_code not in SLOT_MAP):
        return jsonify({"error": "invalid_capacity_date_or_slot"}), 400
    if capacity < 0 or capacity > 100:
        return jsonify({"error": "capacity_must_be_between_0_and_100"}), 400

    db = SessionLocal()
    try:
        item = (
            db.query(BookingCapacityOverride)
            .filter(
                BookingCapacityOverride.date == override_date,
                BookingCapacityOverride.slot_code == slot_code,
            )
            .order_by(BookingCapacityOverride.id.desc())
            .first()
        )
        before = {}
        if not item:
            item = BookingCapacityOverride(
                date=override_date,
                slot_code=slot_code,
                capacity=capacity,
                created_by=_operator_id(),
            )
            db.add(item)
            db.flush()
        else:
            before = {
                "active": item.active,
                "capacity": item.capacity,
            }
            item.active = True
            item.capacity = capacity
            item.created_by = _operator_id()
        _audit(
            db,
            action="availability.capacity.upsert",
            target_type="booking_capacity_override",
            target_id=item.id,
            before=before,
            after={
                "date": item.date,
                "slot_code": item.slot_code,
                "capacity": item.capacity,
                "active": item.active,
            },
        )
        db.commit()
        return jsonify({"ok": True, "id": item.id}), 201
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.delete("/availability/capacity/<int:item_id>")
def deactivate_capacity_override(item_id: int):
    db = SessionLocal()
    try:
        item = db.get(BookingCapacityOverride, item_id)
        if not item:
            return jsonify({"error": "capacity_override_not_found"}), 404
        before = {"active": item.active}
        item.active = False
        _audit(
            db,
            action="availability.capacity.deactivate",
            target_type="booking_capacity_override",
            target_id=item.id,
            before=before,
            after={"active": False},
        )
        db.commit()
        return jsonify({"ok": True})
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@admin_bp.get("/audit")
def audit_log():
    limit = min(max(request.args.get("limit", default=100, type=int), 1), 500)
    product_code_filter, product_filter_error = _registered_product_filter()
    if product_filter_error is not None:
        return product_filter_error
    db = SessionLocal()
    try:
        query = db.query(AdminAuditEvent)
        if product_code_filter:
            order_refs = db.query(DocumentOrder.public_ref).filter(
                DocumentOrder.product_code == product_code_filter
            )
            approval_ids = db.query(
                cast(DocumentTemplateApproval.id, String)
            ).filter(
                DocumentTemplateApproval.product_code
                == product_code_filter
            )
            query = query.filter(
                or_(
                    and_(
                        AdminAuditEvent.target_type == "document_order",
                        AdminAuditEvent.target_id.in_(order_refs),
                    ),
                    and_(
                        AdminAuditEvent.target_type
                        == "document_template_approval",
                        AdminAuditEvent.target_id.in_(approval_ids),
                    ),
                )
            )
        rows = query.order_by(
            AdminAuditEvent.created_at.desc()
        ).limit(limit).all()
        return jsonify(
            {
                "product_scope": product_code_filter or "all",
                "items": [
                    {
                        "id": item.id,
                        "operator_id": item.operator_id,
                        "action": item.action,
                        "target_type": item.target_type,
                        "target_id": item.target_id,
                        "before": json.loads(item.before_json or "{}"),
                        "after": json.loads(item.after_json or "{}"),
                        "request_id": item.request_id,
                        "created_at": item.created_at.isoformat() + "Z",
                    }
                    for item in rows
                ]
            }
        )
    finally:
        db.close()
