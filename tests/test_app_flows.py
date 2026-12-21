from __future__ import annotations

import hashlib
import hmac
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from models import (
    Booking,
    BookingFulfillment,
    BookingStatus,
    CaseBrief,
    Feedback,
    DocumentAnswerRevision,
    DocumentAuditEvent,
    DocumentCapacityReservation,
    DocumentOrder,
    InboundMessageEvent,
    OutboxJob,
    SupportRequest,
    User,
    UserConsent,
)
from services import outbox_service


WHATSAPP_SECRET = "test-whatsapp-secret"


@pytest.mark.parametrize("go_home", [False, True])
@pytest.mark.parametrize("choice", ["menu", "legacy", "book_now", "text"])
def test_payment_help_does_not_capture_booking_navigation(
    monkeypatch, app_module, client, isolated_app_db, transport_spies,
    go_home, choice,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    assert _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.enter-payment-help", interactive_id="payment_help",
    )).status_code == 200
    if go_home:
        assert _signed_whatsapp_post(client, _whatsapp_payload(
            message_id="wamid.leave-support-home", text="hi",
        )).status_code == 200
        with isolated_app_db() as db:
            assert db.get(User, user_id).flow_state == app_module.NORMAL
    booking_input = (
        {"text": "book consultation"} if choice == "text" else
        {"interactive_id": {
            "menu": app_module.HOME_BUTTON_IDS["book"],
            "legacy": app_module.BTN_BOOK_CONSULT,
            "book_now": "book_now",
        }[choice]}
    )
    assert _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.leave-support-book", **booking_input,
    )).status_code == 200
    with isolated_app_db() as db:
        assert db.get(User, user_id).flow_state == app_module.REVIEW_SERVICE
        assert db.query(SupportRequest).count() == 0
        assert db.query(Booking).count() == 0


@pytest.mark.parametrize("language,home", [
    ("en", "home"), ("hi", "mukhya menu"), ("mr", "मुख्य मेनू"),
])
def test_support_home_resets_state_without_creating_ticket(
    monkeypatch, app_module, client, isolated_app_db, transport_spies,
    language, home,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db, flow_state=app_module.ASK_SUPPORT_MESSAGE,
        language=language,
    )
    assert _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.support-home", text=home,
    )).status_code == 200
    with isolated_app_db() as db:
        assert db.get(User, user_id).flow_state == app_module.NORMAL
        assert db.query(SupportRequest).count() == 0
    transport_spies["home"].assert_called_once()


@pytest.mark.parametrize("cancel", [False, True])
def test_support_description_and_cancel_still_work(
    monkeypatch, app_module, client, isolated_app_db, transport_spies, cancel,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.ASK_SUPPORT_MESSAGE)
    message = (
        {"interactive_id": app_module.BTN_SUPPORT_CANCEL} if cancel else
        {"text": "My payment is pending; please help me book consultation"}
    )
    assert _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.support-submit-or-cancel", **message,
    )).status_code == 200
    with isolated_app_db() as db:
        assert db.get(User, user_id).flow_state == app_module.NORMAL
        assert db.query(SupportRequest).count() == (0 if cancel else 1)
        if not cancel:
            assert db.query(SupportRequest).one().message == message["text"]


@pytest.mark.parametrize("paid", [False, True])
@pytest.mark.parametrize("typed", [False, True])
def test_leaving_support_preserves_existing_booking_guards(
    monkeypatch, app_module, client, isolated_app_db, transport_spies, paid, typed,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db, flow_state=app_module.ASK_SUPPORT_MESSAGE,
        last_payment_link="https://example.test/existing-payment",
    )
    with isolated_app_db() as db:
        user = db.get(User, user_id)
        db.add(Booking(
            whatsapp_id=user.whatsapp_id, phone=user.whatsapp_id, name=user.name,
            state_name="Maharashtra", district_name="Pune", category="Civil",
            subcategory="Other", date=date(2099, 8, 3), slot_code="10_11",
            slot_readable="10 AM", amount=499,
            status=BookingStatus.PAID if paid else BookingStatus.PENDING,
        ))
        db.commit()
    message = (
        {"text": "book consultation"} if typed else
        {"interactive_id": app_module.HOME_BUTTON_IDS["book"]}
    )
    assert _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.support-existing-booking", **message,
    )).status_code == 200
    with isolated_app_db() as db:
        assert db.get(User, user_id).flow_state == (
            app_module.PAYMENT_CONFIRMED if paid else app_module.WAITING_PAYMENT
        )
        assert db.query(Booking).count() == 1
        assert db.query(SupportRequest).count() == 0
        assert db.get(User, user_id).last_payment_link == "https://example.test/existing-payment"


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
def test_pending_payment_link_precedes_status_and_help(
    app_module, transport_spies, language,
):
    delivery = MagicMock()
    delivery.attach_mock(transport_spies["text"], "text")
    delivery.attach_mock(transport_spies["buttons"], "buttons")
    user = SimpleNamespace(language=language, last_payment_link="https://example.test/payment")
    app_module.send_pending_payment_options(user, "919911112222", object())
    assert [call[0] for call in delivery.mock_calls] == ["text", "buttons"]
    assert user.last_payment_link in delivery.mock_calls[0].args[1]
    assert [button["id"] for button in delivery.mock_calls[1].args[2]] == [
        app_module.MORE_MENU_IDS["status"], "payment_help",
    ]


def test_missing_payment_link_still_offers_status_and_support(
    app_module, transport_spies,
):
    user = SimpleNamespace(language="en", last_payment_link=None)
    app_module.send_pending_payment_options(user, "919911112222", object())
    transport_spies["text"].assert_not_called()
    assert [button["id"] for button in transport_spies["buttons"].call_args.args[2]] == [
        app_module.MORE_MENU_IDS["status"], "payment_help",
    ]


def test_completed_fulfillment_does_not_request_feedback_before_schedule(
    app_module,
    isolated_app_db,
    transport_spies,
):
    wa_id = "919922223333"
    db = isolated_app_db()
    try:
        user = User(
            whatsapp_id=wa_id,
            case_id="NS-FEEDBACK-FUTURE",
            name="Future Consultation User",
            flow_state="NORMAL",
        )
        booking = Booking(
            whatsapp_id=wa_id,
            name=user.name,
            phone=wa_id,
            state_name="Maharashtra",
            district_name="Pune",
            category="Family",
            subcategory="Other Family Issue",
            date=date(2099, 8, 3),
            slot_code="10_11",
            slot_readable="10:00 AM - 11:00 AM",
            amount=499,
            status=BookingStatus.COMPLETED,
        )
        db.add_all([user, booking])
        db.flush()
        fulfillment = BookingFulfillment(
            booking_id=booking.id,
            status="COMPLETED",
            completed_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        db.add(fulfillment)
        db.commit()

        result = app_module.close_completed_consultation(db, user, wa_id)

        assert result is False
        db.refresh(user)
        db.refresh(fulfillment)
        assert user.flow_state == "NORMAL"
        assert fulfillment.feedback_requested_at is None
        transport_spies["list"].assert_not_called()
    finally:
        db.close()


def _whatsapp_payload(
    *,
    message_id,
    wa_id="919911112222",
    text=None,
    interactive_id=None,
    flow_response=None,
):
    if flow_response is not None:
        message = {
            "from": wa_id,
            "id": message_id,
            "type": "interactive",
            "interactive": {
                "type": "nfm_reply",
                "nfm_reply": {
                    "response_json": json.dumps(flow_response),
                },
            },
        }
    elif interactive_id is not None:
        message = {
            "from": wa_id,
            "id": message_id,
            "type": "interactive",
            "interactive": {
                "type": "list_reply",
                "list_reply": {"id": interactive_id, "title": "Selected"},
            },
        }
    else:
        message = {
            "from": wa_id,
            "id": message_id,
            "type": "text",
            "text": {"body": text or ""},
        }

    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "contacts": [{"wa_id": wa_id}],
                            "messages": [message],
                        },
                    }
                ]
            }
        ],
    }


def _signed_whatsapp_post(client, payload, *, secret=WHATSAPP_SECRET):
    body = json.dumps(payload, separators=(",", ":")).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/webhook",
        data=body,
        content_type="application/json",
        headers={"X-Hub-Signature-256": f"sha256={signature}"},
    )


def test_whatsapp_webhook_rejects_invalid_signature_without_claiming_message(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    body = json.dumps(
        _whatsapp_payload(message_id="wamid.invalid-signature", text="menu"),
        separators=(",", ":"),
    ).encode()

    response = client.post(
        "/webhook",
        data=body,
        content_type="application/json",
        headers={"X-Hub-Signature-256": "sha256=invalid"},
    )

    assert response.status_code == 403
    db = isolated_app_db()
    try:
        assert db.query(InboundMessageEvent).count() == 0
        assert db.query(User).count() == 0
    finally:
        db.close()


def test_whatsapp_webhook_rejects_messages_without_durable_identity(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    malformed_payloads = [
        _whatsapp_payload(message_id=None, text="menu"),
        _whatsapp_payload(
            message_id="wamid.invalid-sender",
            wa_id="not-a-phone-number",
            text="menu",
        ),
        _whatsapp_payload(message_id="x" * 256, text="menu"),
    ]

    responses = [
        _signed_whatsapp_post(client, payload)
        for payload in malformed_payloads
    ]

    assert all(response.status_code == 400 for response in responses)
    db = isolated_app_db()
    try:
        assert db.query(InboundMessageEvent).count() == 0
        assert db.query(User).count() == 0
    finally:
        db.close()


def _create_user(session_factory, *, flow_state, **overrides):
    values = {
        "whatsapp_id": "919911112222",
        "case_id": "NS-FLOWTEST",
        "language": "en",
        "name": "Flow Test",
        "flow_state": flow_state,
        "welcome_sent": True,
    }
    values.update(overrides)
    db = session_factory()
    try:
        user = User(**values)
        db.add(user)
        db.commit()
        return user.id
    finally:
        db.close()


def _secure_whatsapp_route(monkeypatch, app_module):
    monkeypatch.setattr(
        app_module,
        "WHATSAPP_APP_SECRET",
        WHATSAPP_SECRET,
    )
    monkeypatch.setattr(app_module, "ALLOW_INSECURE_WEBHOOKS", False)
    monkeypatch.setattr(app_module, "ENV", "production")


def test_document_studio_home_uses_four_ordered_list_rows(
    monkeypatch,
    app_module,
):
    user = User(
        whatsapp_id="919911112222",
        case_id="NS-DOC-HOME",
        language="en",
    )
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    list_picker = MagicMock(return_value={"ok": True})
    monkeypatch.setattr(app_module, "send_list_picker", list_picker)

    app_module.send_home(user.whatsapp_id, user)

    list_picker.assert_called_once()
    rows = list_picker.call_args.kwargs["rows"]
    assert [row["id"] for row in rows] == [
        "home_ai",
        "home_book",
        "home_documents",
        "home_more",
    ]
    assert rows[2]["title"] == "Draft Studio"


def test_document_studio_beta_disclaimer_precedes_document_actions(
    monkeypatch,
    app_module,
    transport_spies,
):
    from services import document_customer_release

    monkeypatch.setattr(
        document_customer_release,
        "DOCUMENT_STUDIO_CUSTOMER_MODE",
        "beta",
    )
    user = User(
        whatsapp_id="919911112222",
        case_id="NS-DOC-BETA-HOME",
        language="en",
    )

    app_module.send_document_studio_home(user.whatsapp_id, user)

    body = transport_spies["list"].call_args.kwargs["body"].lower()
    assert "beta" in body
    assert "no payment" in body
    assert "no final document" in body
    assert "book consultation" in body


def test_document_studio_beta_help_never_describes_live_payment_or_delivery(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    from services import document_customer_release

    _secure_whatsapp_route(monkeypatch, app_module)
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    monkeypatch.setattr(
        document_customer_release,
        "DOCUMENT_STUDIO_CUSTOMER_MODE",
        "beta",
    )
    _create_user(isolated_app_db, flow_state=app_module.NORMAL)

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.doc.beta-help",
            interactive_id="doc_help",
        ),
    )

    assert response.status_code == 200
    message = transport_spies["text"].call_args.args[1].lower()
    assert "beta" in message
    assert "no payment" in message
    assert "no final document" in message
    assert "book consultation" in message
    assert "payment link" not in message
    assert "final pdf" not in message


def test_document_studio_whatsapp_flow_starts_for_every_open_user(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    from services import document_catalogue

    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.NORMAL,
    )
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_ENABLED", True)
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_PRICE_INR", 299)
    monkeypatch.setattr(
        document_catalogue,
        "DOCUMENT_STUDIO_PRODUCT_ALLOWLIST",
        frozenset(
            {"mh_residential_leave_licence_11m_self_service"}
        ),
    )
    monkeypatch.setattr(app_module, "is_user_rate_limited", lambda _wa: False)
    monkeypatch.setattr(app_module, "is_global_rate_limited", lambda: False)

    selections = (
        ("home_documents", None),
        ("doc_create", None),
        (None, "1"),
        ("doc_start::mh_residential_leave_licence_11m_self_service", None),
    )
    for index, (selection, text) in enumerate(selections, start=1):
        response = _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id=f"wamid.doc.selection.{index}",
                interactive_id=selection,
                text=text,
            ),
        )
        assert response.status_code == 200
        assert response.get_json()["status"] == "ok"

    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        order = db.query(DocumentOrder).one()
        assert user.flow_state == app_module.DOCUMENT_STUDIO_QUESTION
        assert order.state == "ELIGIBILITY"
        assert order.product_code == (
            "mh_residential_leave_licence_11m_self_service"
        )
        assert order.output_classification == "SELF_SERVICE_DRAFT"
        assert order.uat_only is False
        assert db.query(DocumentAnswerRevision).count() == 0
        assert db.query(DocumentAuditEvent).count() == 1
        assert db.query(DocumentCapacityReservation).count() == 1
        assert db.query(Booking).count() == 0
    finally:
        db.close()


@pytest.mark.parametrize(
    ("environment", "staging_switch", "flow_mode", "uat_only"),
    (
        ("staging", True, "draft", True),
        ("production", False, "published", False),
    ),
)
def test_cheque_notice_beta_starts_the_secure_fact_flow(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
    environment,
    staging_switch,
    flow_mode,
    uat_only,
):
    from services import cheque_notice_intake_service
    from services import document_catalogue
    from services import document_customer_release
    from services.document_release_service import (
        record_approval,
        release_manifest,
    )

    _secure_whatsapp_route(monkeypatch, app_module)
    monkeypatch.setattr(app_module, "ENV", environment)
    monkeypatch.setattr(
        app_module,
        "CHEQUE_NOTICE_STAGING_UAT_ENABLED",
        staging_switch,
    )
    monkeypatch.setattr(
        app_module,
        "WHATSAPP_CHEQUE_NOTICE_FLOW_ID",
        "123456789012345",
    )
    monkeypatch.setattr(
        app_module,
        "WHATSAPP_CHEQUE_NOTICE_FLOW_MODE",
        flow_mode,
    )
    monkeypatch.setattr(
        cheque_notice_intake_service,
        "SECRET_KEY",
        "s" * 64,
    )
    monkeypatch.setattr(
        cheque_notice_intake_service,
        "ENV",
        environment,
    )
    monkeypatch.setattr(
        cheque_notice_intake_service,
        "CHEQUE_NOTICE_STAGING_UAT_ENABLED",
        staging_switch,
    )
    monkeypatch.setattr(
        document_customer_release,
        "DOCUMENT_STUDIO_CUSTOMER_MODE",
        "beta",
    )
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_ENABLED", True)
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_PRICE_INR", 299)
    monkeypatch.setattr(
        document_catalogue,
        "DOCUMENT_STUDIO_PRODUCT_ALLOWLIST",
        frozenset(
            {
                document_catalogue.PRODUCT_CODE,
                document_catalogue.CHEQUE_NOTICE_PRODUCT_CODE,
            }
        ),
    )
    user_id = _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    db = isolated_app_db()
    try:
        manifest = release_manifest(document_catalogue.CHEQUE_NOTICE_PRODUCT_CODE)
        now = datetime.now(timezone.utc)
        record_approval(
            db,
            {
                "reviewer_name": "Synthetic Verified Advocate",
                "reviewer_enrolment_ref": "SYNTHETIC-REVIEW-REF",
                "authority_statement": "Approved exact synthetic package",
                "authenticated_method": "NAMED_MFA_AND_SIGNED_RECORD",
                "authenticated_at": (now - timedelta(minutes=1)).isoformat(),
                "next_review_at": (now + timedelta(days=30)).isoformat(),
                "decision": "APPROVED",
                "template_aggregate_hash": manifest[
                    "template_aggregate_hash"
                ],
                "golden_artifact_hashes": manifest[
                    "golden_artifact_hashes"
                ],
            },
            recorded_by="phase-e-test-operator",
            product_code=document_catalogue.CHEQUE_NOTICE_PRODUCT_CODE,
        )
        db.commit()
    finally:
        db.close()

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.cheque-notice.start",
            interactive_id=(
                "doc_start::" + document_catalogue.CHEQUE_NOTICE_PRODUCT_CODE
            ),
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "cheque_notice_flow_sent"
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        order = db.query(DocumentOrder).one()
        assert user.flow_state == app_module.DOCUMENT_NOTICE_FLOW_PENDING
        assert order.product_code == document_catalogue.CHEQUE_NOTICE_PRODUCT_CODE
        assert order.output_classification == "ADVOCATE_ISSUED_NOTICE"
        assert order.state == "INTAKE"
        assert order.uat_only is uat_only
        assert order.release_status == "BETA"
        assert order.price_minor is None
        assert order.payment_processed is False
        assert db.query(DocumentCapacityReservation).count() == 0
    finally:
        db.close()
    flow_call = transport_spies["flow"].call_args
    assert flow_call.args == ("919911112222",)
    assert flow_call.kwargs["flow_id"] == "123456789012345"
    assert flow_call.kwargs["flow_action"] == "data_exchange"
    assert "screen" not in flow_call.kwargs
    assert "data" not in flow_call.kwargs
    assert flow_call.kwargs["mode"] == flow_mode


def test_cheque_notice_beta_completion_acknowledges_no_service_or_payment(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    from services import cheque_notice_intake_service
    from services import document_catalogue

    _secure_whatsapp_route(monkeypatch, app_module)
    monkeypatch.setattr(
        cheque_notice_intake_service,
        "SECRET_KEY",
        "s" * 64,
    )
    monkeypatch.setattr(
        cheque_notice_intake_service,
        "ENV",
        "staging",
    )
    monkeypatch.setattr(
        cheque_notice_intake_service,
        "CHEQUE_NOTICE_STAGING_UAT_ENABLED",
        True,
    )
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.DOCUMENT_NOTICE_FLOW_PENDING,
    )
    db = isolated_app_db()
    try:
        product = document_catalogue.resolve_product(
            document_catalogue.CHEQUE_NOTICE_PRODUCT_CODE
        )
        order = DocumentOrder(
            public_ref="DS-PHASEE-WEBHOOK",
            user_id=user_id,
            product_code=product.code,
            template_version=product.template_version,
            state="BETA_COMPLETE",
            current_step="complete",
            draft_answers_json="{}",
            output_classification=product.output_classification,
            uat_only=True,
            schema_hash=product.schema_hash,
            template_hash=product.template_hash,
            currency="INR",
            payment_processed=False,
            release_status="BETA",
        )
        db.add(order)
        db.flush()
        token = cheque_notice_intake_service.issue_notice_flow_token(order)
        order_ref = order.public_ref
        db.commit()
    finally:
        db.close()

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.cheque-notice.complete",
            flow_response={
                "flow_token": token,
                "order_ref": order_ref,
                "status": "BETA_COMPLETE",
            },
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "cheque_notice_intake_saved"
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        order = db.query(DocumentOrder).one()
        assert user.flow_state == app_module.NORMAL
        assert order.state == "BETA_COMPLETE"
        assert order.payment_processed is False
        assert order.razorpay_payment_link_id is None
    finally:
        db.close()
    message = transport_spies["text"].call_args.args[1].lower()
    assert "beta" in message
    assert "no payment" in message
    assert "no final notice" in message
    assert "no legal service" in message
    transport_spies["home"].assert_called_once()


def test_document_studio_capacity_exhaustion_creates_no_draft_or_payment(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    from services import document_capacity_service
    from services import document_catalogue

    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.NORMAL,
    )
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_ENABLED", True)
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_PRICE_INR", 299)
    monkeypatch.setattr(
        document_catalogue,
        "DOCUMENT_STUDIO_PRODUCT_ALLOWLIST",
        frozenset(
            {"mh_residential_leave_licence_11m_self_service"}
        ),
    )
    monkeypatch.setattr(
        document_capacity_service,
        "DOCUMENT_STUDIO_DAILY_CAPACITY",
        0,
    )
    monkeypatch.setattr(app_module, "is_user_rate_limited", lambda _wa: False)
    monkeypatch.setattr(app_module, "is_global_rate_limited", lambda: False)

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.doc.capacity.exhausted",
            interactive_id=(
                "doc_start::"
                "mh_residential_leave_licence_11m_self_service"
            ),
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == (
        "document_studio_capacity_reached"
    )
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == app_module.NORMAL
        assert db.query(DocumentOrder).count() == 0
        assert db.query(DocumentCapacityReservation).count() == 0
    finally:
        db.close()


def test_document_draft_save_and_exit_preserves_progress(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    from services import document_catalogue
    from services.document_studio_rc9_service import create_or_resume_order

    _secure_whatsapp_route(monkeypatch, app_module)
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_ENABLED", True)
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_PRICE_INR", 299)
    monkeypatch.setattr(
        document_catalogue,
        "DOCUMENT_STUDIO_PRODUCT_ALLOWLIST",
        frozenset({document_catalogue.PRODUCT_CODE}),
    )
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.DOCUMENT_STUDIO_QUESTION,
    )
    db = isolated_app_db()
    try:
        order = create_or_resume_order(db, user_id)
        order_ref = order.public_ref
        current_step = order.current_step
        db.commit()
    finally:
        db.close()

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.doc.save-exit",
            interactive_id="doc_save_exit",
        ),
    )

    assert response.status_code == 200
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        order = db.query(DocumentOrder).filter_by(public_ref=order_ref).one()
        assert user.flow_state == app_module.NORMAL
        assert order.state == "ELIGIBILITY"
        assert order.current_step == current_step
    finally:
        db.close()
    assert "saved" in transport_spies["text"].call_args.args[1].lower()
    transport_spies["home"].assert_called_once()


def test_document_review_edit_opens_section_picker_without_erasing_answers(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    from services import document_catalogue
    from services.document_studio_rc9_service import create_or_resume_order

    _secure_whatsapp_route(monkeypatch, app_module)
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_ENABLED", True)
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_PRICE_INR", 299)
    monkeypatch.setattr(
        document_catalogue,
        "DOCUMENT_STUDIO_PRODUCT_ALLOWLIST",
        frozenset({document_catalogue.PRODUCT_CODE}),
    )
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.DOCUMENT_STUDIO_REVIEW,
    )
    db = isolated_app_db()
    try:
        order = create_or_resume_order(db, user_id)
        order.state = "DRAFTING"
        order.current_step = "review"
        order.draft_answers_json = json.dumps(
            {"licensor_full_name": "Asha Patil"}
        )
        db.commit()
    finally:
        db.close()

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.doc.edit-sections",
            interactive_id="doc_edit",
        ),
    )

    assert response.status_code == 200
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        order = db.query(DocumentOrder).one()
        assert user.flow_state == app_module.DOCUMENT_STUDIO_EDIT_SECTION
        assert json.loads(order.draft_answers_json) == {
            "licensor_full_name": "Asha Patil"
        }
    finally:
        db.close()
    rows = transport_spies["list"].call_args.kwargs["rows"]
    assert len(rows) == 5
    assert rows[1]["id"] == "doc_edit_section::parties"

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.doc.edit-parties",
            interactive_id="doc_edit_section::parties",
        ),
    )

    assert response.status_code == 200
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        order = db.query(DocumentOrder).one()
        assert user.flow_state == app_module.DOCUMENT_STUDIO_QUESTION
        assert json.loads(order.draft_answers_json) == {}
        assert order.current_step == "licensor_full_name"
    finally:
        db.close()
    question_body = transport_spies["buttons"].call_args.args[1]
    assert "Section 2 of 5" in question_body


def test_document_beta_confirmation_stops_before_preview_and_payment(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    from services import document_catalogue
    from services.document_studio_rc9_service import create_or_resume_order

    _secure_whatsapp_route(monkeypatch, app_module)
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_ENABLED", True)
    monkeypatch.setattr(document_catalogue, "DOCUMENT_STUDIO_PRICE_INR", 299)
    monkeypatch.setattr(
        document_catalogue,
        "DOCUMENT_STUDIO_PRODUCT_ALLOWLIST",
        frozenset({document_catalogue.PRODUCT_CODE}),
    )
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.DOCUMENT_STUDIO_REVIEW,
    )
    db = isolated_app_db()
    try:
        order = create_or_resume_order(db, user_id)
        product = document_catalogue.resolve_product()
        order.state = "DRAFTING"
        order.current_step = "review"
        order.draft_answers_json = json.dumps(product.golden_answers())
        order.release_status = "BETA"
        order.price_minor = None
        order_ref = order.public_ref
        db.commit()
    finally:
        db.close()

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.doc.beta-confirm",
            interactive_id="doc_confirm",
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "document_studio_beta_completed"
    db = isolated_app_db()
    try:
        order = db.query(DocumentOrder).filter_by(public_ref=order_ref).one()
        assert order.state == "CONFIRMED"
        assert order.release_status == "BETA"
        assert order.price_minor is None
        assert order.payment_processed is False
        assert order.razorpay_payment_link_id is None
        assert order.preview_manifest_hash is None
    finally:
        db.close()
    messages = [
        call.args[1].lower()
        for call in transport_spies["text"].call_args_list
    ]
    assert any("beta" in message for message in messages)
    assert any("no payment" in message for message in messages)
    assert any("no final document" in message for message in messages)


def test_document_question_uses_list_for_three_choices_and_keeps_save_exit(
    app_module,
    transport_spies,
):
    user = User(
        whatsapp_id="919911112222",
        case_id="NS-DOC-THREE-CHOICES",
        language="en",
    )
    order = DocumentOrder(
        public_ref="DS-THREE-CHOICES",
        state="DRAFTING",
        current_step="fee_payment_mode",
        draft_answers_json="{}",
    )

    app_module.send_document_question(user.whatsapp_id, user, order)

    transport_spies["buttons"].assert_not_called()
    rows = transport_spies["list"].call_args.kwargs["rows"]
    assert len(rows) == 4
    assert rows[-1]["id"] == "doc_save_exit"
    assert "Section 4 of 5" in transport_spies["list"].call_args.kwargs[
        "body"
    ]


def test_pre_capacity_draft_confirmation_fails_closed_when_day_is_full(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    from services import document_capacity_service

    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.DOCUMENT_STUDIO_REVIEW,
    )
    db = isolated_app_db()
    try:
        db.add(
            DocumentOrder(
                public_ref="DS-PRE-CAPACITY",
                user_id=user_id,
                product_code=(
                    "mh_residential_leave_licence_11m_self_service"
                ),
                template_version="mh-ll-11m-self-service-2026-08-v1",
                state="DRAFTING",
                current_step="review",
                draft_answers_json="{}",
                output_classification="SELF_SERVICE_DRAFT",
                uat_only=False,
                release_status="CANDIDATE",
            )
        )
        db.commit()
    finally:
        db.close()
    monkeypatch.setattr(
        app_module,
        "document_studio_available",
        lambda _user=None: True,
    )
    monkeypatch.setattr(
        document_capacity_service,
        "DOCUMENT_STUDIO_DAILY_CAPACITY",
        0,
    )
    monkeypatch.setattr(app_module, "is_user_rate_limited", lambda _wa: False)
    monkeypatch.setattr(app_module, "is_global_rate_limited", lambda: False)

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.doc.capacity.legacy-confirm",
            interactive_id="doc_confirm",
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == (
        "document_studio_capacity_reached"
    )
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        order = db.query(DocumentOrder).one()
        assert user.flow_state == app_module.NORMAL
        assert order.state == "DRAFTING"
        assert order.current_step == "review"
        assert db.query(DocumentCapacityReservation).count() == 0
        assert db.query(DocumentAnswerRevision).count() == 0
    finally:
        db.close()


def _website_advocate_intake(*, summary="My employer has not paid my salary."):
    return "\n".join(
        [
            "Hi NyaySetu, I want to request consultation coordination with an "
            "independent advocate.",
            "",
            "Category: Employment and workplace",
            "Preferred language: English",
            "Known timing: No known immediate deadline",
            f"Question summary: {summary}",
            "",
            "I understand this is NyaySetu intake, not emergency assistance "
            "or a confirmed advocate-client relationship. Please share "
            "availability, scope, professional details and price before any "
            "booking.",
        ]
    )


def test_website_advocate_intake_is_recorded_and_acknowledged(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
    deferred_threads,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.NORMAL,
        language="hi",
    )
    monkeypatch.setattr(
        app_module,
        "EMAIL_NOTIFICATIONS_ENABLED",
        True,
        raising=False,
    )
    monkeypatch.setattr(
        app_module,
        "SUPPORT_NOTIFICATION_EMAILS",
        ("support@example.com",),
    )

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.website-advocate-intake",
            text=_website_advocate_intake(),
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "advocate_intake_recorded"
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        support_request = db.query(SupportRequest).one()
        job = db.query(OutboxJob).one()
        assert user.language == "en"
        assert user.flow_state == app_module.NORMAL
        assert support_request.request_type == "ADVOCATE_INTAKE"
        assert support_request.subject == (
            "Advocate intake: Employment and workplace"
        )
        assert "Question summary: My employer" in support_request.message
        assert json.loads(job.payload_json) == {
            "support_request_id": support_request.id
        }
        assert deferred_threads == [job.id]
    finally:
        db.close()

    acknowledgement = transport_spies["text"].call_args.args[1]
    assert "NSH-000001" in acknowledgement
    assert "not a confirmed booking" in acknowledgement
    transport_spies["home"].assert_called_once()


def test_email_disabled_records_advocate_intake_without_email_job(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
    deferred_threads,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    monkeypatch.setattr(
        app_module,
        "EMAIL_NOTIFICATIONS_ENABLED",
        False,
        raising=False,
    )
    monkeypatch.setattr(
        app_module,
        "SUPPORT_NOTIFICATION_EMAILS",
        ("support@example.com",),
    )

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.email-disabled-advocate-intake",
            text=_website_advocate_intake(),
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "advocate_intake_recorded"
    db = isolated_app_db()
    try:
        assert db.query(SupportRequest).count() == 1
        assert db.query(OutboxJob).count() == 0
    finally:
        db.close()
    assert deferred_threads == []


def test_website_advocate_intake_duplicate_is_not_recorded_twice(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    monkeypatch.setattr(app_module, "SUPPORT_NOTIFICATION_EMAILS", ())
    message = _website_advocate_intake()

    first = _signed_whatsapp_post(
        client,
        _whatsapp_payload(message_id="wamid.intake-first", text=message),
    )
    second = _signed_whatsapp_post(
        client,
        _whatsapp_payload(message_id="wamid.intake-second", text=message),
    )

    assert first.get_json()["status"] == "advocate_intake_recorded"
    assert second.get_json()["status"] == "advocate_intake_already_recorded"
    db = isolated_app_db()
    try:
        assert db.query(SupportRequest).count() == 1
    finally:
        db.close()
    assert transport_spies["text"].call_count == 2


def test_lookalike_advocate_message_is_not_saved_as_intake(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    malformed = _website_advocate_intake().replace(
        "Category: Employment and workplace",
        "Category: Unapproved category",
    )

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.invalid-advocate-intake",
            text=malformed,
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "advocate_intake_invalid"
    db = isolated_app_db()
    try:
        assert db.query(SupportRequest).count() == 0
    finally:
        db.close()
    transport_spies["text"].assert_called_once()
    assert "could not submit" in transport_spies["text"].call_args.args[1]
    transport_spies["home"].assert_called_once()


def test_primary_choice_accepts_typed_booking_and_legal_question(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.ASK_AI_OR_BOOK,
    )

    booking_response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.typed-booking-choice",
            text="book consultation",
        ),
    )

    assert booking_response.status_code == 200
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == app_module.REVIEW_SERVICE
    finally:
        db.close()

    db = isolated_app_db()
    try:
        db.get(User, user_id).flow_state = app_module.ASK_AI_OR_BOOK
        db.commit()
    finally:
        db.close()

    question_response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.typed-question-choice",
            text="My employer has not paid my salary",
        ),
    )

    assert question_response.status_code == 200
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == app_module.NORMAL
    finally:
        db.close()
    assert transport_spies["buttons"].call_args.args[1] == app_module.t(
        SimpleNamespace(language="en"), "ai_paused_notice"
    )


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
@pytest.mark.parametrize("choice", ["home_ai", "opt_ai", "legacy"])
def test_ai_selection_always_shows_localized_notice(
    monkeypatch, app_module, client, isolated_app_db, transport_spies,
    language, choice,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.NORMAL,
                           language=language, ai_enabled=True)
    button = app_module.BTN_ASK_AI if choice == "legacy" else choice
    for index in range(2):
        response = _signed_whatsapp_post(client, _whatsapp_payload(
            message_id=f"wamid.ai-paused-{index}", interactive_id=button,
        ))
        assert response.status_code == 200
    assert transport_spies["buttons"].call_count == 2
    _, notice, buttons = transport_spies["buttons"].call_args.args
    assert notice == app_module.t(SimpleNamespace(language=language), "ai_paused_notice")
    assert [item["id"] for item in buttons] == ["home_book", "ai_notice_home"]
    assert all(len(item["title"]) <= 20 for item in buttons)
    with isolated_app_db() as db:
        assert db.get(User, user_id).ai_enabled is False


@pytest.mark.parametrize("state", ["NORMAL", "ASK_AI_CONSENT"])
def test_existing_ai_state_does_not_generate_answers(
    monkeypatch, app_module, client, isolated_app_db, transport_spies, state,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=getattr(app_module, state),
                           ai_enabled=True)
    message = ({"interactive_id": app_module.BTN_AI_CONSENT}
               if state == "ASK_AI_CONSENT" else {"text": "My legal question"})
    response = _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.existing-ai-state", **message,
    ))
    assert response.status_code == 200
    assert transport_spies["buttons"].call_args.args[1] == app_module.t(
        SimpleNamespace(language="en"), "ai_paused_notice"
    )
    with isolated_app_db() as db:
        user = db.get(User, user_id)
        assert user.ai_enabled is False
        assert user.flow_state == app_module.NORMAL
        assert db.query(UserConsent).filter_by(purpose="AI_PROCESSING").count() == 0


def test_ai_selection_leaves_support_without_creating_ticket(
    monkeypatch, app_module, client, isolated_app_db, transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.ASK_SUPPORT_MESSAGE)
    response = _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.support-ai-choice", interactive_id="home_ai",
    ))
    assert response.status_code == 200
    assert transport_spies["buttons"].call_args.args[1] == app_module.t(
        SimpleNamespace(language="en"), "ai_paused_notice"
    )
    with isolated_app_db() as db:
        assert db.get(User, user_id).flow_state == app_module.NORMAL
        assert db.query(SupportRequest).count() == 0


def test_ai_notice_booking_and_home_buttons(
    monkeypatch, app_module, client, isolated_app_db, transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    for index, choice in enumerate(("home_ai", "ai_notice_home", "home_ai", "home_book")):
        assert _signed_whatsapp_post(client, _whatsapp_payload(
            message_id=f"wamid.notice-navigation-{index}", interactive_id=choice,
        )).status_code == 200
    transport_spies["home"].assert_called_once()
    with isolated_app_db() as db:
        assert db.get(User, user_id).flow_state == app_module.REVIEW_SERVICE
        assert db.query(Booking).count() == 0


def test_paid_session_ai_paused_without_changing_booking(
    monkeypatch, app_module, client, isolated_app_db, transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.PAYMENT_CONFIRMED,
                           ai_enabled=True)
    with isolated_app_db() as db:
        user = db.get(User, user_id)
        db.add(Booking(whatsapp_id=user.whatsapp_id, phone=user.whatsapp_id,
            name=user.name, state_name="Maharashtra", district_name="Pune",
            category="property", subcategory="other", date=date(2099, 8, 3),
            slot_code="10_11", slot_readable="10 AM", amount=499,
            status=BookingStatus.PAID))
        db.commit()
    response = _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.paid-ai-paused", text="My legal question",
    ))
    assert response.status_code == 200
    assert transport_spies["buttons"].call_args.args[1] == app_module.t(
        SimpleNamespace(language="en"), "ai_paused_notice"
    )
    with isolated_app_db() as db:
        assert db.get(User, user_id).flow_state == app_module.PAYMENT_CONFIRMED
        assert db.get(User, user_id).ai_enabled is False
        assert db.query(Booking).one().status == BookingStatus.PAID
    receipt = MagicMock()
    monkeypatch.setattr(app_module, "send_payment_receipt_again", receipt)
    response = _signed_whatsapp_post(client, _whatsapp_payload(
        message_id="wamid.paid-receipt-after-notice", text="receipt",
    ))
    assert response.status_code == 200
    receipt.assert_called_once()


def test_unknown_normal_message_returns_visible_recovery_menu(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(
        isolated_app_db,
        flow_state=app_module.NORMAL,
        ai_enabled=False,
    )

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.visible-fallback",
            text="something unexpected",
        ),
    )

    assert response.status_code == 200
    assert response.get_json()["status"] == "recovery_menu_sent"
    transport_spies["text"].assert_called_once()
    assert "progress is safe" in transport_spies["text"].call_args.args[1]
    transport_spies["home"].assert_called_once()


def test_all_booking_subcategory_lists_stay_within_whatsapp_limit(
    app_module,
    isolated_app_db,
    transport_spies,
):
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.ASK_SUBCATEGORY,
    )
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        for category in app_module.CATEGORY_SUBCATEGORIES:
            transport_spies["list"].reset_mock()
            app_module.send_subcategory_list(db, user.whatsapp_id, user, category)
            rows = transport_spies["list"].call_args.kwargs["rows"]
            assert 1 <= len(rows) <= 10
            assert any("Not Sure" in row["title"] for row in rows)
    finally:
        db.close()


def test_short_case_brief_moves_to_dates_without_early_consent(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.ASK_SUBCATEGORY,
        category="Family",
        subcategory=None,
    )
    messages = [
        {"interactive_id": "subcat::Family::Divorce"},
        {
            "text": (
                "My spouse and I have separated and I need to understand "
                "the appropriate legal process."
            )
        },
    ]

    for index, message in enumerate(messages, start=1):
        response = _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id=f"wamid.case-brief-{index}",
                **message,
            ),
        )
        assert response.status_code == 200

    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        brief = db.query(CaseBrief).one()
        assert user.flow_state == app_module.ASK_DATE
        assert brief.status == "DRAFT"
        assert brief.consented_at is None
        assert brief.urgency is None
        assert brief.legal_stage is None
        assert brief.important_dates is None
        assert brief.desired_outcome is None
        assert json.loads(brief.documents_json) == []
        assert brief.opposing_party is None
        assert db.query(UserConsent).filter_by(purpose="ADVOCATE_CASE_BRIEF_SHARING").count() == 0
    finally:
        db.close()
    assert transport_spies["list"].call_count >= 1


def test_description_can_include_deadline_without_urgency_question(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.ASK_SUBCATEGORY,
        category="Civil",
    )
    messages = [
        {"interactive_id": "subcat::Civil::Property Dispute"},
        {
            "text": (
                "I received a notice and need advice before the stated "
                "response deadline."
            )
        },
    ]

    for index, message in enumerate(messages, start=1):
        response = _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id=f"wamid.deadline-brief-{index}",
                **message,
            ),
        )
        assert response.status_code == 200

    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        brief = db.query(CaseBrief).one()
        assert user.flow_state == app_module.ASK_DATE
        assert "response deadline" in brief.issue_summary
        assert brief.urgency is None
        assert brief.important_dates is None
    finally:
        db.close()


@pytest.mark.parametrize("summary,expected_state", [
    ("Property dispute", "ASK_DATE"),
    ("x" * 700, "ASK_DATE"),
    ("x" * 701, "ASK_BRIEF_SUMMARY"),
    ("   ", "ASK_BRIEF_SUMMARY"),
])
def test_booking_description_boundaries(monkeypatch, app_module, client, isolated_app_db, transport_spies, summary, expected_state):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.ASK_BRIEF_SUMMARY)
    db = isolated_app_db()
    db.add(CaseBrief(user_id=user_id, status="DRAFT"))
    db.commit()
    db.close()
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.brief-boundary", text=summary))
    assert response.status_code == 200
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == expected_state
        assert db.query(UserConsent).filter_by(purpose="ADVOCATE_CASE_BRIEF_SHARING").count() == 0
    finally:
        db.close()


def test_final_accept_records_brief_sharing_consent(monkeypatch, app_module, client, isolated_app_db, transport_spies):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.REVIEW_BOOKING, state_name="Maharashtra", district_name="Pune", category="Civil", subcategory="Other", temp_date="2099-08-03", temp_slot="10_11")
    db = isolated_app_db()
    db.add(CaseBrief(user_id=user_id, status="DRAFT", issue_summary="Property dispute"))
    db.commit()
    db.close()
    monkeypatch.setattr(app_module, "create_booking_temp", lambda **kwargs: (None, "No slot available"))
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.accept-brief", interactive_id=app_module.BTN_REVIEW_PAY))
    assert response.status_code == 200
    db = isolated_app_db()
    try:
        brief = db.query(CaseBrief).one()
        consent = db.query(UserConsent).filter_by(purpose="ADVOCATE_CASE_BRIEF_SHARING").one()
        assert brief.status == "CONFIRMED"
        assert brief.consented_at is not None
        assert consent.granted and consent.policy_version == app_module.CASE_BRIEF_CONSENT_VERSION
    finally:
        db.close()


def test_accepted_review_attaches_confirmed_brief_to_booking(monkeypatch, app_module, client, isolated_app_db, transport_spies):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.REVIEW_BOOKING, state_name="Maharashtra", district_name="Pune", category="Civil", subcategory="Other", temp_date="2099-08-03", temp_slot="10_11")
    db = isolated_app_db()
    db.add(CaseBrief(user_id=user_id, status="DRAFT", issue_summary="Property dispute"))
    db.commit()
    db.close()

    def create_test_booking(**kwargs):
        booking = Booking(whatsapp_id=kwargs["user"].whatsapp_id, name=kwargs["name"], phone=kwargs["user"].whatsapp_id,
                          state_name=kwargs["state"], district_name=kwargs["district"], category=kwargs["category"],
                          subcategory=kwargs["subcategory"], date=date(2099, 8, 3), slot_code=kwargs["slot_code"],
                          slot_readable="10 AM", amount=499, status=BookingStatus.PENDING)
        kwargs["db"].add(booking)
        kwargs["db"].flush()
        return booking, "https://example.test/payment"

    delivery = MagicMock()
    delivery.attach_mock(transport_spies["text"], "text")
    delivery.attach_mock(transport_spies["buttons"], "buttons")
    monkeypatch.setattr(app_module, "create_booking_temp", create_test_booking)
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.accept-booking", interactive_id=app_module.BTN_REVIEW_PAY))
    assert response.status_code == 200
    assert [call[0] for call in delivery.mock_calls] == ["text", "buttons"]
    assert "https://example.test/payment" in delivery.mock_calls[0].args[1]
    db = isolated_app_db()
    try:
        booking = db.query(Booking).one()
        brief = db.query(CaseBrief).one()
        assert brief.status == "CONFIRMED" and brief.booking_id == booking.id
        assert db.get(User, user_id).flow_state == app_module.WAITING_PAYMENT
        assert db.query(UserConsent).filter_by(purpose="ADVOCATE_CASE_BRIEF_SHARING").one().granted
    finally:
        db.close()


@pytest.mark.parametrize("choice,expected_state", [
    ("feedback_skip", "NORMAL"),
    ("BOOK_CONSULT", "REVIEW_SERVICE"),
])
def test_feedback_never_blocks_skip_or_booking(monkeypatch, app_module, client, isolated_app_db, transport_spies, choice, expected_state):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.ASK_FEEDBACK_RATING)
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.feedback-navigation", interactive_id=choice))
    assert response.status_code == 200
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == expected_state
        assert db.query(Feedback).count() == 0
    finally:
        db.close()


def test_feedback_rating_attaches_to_prompted_booking(monkeypatch, app_module, client, isolated_app_db, transport_spies):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.ASK_FEEDBACK_RATING)
    db = isolated_app_db()
    user = db.get(User, user_id)
    bookings = []
    for day in (1, 2):
        booking = Booking(whatsapp_id=user.whatsapp_id, name=user.name, phone=user.whatsapp_id,
                          state_name="Maharashtra", district_name="Pune", category="Civil",
                          subcategory="Other", date=date(2020, 1, day), slot_code="10_11",
                          slot_readable="10 AM", amount=499, status=BookingStatus.COMPLETED)
        db.add(booking)
        db.flush()
        db.add(BookingFulfillment(booking_id=booking.id, status="COMPLETED",
                                  feedback_requested_at=datetime(2020, 1, day)))
        bookings.append(booking.id)
    db.commit()
    db.close()
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.feedback-specific", interactive_id=f"feedback::{bookings[0]}::5"))
    assert response.status_code == 200
    db = isolated_app_db()
    try:
        feedback = db.query(Feedback).one()
        assert json.loads(feedback.context_json)["booking_id"] == bookings[0]
        assert feedback.rating == 5
    finally:
        db.close()


def test_next_message_offers_skippable_feedback_after_admin_completion(monkeypatch, app_module, client, isolated_app_db, transport_spies):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    db = isolated_app_db()
    user = db.get(User, user_id)
    booking = Booking(whatsapp_id=user.whatsapp_id, name=user.name, phone=user.whatsapp_id,
                      state_name="Maharashtra", district_name="Pune", category="Civil",
                      subcategory="Other", date=date(2020, 1, 1), slot_code="10_11",
                      slot_readable="10 AM", amount=499, status=BookingStatus.COMPLETED)
    db.add(booking)
    db.flush()
    booking_id = booking.id
    db.add(BookingFulfillment(booking_id=booking_id, status="COMPLETED", completed_at=datetime(2020, 1, 1)))
    db.commit()
    db.close()
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.feedback-offer", text="Hi"))
    assert response.status_code == 200
    rows = transport_spies["list"].call_args.kwargs["rows"]
    assert any(row["id"] == "feedback_skip" for row in rows)
    assert any(row["id"] == f"feedback::{booking_id}::5" for row in rows)
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.feedback-skip", interactive_id="feedback_skip"))
    assert response.status_code == 200
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == app_module.NORMAL
        assert db.query(BookingFulfillment).one().feedback_requested_at is not None
        assert db.query(Feedback).count() == 0
    finally:
        db.close()


def test_admin_completion_then_customer_message_offers_feedback(monkeypatch, app_module, client, isolated_app_db, transport_spies):
    import admin

    _secure_whatsapp_route(monkeypatch, app_module)
    monkeypatch.setattr(admin, "SessionLocal", isolated_app_db)
    monkeypatch.setattr(admin, "ADMIN_TOKEN", "admin-test-token")
    user_id = _create_user(isolated_app_db, flow_state=app_module.PAYMENT_CONFIRMED)
    db = isolated_app_db()
    user = db.get(User, user_id)
    booking = Booking(whatsapp_id=user.whatsapp_id, name=user.name, phone=user.whatsapp_id,
                      state_name="Maharashtra", district_name="Pune", category="Civil",
                      subcategory="Other", date=date(2020, 1, 1), slot_code="10_11",
                      slot_readable="10 AM", amount=499, status=BookingStatus.PAID)
    db.add(booking)
    db.flush()
    booking_id = booking.id
    db.add(BookingFulfillment(booking_id=booking_id, status="CONFIRMED", assigned_to="Test Advocate"))
    db.commit()
    db.close()
    completed = client.patch(f"/admin/fulfillments/{booking_id}",
                             headers={"Authorization": "Bearer admin-test-token", "X-Operator-ID": "ops@example.test"},
                             json={"status": "COMPLETED", "operator_notes": "Consultation completed."})
    assert completed.status_code == 200
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.admin-completed-feedback", text="Hi"))
    assert response.status_code == 200
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == app_module.ASK_FEEDBACK_RATING
        assert db.query(BookingFulfillment).one().feedback_requested_at is not None
        assert any(row["id"] == f"feedback::{booking_id}::5" for row in transport_spies["list"].call_args.kwargs["rows"])
    finally:
        db.close()


def test_rejected_feedback_delivery_remains_eligible(monkeypatch, app_module, isolated_app_db, transport_spies):
    user_id = _create_user(isolated_app_db, flow_state=app_module.PAYMENT_CONFIRMED)
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        booking = Booking(whatsapp_id=user.whatsapp_id, name=user.name, phone=user.whatsapp_id,
                          state_name="Maharashtra", district_name="Pune", category="Civil", subcategory="Other",
                          date=date(2020, 1, 1), slot_code="10_11", slot_readable="10 AM", amount=499,
                          status=BookingStatus.COMPLETED)
        db.add(booking)
        db.flush()
        fulfillment = BookingFulfillment(booking_id=booking.id, status="COMPLETED")
        db.add(fulfillment)
        db.commit()
        transport_spies["list"].side_effect = app_module.WhatsAppDeliveryError("rejected")
        with pytest.raises(app_module.WhatsAppDeliveryError):
            app_module.close_completed_consultation(db, user, user.whatsapp_id)
        assert fulfillment.feedback_requested_at is None
        assert user.flow_state == app_module.PAYMENT_CONFIRMED
    finally:
        db.close()


def test_feedback_does_not_interrupt_another_active_paid_booking(monkeypatch, app_module, client, isolated_app_db, transport_spies):
    _secure_whatsapp_route(monkeypatch, app_module)
    close_feedback = MagicMock(return_value=False)
    monkeypatch.setattr(app_module, "close_completed_consultation", close_feedback)
    user_id = _create_user(isolated_app_db, flow_state=app_module.PAYMENT_CONFIRMED)
    db = isolated_app_db()
    user = db.get(User, user_id)
    for booked_date, status in [(date(2099, 1, 1), BookingStatus.PAID), (date(2020, 1, 1), BookingStatus.COMPLETED)]:
        db.add(Booking(whatsapp_id=user.whatsapp_id, name=user.name, phone=user.whatsapp_id,
                       state_name="Maharashtra", district_name="Pune", category="Civil", subcategory="Other",
                       date=booked_date, slot_code="10_11", slot_readable="10 AM", amount=499, status=status))
    db.commit()
    db.close()
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.active-paid-protection", text="Hi"))
    assert response.status_code == 200
    close_feedback.assert_not_called()


def test_retryable_feedback_failure_queues_delivery_and_preserves_rating_state(monkeypatch, app_module, client, isolated_app_db, transport_spies):
    _secure_whatsapp_route(monkeypatch, app_module)
    monkeypatch.setattr(app_module, "submit_outbox_job", MagicMock())
    user_id = _create_user(isolated_app_db, flow_state=app_module.PAYMENT_CONFIRMED)
    db = isolated_app_db()
    user = db.get(User, user_id)
    booking = Booking(whatsapp_id=user.whatsapp_id, name=user.name, phone=user.whatsapp_id,
                      state_name="Maharashtra", district_name="Pune", category="Civil", subcategory="Other",
                      date=date(2020, 1, 1), slot_code="10_11", slot_readable="10 AM", amount=499,
                      status=BookingStatus.COMPLETED)
    db.add(booking)
    db.flush()
    db.add(BookingFulfillment(booking_id=booking.id, status="COMPLETED"))
    db.commit()
    db.close()
    transport_spies["list"].side_effect = app_module.WhatsAppDeliveryError(
        "temporary", operation="list", payload={"to": "919911112222", "header": "Feedback", "body": "Rate", "rows": []}, retryable=True)
    response = _signed_whatsapp_post(client, _whatsapp_payload(message_id="wamid.feedback-retry", text="Hi"))
    assert response.status_code == 200
    assert response.get_json()["status"] == "delivery_queued"
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == app_module.ASK_FEEDBACK_RATING
        assert db.query(BookingFulfillment).one().feedback_requested_at is not None
        assert db.query(OutboxJob).count() == 1
    finally:
        db.close()


def test_unasked_safety_is_not_reported_as_none_disclosed(monkeypatch, app_module, transport_spies):
    user = User(id=1, whatsapp_id="919911112222", case_id="TEST-SAFETY", language="en")
    brief = CaseBrief(user_id=1, status="CONFIRMED", issue_summary="Test issue", safety_concerns=None, documents_json="[]")
    app_module.send_case_brief_review(MagicMock(), user, user.whatsapp_id, brief)
    review = transport_spies["text"].call_args.args[1]
    assert "Not asked or assessed" in review


def test_customer_can_edit_issue_and_return_to_review(monkeypatch, app_module, client, isolated_app_db, transport_spies):
    _secure_whatsapp_route(monkeypatch, app_module)
    chosen_date = (datetime.now(timezone.utc) + timedelta(days=1)).date().isoformat()
    user_id = _create_user(isolated_app_db, flow_state=app_module.REVIEW_BOOKING,
                           state_name="Maharashtra", district_name="Pune", category="Civil", subcategory="Other",
                           temp_date=chosen_date, temp_slot="3_4")
    db = isolated_app_db()
    db.add(CaseBrief(user_id=user_id, status="DRAFT", issue_summary="Original issue"))
    db.commit()
    db.close()
    for index, message in enumerate([
        {"interactive_id": app_module.BTN_REVIEW_EDIT},
        {"interactive_id": app_module.BTN_REVIEW_EDIT_ISSUE},
        {"text": "Updated issue"},
    ]):
        response = _signed_whatsapp_post(client, _whatsapp_payload(message_id=f"wamid.edit-issue-{index}", **message))
        assert response.status_code == 200
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        assert user.flow_state == app_module.REVIEW_BOOKING
        assert user.temp_date == chosen_date and user.temp_slot == "3_4"
        assert db.query(CaseBrief).one().issue_summary == "Updated issue"
        assert db.query(UserConsent).filter_by(purpose="ADVOCATE_CASE_BRIEF_SHARING").count() == 0
    finally:
        db.close()


def test_document_review_keeps_long_facts_out_of_interactive_body(
    app_module,
    transport_spies,
):
    user = User(
        whatsapp_id="919911112222",
        case_id="NS-DOC-LONG-REVIEW",
        language="en",
    )
    long_address = "A" * 450
    order = DocumentOrder(
        public_ref="DS-LONG-REVIEW",
        draft_answers_json=json.dumps(
            {
                "licensor_full_name": "Asha Patil",
                "licensee_full_name": "Rohan Joshi",
                "licensor_notice_address": long_address,
                "licensee_notice_address": long_address,
                "premises_address_lines": long_address,
                "premises_pin": "411001",
                "commencement_date": "2026-10-01",
                "monthly_licence_fee_inr": "25000",
                "refundable_deposit_inr": "50000",
            }
        ),
    )

    app_module.send_document_review(user.whatsapp_id, user, order)

    assert transport_spies["text"].call_count == 1
    assert long_address in transport_spies["text"].call_args.args[1]
    assert len(transport_spies["buttons"].call_args.args[1]) < 1024


def test_paid_preparation_enriches_brief_without_affecting_entitlement(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.PAYMENT_CONFIRMED,
        category="Family",
        subcategory="Divorce",
        state_name="Maharashtra",
        district_name="Pune",
    )
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        booking = Booking(
            whatsapp_id=user.whatsapp_id,
            name=user.name,
            phone=user.whatsapp_id,
            state_name=user.state_name,
            district_name=user.district_name,
            category=user.category,
            subcategory=user.subcategory,
            date=(datetime.now(timezone.utc) + timedelta(days=2)).date(),
            slot_code="10_11",
            slot_readable="10:00 AM - 11:00 AM",
            amount=499,
            status=BookingStatus.PAID,
            payment_processed=True,
            payment_token="paid-preparation-token",
            razorpay_payment_link_id="plink_paid_preparation",
            razorpay_payment_id="pay_paid_preparation",
        )
        db.add(booking)
        db.flush()
        db.add(
            CaseBrief(
                user_id=user.id,
                booking_id=booking.id,
                status="CONFIRMED",
                issue_summary=(
                    "My spouse and I separated and I need legal advice."
                ),
                urgency="Standard",
                safety_concerns="None disclosed",
                preferred_language="en",
                documents_json="[]",
                consent_version=app_module.CASE_BRIEF_CONSENT_VERSION,
                consented_at=datetime.now(timezone.utc),
                confirmed_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
        booking_id = booking.id
    finally:
        db.close()

    messages = [
        {"interactive_id": app_module.BTN_PREPARE_ADVOCATE},
        {"interactive_id": "brief_stage::pre_litigation"},
        {"text": "Separated in June; no hearing date is known."},
        {
            "text": (
                "I want to understand the lawful options and the first "
                "three steps I should take."
            )
        },
        {"text": "2,3"},
        {"text": "Skip"},
        {"interactive_id": app_module.BTN_PREP_BRIEF_CONFIRM},
    ]
    for index, message in enumerate(messages, start=1):
        response = _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id=f"wamid.paid-preparation-{index}",
                **message,
            ),
        )
        assert response.status_code == 200

    db = isolated_app_db()
    try:
        booking = db.get(Booking, booking_id)
        brief = db.query(CaseBrief).filter_by(booking_id=booking_id).one()
        assert booking.status == BookingStatus.PAID
        assert booking.payment_processed is True
        assert brief.status == "PREPARED"
        assert brief.legal_stage == "Before court or formal filing"
        assert brief.desired_outcome.startswith("I want to understand")
        assert json.loads(brief.documents_json) == [
            "Agreement or contract",
            "Receipt or payment proof",
        ]
        assert brief.opposing_party == "None disclosed"
    finally:
        db.close()


def test_menu_is_persistent_and_does_not_destroy_booking_progress(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.ASK_SLOT,
        temp_date=(
            datetime.now(timezone.utc) + timedelta(days=1)
        ).date().isoformat(),
    )

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(message_id="wamid.menu", text="menu"),
    )

    assert response.status_code == 200
    transport_spies["home"].assert_called_once()
    db = isolated_app_db()
    try:
        assert db.get(User, user_id).flow_state == app_module.ASK_SLOT
    finally:
        db.close()


def test_rate_limits_cover_early_menu_routes_and_dedupe_notices(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    monkeypatch.setattr(app_module, "USER_MSG_LIMIT", 2)
    monkeypatch.setattr(app_module, "GLOBAL_REQ_LIMIT", 100)

    responses = [
        _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id=f"wamid.menu-rate-{index}",
                text="menu",
            ),
        )
        for index in range(4)
    ]

    assert all(response.status_code == 200 for response in responses)
    assert transport_spies["home"].call_count == 2
    assert transport_spies["text"].call_count == 1
    assert responses[2].get_json()["status"] == "rate_limited"
    assert responses[3].get_json()["status"] == "rate_limited"

    db = isolated_app_db()
    try:
        assert (
            db.query(InboundMessageEvent)
            .filter(InboundMessageEvent.status == "DONE")
            .count()
            == 4
        )
    finally:
        db.close()


def test_global_rate_limit_covers_early_routes_and_dedupes_busy_message(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    monkeypatch.setattr(app_module, "USER_MSG_LIMIT", 100)
    monkeypatch.setattr(app_module, "GLOBAL_REQ_LIMIT", 1)

    responses = [
        _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id=f"wamid.global-rate-{index}",
                text="menu",
            ),
        )
        for index in range(3)
    ]

    assert all(response.status_code == 200 for response in responses)
    assert transport_spies["home"].call_count == 1
    assert transport_spies["text"].call_count == 1
    assert responses[1].get_json()["status"] == "rate_limited"
    assert responses[2].get_json()["status"] == "rate_limited"


def test_process_local_rate_limit_state_is_bounded_and_prunes_idle_users(
    monkeypatch,
    app_module,
):
    clock = {"now": 1_000.0}
    monkeypatch.setattr(
        app_module.time_module,
        "time",
        lambda: clock["now"],
    )
    monkeypatch.setattr(app_module, "_RATE_LIMIT_STATE_MAX_KEYS", 3)
    monkeypatch.setattr(
        app_module,
        "_RATE_LIMIT_CLEANUP_INTERVAL_SECONDS",
        0.0,
    )
    app_module._rate_limit_last_cleanup = 0.0

    for index in range(10):
        clock["now"] += 1
        wa_id = f"91990000{index:02d}"
        assert app_module.is_user_rate_limited(wa_id) is False
        assert app_module.is_ai_rate_limited(wa_id) is False
        assert app_module.should_send_rate_limit_notice(
            "user",
            wa_id,
            1,
        )
        assert app_module.should_send_maintenance_notice(
            wa_id,
            clock["now"],
        )

    assert len(app_module.user_message_times) <= 3
    assert len(app_module.user_last_ai_call) <= 3
    assert len(app_module._rate_limit_notice_times) <= 3
    assert len(app_module.maintenance_last_sent) <= 3

    clock["now"] += 10_000
    assert app_module.is_user_rate_limited("919911112222") is False
    assert set(app_module.user_message_times) == {"919911112222"}
    assert app_module.user_last_ai_call == {}
    assert app_module._rate_limit_notice_times == {}


def test_outbox_fast_path_is_bounded_and_releases_submission_slot(
    monkeypatch,
    app_module,
):
    slots = MagicMock()
    slots.acquire.return_value = False
    executor = MagicMock()
    monkeypatch.setattr(app_module, "_outbox_submission_slots", slots)
    monkeypatch.setattr(app_module, "_outbox_executor", executor)

    assert app_module.submit_outbox_job(41) is False
    executor.submit.assert_not_called()

    slots.acquire.return_value = True
    processed = MagicMock()
    monkeypatch.setattr(app_module, "process_job", processed)
    executor.submit.side_effect = lambda callback, job_id: callback(job_id)

    assert app_module.submit_outbox_job(42) is True
    processed.assert_called_once_with(42)
    slots.release.assert_called_once_with()


def test_booking_home_action_shows_scope_before_collecting_details(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.NORMAL,
    )

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.booking-scope",
            interactive_id=app_module.HOME_BUTTON_IDS["book"],
        ),
    )

    assert response.status_code == 200
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        assert user.flow_state == app_module.REVIEW_SERVICE
        assert db.query(Booking).count() == 0
    finally:
        db.close()

    prompt = transport_spies["buttons"].call_args.args[1]
    assert str(app_module.BOOKING_PRICE) in prompt
    assert "emergency" in prompt.lower()
    assert "urgency" not in prompt.lower()


def test_legal_guides_form_a_multilingual_tree_with_feedback_and_booking(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(
        isolated_app_db,
        flow_state=app_module.NORMAL,
        language="hi",
    )
    events = MagicMock()
    monkeypatch.setattr(app_module, "record_event", events)

    responses = [
        _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id="wamid.guides-root",
                interactive_id=app_module.MORE_MENU_IDS["guides"],
            ),
        ),
        _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id="wamid.guides-job",
                interactive_id="guidecat::job",
            ),
        ),
        _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id="wamid.guides-salary",
                interactive_id="guide::job::unpaid_salary",
            ),
        ),
        _signed_whatsapp_post(
            client,
            _whatsapp_payload(
                message_id="wamid.guides-feedback",
                interactive_id="guidefb::yes::job::unpaid_salary",
            ),
        ),
    ]

    assert all(response.status_code == 200 for response in responses)
    assert transport_spies["list"].call_count == 2
    category_rows = transport_spies["list"].call_args_list[0].kwargs["rows"]
    issue_rows = transport_spies["list"].call_args_list[1].kwargs["rows"]
    assert len(category_rows) == len(app_module.CATEGORY_SUBCATEGORIES)
    assert any(row["id"] == "guidecat::job" for row in category_rows)
    assert any(row["id"] == "guide::job::unpaid_salary" for row in issue_rows)

    guide_message = transport_spies["text"].call_args_list[0].args[1]
    guide_call = transport_spies["buttons"].call_args_list[0]
    assert "Abhi kya karein" in guide_message
    assert "Baki Tankhwa" in guide_message
    assert any(button["id"] == "book_now" for button in guide_call.args[2])

    feedback_events = [
        call
        for call in events.call_args_list
        if call.args and call.args[0] == "legal_guide_feedback"
    ]
    assert len(feedback_events) == 1
    assert feedback_events[0].args[1]["helpful"] is True


def test_slot_selection_requires_review_before_payment_link_creation(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(
        isolated_app_db,
        flow_state=app_module.ASK_SLOT,
        state_name="Maharashtra",
        district_name="Pune",
        category="Family",
        subcategory="Divorce",
        temp_date=(
            datetime.now(timezone.utc) + timedelta(days=1)
        ).date().isoformat(),
    )
    db = isolated_app_db()
    try:
        db.add(CaseBrief(user_id=user_id, status="DRAFT", issue_summary="Property dispute"))
        db.commit()
    finally:
        db.close()

    response = _signed_whatsapp_post(
        client,
        _whatsapp_payload(
            message_id="wamid.slot-review",
            interactive_id="slot_3_4",
        ),
    )

    assert response.status_code == 200
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        assert user.flow_state == app_module.REVIEW_BOOKING
        assert user.temp_slot == "3_4"
        assert db.query(Booking).count() == 0
    finally:
        db.close()

    review_prompt = transport_spies["buttons"].call_args.args[1]
    assert str(app_module.BOOKING_PRICE) in review_prompt


@pytest.mark.parametrize("language", ["en", "hi", "mr"])
def test_long_booking_review_keeps_policy_and_consent_before_pay(
    monkeypatch, app_module, language
):
    sent_text = MagicMock()
    sent_buttons = MagicMock()
    monkeypatch.setattr(app_module, "send_text", sent_text)
    monkeypatch.setattr(app_module, "send_buttons", sent_buttons)
    monkeypatch.setattr(app_module, "PRIVACY_POLICY_URL", "https://example.test/privacy")
    monkeypatch.setattr(app_module, "_latest_unattached_case_brief", lambda db, user: SimpleNamespace(issue_summary="Property dispute"))
    user = SimpleNamespace(
        language=language, name="A" * 800, category="Criminal",
        district_name="Pune", state_name="Maharashtra",
        temp_date="2026-11-01", temp_slot="10_11", flow_state="ASK_SLOT",
    )

    app_module.send_booking_review(MagicMock(), user, "919900000000")

    sent_text.assert_called_once()
    review = sent_text.call_args.args[1]
    assert len(review) <= 4096
    assert app_module.BOOKING_TERMS_VERSION in review
    assert str(app_module.BOOKING_PRICE) in review
    assert "https://example.test/privacy" in review
    assert "Property dispute" in review
    assert app_module.CASE_BRIEF_CONSENT_VERSION in review
    buttons = sent_buttons.call_args.args[2]
    assert any(button["id"] == app_module.BTN_REVIEW_PAY for button in buttons)
    assert len(sent_buttons.call_args.args[1]) <= 1024


def test_extremely_long_booking_review_never_offers_payment(
    monkeypatch, app_module
):
    sent_buttons = MagicMock()
    monkeypatch.setattr(app_module, "send_text", MagicMock())
    monkeypatch.setattr(app_module, "send_buttons", sent_buttons)
    monkeypatch.setattr(app_module, "_latest_unattached_case_brief", lambda db, user: SimpleNamespace(issue_summary="Property dispute"))
    user = SimpleNamespace(
        language="en", name="A" * 5000, category="Criminal",
        district_name="Pune", state_name="Maharashtra",
        temp_date="2026-11-01", temp_slot="10_11", flow_state="ASK_SLOT",
    )

    app_module.send_booking_review(MagicMock(), user, "919900000000")

    sent_buttons.assert_not_called()
    assert user.flow_state != app_module.REVIEW_BOOKING


def test_failed_long_review_delivery_does_not_enable_payment(
    monkeypatch, app_module
):
    monkeypatch.setattr(app_module, "send_text", MagicMock(side_effect=RuntimeError))
    sent_buttons = MagicMock()
    monkeypatch.setattr(app_module, "send_buttons", sent_buttons)
    monkeypatch.setattr(app_module, "_latest_unattached_case_brief", lambda db, user: SimpleNamespace(issue_summary="Property dispute"))
    user = SimpleNamespace(
        language="en", name="A" * 800, category="Criminal",
        district_name="Pune", state_name="Maharashtra",
        temp_date="2026-11-01", temp_slot="10_11", flow_state="ASK_SLOT",
    )

    with pytest.raises(RuntimeError):
        app_module.send_booking_review(MagicMock(), user, "919900000000")

    sent_buttons.assert_not_called()
    assert user.flow_state != app_module.REVIEW_BOOKING


def test_failed_message_is_released_for_provider_retry(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    payload = _whatsapp_payload(message_id="wamid.retryable", text="menu")
    transport_spies["home"].side_effect = RuntimeError("temporary transport error")

    failed = _signed_whatsapp_post(client, payload)

    assert 500 <= failed.status_code < 600
    db = isolated_app_db()
    try:
        event = (
            db.query(InboundMessageEvent)
            .filter_by(message_id="wamid.retryable")
            .one()
        )
        assert event.status == "FAILED"
        assert event.attempts == 1
    finally:
        db.close()

    transport_spies["home"].side_effect = None
    retried = _signed_whatsapp_post(client, payload)
    assert retried.status_code == 200

    db = isolated_app_db()
    try:
        event = (
            db.query(InboundMessageEvent)
            .filter_by(message_id="wamid.retryable")
            .one()
        )
        assert event.status == "DONE"
        assert event.attempts == 2
    finally:
        db.close()


def test_committed_state_is_not_replayed_when_safe_delivery_is_deferred(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    deferred_threads,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    payload = _whatsapp_payload(
        message_id="wamid.committed-delivery-retry",
        interactive_id=app_module.MORE_MENU_IDS["language"],
    )
    initial_send = MagicMock(
        return_value={
            "ok": False,
            "error": "whatsapp_transport_error",
            "reason": "ConnectTimeout",
        }
    )
    monkeypatch.setattr(app_module, "_wa_send_buttons", initial_send)

    first = _signed_whatsapp_post(client, payload)

    assert first.status_code == 200
    assert first.get_json()["status"] == "delivery_queued"
    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        event = (
            db.query(InboundMessageEvent)
            .filter_by(message_id="wamid.committed-delivery-retry")
            .one()
        )
        job = (
            db.query(OutboxJob)
            .filter_by(kind=outbox_service.CONVERSATION_DELIVERY_KIND)
            .one()
        )
        job_id = job.id
        queued_payload = json.loads(job.payload_json)
        assert user.flow_state == app_module.ASK_LANGUAGE
        assert event.status == "DONE"
        assert event.attempts == 1
        assert event.last_error.startswith("OutboundDeliveryQueued:")
        assert job.status == outbox_service.PENDING
        assert queued_payload["operation"] == "buttons"
        assert queued_payload["to"] == user.whatsapp_id
    finally:
        db.close()
    assert deferred_threads == [job_id]

    duplicate = _signed_whatsapp_post(client, payload)

    assert duplicate.status_code == 200
    assert duplicate.get_json()["status"] == "duplicate_ignored"
    assert initial_send.call_count == 1

    monkeypatch.setattr(outbox_service, "SessionLocal", isolated_app_db)
    worker_send = MagicMock(
        return_value={
            "ok": False,
            "error": "whatsapp_transport_error",
            "reason": "ConnectError",
        }
    )
    monkeypatch.setattr(outbox_service, "send_buttons", worker_send)

    assert outbox_service.process_job(job_id) is False
    db = isolated_app_db()
    try:
        job = db.get(OutboxJob, job_id)
        assert job.status == outbox_service.PENDING
        assert job.attempts == 1
        assert "body" in json.loads(job.payload_json)
        job.available_at = outbox_service._utc_now() - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()

    worker_send.return_value = {"ok": True, "messages": [{"id": "accepted"}]}
    assert outbox_service.process_job(job_id) is True

    db = isolated_app_db()
    try:
        event = (
            db.query(InboundMessageEvent)
            .filter_by(message_id="wamid.committed-delivery-retry")
            .one()
        )
        job = db.get(OutboxJob, job_id)
        terminal_payload = json.loads(job.payload_json)
        assert event.status == "DONE"
        assert event.attempts == 1
        assert job.status == outbox_service.COMPLETED
        assert terminal_payload == {
            "_delivery": {"whatsapp_conversation_delivery": True}
        }
    finally:
        db.close()
    assert worker_send.call_count == 2


def test_ambiguous_delivery_is_not_retried_or_reinterpreted(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    deferred_threads,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    user_id = _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    payload = _whatsapp_payload(
        message_id="wamid.ambiguous-delivery",
        interactive_id=app_module.MORE_MENU_IDS["language"],
    )
    ambiguous_send = MagicMock(
        return_value={
            "ok": False,
            "error": "whatsapp_transport_error",
            "reason": "ReadTimeout",
        }
    )
    monkeypatch.setattr(app_module, "_wa_send_buttons", ambiguous_send)

    first = _signed_whatsapp_post(client, payload)
    duplicate = _signed_whatsapp_post(client, payload)

    assert first.status_code == 200
    assert first.get_json()["status"] == "delivery_not_retried"
    assert duplicate.status_code == 200
    assert duplicate.get_json()["status"] == "duplicate_ignored"
    assert ambiguous_send.call_count == 1
    assert deferred_threads == []

    db = isolated_app_db()
    try:
        user = db.get(User, user_id)
        event = (
            db.query(InboundMessageEvent)
            .filter_by(message_id="wamid.ambiguous-delivery")
            .one()
        )
        assert user.flow_state == app_module.ASK_LANGUAGE
        assert event.status == "DONE"
        assert event.attempts == 1
        assert event.last_error.startswith(
            "OutboundDeliveryAmbiguousNotRetried:"
        )
        assert db.query(OutboxJob).count() == 0
    finally:
        db.close()


def test_batched_messages_are_drained_safely_across_provider_retry(
    monkeypatch,
    app_module,
    client,
    isolated_app_db,
    transport_spies,
):
    _secure_whatsapp_route(monkeypatch, app_module)
    _create_user(isolated_app_db, flow_state=app_module.NORMAL)
    payload = _whatsapp_payload(message_id="wamid.batch-1", text="menu")
    messages = payload["entry"][0]["changes"][0]["value"]["messages"]
    messages.append(
        {
            "from": "919911112222",
            "id": "wamid.batch-2",
            "type": "text",
            "text": {"body": "menu"},
        }
    )

    first = _signed_whatsapp_post(client, payload)

    assert first.status_code == 503
    db = isolated_app_db()
    try:
        claimed = {
            row[0]
            for row in (
                db.query(InboundMessageEvent.message_id)
                .filter(InboundMessageEvent.status == "DONE")
                .all()
            )
        }
        assert claimed == {"wamid.batch-1"}
    finally:
        db.close()

    second = _signed_whatsapp_post(client, payload)
    assert second.status_code == 200
    assert transport_spies["home"].call_count == 2

    db = isolated_app_db()
    try:
        claimed = {
            row[0]
            for row in (
                db.query(InboundMessageEvent.message_id)
                .filter(InboundMessageEvent.status == "DONE")
                .all()
            )
        }
        assert claimed == {"wamid.batch-1", "wamid.batch-2"}
    finally:
        db.close()
