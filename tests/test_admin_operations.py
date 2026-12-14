from __future__ import annotations

import base64
import re
from itertools import product
from datetime import date, timedelta
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Query, Session, sessionmaker
from sqlalchemy.pool import StaticPool

import admin
from db import Base
from services import document_catalogue as catalogue
from services import document_customer_release
from models import (
    AdminAuditEvent,
    Advocate,
    Booking,
    BookingFulfillment,
    BookingStatus,
    CaseBrief,
    DocumentAuditEvent,
    DocumentOrder,
    ManualContactEvent,
    OutboxJob,
    PaymentReconciliation,
    SupportRequest,
    User,
    utc_now,
)
from services.document_operations_service import DocumentOperationResult
from services.document_catalogue import PRODUCT_CODE
from services.engagement_service import booking_status_message
from services.booking_service import SLOT_MAP
from services.admin_identity_service import (
    begin_operator_enrollment,
    confirm_operator_enrollment,
    set_operator_active,
    totp_code,
)


ADMIN_MFA_KEY = base64.urlsafe_b64encode(b"a" * 32).decode("ascii")


@pytest.mark.parametrize(
    ("email", "expected_status"),
    [
        ("synthetic@example.test", 201),
        ("synthetic+tag@sub.example.test", 201),
        ("synthetic@a.b.", 201),
        ("synthetic@.a.b", 201),
        ("synthetic@example", 400),
        ("synthetic@.example", 400),
        ("synthetic@example.", 400),
        ("synthetic@@example.test", 400),
        ("synthetic name@example.test", 400),
        ("synthetic\u2003name@example.test", 400),
    ],
)
def test_advocate_registration_email_shape(client, admin_db, email, expected_status):
    response = client.post(
        "/admin/advocates",
        headers=_headers(),
        json={
            "name": "Synthetic Advocate", "email": email, "phone": "9876543210",
            "bar_registration_number": "SYNTHETIC-01", "category": "family", "district": "Pune",
        },
    )
    assert response.status_code == expected_status
    if expected_status == 400:
        assert response.get_json()["error"] == "invalid_advocate_email"


def test_advocate_email_validator_matches_previous_bounded_pattern():
    # Exhaustive short inputs plus representative Unicode whitespace and boundaries.
    alphabet = "a.@ !\u2003"
    samples = ("".join(chars) for length in range(6) for chars in product(alphabet, repeat=length))
    for value in samples:
        expected = len(value) <= 255 and bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value))
        assert admin._valid_advocate_registration_email(value) == expected
    for value in ["x" * 250 + "@a.b", "x" * 252 + "@a.b"]:
        expected = len(value) <= 255 and bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value))
        assert admin._valid_advocate_registration_email(value) == expected


def test_advocate_registration_rejects_oversized_email_without_truncation(client, admin_db):
    response = client.post(
        "/admin/advocates",
        headers=_headers(),
        json={
            "name": "Synthetic Advocate",
            "email": "a" * 245 + "@example.test",
            "phone": "9876543210",
            "bar_registration_number": "SYNTHETIC-01",
            "category": "family",
            "district": "Pune",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "invalid_advocate_email"


@pytest.mark.parametrize("follow_up", ["not-a-date", "0001-01-01T00:00:00+14:00"])
def test_manual_contact_rejects_invalid_follow_up_without_internal_error(client, admin_db, follow_up):
    response = client.post(
        "/admin/fulfillments/1/contact-events",
        headers=_headers(),
        json={
            "audience": "CLIENT",
            "channel": "WHATSAPP",
            "outcome": "INFORMATION_SHARED",
            "notes": "Synthetic test only",
            "follow_up_due_at": follow_up,
        },
    )

    assert response.status_code == 400
    assert response.get_json() == {"error": "invalid_follow_up_due_at"}


def test_manual_contact_accepts_valid_follow_up(client, admin_db):
    booking_id = _seed_operations(admin_db)["booking_id"]
    response = client.post(
        f"/admin/fulfillments/{booking_id}/contact-events",
        headers=_headers(),
        json={
            "audience": "CLIENT",
            "channel": "WHATSAPP",
            "outcome": "INFORMATION_SHARED",
            "notes": "Synthetic test only",
            "follow_up_due_at": "2026-11-24T15:00:00+05:30",
        },
    )

    assert response.status_code == 201
    assert response.get_json()["event"]["follow_up_due_at"] == "2026-11-24T09:30:00Z"


def test_document_release_does_not_disclose_unexpected_database_error(client, admin_db, monkeypatch):
    before = client.get("/admin/document-template-release", headers=_headers())
    assert before.status_code == 200
    data = before.get_json()
    now = datetime.now(timezone.utc)
    payload = {
        **data["manifest"],
        "reviewer_name": "Synthetic reviewer",
        "reviewer_enrolment_ref": "SYNTHETIC-001",
        "authority_statement": "Synthetic test approval only",
        "authenticated_method": "synthetic test",
        "authenticated_at": (now - timedelta(minutes=1)).isoformat(),
        "next_review_at": (now + timedelta(days=1)).isoformat(),
        "decision": "APPROVED",
    }

    def fail_database_flush(self, *args, **kwargs):
        raise ValueError("SYNTHETIC_INTERNAL_DETAIL")

    with monkeypatch.context() as patcher:
        patcher.setattr(Session, "flush", fail_database_flush)
        response = client.post("/admin/document-template-release", headers=_headers(), json=payload)

    assert response.status_code == 400
    assert response.get_json() == {"error": "invalid_document_release_approval"}
    after = client.get("/admin/document-template-release", headers=_headers())
    assert after.get_json()["approval"] == data["approval"]


def test_document_release_keeps_safe_validation_message(client, admin_db):
    response = client.post("/admin/document-template-release", headers=_headers(), json={})

    assert response.status_code == 400
    assert response.get_json() == {"error": "approval_identity_fields_required"}
    current = client.get("/admin/document-template-release", headers=_headers())
    assert current.get_json()["approval"] is None


@pytest.fixture
def admin_db(monkeypatch, app_module):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
    monkeypatch.setattr(admin, "SessionLocal", testing_session)
    monkeypatch.setattr(admin, "ADMIN_TOKEN", "admin-test-token")
    monkeypatch.setattr(
        admin,
        "ADMIN_PASSWORD",
        "strong-admin-test-password",
    )
    monkeypatch.setattr(admin, "ADMIN_MFA_ENCRYPTION_KEY", ADMIN_MFA_KEY)
    monkeypatch.setattr(
        document_customer_release,
        "DOCUMENT_STUDIO_CUSTOMER_MODE",
        "live",
    )
    original_config = {
        key: app_module.app.config.get(key)
        for key in (
            "SECRET_KEY",
            "SESSION_COOKIE_SECURE",
            "TESTING",
        )
    }
    app_module.app.config.update(
        TESTING=True,
        SECRET_KEY="test-browser-session-secret-value-123456",
        SESSION_COOKIE_SECURE=False,
    )
    admin._login_attempts.clear()
    try:
        yield testing_session
    finally:
        admin._login_attempts.clear()
        app_module.app.config.update(original_config)
        Base.metadata.drop_all(engine)
        engine.dispose()


def _headers(*, operator=True):
    headers = {"Authorization": "Bearer admin-test-token"}
    if operator:
        headers["X-Operator-ID"] = "ops.user@example.com"
    return headers


def _seed_operations(session_factory):
    db = session_factory()
    try:
        user = User(
            whatsapp_id="919955551234",
            case_id="NS-ADMIN01",
            name="Admin Test User",
        )
        db.add(user)
        db.flush()
        support = SupportRequest(
            user_id=user.id,
            case_id=user.case_id,
            request_type="PAYMENT",
            message="Please check my payment.",
            status="OPEN",
        )
        booking = Booking(
            whatsapp_id=user.whatsapp_id,
            name=user.name,
            phone=user.whatsapp_id,
            state_name="Maharashtra",
            district_name="Pune",
            category="Family",
            subcategory="Other Family Issue",
            date=date(2026, 8, 3),
            slot_code="10_11",
            slot_readable="10:00 AM - 11:00 AM",
            amount=499,
            status=BookingStatus.PAID,
            payment_token="admin-token",
            razorpay_payment_link_id="plink_Admin123",
            razorpay_payment_id="pay_Admin123",
            payment_processed=True,
        )
        db.add_all([support, booking])
        db.flush()
        advocate = Advocate(
            name="Verified Advocate",
            email="advocate@example.test",
            phone="919988887777",
            bar_registration_number="MAH/1234/2020",
            category="Family",
            district="Pune",
            languages="English, Hindi, Marathi",
            active=True,
            verification_status="VERIFIED",
            verification_ref="synthetic-admin-operations-verification",
            verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        brief = CaseBrief(
            user_id=user.id,
            booking_id=booking.id,
            status="CONFIRMED",
            issue_summary="A family-law consultation is required.",
            legal_stage="Before court or formal filing",
            important_dates="No known immediate deadline",
            desired_outcome="Understand available legal options.",
            urgency="Standard",
            documents_json='["Agreement or contract"]',
            consent_version="case-brief-sharing-2026-08",
        )
        db.add_all([advocate, brief])
        db.flush()
        fulfillment = BookingFulfillment(
            booking_id=booking.id,
            status="UNASSIGNED",
        )
        reconciliation = PaymentReconciliation(
            provider="razorpay",
            payment_id="pay_Review123",
            payment_link_id=booking.razorpay_payment_link_id,
            booking_id=booking.id,
            reason="TEST_REVIEW",
            status="OPEN",
        )
        db.add_all([fulfillment, reconciliation])
        db.commit()
        return {
            "support_id": support.id,
            "booking_id": booking.id,
            "advocate_id": advocate.id,
            "reconciliation_id": reconciliation.id,
        }
    finally:
        db.close()


def test_admin_requires_bearer_token_and_operator_for_mutations(
    client,
    admin_db,
):
    assert client.get("/admin/metrics").status_code == 401
    assert client.get("/admin/metrics", headers=_headers()).status_code == 200

    response = client.post(
        "/admin/availability/blackouts",
        headers=_headers(operator=False),
        json={"date": "2026-08-04", "reason": "Court holiday"},
    )
    assert response.status_code == 400
    assert response.get_json()["error"] == "valid_x_operator_id_required"


def _browser_login(client, *, operator_id="ops.user@example.com"):
    login_page = client.get("/admin/login")
    assert login_page.status_code == 200
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    response = client.post(
        "/admin/login",
        data={
            "operator_id": operator_id,
            "password": "strong-admin-test-password",
            "csrf_token": csrf_token,
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/appointments")


def test_admin_browser_login_dashboard_and_security_headers(client, admin_db):
    unauthenticated = client.get("/admin/appointments")
    assert unauthenticated.status_code == 302
    assert unauthenticated.headers["Location"].endswith("/admin/login")

    invalid_page = client.get("/admin/login")
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    invalid = client.post(
        "/admin/login",
        data={
            "operator_id": "ops.user@example.com",
            "password": "incorrect-password-value",
            "csrf_token": csrf_token,
        },
    )
    assert invalid_page.status_code == 200
    assert invalid.status_code == 200
    assert b"Invalid operator ID or password" in invalid.data

    _browser_login(client)
    dashboard = client.get("/admin/appointments")

    assert dashboard.status_code == 200
    assert b"Appointment control desk" in dashboard.data
    assert dashboard.headers["Cache-Control"] == "no-store, max-age=0"
    assert dashboard.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in dashboard.headers["Content-Security-Policy"]


def test_admin_reschedule_options_match_customer_booking_slots(
    client,
    admin_db,
):
    _browser_login(client)

    dashboard = client.get("/admin/appointments")
    html = dashboard.get_data(as_text=True)
    slot_select = html.split('id="dialog-slot"', 1)[1].split(
        "</select>",
        1,
    )[0]
    rendered_values = re.findall(r'<option value="([^"]*)"', slot_select)

    assert dashboard.status_code == 200
    assert rendered_values == ["", *SLOT_MAP]
    for code, label in SLOT_MAP.items():
        assert f'<option value="{code}">{label}</option>' in slot_select


def test_named_admin_browser_login_requires_password_and_authenticator_code(
    client,
    admin_db,
):
    now = datetime.now(timezone.utc)
    db = admin_db()
    try:
        enrollment = begin_operator_enrollment(
            db,
            operator_id="Named.Admin@example.com",
            display_name="Named Administrator",
            role="ADMIN",
            password="named admin password value",
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        confirm_operator_enrollment(
            db,
            operator_id=enrollment.operator_id,
            verification_code=totp_code(enrollment.secret, timestamp=now),
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        db.commit()
    finally:
        db.close()

    login_page = client.get("/admin/login")
    assert b"Authenticator code" in login_page.data
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]

    missing_code = client.post(
        "/admin/login",
        data={
            "operator_id": "named.admin@example.com",
            "password": "named admin password value",
            "csrf_token": csrf_token,
        },
    )
    assert missing_code.status_code == 200

    authenticated = client.post(
        "/admin/login",
        data={
            "operator_id": "named.admin@example.com",
            "password": "named admin password value",
            "verification_code": totp_code(
                enrollment.secret,
                timestamp=datetime.now(timezone.utc),
            ),
            "csrf_token": csrf_token,
        },
    )
    assert authenticated.status_code == 302
    assert authenticated.headers["Location"].endswith("/admin/appointments")
    with client.session_transaction() as browser_session:
        assert browser_session["operator_id"] == "named.admin@example.com"
        assert browser_session["admin_role"] == "ADMIN"
        assert browser_session["admin_mfa_authenticated"] is True
    db = admin_db()
    try:
        login_audit = db.query(AdminAuditEvent).one()
        assert login_audit.operator_id == "named.admin@example.com"
        assert login_audit.action == "admin.login"
        assert "totp" in login_audit.after_json
    finally:
        db.close()


@pytest.mark.parametrize("role", ("VIEWER", "OPERATOR"))
def test_named_non_admin_can_read_but_cannot_change_admin_only_data(
    client,
    admin_db,
    role,
):
    seeded = _seed_operations(admin_db)
    now = datetime.now(timezone.utc)
    operator_id = f"{role.lower()}@example.com"
    db = admin_db()
    try:
        enrollment = begin_operator_enrollment(
            db,
            operator_id=operator_id,
            display_name=f"Named {role.title()}",
            role=role,
            password="non admin password is long enough",
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        confirm_operator_enrollment(
            db,
            operator_id=enrollment.operator_id,
            verification_code=totp_code(enrollment.secret, timestamp=now),
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        db.commit()
    finally:
        db.close()

    client.get("/admin/login")
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    login = client.post(
        "/admin/login",
        data={
            "operator_id": enrollment.operator_id,
            "password": "non admin password is long enough",
            "verification_code": totp_code(
                enrollment.secret,
                timestamp=datetime.now(timezone.utc),
            ),
            "csrf_token": csrf_token,
        },
    )
    assert login.status_code == 302
    assert client.get("/admin/metrics").status_code == 200
    directory = client.get("/admin/advocates")
    assert directory.status_code == 200
    assert any(item["id"] == seeded["advocate_id"] for item in directory.get_json()["items"])
    assert all("email" not in item and "contact_masked" not in item for item in directory.get_json()["items"])

    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    forbidden = client.post(
        "/admin/availability/blackouts",
        headers={"X-CSRF-Token": csrf_token},
        json={"date": "2026-09-15", "reason": "Security role test"},
    )

    assert forbidden.status_code == 403
    assert forbidden.get_json()["error"] == "insufficient_role"
    assert client.get("/admin/advocate-directory").status_code == 403
    assert client.post(
        "/admin/advocates/999999/verify",
        headers={"X-CSRF-Token": csrf_token},
        json={"verification_reference": "synthetic-check", "independent_checks_confirmed": True},
    ).status_code == 403
    if role == "VIEWER":
        override = client.patch(
            "/admin/fulfillments/999999",
            headers={"X-CSRF-Token": csrf_token},
            json={
                "status": "COMPLETED",
                "early_completion_override": True,
                "operator_notes": "Synthetic early completion request.",
            },
        )
        assert override.status_code == 403
        assert override.get_json()["error"] == "insufficient_role"


def test_advocate_identity_cannot_enter_general_operations_dashboard(
    client,
    admin_db,
):
    now = datetime.now(timezone.utc)
    db = admin_db()
    try:
        advocate = Advocate(
            name="Synthetic Portal Advocate",
            email="portal.advocate@example.com",
            category="banking",
            district="Mumbai",
            active=True,
            verification_status="VERIFIED",
            verification_ref="synthetic-portal-verification",
            verified_at=now.replace(tzinfo=None),
            authority_scope_json=(
                '{"version":"synthetic-v1",'
                '"product_codes":["synthetic_advocate_notice"]}'
            ),
        )
        db.add(advocate)
        db.flush()
        enrollment = begin_operator_enrollment(
            db,
            operator_id="portal.advocate@example.com",
            display_name="Synthetic Portal Advocate",
            role="ADVOCATE",
            advocate_id=advocate.id,
            password="advocate password is long enough",
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        confirm_operator_enrollment(
            db,
            operator_id=enrollment.operator_id,
            verification_code=totp_code(enrollment.secret, timestamp=now),
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        db.commit()
    finally:
        db.close()

    client.get("/admin/login")
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    login = client.post(
        "/admin/login",
        data={
            "operator_id": enrollment.operator_id,
            "password": "advocate password is long enough",
            "verification_code": totp_code(
                enrollment.secret,
                timestamp=datetime.now(timezone.utc),
            ),
            "csrf_token": csrf_token,
        },
    )

    assert login.status_code == 302
    forbidden = client.get("/admin/document-orders")
    assert forbidden.status_code == 403
    assert forbidden.get_json() == {"error": "insufficient_role"}


def test_named_admin_audit_actor_cannot_be_overridden_by_request_header(
    client,
    admin_db,
):
    now = datetime.now(timezone.utc)
    db = admin_db()
    try:
        enrollment = begin_operator_enrollment(
            db,
            operator_id="verified.admin@example.com",
            display_name="Verified Administrator",
            role="ADMIN",
            password="verified password is long enough",
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        confirm_operator_enrollment(
            db,
            operator_id=enrollment.operator_id,
            verification_code=totp_code(enrollment.secret, timestamp=now),
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        db.commit()
    finally:
        db.close()

    client.get("/admin/login")
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    login = client.post(
        "/admin/login",
        data={
            "operator_id": enrollment.operator_id,
            "password": "verified password is long enough",
            "verification_code": totp_code(
                enrollment.secret,
                timestamp=datetime.now(timezone.utc),
            ),
            "csrf_token": csrf_token,
        },
    )
    assert login.status_code == 302

    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    changed = client.post(
        "/admin/availability/blackouts",
        headers={
            "X-CSRF-Token": csrf_token,
            "X-Operator-ID": "spoofed.actor@example.com",
        },
        json={"date": "2026-09-15", "reason": "Audit identity test"},
    )
    assert changed.status_code == 201

    db = admin_db()
    try:
        event = (
            db.query(AdminAuditEvent)
            .filter(AdminAuditEvent.action == "availability.blackout.create")
            .one()
        )
        assert event.operator_id == "verified.admin@example.com"
    finally:
        db.close()


def test_disabling_and_reenabling_named_operator_invalidates_old_session(
    client,
    admin_db,
):
    now = datetime.now(timezone.utc)
    db = admin_db()
    try:
        enrollments = {}
        for operator_id in (
            "session.admin@example.com",
            "backup.admin@example.com",
        ):
            enrollment = begin_operator_enrollment(
                db,
                operator_id=operator_id,
                display_name=operator_id,
                role="ADMIN",
                password="session password is long enough",
                encryption_key=ADMIN_MFA_KEY,
                now=now,
            )
            confirm_operator_enrollment(
                db,
                operator_id=operator_id,
                verification_code=totp_code(
                    enrollment.secret,
                    timestamp=now,
                ),
                encryption_key=ADMIN_MFA_KEY,
                now=now,
            )
            enrollments[operator_id] = enrollment
        db.commit()
    finally:
        db.close()

    client.get("/admin/login")
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    login = client.post(
        "/admin/login",
        data={
            "operator_id": "session.admin@example.com",
            "password": "session password is long enough",
            "verification_code": totp_code(
                enrollments["session.admin@example.com"].secret,
                timestamp=datetime.now(timezone.utc),
            ),
            "csrf_token": csrf_token,
        },
    )
    assert login.status_code == 302

    db = admin_db()
    try:
        set_operator_active(
            db,
            operator_id="session.admin@example.com",
            active=False,
        )
        set_operator_active(
            db,
            operator_id="session.admin@example.com",
            active=True,
        )
        db.commit()
    finally:
        db.close()

    expired = client.get("/admin/appointments")
    assert expired.status_code == 302
    assert expired.headers["Location"].endswith("/admin/login")


def test_admin_browser_session_requires_csrf_and_audits_operator(
    client,
    admin_db,
):
    ids = _seed_operations(admin_db)
    _browser_login(client, operator_id="browser.ops@example.com")

    queue = client.get("/admin/fulfillments")
    workflow = client.get("/admin/fulfillment-workflow")
    assert queue.status_code == 200
    assert workflow.status_code == 200

    missing_csrf = client.patch(
        f"/admin/fulfillments/{ids['booking_id']}",
        json={"status": "ASSIGNED", "assigned_to": "Advocate One"},
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.get_json()["error"] == "invalid_csrf_token"

    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    updated = client.patch(
        f"/admin/fulfillments/{ids['booking_id']}",
        headers={"X-CSRF-Token": csrf_token},
        json={"status": "ASSIGNED", "advocate_id": ids["advocate_id"]},
    )
    assert updated.status_code == 200
    assert updated.get_json()["item"]["fulfillment_status"] == "ASSIGNED"

    db = admin_db()
    try:
        audit = db.query(AdminAuditEvent).order_by(AdminAuditEvent.id.desc()).first()
        assert audit.operator_id == "browser.ops@example.com"
    finally:
        db.close()

    logged_out = client.post(
        "/admin/logout",
        data={"csrf_token": csrf_token},
    )
    assert logged_out.status_code == 302
    assert client.get("/admin/fulfillments").status_code == 401


def test_appointment_queue_can_reach_records_beyond_first_200(client, admin_db):
    db = admin_db()
    try:
        for index in range(201):
            booking = Booking(
                whatsapp_id=f"919000{index:06d}",
                name=f"Synthetic Queue User {index}",
                phone=f"919000{index:06d}",
                state_name="Maharashtra",
                district_name="Pune",
                category="Family",
                subcategory="Other Family Issue",
                date=date(2099, 8, 3),
                slot_code="10_11",
                slot_readable="10:00 AM - 11:00 AM",
                amount=499,
                status=BookingStatus.PAID,
                payment_token=f"synthetic-queue-{index}",
            )
            db.add(booking)
            db.flush()
            db.add(BookingFulfillment(
                booking_id=booking.id,
                status="ASSIGNED" if index == 200 else "UNASSIGNED",
            ))
        db.commit()
    finally:
        db.close()

    first = client.get("/admin/fulfillments?limit=200&offset=0", headers=_headers())
    second = client.get("/admin/fulfillments?limit=200&offset=200", headers=_headers())

    assert first.status_code == second.status_code == 200
    assert first.get_json()["total"] == 201
    assert first.get_json()["status_counts"]["UNASSIGNED"] == 200
    assert first.get_json()["status_counts"]["ASSIGNED"] == 1
    first_ids = {item["booking_id"] for item in first.get_json()["items"]}
    second_ids = {item["booking_id"] for item in second.get_json()["items"]}
    assert len(first_ids) == 200
    assert len(second_ids) == 1
    assert first_ids.isdisjoint(second_ids)
    search = client.get(
        "/admin/fulfillments",
        query_string={"limit": 200, "search": "Synthetic Queue User 200"},
        headers=_headers(),
    )
    assert search.status_code == 200
    assert search.get_json()["total"] == 1
    assert {item["booking_id"] for item in search.get_json()["items"]} == second_ids
    assigned = client.get(
        "/admin/fulfillments?status=ASSIGNED", headers=_headers(),
    )
    assert assigned.get_json()["total"] == 1
    assert assigned.get_json()["status_counts"]["UNASSIGNED"] == 200
    assert {item["booking_id"] for item in assigned.get_json()["items"]} == second_ids
    literal = client.get(
        "/admin/fulfillments", query_string={"search": "%"}, headers=_headers(),
    )
    assert literal.get_json()["total"] == 0
    assert literal.get_json()["items"] == []
    assert client.get("/admin/fulfillments").status_code == 401
    assert client.get(
        "/admin/fulfillments?offset=-1", headers=_headers(),
    ).status_code == 400
    assert client.get(
        "/admin/fulfillments?offset=invalid", headers=_headers(),
    ).status_code == 400


def test_support_resolution_is_audited(client, admin_db):
    seeded = _seed_operations(admin_db)
    response = client.patch(
        f"/admin/support/{seeded['support_id']}",
        headers=_headers(),
        json={
            "status": "RESOLVED",
            "assigned_to": "Support Team",
            "resolution_note": "Payment status explained to the user.",
        },
    )
    assert response.status_code == 200
    assert response.get_json()["status"] == "RESOLVED"

    db = admin_db()
    try:
        ticket = db.get(SupportRequest, seeded["support_id"])
        assert ticket.resolved_at is not None
        audit = db.query(AdminAuditEvent).one()
        assert audit.operator_id == "ops.user@example.com"
        assert audit.action == "support.update"
    finally:
        db.close()


def test_paid_consultation_assignment_and_completion_are_explicit(
    client,
    admin_db,
):
    seeded = _seed_operations(admin_db)
    booking_id = seeded["booking_id"]

    assigned = client.patch(
        f"/admin/fulfillments/{booking_id}",
        headers=_headers(),
        json={
            "status": "ASSIGNED",
            "advocate_id": seeded["advocate_id"],
        },
    )
    assert assigned.status_code == 200
    assert assigned.get_json()["item"]["fulfillment_status"] == "ASSIGNED"

    completed = client.patch(
        f"/admin/fulfillments/{booking_id}",
        headers=_headers(),
        json={
            "status": "COMPLETED",
            "operator_notes": "Consultation completed with the client.",
        },
    )
    assert completed.status_code == 200

    db = admin_db()
    try:
        assert db.get(Booking, booking_id).status == BookingStatus.COMPLETED
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == booking_id)
            .one()
        )
        assert fulfillment.completed_at is not None
        assert db.query(AdminAuditEvent).count() == 2
    finally:
        db.close()


def test_paid_consultation_cannot_complete_before_scheduled_end(
    client,
    admin_db,
):
    seeded = _seed_operations(admin_db)
    db = admin_db()
    try:
        booking = db.get(Booking, seeded["booking_id"])
        booking.date = date(2099, 8, 3)
        db.commit()
    finally:
        db.close()

    assigned = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=_headers(),
        json={
            "status": "ASSIGNED",
            "advocate_id": seeded["advocate_id"],
        },
    )
    assert assigned.status_code == 200

    completed = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=_headers(),
        json={
            "status": "COMPLETED",
            "operator_notes": "Consultation completed with the client.",
        },
    )

    assert completed.status_code == 409
    assert completed.get_json()["error"] == "consultation_not_ended"

    db = admin_db()
    try:
        booking = db.get(Booking, seeded["booking_id"])
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == seeded["booking_id"])
            .one()
        )
        assert booking.status == BookingStatus.PAID
        assert fulfillment.status == "ASSIGNED"
        assert fulfillment.completed_at is None
        assert db.query(AdminAuditEvent).count() == 1
    finally:
        db.close()


@pytest.mark.parametrize(
    ("now_utc", "expected_status"),
    [
        (datetime(2099, 8, 3, 5, 29, 59), 409),
        (datetime(2099, 8, 3, 5, 30), 200),
        (datetime(2099, 8, 3, 5, 30, 1), 200),
    ],
)
def test_completion_without_override_at_scheduled_end_boundary(
    client, admin_db, monkeypatch, now_utc, expected_status,
):
    seeded = _seed_operations(admin_db)
    db = admin_db()
    try:
        db.get(Booking, seeded["booking_id"]).date = date(2099, 8, 3)
        db.commit()
    finally:
        db.close()
    assigned = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=_headers(),
        json={"status": "ASSIGNED", "advocate_id": seeded["advocate_id"]},
    )
    assert assigned.status_code == 200
    monkeypatch.setattr(admin, "utc_now", lambda: now_utc)

    response = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=_headers(),
        json={"status": "COMPLETED", "operator_notes": "Consultation completed."},
    )

    assert response.status_code == expected_status
    if expected_status == 409:
        assert response.get_json()["error"] == "consultation_not_ended"
    else:
        assert response.get_json()["item"]["fulfillment_status"] == "COMPLETED"


def test_named_operator_can_record_audited_early_consultation_completion(
    client,
    admin_db,
    monkeypatch,
):
    seeded = _seed_operations(admin_db)
    now = datetime.now(timezone.utc)
    db = admin_db()
    try:
        db.get(Booking, seeded["booking_id"]).date = date(2099, 8, 3)
        enrollment = begin_operator_enrollment(
            db,
            operator_id="early.operator@example.com",
            display_name="Synthetic Operator",
            role="OPERATOR",
            password="synthetic operator password",
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        confirm_operator_enrollment(
            db,
            operator_id=enrollment.operator_id,
            verification_code=totp_code(enrollment.secret, timestamp=now),
            encryption_key=ADMIN_MFA_KEY,
            now=now,
        )
        db.commit()
    finally:
        db.close()

    client.get("/admin/login")
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    login = client.post(
        "/admin/login",
        data={
            "operator_id": enrollment.operator_id,
            "password": "synthetic operator password",
            "verification_code": totp_code(enrollment.secret, timestamp=now),
            "csrf_token": csrf_token,
        },
    )
    assert login.status_code == 302
    with client.session_transaction() as browser_session:
        csrf_token = browser_session["admin_csrf_token"]
    headers = {"X-CSRF-Token": csrf_token}
    assigned = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=headers,
        json={"status": "ASSIGNED", "advocate_id": seeded["advocate_id"]},
    )
    assert assigned.status_code == 200

    # 10:30 AM IST: the consultation has started but its 11 AM end is future.
    monkeypatch.setattr(admin, "utc_now", lambda: datetime(2099, 8, 3, 5, 0))
    reason = "Consultation finished early and both parties confirmed completion."
    missing_reason = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=headers,
        json={"status": "COMPLETED", "early_completion_override": True},
    )
    assert missing_reason.status_code == 400
    assert missing_reason.get_json()["error"] == "operator_notes_required"
    token_override = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=_headers(),
        json={
            "status": "COMPLETED",
            "early_completion_override": True,
            "operator_notes": reason,
        },
    )
    assert token_override.status_code == 403
    assert token_override.get_json()["error"] == "named_operator_required"
    completed = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=headers,
        json={
            "status": "COMPLETED",
            "early_completion_override": True,
            "operator_notes": reason,
        },
    )
    assert completed.status_code == 200
    assert completed.get_json()["item"]["fulfillment_status"] == "COMPLETED"

    audit = client.get("/admin/audit")
    assert audit.status_code == 200
    events = audit.get_json()["items"]
    assert any(
        event["operator_id"] == "early.operator@example.com"
        and event["target_id"] == str(seeded["booking_id"])
        and event["after"].get("early_completion_override") is True
        and event["after"].get("operator_notes") == reason
        for event in events
    )


def test_paid_consultation_assignment_rejects_unverified_advocate(
    client,
    admin_db,
):
    seeded = _seed_operations(admin_db)
    db = admin_db()
    try:
        unverified_advocate = Advocate(
            name="Pending Advocate",
            email="pending.advocate@example.test",
            phone="919977776666",
            bar_registration_number="MAH/5678/2026",
            category="Family",
            district="Pune",
            active=True,
        )
        db.add(unverified_advocate)
        db.commit()
        unverified_advocate_id = unverified_advocate.id
    finally:
        db.close()

    response = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=_headers(),
        json={
            "status": "ASSIGNED",
            "advocate_id": unverified_advocate_id,
        },
    )

    assert response.status_code == 409
    assert response.get_json()["error"] == "advocate_not_verified"

    db = admin_db()
    try:
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == seeded["booking_id"])
            .one()
        )
        assert fulfillment.status == "UNASSIGNED"
        assert fulfillment.advocate_id is None
        assert db.query(AdminAuditEvent).count() == 0
    finally:
        db.close()


@pytest.mark.parametrize(
    ("category", "district", "expected_error"),
    [
        ("Criminal", "Pune", "advocate_category_mismatch"),
        ("Family", "Nashik", "advocate_district_confirmation_required"),
    ],
)
def test_paid_consultation_assignment_rejects_scope_mismatch(
    client,
    admin_db,
    category,
    district,
    expected_error,
):
    seeded = _seed_operations(admin_db)
    db = admin_db()
    try:
        advocate = Advocate(
            name="Out of Scope Advocate",
            email=f"{category.lower()}.{district.lower()}@example.test",
            phone="919966665555",
            bar_registration_number=f"MAH/{category}/{district}/2026",
            category=category,
            district=district,
            active=True,
            verification_status="VERIFIED",
            verification_ref="synthetic-scope-verification",
            verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        db.add(advocate)
        db.commit()
        advocate_id = advocate.id
    finally:
        db.close()

    response = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}",
        headers=_headers(),
        json={"status": "ASSIGNED", "advocate_id": advocate_id},
    )

    assert response.status_code == 409
    assert response.get_json()["error"] == expected_error

    db = admin_db()
    try:
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == seeded["booking_id"])
            .one()
        )
        assert fulfillment.status == "UNASSIGNED"
        assert fulfillment.advocate_id is None
        assert db.query(AdminAuditEvent).count() == 0
    finally:
        db.close()


def test_cross_district_assignment_requires_confirmation_and_audits_it(client, admin_db):
    seeded = _seed_operations(admin_db)
    db = admin_db()
    try:
        advocate = db.get(Advocate, seeded["advocate_id"])
        advocate.district = "Nashik"
        user = db.query(User).filter(User.case_id == "NS-ADMIN01").one()
        user.language = "mr"
        db.commit()
    finally:
        db.close()

    queue = client.get("/admin/fulfillments", headers=_headers()).get_json()
    assert queue["items"][0]["whatsapp_language"] == "mr"
    payload = {"status": "ASSIGNED", "advocate_id": seeded["advocate_id"]}
    denied = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}", headers=_headers(), json=payload
    )
    assert denied.status_code == 409
    assert denied.get_json()["error"] == "advocate_district_confirmation_required"
    payload["district_mismatch_confirmed"] = True
    accepted = client.patch(
        f"/admin/fulfillments/{seeded['booking_id']}", headers=_headers(), json=payload
    )
    assert accepted.status_code == 200
    assert accepted.get_json()["item"]["advocate_id"] == seeded["advocate_id"]
    db = admin_db()
    try:
        audit = db.query(AdminAuditEvent).filter_by(action="fulfillment.update").one()
        assert '"district_mismatch_confirmed": true' in audit.after_json
    finally:
        db.close()


def test_unverified_advocate_contact_cannot_be_revealed(client, admin_db):
    db = admin_db()
    try:
        advocate = Advocate(
            name="Pending Contact Advocate",
            email="pending.contact@example.test",
            phone="919955554444",
            bar_registration_number="MAH/CONTACT/2026",
            category="Family",
            district="Pune",
            active=True,
        )
        db.add(advocate)
        db.commit()
        advocate_id = advocate.id
    finally:
        db.close()

    response = client.post(
        f"/admin/advocates/{advocate_id}/contact-reveal",
        headers=_headers(),
        json={"reason": "Contacting assigned advocate for consultation."},
    )

    assert response.status_code == 409
    assert response.get_json()["error"] == "advocate_not_verified"

    db = admin_db()
    try:
        assert db.query(AdminAuditEvent).count() == 0
    finally:
        db.close()


def test_advocate_verification_rejects_bearer_token(client, admin_db):
    seeded = _seed_operations(admin_db)
    response = client.post(
        f"/admin/advocates/{seeded['advocate_id']}/verify",
        headers=_headers(),
        json={"verification_reference": "synthetic-reference", "independent_checks_confirmed": True},
    )
    assert response.status_code == 403
    assert response.get_json()["error"] == "named_mfa_admin_required"
    directory = client.get("/admin/advocate-directory", headers=_headers())
    assert directory.status_code == 403
    assert client.get(f"/admin/advocates/{seeded['advocate_id']}/verification-history", headers=_headers()).status_code == 403


def test_named_admin_can_verify_pending_advocate_with_audit(client, admin_db, monkeypatch):
    now = datetime.now(timezone.utc)
    db = admin_db()
    try:
        advocate = Advocate(name="Synthetic Advocate", email="test@example.com", phone="919900001234", bar_registration_number="SYNTHETIC/123", category="family", district="Pune", active=True)
        db.add(advocate)
        db.flush()
        advocate_id = advocate.id
        enrollment = begin_operator_enrollment(
            db, operator_id="verifier@example.com", display_name="Verifier", role="ADMIN",
            password="synthetic password long enough", encryption_key=ADMIN_MFA_KEY, now=now,
        )
        confirm_operator_enrollment(db, operator_id=enrollment.operator_id,
            verification_code=totp_code(enrollment.secret, timestamp=now), encryption_key=ADMIN_MFA_KEY, now=now)
        db.commit()
    finally:
        db.close()
    client.get("/admin/login")
    with client.session_transaction() as browser_session:
        csrf = browser_session["admin_csrf_token"]
    login = client.post("/admin/login", data={"operator_id": enrollment.operator_id,
        "password": "synthetic password long enough", "verification_code": totp_code(enrollment.secret, timestamp=datetime.now(timezone.utc)), "csrf_token": csrf})
    assert login.status_code == 302
    with client.session_transaction() as browser_session:
        csrf = browser_session["admin_csrf_token"]
    body = {"verification_reference": "synthetic-check", "independent_checks_confirmed": True}
    assert client.post(f"/admin/advocates/{advocate_id}/verify", json=body).status_code == 403
    pending = client.get("/admin/advocate-directory?status=PENDING&search=Synthetic")
    assert pending.status_code == 200
    assert pending.get_json()["total"] == 1
    assert pending.get_json()["items"][0]["id"] == advocate_id
    assert client.get("/admin/advocate-directory?status=BAD").status_code == 400
    assert client.post(f"/admin/advocates/{advocate_id}/verify", headers={"X-CSRF-Token": csrf}, json={"verification_reference": "", "independent_checks_confirmed": True}).status_code == 400
    assert client.post(f"/admin/advocates/{advocate_id}/verify", headers={"X-CSRF-Token": csrf}, json={"verification_reference": "synthetic-check", "independent_checks_confirmed": False}).status_code == 400
    for field in ("name", "email", "phone", "bar_registration_number", "category", "district"):
        db = admin_db()
        try:
            advocate = db.get(Advocate, advocate_id)
            original = getattr(advocate, field)
            setattr(advocate, field, "  ")
            db.commit()
        finally:
            db.close()
        rejected = client.post(f"/admin/advocates/{advocate_id}/verify", headers={"X-CSRF-Token": csrf}, json=body)
        assert rejected.status_code == 409
        assert rejected.get_json()["error"] == "advocate_details_incomplete"
        assert field in rejected.get_json()["fields"]
        directory = client.get("/admin/advocate-directory?search=Synthetic")
        assert field in directory.get_json()["items"][0]["verification_issues"]
        db = admin_db()
        try:
            advocate = db.get(Advocate, advocate_id)
            assert advocate.verification_status == "PENDING"
            assert db.query(AdminAuditEvent).filter_by(action="advocate.verify").count() == 0
            setattr(advocate, field, original)
            db.commit()
        finally:
            db.close()
    for field, invalid in (("email", "bad email"), ("phone", "not-a-number")):
        db = admin_db()
        try:
            advocate = db.get(Advocate, advocate_id)
            original = getattr(advocate, field)
            setattr(advocate, field, invalid)
            db.commit()
        finally:
            db.close()
        rejected = client.post(f"/admin/advocates/{advocate_id}/verify", headers={"X-CSRF-Token": csrf}, json=body)
        assert rejected.status_code == 409
        assert field in rejected.get_json()["fields"]
        db = admin_db()
        try:
            advocate = db.get(Advocate, advocate_id)
            setattr(advocate, field, original)
            db.commit()
        finally:
            db.close()
    with monkeypatch.context() as patcher:
        def fail_audit(*_args, **_kwargs):
            raise RuntimeError("synthetic audit failure")
        patcher.setattr(admin, "_audit", fail_audit)
        with pytest.raises(RuntimeError, match="synthetic audit failure"):
            client.post(f"/admin/advocates/{advocate_id}/verify", headers={"X-CSRF-Token": csrf}, json=body)
    db = admin_db()
    try:
        assert db.get(Advocate, advocate_id).verification_status == "PENDING"
        assert db.query(AdminAuditEvent).filter_by(action="advocate.verify").count() == 0
    finally:
        db.close()
    result = client.post(f"/admin/advocates/{advocate_id}/verify", headers={"X-CSRF-Token": csrf}, json=body)
    assert result.status_code == 200
    history = client.get(f"/admin/advocates/{advocate_id}/verification-history").get_json()
    assert history["items"][0]["action"] == "advocate.verify"
    assert history["items"][0]["operator_id"] == "verifier@example.com"
    assert set(history["items"][0]) == {"action", "operator_id", "created_at"}
    assert client.get("/admin/advocate-directory?status=VERIFIED&district=Pune").get_json()["total"] == 1
    assert client.post(f"/admin/advocates/{advocate_id}/verify", headers={"X-CSRF-Token": csrf}, json=body).status_code == 409
    db = admin_db()
    try:
        advocate = db.get(Advocate, advocate_id)
        assert advocate.verification_status == "VERIFIED"
        assert advocate.verification_ref == "synthetic-check"
        assert advocate.verified_at is not None
        audit = db.query(AdminAuditEvent).filter_by(action="advocate.verify").one()
        assert audit.operator_id == "verifier@example.com"
        for index in range(55):
            db.add(Advocate(name=f"Synthetic Directory {index:02}", email=f"entry{index}@example.com", category="family", district="Pune", active=True))
        db.commit()
    finally:
        db.close()
    first = client.get("/admin/advocate-directory?search=Synthetic%20Directory").get_json()
    second = client.get("/admin/advocate-directory?search=Synthetic%20Directory&offset=50").get_json()
    assert first["total"] == second["total"] == 55
    assert first["counts"]["total"] == 56
    assert first["counts"]["verified"] == 1
    assert len(first["items"]) == 50
    assert len(second["items"]) == 5
    assert {item["id"] for item in first["items"]}.isdisjoint(item["id"] for item in second["items"])


def test_advocate_directory_exposes_assignment_eligibility(client, admin_db):
    seeded = _seed_operations(admin_db)
    db = admin_db()
    try:
        pending_advocate = Advocate(
            name="Pending Directory Advocate",
            email="pending.directory@example.test",
            phone="919944443333",
            bar_registration_number="MAH/DIRECTORY/2026",
            category="Family",
            district="Pune",
            active=True,
        )
        db.add(pending_advocate)
        db.commit()
        pending_advocate_id = pending_advocate.id
    finally:
        db.close()

    response = client.get("/admin/advocates", headers=_headers())

    assert response.status_code == 200
    items = {item["id"]: item for item in response.get_json()["items"]}
    assert all("email" not in item and "contact_masked" not in item for item in items.values())
    assert {"id", "name", "bar_registration_number", "category", "district", "assignment_eligible"} <= set(items[seeded["advocate_id"]])
    assert items[seeded["advocate_id"]]["verification_status"] == "VERIFIED"
    assert items[seeded["advocate_id"]]["assignment_eligible"] is True
    assert items[pending_advocate_id]["verification_status"] == "PENDING"
    assert items[pending_advocate_id]["assignment_eligible"] is False


def test_queue_masks_contact_and_reveal_and_manual_handover_are_audited(
    client,
    admin_db,
):
    seeded = _seed_operations(admin_db)
    booking_id = seeded["booking_id"]

    queue_response = client.get("/admin/fulfillments", headers=_headers())
    assert queue_response.status_code == 200
    queue_item = queue_response.get_json()["items"][0]
    assert queue_item["contact_masked"] == "••••••1234"
    assert "whatsapp_id" not in queue_item
    assert queue_item["district"] == "Pune"
    assert queue_item["case_brief"]["issue_summary"].startswith("A family")
    assert queue_item["case_brief"]["preparation_status"] == "INCOMPLETE"

    missing_reason = client.post(
        f"/admin/fulfillments/{booking_id}/contact-reveal",
        headers=_headers(),
        json={"reason": "short"},
    )
    assert missing_reason.status_code == 400

    revealed = client.post(
        f"/admin/fulfillments/{booking_id}/contact-reveal",
        headers=_headers(),
        json={"reason": "Contacting client about paid appointment assignment."},
    )
    assert revealed.status_code == 200
    assert revealed.get_json()["contact"] == "919955551234"

    assigned = client.patch(
        f"/admin/fulfillments/{booking_id}",
        headers=_headers(),
        json={
            "status": "ASSIGNED",
            "advocate_id": seeded["advocate_id"],
        },
    )
    assert assigned.status_code == 200

    contacted = client.post(
        f"/admin/fulfillments/{booking_id}/contact-events",
        headers=_headers(),
        json={
            "audience": "CLIENT",
            "channel": "WHATSAPP",
            "outcome": "INFORMATION_SHARED",
            "notes": "Appointment and assigned advocate details shared manually.",
        },
    )
    assert contacted.status_code == 201
    assert contacted.get_json()["event"]["operator_id"] == "ops.user@example.com"

    db = admin_db()
    try:
        actions = {
            item.action for item in db.query(AdminAuditEvent).all()
        }
        assert "client_contact.reveal" in actions
        assert "manual_contact.record" in actions
        event = db.query(ManualContactEvent).one()
        assert event.audience == "CLIENT"
        assert event.outcome == "INFORMATION_SHARED"
    finally:
        db.close()


def test_refunded_fulfillment_revokes_entitlement_and_preserves_payment(
    client,
    admin_db,
    monkeypatch,
):
    lock_order = []
    original_with_for_update = Query.with_for_update

    def record_lock(query, *args, **kwargs):
        entity = query.column_descriptions[0].get("entity")
        if entity in {
            Booking,
            PaymentReconciliation,
            BookingFulfillment,
            User,
        }:
            lock_order.append(entity)
        return original_with_for_update(query, *args, **kwargs)

    monkeypatch.setattr(Query, "with_for_update", record_lock)
    seeded = _seed_operations(admin_db)
    booking_id = seeded["booking_id"]
    db = admin_db()
    try:
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == booking_id)
            .one()
        )
        fulfillment.status = "REFUND_REVIEW"
        user = db.query(User).one()
        user.flow_state = "PAYMENT_CONFIRMED"
        user.ai_enabled = True
        user.temp_date = "2026-08-03"
        user.temp_slot = "10_11"
        user.last_payment_link = "https://rzp.example.test/link"
        db.commit()
    finally:
        db.close()

    response = client.patch(
        f"/admin/fulfillments/{booking_id}",
        headers=_headers(),
        json={
            "status": "REFUNDED",
            "operator_notes": "Full refund confirmed in Razorpay.",
        },
    )

    assert response.status_code == 200
    payload = response.get_json()["item"]
    assert payload["fulfillment_status"] == "REFUNDED"
    assert payload["payment_status"] == "CANCELLED"

    db = admin_db()
    try:
        booking = db.get(Booking, booking_id)
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == booking_id)
            .one()
        )
        user = db.query(User).one()
        assert booking.status == BookingStatus.CANCELLED
        assert booking.payment_processed is True
        assert booking.razorpay_payment_id == "pay_Admin123"
        assert booking.razorpay_payment_link_id == "plink_Admin123"
        assert fulfillment.status == "REFUNDED"
        reconciliations = db.query(PaymentReconciliation).all()
        assert len(reconciliations) == 2
        assert {item.status for item in reconciliations} == {"REFUNDED"}
        exact_reconciliation = next(
            item
            for item in reconciliations
            if item.payment_id == booking.razorpay_payment_id
        )
        assert exact_reconciliation.booking_id == booking.id
        assert exact_reconciliation.reason == "FULFILLMENT_REFUNDED"
        assert (
            exact_reconciliation.resolution_note
            == "Full refund confirmed in Razorpay."
        )
        assert user.flow_state == "NORMAL"
        assert user.ai_enabled is False
        assert user.temp_date is None
        assert user.temp_slot is None
        assert user.last_payment_link is None
        assert "Payment refunded" in booking_status_message(user, booking)
    finally:
        db.close()
    assert lock_order[:4] == [
        Booking,
        PaymentReconciliation,
        BookingFulfillment,
        User,
    ]


def test_paid_fulfillment_cannot_be_cancelled_without_refund_workflow(
    client,
    admin_db,
):
    seeded = _seed_operations(admin_db)
    booking_id = seeded["booking_id"]

    response = client.patch(
        f"/admin/fulfillments/{booking_id}",
        headers=_headers(),
        json={
            "status": "CANCELLED",
            "operator_notes": "Customer requested cancellation.",
        },
    )

    assert response.status_code == 409
    assert response.get_json() == {
        "error": "invalid_fulfillment_transition",
        "from": "UNASSIGNED",
        "to": "CANCELLED",
    }
    db = admin_db()
    try:
        booking = db.get(Booking, booking_id)
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == booking_id)
            .one()
        )
        assert booking.status == BookingStatus.PAID
        assert booking.payment_processed is True
        assert fulfillment.status == "UNASSIGNED"
        assert db.query(AdminAuditEvent).count() == 0
    finally:
        db.close()


def test_reconciliation_resolution_locks_booking_before_reviews(
    client,
    admin_db,
    monkeypatch,
):
    seeded = _seed_operations(admin_db)
    lock_order = []
    original_with_for_update = Query.with_for_update

    def record_lock(query, *args, **kwargs):
        entity = query.column_descriptions[0].get("entity")
        if entity in {Booking, PaymentReconciliation}:
            lock_order.append(entity)
        return original_with_for_update(query, *args, **kwargs)

    monkeypatch.setattr(Query, "with_for_update", record_lock)
    response = client.patch(
        (
            "/admin/payment-reconciliations/"
            f"{seeded['reconciliation_id']}"
        ),
        headers=_headers(),
        json={
            "status": "RESOLVED",
            "resolution_note": "Provider evidence reconciled.",
        },
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "RESOLVED"
    assert lock_order[:2] == [Booking, PaymentReconciliation]


def test_paid_reconciliation_refund_requires_fulfillment_workflow(
    client,
    admin_db,
):
    seeded = _seed_operations(admin_db)
    booking_id = seeded["booking_id"]
    reconciliation_id = seeded["reconciliation_id"]
    db = admin_db()
    try:
        user = db.query(User).one()
        user.flow_state = "PAYMENT_CONFIRMED"
        user.ai_enabled = True
        db.commit()
    finally:
        db.close()

    direct_refund = client.patch(
        f"/admin/payment-reconciliations/{reconciliation_id}",
        headers=_headers(),
        json={
            "status": "REFUNDED",
            "resolution_note": "Provider reports refund complete.",
        },
    )
    direct_initiation = client.patch(
        f"/admin/payment-reconciliations/{reconciliation_id}",
        headers=_headers(),
        json={
            "status": "REFUND_INITIATED",
            "resolution_note": "Refund submitted to provider.",
        },
    )

    assert direct_refund.status_code == 409
    assert (
        direct_refund.get_json()["error"]
        == "fulfillment_refund_required"
    )
    assert direct_initiation.status_code == 409
    assert (
        direct_initiation.get_json()["error"]
        == "fulfillment_refund_review_required"
    )

    review = client.patch(
        f"/admin/fulfillments/{booking_id}",
        headers=_headers(),
        json={
            "status": "REFUND_REVIEW",
            "operator_notes": "Refund requested by customer.",
        },
    )
    initiated = client.patch(
        f"/admin/payment-reconciliations/{reconciliation_id}",
        headers=_headers(),
        json={
            "status": "REFUND_INITIATED",
            "resolution_note": "Refund submitted to provider.",
        },
    )
    premature_completion = client.patch(
        f"/admin/payment-reconciliations/{reconciliation_id}",
        headers=_headers(),
        json={
            "status": "REFUNDED",
            "resolution_note": "Provider reports refund complete.",
        },
    )

    assert review.status_code == 200
    assert initiated.status_code == 200
    assert initiated.get_json()["status"] == "REFUND_INITIATED"
    assert premature_completion.status_code == 409
    assert (
        premature_completion.get_json()["error"]
        == "fulfillment_refund_required"
    )

    db = admin_db()
    try:
        booking = db.get(Booking, booking_id)
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == booking_id)
            .one()
        )
        reconciliation = db.get(
            PaymentReconciliation,
            reconciliation_id,
        )
        user = db.query(User).one()
        # REFUND_INITIATED pauses fulfillment but is not proof that funds have
        # returned, so entitlement is revoked only on confirmed REFUNDED.
        assert booking.status == BookingStatus.PAID
        assert fulfillment.status == "REFUND_REVIEW"
        assert reconciliation.status == "REFUND_INITIATED"
        assert user.flow_state == "PAYMENT_CONFIRMED"
        assert user.ai_enabled is True
    finally:
        db.close()

    completed = client.patch(
        f"/admin/fulfillments/{booking_id}",
        headers=_headers(),
        json={
            "status": "REFUNDED",
            "operator_notes": "Full refund confirmed in Razorpay.",
        },
    )
    idempotent_financial_update = client.patch(
        f"/admin/payment-reconciliations/{reconciliation_id}",
        headers=_headers(),
        json={
            "status": "REFUNDED",
            "resolution_note": "Full refund confirmed in Razorpay.",
        },
    )

    assert completed.status_code == 200
    assert idempotent_financial_update.status_code == 200
    db = admin_db()
    try:
        booking = db.get(Booking, booking_id)
        fulfillment = (
            db.query(BookingFulfillment)
            .filter(BookingFulfillment.booking_id == booking_id)
            .one()
        )
        reconciliation = db.get(
            PaymentReconciliation,
            reconciliation_id,
        )
        user = db.query(User).one()
        assert booking.status == BookingStatus.CANCELLED
        assert fulfillment.status == "REFUNDED"
        assert reconciliation.status == "REFUNDED"
        assert user.flow_state == "NORMAL"
        assert user.ai_enabled is False
    finally:
        db.close()


def test_availability_and_payment_review_mutations_are_audited(
    client,
    admin_db,
):
    seeded = _seed_operations(admin_db)
    blackout = client.post(
        "/admin/availability/blackouts",
        headers=_headers(),
        json={"date": "2026-08-04", "reason": "Court holiday"},
    )
    assert blackout.status_code == 201

    capacity = client.post(
        "/admin/availability/capacity",
        headers=_headers(),
        json={
            "date": "2026-08-05",
            "slot_code": "3_4",
            "capacity": 2,
        },
    )
    assert capacity.status_code == 201

    resolved = client.patch(
        (
            "/admin/payment-reconciliations/"
            f"{seeded['reconciliation_id']}"
        ),
        headers=_headers(),
        json={
            "status": "RESOLVED",
            "resolution_note": "Matched against the provider dashboard.",
        },
    )
    assert resolved.status_code == 200

    db = admin_db()
    try:
        item = db.get(
            PaymentReconciliation,
            seeded["reconciliation_id"],
        )
        assert item.status == "RESOLVED"
        assert db.query(AdminAuditEvent).count() == 3
    finally:
        db.close()


def test_document_studio_ledger_excludes_answers_and_contact_data(
    client,
    admin_db,
):
    db = admin_db()
    try:
        user = User(
            whatsapp_id="919900009999",
            case_id="NS-DOC-ADMIN",
            name="Private Synthetic User",
        )
        db.add(user)
        db.flush()
        db.add(
            DocumentOrder(
                public_ref="DSU-ADMIN01",
                user_id=user.id,
                product_code=(
                    "mh_residential_leave_licence_11m_self_service"
                ),
                template_version="mh-ll-11m-self-service-2026-08-v1",
                state="DRAFTING",
                current_step="licensee_full_name",
                draft_answers_json=(
                    '{"licensor_full_name":"Do Not Expose This Answer"}'
                ),
                output_classification="SELF_SERVICE_DRAFT",
                uat_only=False,
                release_status="CANDIDATE",
                exception_code="AWAITING_EXACT_APPROVAL",
            )
        )
        db.commit()
    finally:
        db.close()

    response = client.get("/admin/document-orders", headers=_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["scope"] == "all_document_orders"
    assert payload["capacity"]["limit"] == 10
    assert payload["capacity"]["used"] == 0
    assert payload["capacity"]["remaining"] == 10
    assert payload["items"] == [
        {
            "reference": "DSU-ADMIN01",
            "product_code": (
                "mh_residential_leave_licence_11m_self_service"
            ),
            "template_version": "mh-ll-11m-self-service-2026-08-v1",
            "state": "DRAFTING",
            "current_step": "licensee_full_name",
            "output_classification": "SELF_SERVICE_DRAFT",
            "release_status": "CANDIDATE",
            "exception_code": "AWAITING_EXACT_APPROVAL",
            "payment_processed": False,
            "final_available_until": None,
            "created_at": payload["items"][0]["created_at"],
            "updated_at": payload["items"][0]["updated_at"],
        }
    ]
    serialized = response.get_data(as_text=True)
    assert "Do Not Expose This Answer" not in serialized
    assert "919900009999" not in serialized
    assert "Private Synthetic User" not in serialized


def test_document_release_endpoint_uses_explicit_product_code(
    client,
    admin_db,
):
    response = client.get(
        f"/admin/document-template-release?product_code={PRODUCT_CODE}",
        headers=_headers(),
    )
    unknown = client.get(
        "/admin/document-template-release?product_code=unknown_product",
        headers=_headers(),
    )

    assert response.status_code == 200
    assert response.get_json()["manifest"]["product_code"] == PRODUCT_CODE
    assert unknown.status_code == 404
    assert unknown.get_json() == {"error": "unknown_document_product"}


def test_document_admin_views_filter_by_registered_product(
    client,
    admin_db,
):
    db = admin_db()
    try:
        user = User(
            whatsapp_id="919911110001",
            case_id="NS-PRODUCT-FILTER",
        )
        db.add(user)
        db.flush()
        current = DocumentOrder(
            public_ref="DS-PRODUCT-CURRENT",
            user_id=user.id,
            product_code=PRODUCT_CODE,
            template_version="current-v1",
            state="DRAFTING",
            current_step="review",
            draft_answers_json="{}",
            output_classification="SELF_SERVICE_DRAFT",
        )
        other = DocumentOrder(
            public_ref="DS-PRODUCT-OTHER",
            user_id=user.id,
            product_code="historical_removed_product",
            template_version="historical-v1",
            state="ABANDONED",
            current_step="closed",
            draft_answers_json="{}",
            output_classification="SELF_SERVICE_DRAFT",
        )
        db.add_all((current, other))
        db.flush()
        db.add_all(
            (
                AdminAuditEvent(
                    operator_id="test-operator",
                    action="document_order.reconcile",
                    target_type="document_order",
                    target_id=current.public_ref,
                ),
                AdminAuditEvent(
                    operator_id="test-operator",
                    action="document_order.reconcile",
                    target_type="document_order",
                    target_id=other.public_ref,
                ),
            )
        )
        db.commit()
    finally:
        db.close()

    orders = client.get(
        f"/admin/document-orders?product_code={PRODUCT_CODE}",
        headers=_headers(),
    )
    metrics = client.get(
        f"/admin/metrics?product_code={PRODUCT_CODE}",
        headers=_headers(),
    )
    audit = client.get(
        f"/admin/audit?product_code={PRODUCT_CODE}",
        headers=_headers(),
    )
    unknown = client.get(
        "/admin/document-orders?product_code=unknown_product",
        headers=_headers(),
    )

    assert orders.status_code == 200
    assert orders.get_json()["scope"] == f"document_product:{PRODUCT_CODE}"
    assert [item["reference"] for item in orders.get_json()["items"]] == [
        "DS-PRODUCT-CURRENT"
    ]
    assert metrics.status_code == 200
    operations = metrics.get_json()["operations"]
    assert operations["document_product_scope"] == PRODUCT_CODE
    assert operations["document_orders_by_state"] == {"DRAFTING": 1}
    assert operations["document_orders_by_product"] == {
        PRODUCT_CODE: {"DRAFTING": 1}
    }
    assert audit.status_code == 200
    assert audit.get_json()["product_scope"] == PRODUCT_CODE
    assert [item["target_id"] for item in audit.get_json()["items"]] == [
        "DS-PRODUCT-CURRENT"
    ]
    assert unknown.status_code == 404


def test_document_product_admin_endpoint_is_non_secret_and_fail_closed(
    monkeypatch,
    client,
    admin_db,
):
    monkeypatch.setattr(catalogue, "DOCUMENT_STUDIO_ENABLED", True)
    monkeypatch.setattr(catalogue, "DOCUMENT_STUDIO_PRICE_INR", 299)
    monkeypatch.setattr(
        catalogue,
        "DOCUMENT_STUDIO_PRODUCT_PRICES_INR_CONFIGURED",
        False,
    )
    monkeypatch.setattr(
        catalogue,
        "DOCUMENT_STUDIO_PRODUCT_ALLOWLIST",
        frozenset({PRODUCT_CODE}),
    )

    response = client.get("/admin/document-products", headers=_headers())

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["configuration"] == {
        "ok": True,
        "reason_code": "CONFIGURED",
        "enabled_product_codes": [PRODUCT_CODE],
    }
    assert payload["release"]["ok"] is False
    assert payload["release"]["reason_code"] == (
        "ADVOCATE_APPROVAL_MISSING"
    )
    assert payload["items"][0]["customer_visible"] is True
    serialized = response.get_data(as_text=True).lower()
    assert "reviewer_name" not in serialized
    assert "enrolment" not in serialized


def _seed_document_operation(session_factory, *, state="FINAL_AVAILABLE"):
    db = session_factory()
    try:
        user = User(
            whatsapp_id="919911112222",
            case_id="NS-DOC-OPS-ADMIN",
            name="Private Document Customer",
        )
        db.add(user)
        db.flush()
        order = DocumentOrder(
            public_ref="DS-ADMINOPS01",
            user_id=user.id,
            product_code="mh_residential_leave_licence_11m_self_service",
            template_version="mh-ll-en-2026-08-candidate-1",
            state=state,
            current_step="review",
            draft_answers_json='{"private":"never expose"}',
            output_classification="SELF_SERVICE_DRAFT",
            payment_token="admin-document-payment-token",
            razorpay_payment_link_id="plink_admin_document_1",
            razorpay_payment_id=(
                "pay_admin_document_1" if state == "FINAL_AVAILABLE" else None
            ),
            payment_processed=state == "FINAL_AVAILABLE",
            final_available_until=(
                utc_now() + timedelta(days=30)
                if state == "FINAL_AVAILABLE"
                else None
            ),
        )
        db.add(order)
        db.flush()
        db.add(
            DocumentAuditEvent(
                document_order_id=order.id,
                actor_type="SYSTEM",
                event_type="DOCUMENT_TEST_EVENT",
                from_state="PAYMENT_PENDING",
                to_state=state,
                details_json='{"reason_code":"TEST_ONLY"}',
            )
        )
        db.commit()
        return order.id
    finally:
        db.close()


def test_document_order_detail_is_privacy_safe(client, admin_db):
    _seed_document_operation(admin_db)

    response = client.get(
        "/admin/document-orders/DS-ADMINOPS01",
        headers=_headers(),
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["state"] == "FINAL_AVAILABLE"
    assert payload["payment_link_present"] is True
    assert payload["payment_id_present"] is True
    assert payload["events"][0]["event_type"] == "DOCUMENT_TEST_EVENT"
    serialized = response.get_data(as_text=True)
    assert "never expose" not in serialized
    assert "919911112222" not in serialized
    assert "Private Document Customer" not in serialized
    assert "plink_admin_document_1" not in serialized
    assert "pay_admin_document_1" not in serialized


def test_admin_can_trigger_audited_document_reconciliation(
    monkeypatch,
    client,
    admin_db,
):
    order_id = _seed_document_operation(admin_db, state="NEEDS_ATTENTION")
    result = DocumentOperationResult(
        True,
        "recovered",
        "DOCUMENT_FINAL_RECOVERED",
        "DS-ADMINOPS01",
        42,
    )
    monkeypatch.setattr(admin, "reconcile_document_order", lambda *_a, **_k: result)

    response = client.post(
        "/admin/document-orders/DS-ADMINOPS01/reconcile",
        headers=_headers(),
    )

    assert response.status_code == 200
    assert response.get_json()["outcome"] == "recovered"
    db = admin_db()
    try:
        audit = (
            db.query(AdminAuditEvent)
            .filter(AdminAuditEvent.action == "document_order.reconcile")
            .one()
        )
        assert audit.target_id == "DS-ADMINOPS01"
        assert audit.operator_id == "ops.user@example.com"
        assert db.get(DocumentOrder, order_id) is not None
    finally:
        db.close()


def test_admin_refund_review_and_redelivery_are_audited(
    client,
    admin_db,
):
    order_id = _seed_document_operation(admin_db)

    refund = client.post(
        "/admin/document-orders/DS-ADMINOPS01/refund-review",
        headers=_headers(),
        json={"reason": "Manual full refund approved after customer request."},
    )
    assert refund.status_code == 200

    db = admin_db()
    try:
        order = db.get(DocumentOrder, order_id)
        assert order.state == "REFUND_REVIEW"
        # Restore entitlement to exercise the separate redelivery operation.
        order.state = "FINAL_AVAILABLE"
        db.commit()
    finally:
        db.close()

    redelivery = client.post(
        "/admin/document-orders/DS-ADMINOPS01/redeliver",
        headers=_headers(),
        json={
            "reason": "Customer requested a fresh pair of download links.",
            "idempotency_key": "support-ticket-1234",
        },
    )
    assert redelivery.status_code == 202
    replay = client.post(
        "/admin/document-orders/DS-ADMINOPS01/redeliver",
        headers=_headers(),
        json={
            "reason": "Customer repeated the same support request.",
            "idempotency_key": "support-ticket-1234",
        },
    )
    assert replay.status_code == 202
    assert (
        replay.get_json()["delivery_job_id"]
        == redelivery.get_json()["delivery_job_id"]
    )

    db = admin_db()
    try:
        assert (
            db.query(OutboxJob)
            .filter(OutboxJob.kind == "document_final_delivery")
            .count()
            == 1
        )
        actions = {
            row[0]
            for row in db.query(AdminAuditEvent.action)
            .filter(
                AdminAuditEvent.action.in_(
                    (
                        "document_order.refund_review",
                        "document_order.redeliver",
                    )
                )
            )
            .all()
        }
        assert actions == {
            "document_order.refund_review",
            "document_order.redeliver",
        }
    finally:
        db.close()
