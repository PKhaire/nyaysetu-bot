from __future__ import annotations

import atexit
import base64
import os
import json
import logging
import time as time_module
import hmac
import hashlib
import html
import re
import unicodedata
import uuid

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Lock
from collections import defaultdict, deque
from datetime import datetime, time as dt_time, timedelta, timezone
from urllib.parse import urlsplit

from flask import Flask, g, jsonify, request
from config import (
    AI_CONSENT_VERSION,
    ALLOW_INSECURE_WEBHOOKS,
    ADMIN_MFA_ENCRYPTION_KEY,
    ADMIN_TOKEN,
    ADMIN_PASSWORD,
    AUTO_CREATE_SCHEMA,
    ENV,
    LOG_LEVEL,
    WHATSAPP_APP_SECRET,
    WHATSAPP_APP_SECRET_PREVIOUS,
    WHATSAPP_PHONE_ID,
    WHATSAPP_TOKEN,
    WHATSAPP_VERIFY_TOKEN,
    CHEQUE_NOTICE_STAGING_UAT_ENABLED,
    WHATSAPP_CHEQUE_NOTICE_FLOW_ID,
    WHATSAPP_CHEQUE_NOTICE_FLOW_MODE,
    WHATSAPP_CHEQUE_NOTICE_FLOW_PRIVATE_KEY,
    WHATSAPP_CHEQUE_NOTICE_FLOW_PRIVATE_KEY_PASSPHRASE,
    BOOKING_TERMS_VERSION,
    CASE_BRIEF_CONSENT_VERSION,
    DOCUMENT_STUDIO_ENABLED,
    DOCUMENT_STUDIO_CONSENT_VERSION,
    DOCUMENT_STUDIO_DAILY_CAPACITY,
    DOCUMENT_STUDIO_S3_ACCESS_KEY_ID,
    DOCUMENT_STUDIO_S3_BUCKET,
    DOCUMENT_STUDIO_S3_SECRET_ACCESS_KEY,
    EMAIL_NOTIFICATIONS_ENABLED,
    BOOKING_PRICE,
    BOOKING_PRICE_CONFIGURED,
    CANCELLATION_POLICY_URL,
    AWS_ACCESS_KEY_ID,
    AWS_SECRET_ACCESS_KEY,
    AWS_SESSION_TOKEN,
    RAZORPAY_MODE,
    RAZORPAY_KEY_ID,
    RAZORPAY_KEY_SECRET,
    RAZORPAY_WEBHOOK_SECRET,
    RAZORPAY_WEBHOOK_SECRET_PREVIOUS,
    REFUND_POLICY_URL,
    MAINTENANCE_MODE,
    MAINTENANCE_ADMIN_BYPASS,
    AUTO_SEND_RECEIPTS,
    BOOKING_NOTIFICATION_EMAILS,
    PAYMENT_RECONCILIATION_EMAILS,
    SUPPORT_NOTIFICATION_EMAILS,
    SUPPORT_SLA_HOURS,
    SUPPORT_EMAIL,
    AI_SAFETY_IDENTIFIER_SECRET,
    AI_CALL_COOLDOWN_SECONDS,
    GLOBAL_REQUEST_LIMIT,
    GLOBAL_REQUEST_WINDOW_SECONDS,
    INBOUND_MESSAGE_LEASE_SECONDS,
    INBOUND_USER_LOCK_TIMEOUT_SECONDS,
    LEGAL_CONTENT_REVIEWED_VERSION,
    LEGAL_CONTENT_REVIEWED_ON,
    LEGAL_CONTENT_VERSION,
    PRIVACY_EMAIL,
    PRIVACY_POLICY_URL,
    PROCESSED_MESSAGE_TTL_DAYS,
    TERMS_OF_SERVICE_URL,
    USER_MESSAGE_LIMIT,
    USER_MESSAGE_WINDOW_SECONDS,
    SES_CONFIGURATION_SET,
    SES_FROM_EMAIL,
    SES_REGION,
    SECRET_KEY,
    WEBHOOK_EVENT_TTL_DAYS,
    WEBHOOK_MAX_PAYLOAD_BYTES,
    WEBHOOK_REPLAY_WINDOW_SECONDS,
)
from location_service import detect_district_and_state
from models import (
    User,
    Booking,
    BookingFulfillment,
    CategoryAnalytics,
    BookingStatus,
    CaseBrief,
    DocumentOrder,
    DocumentQuote,
    Feedback,
    InboundMessageEvent,
    PaymentReconciliation,
    SupportRequest,
    UserConsent,
    WebhookEvent,
    utc_now,
)
from db import (
    EXPECTED_SCHEMA_REVISION,
    SessionLocal,
    get_db_health,
    get_schema_revision,
    init_db,
)
from sqlalchemy.exc import IntegrityError
from admin import admin_bp
from category_labels import CATEGORY_LABELS
from subcategory_labels import SUBCATEGORY_LABELS
from utils.date_utils import format_date_readable
from utils.i18n import t
from services.whatsapp_service import (
    INTERACTIVE_BODY_MAX,
    TEXT_BODY_MAX,
    is_ambiguous_delivery_failure,
    is_retryable_delivery_failure,
    send_text as _wa_send_text,
    send_buttons as _wa_send_buttons,
    send_typing_on as _wa_send_typing_on,
    send_typing_off as _wa_send_typing_off,
    send_list_picker as _wa_send_list_picker,
    send_flow as _wa_send_flow,
    send_payment_receipt_pdf as _wa_send_payment_receipt_pdf,
)
from services.receipt_service import generate_pdf_receipt
from services.admin_identity_service import admin_identity_readiness
from services.ai_router import ai_reply_router
from services.booking_service import (
    IST,
    SLOT_START_HOUR,
    generate_dates_calendar,
    generate_slots_calendar,
    create_booking_temp,
    mark_booking_as_paid,
    payment_capacity_conflict,
    SLOT_MAP,
    expire_old_pending_bookings,
)
from services.engagement_service import (
    HOME_BUTTON_IDS,
    MORE_MENU_IDS,
    booking_status_message,
    home_buttons,
    latest_booking,
    latest_booking_with_statuses,
    legal_guide_message,
    legal_guide_rows,
    legal_guide_subcategory_rows,
    more_menu_rows,
    preparation_message,
    privacy_message,
    support_contact_message,
)
from services.legal_knowledge import (
    CATEGORY_SUBCATEGORIES,
    guide_feedback_buttons,
    parse_guide_feedback_id,
    parse_guide_id,
    ui as legal_ui,
)
from services.document_studio_rc9_service import (
    DOCUMENT_STUDIO_EDIT_SECTION,
    DOCUMENT_STUDIO_IDS,
    DOCUMENT_STUDIO_QUESTION,
    DOCUMENT_STUDIO_REVIEW,
    START_ID_PREFIX as DOCUMENT_START_ID_PREFIX,
    cancel_order as cancel_document_order,
    confirm_answers as confirm_document_answers,
    create_or_resume_order,
    current_question as current_document_question,
    document_studio_available,
    edit_section_rows as document_edit_section_rows,
    home_rows as document_home_rows,
    landing_rows as document_landing_rows,
    latest_draft as latest_document_draft,
    latest_order as latest_document_order,
    order_routed_out as document_order_routed_out,
    parse_answer_id as parse_document_answer_id,
    parse_edit_section_id as parse_document_edit_section_id,
    parse_product_number as parse_document_product_number,
    parse_product_page_id as parse_document_product_page_id,
    parse_product_id,
    product_selection_page as document_product_selection_page,
    product_selection_details as document_product_selection_details,
    product_selection_state as document_product_selection_state,
    product_rows as document_product_rows,
    recent_orders_message,
    reset_section_for_edit as reset_document_section_for_edit,
    review_message as document_review_message,
    save_answer as save_document_answer,
    validate_answer as validate_document_answer,
)
from services.document_catalogue import (
    CHEQUE_NOTICE_PRODUCT_CODE,
    catalogue_configuration,
    resolve_product,
)
from services.document_capacity_service import DocumentStudioCapacityExhausted
from services.document_customer_release import (
    beta_mode_enabled,
    cheque_notice_beta_enabled,
    document_commerce_disabled,
    order_is_beta,
)
from services.document_release_service import release_readiness
from services.document_payment_service import validate_current_document_capture
from services.document_operations_service import enqueue_final_delivery
from services.advocate_issued_workflow import (
    RecordVerifiedPayment,
    WorkflowActor,
    execute_notice_command,
)
from services.cheque_notice_intake_service import (
    ChequeNoticeFlowError,
    DOCUMENT_NOTICE_FLOW_PENDING,
    cancel_notice_order,
    completion_for_user as cheque_notice_completion_for_user,
    create_or_resume_notice_order,
    handle_notice_flow_request,
    issue_notice_flow_token,
    latest_resumable_notice_order,
)
from services.whatsapp_flow_crypto import (
    FlowEncryptionError,
    decrypt_flow_request,
    encrypt_flow_response,
    flow_private_key_is_valid,
)
from services.document_workflow import (
    apply_verified_payment as apply_verified_document_payment,
    build_preview as build_document_preview,
    download_links_for_user as document_download_links_for_user,
    preview_link_for_user as document_preview_link_for_user,
    request_payment as request_document_payment,
)
from services.analytics_service import record_event
from services.fulfillment_service import ensure_booking_fulfillment
from services.outbox_service import (
    CONVERSATION_DELIVERY_KIND,
    enqueue_job,
    process_job,
)
from services.payment_reconciliation_service import (
    fetch_current_razorpay_capture,
    lock_matching_payment_reconciliations,
    validate_current_razorpay_capture,
)

# ===============================
# APP
# ===============================
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO)
)
logger = logging.getLogger("app")

app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=WEBHOOK_MAX_PAYLOAD_BYTES,
    SECRET_KEY=SECRET_KEY or None,
    SESSION_COOKIE_NAME="nyaysetu_admin_session",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_SECURE=ENV in {"staging", "production"},
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
    SESSION_REFRESH_EACH_REQUEST=True,
)
if AUTO_CREATE_SCHEMA:
    init_db()

# ===============================
# CONFIG
# ===============================
FREE_AI_LIMIT = 5
FREE_AI_SOFT_PROMPT_AT = 4
# ===============================
# RATE LIMITING CONFIG
# ===============================
USER_MSG_LIMIT = USER_MESSAGE_LIMIT
USER_MSG_WINDOW = USER_MESSAGE_WINDOW_SECONDS
AI_CALL_COOLDOWN = AI_CALL_COOLDOWN_SECONDS
GLOBAL_REQ_LIMIT = GLOBAL_REQUEST_LIMIT
GLOBAL_REQ_WINDOW = GLOBAL_REQUEST_WINDOW_SECONDS

# ===============================
# RATE LIMITING STORES (IN-MEMORY)
# ===============================
user_message_times = defaultdict(lambda: deque())
user_last_ai_call = {}
global_request_times = deque()
_rate_limit_guard = Lock()
_rate_limit_notice_times: dict[tuple[str, str], float] = {}
_rate_limit_last_cleanup = 0.0
_RATE_LIMIT_CLEANUP_INTERVAL_SECONDS = 300.0
_RATE_LIMIT_STATE_MAX_KEYS = 100_000

# The Render topology intentionally uses one Gunicorn worker with threads.
# Serialize messages from the same WhatsApp account inside that process so two
# rapid replies cannot mutate a conversation state out of order.
_user_processing_locks: dict[str, tuple[Lock, int]] = {}
_user_processing_locks_guard = Lock()
_outbox_executor = ThreadPoolExecutor(
    max_workers=4,
    thread_name_prefix="nyaysetu-outbox",
)
_OUTBOX_FAST_PATH_MAX_IN_FLIGHT = 32
_outbox_submission_slots = BoundedSemaphore(
    value=_OUTBOX_FAST_PATH_MAX_IN_FLIGHT
)
atexit.register(
    _outbox_executor.shutdown,
    wait=False,
    cancel_futures=False,
)


def _run_outbox_job(job_id: int) -> None:
    try:
        process_job(job_id)
    finally:
        _outbox_submission_slots.release()


def submit_outbox_job(job_id: int) -> bool:
    """Best-effort low-latency kick; the durable worker remains authoritative."""

    if not _outbox_submission_slots.acquire(blocking=False):
        return False
    try:
        _outbox_executor.submit(_run_outbox_job, job_id)
    except RuntimeError:
        _outbox_submission_slots.release()
        # Interpreter/service shutdown can reject new work. The committed
        # outbox row remains available for the independent worker.
        logger.info("Outbox fast path unavailable during shutdown")
        return False
    except Exception:
        _outbox_submission_slots.release()
        raise
    return True

# ===============================
# MAINTENANCE DEDUPE (IN-MEMORY)
# ===============================
maintenance_last_sent = {}
MAINTENANCE_DEDUPE_SECONDS = 3

WELCOME_KEYWORDS = {"hi", "hii", "hie", "hello", "hey", "start"}

HOME_KEYWORDS = {
    "hi",
    "hii",
    "hie",
    "hello",
    "hey",
    "help",
    "menu",
    "main menu",
    "home",
    "madad",
    "mukhya menu",
    "नमस्कार",
    "मदत",
    "मेनू",
    "मुख्य मेनू",
    "होम",
}

RESTART_KEYWORDS = {
    "restart", "reset", "start over", "begin again",
    "cancel", "stop", "exit", "radd", "roko", "bahar niklein",
    "रद्द", "थांबा", "बाहेर पडा", "पुन्हा सुरू करा",
}

BOOKING_KEYWORDS = {
    "book",
    "book consultation",
    "book appointment",
    "consult",
    "consultation",
    "lawyer",
    "consultation book karein",
    "vakil",
    "सल्लामसलत बुक करा",
    "अपॉइंटमेंट बुक करा",
    "वकील",
}

DOCUMENT_STUDIO_KEYWORDS = {
    "draft studio",
    "document studio",
    "document test",
    "agreement test",
    "document banayein",
    "draft taiyar karein",
    "दस्तऐवज तयार करा",
    "मसुदा तयार करा",
}

SAVE_KEYWORDS = {
    "save",
    "save and exit",
    "save karke niklein",
    "जतन करा",
    "जतन करा व बाहेर पडा",
}

ADVOCATE_INTAKE_PREFIX = (
    "Hi NyaySetu, I want to request consultation coordination with an "
    "independent advocate."
)
ADVOCATE_INTAKE_NOTICE = (
    "I understand this is NyaySetu intake, not emergency assistance or a "
    "confirmed advocate-client relationship. Please share availability, "
    "scope, professional details and price before any booking."
)
ADVOCATE_INTAKE_CATEGORIES = {
    "Family and matrimonial",
    "Property and housing",
    "Employment and workplace",
    "Consumer complaint",
    "Money recovery and debt",
    "Criminal complaint or police matter",
    "Business and contracts",
    "Cybercrime and online fraud",
    "Other legal issue",
}
ADVOCATE_INTAKE_LANGUAGES = {
    "english": "en",
    "hindi": "hi",
    "marathi": "mr",
}
ADVOCATE_INTAKE_TIMINGS = {
    "No known immediate deadline",
    "A date is within 7 days",
    "A date is within 30 days",
    "I am unsure and need to explain",
}

app.register_blueprint(admin_bp)


class WhatsAppDeliveryError(RuntimeError):
    """Raised when Meta did not accept an outbound message."""

    def __init__(
        self,
        error: str,
        *,
        operation: str | None = None,
        payload: dict | None = None,
        retryable: bool = False,
        ambiguous: bool = False,
    ):
        super().__init__(error)
        self.error = error
        self.operation = operation
        self.payload = payload
        self.retryable = retryable
        self.ambiguous = ambiguous


def _require_whatsapp_delivery(
    result,
    *,
    operation: str | None = None,
    payload: dict | None = None,
):
    if not isinstance(result, dict) or not result.get("ok"):
        error = (
            result.get("error", "unknown")
            if isinstance(result, dict)
            else "invalid_result"
        )
        raise WhatsAppDeliveryError(
            str(error)[:120],
            operation=operation,
            payload=payload,
            retryable=is_retryable_delivery_failure(result),
            ambiguous=is_ambiguous_delivery_failure(result),
        )
    return result


def send_text(wa_id: str, body: str):
    return _require_whatsapp_delivery(
        _wa_send_text(wa_id, body),
        operation="text",
        payload={"to": wa_id, "body": body},
    )


def send_buttons(wa_id: str, body: str, buttons: list):
    return _require_whatsapp_delivery(
        _wa_send_buttons(wa_id, body, buttons),
        operation="buttons",
        payload={
            "to": wa_id,
            "body": body,
            "buttons": buttons,
        },
    )


def send_typing_on(*args, **kwargs):
    return _require_whatsapp_delivery(_wa_send_typing_on(*args, **kwargs))


def send_typing_off(*args, **kwargs):
    return _require_whatsapp_delivery(_wa_send_typing_off(*args, **kwargs))


def send_list_picker(
    wa_id: str,
    header: str,
    body: str,
    rows: list,
    section_title: str = "Options",
):
    return _require_whatsapp_delivery(
        _wa_send_list_picker(
            wa_id,
            header=header,
            body=body,
            rows=rows,
            section_title=section_title,
        ),
        operation="list",
        payload={
            "to": wa_id,
            "header": header,
            "body": body,
            "rows": rows,
            "section_title": section_title,
        },
    )


def send_flow(wa_id: str, **kwargs):
    return _require_whatsapp_delivery(
        _wa_send_flow(wa_id, **kwargs),
        operation="flow",
        payload={"to": wa_id, "flow_id": kwargs.get("flow_id")},
    )


def send_payment_receipt_pdf(*args, **kwargs):
    return _require_whatsapp_delivery(
        _wa_send_payment_receipt_pdf(*args, **kwargs)
    )


@app.before_request
def apply_request_guards():
    request_id = request.headers.get("X-Request-ID", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", request_id):
        request_id = uuid.uuid4().hex
    g.request_id = request_id

    if (
        request.content_length is not None
        and request.content_length > WEBHOOK_MAX_PAYLOAD_BYTES
    ):
        return jsonify({"error": "payload_too_large"}), 413
    return None


@app.after_request
def add_response_headers(response):
    response.headers["X-Request-ID"] = getattr(g, "request_id", uuid.uuid4().hex)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if (
        request.path == "/webhook"
        and request.method == "POST"
        and getattr(g, "inbound_message_claimed", False)
        and response.status_code < 500
    ):
        if not finish_inbound_message(
            getattr(g, "inbound_message_id", None)
        ):
            # Do not acknowledge an event whose durable terminal state could
            # not be recorded. Its lease makes a later Meta retry recoverable.
            response.status_code = 503

    if (
        request.path == "/webhook"
        and request.method == "POST"
        and getattr(g, "whatsapp_batch_has_more", False)
        and response.status_code < 400
    ):
        # Meta retries the complete batch. On the retry we select the next
        # message whose durable ID has not yet been processed.
        response.status_code = 503
    return response

# ===============================
# STATES
# ===============================
NORMAL = "NORMAL"
ASK_LANGUAGE = "ASK_LANGUAGE"
ASK_AI_OR_BOOK = "ASK_AI_OR_BOOK"
ASK_NAME = "ASK_NAME"
ASK_DISTRICT = "ASK_DISTRICT"
CONFIRM_LOCATION = "CONFIRM_LOCATION"
ASK_CATEGORY = "ASK_CATEGORY"
ASK_SUBCATEGORY = "ASK_SUBCATEGORY"
ASK_BRIEF_SUMMARY = "ASK_BRIEF_SUMMARY"
ASK_BRIEF_DEADLINE = "ASK_BRIEF_DEADLINE"
ASK_BRIEF_STAGE = "ASK_BRIEF_STAGE"
ASK_BRIEF_DATES = "ASK_BRIEF_DATES"
ASK_BRIEF_OUTCOME = "ASK_BRIEF_OUTCOME"
ASK_BRIEF_URGENCY = "ASK_BRIEF_URGENCY"
ASK_BRIEF_SAFETY = "ASK_BRIEF_SAFETY"
ASK_BRIEF_DOCUMENTS = "ASK_BRIEF_DOCUMENTS"
ASK_BRIEF_OPPOSING_PARTY = "ASK_BRIEF_OPPOSING_PARTY"
REVIEW_CASE_BRIEF = "REVIEW_CASE_BRIEF"
REVIEW_PREP_CASE_BRIEF = "REVIEW_PREP_CASE_BRIEF"
ASK_DATE = "ASK_DATE"
ASK_SLOT = "ASK_SLOT"
WAITING_PAYMENT = "WAITING_PAYMENT"
PAYMENT_CONFIRMED = "PAYMENT_CONFIRMED"
FLOW_VERIFY_DETAILS = "VERIFY_DETAILS"
ASK_AI_CONSENT = "ASK_AI_CONSENT"
REVIEW_SERVICE = "REVIEW_SERVICE"
REVIEW_BOOKING = "REVIEW_BOOKING"
REVIEW_BOOKING_EDIT = "REVIEW_BOOKING_EDIT"
EDIT_BOOKING_SUMMARY = "EDIT_BOOKING_SUMMARY"
ASK_SUPPORT_MESSAGE = "ASK_SUPPORT_MESSAGE"
ASK_FEEDBACK_RATING = "ASK_FEEDBACK_RATING"
ASK_FEEDBACK_COMMENT = "ASK_FEEDBACK_COMMENT"
BTN_ASK_AI = "ASK_AI"
BTN_BOOK_CONSULT = "BOOK_CONSULT"
BTN_DETAILS_OK = "DETAILS_OK"
BTN_DETAILS_EDIT = "DETAILS_EDIT"
BTN_AI_CONSENT = "ai_consent_yes"
BTN_AI_DECLINE = "ai_consent_no"
BTN_BOOKING_SCOPE_CONTINUE = "booking_scope_continue"
BTN_BOOKING_SCOPE_CANCEL = "booking_scope_cancel"
BTN_BRIEF_CONFIRM = "case_brief_confirm"
BTN_BRIEF_EDIT = "case_brief_edit"
BTN_BRIEF_CANCEL = "case_brief_cancel"
BTN_PREPARE_ADVOCATE = "prepare_for_advocate"
BTN_PREP_BRIEF_CONFIRM = "prepared_brief_confirm"
BTN_PREP_BRIEF_EDIT = "prepared_brief_edit"
BTN_PREP_BRIEF_SKIP = "prepared_brief_skip"
BTN_REVIEW_PAY = "review_pay"
BTN_REVIEW_CHANGE_TIME = "review_change_time"
BTN_REVIEW_EDIT = "review_edit"
BTN_REVIEW_EDIT_ISSUE = "review_edit_issue"
BTN_REVIEW_EDIT_BACK = "review_edit_back"
BTN_REVIEW_CANCEL = "review_cancel"
BTN_SUPPORT_CANCEL = "support_cancel"


# ===============================
# HELPERS
# ===============================
# =================================================
# WHATSAPP SIGNATURE VERIFICATION (PRODUCTION)
# =================================================
def verify_whatsapp_signature():
    signature = request.headers.get("X-Hub-Signature-256")
    if not signature:
        return False

    try:
        sha_name, signature_hash = signature.split("=")
        if sha_name != "sha256":
            return False
    except Exception:
        return False

    secrets = tuple(
        secret
        for secret in (
            WHATSAPP_APP_SECRET,
            WHATSAPP_APP_SECRET_PREVIOUS,
        )
        if secret
    )
    if not secrets:
        logger.critical("WHATSAPP_APP_SECRET missing in production")
        return False

    payload = request.data
    return any(
        hmac.compare_digest(
            hmac.new(
                secret.encode("utf-8"),
                payload,
                hashlib.sha256,
            ).hexdigest(),
            signature_hash,
        )
        for secret in secrets
    )

def get_db():
    return SessionLocal()

def get_flow_state(user):
    return user.flow_state

def set_flow_state(db, user, value):
    user.flow_state = value
    db.commit()

def save_state(db, user, state):
    set_flow_state(db, user, state)

def generate_case_id():
    return f"NS-{uuid.uuid4().hex[:8].upper()}"

def get_or_create_user(db, wa_id):
    user = db.query(User).filter_by(whatsapp_id=wa_id).first()

    if not user:
        user = User(
            whatsapp_id=wa_id,
            case_id=generate_case_id(),
            language=None,
            flow_state=NORMAL,
            ai_enabled=False,
            free_ai_count=0,
            welcome_sent=False,     
            created_at=utc_now(),
        )
        db.add(user)
        try:
            db.commit()
            db.refresh(user)
            record_event("user_created", user_id=user.id)
        except IntegrityError:
            # Meta may deliver two first messages concurrently. The unique
            # WhatsApp ID is the source of truth; fetch the winner.
            db.rollback()
            user = db.query(User).filter_by(whatsapp_id=wa_id).first()
            if not user:
                raise

    return user


# ===============================
# RATE LIMIT HELPERS
# ===============================
def _oldest_message_time(wa_id: str) -> float:
    times = user_message_times.get(wa_id)
    return times[-1] if times else 0.0


def _trim_oldest_keys(mapping, timestamp_for_key) -> None:
    overflow = len(mapping) - _RATE_LIMIT_STATE_MAX_KEYS
    if overflow <= 0:
        return
    oldest = sorted(mapping, key=timestamp_for_key)[:overflow]
    for key in oldest:
        mapping.pop(key, None)


def _prune_rate_limit_state(now: float) -> None:
    """Bound idle per-user state; caller must hold ``_rate_limit_guard``."""

    global _rate_limit_last_cleanup

    state_is_bounded = all(
        len(mapping) <= _RATE_LIMIT_STATE_MAX_KEYS
        for mapping in (
            user_message_times,
            user_last_ai_call,
            _rate_limit_notice_times,
        )
    )
    cleanup_elapsed = now - _rate_limit_last_cleanup
    if (
        state_is_bounded
        and 0 <= cleanup_elapsed < _RATE_LIMIT_CLEANUP_INTERVAL_SECONDS
    ):
        return

    for wa_id, times in list(user_message_times.items()):
        if times and times[-1] > now:
            times.clear()
        while times and now - times[0] > USER_MSG_WINDOW:
            times.popleft()
        if not times:
            user_message_times.pop(wa_id, None)

    ai_idle_ttl = max(300.0, float(AI_CALL_COOLDOWN) * 2)
    for wa_id, last_call in list(user_last_ai_call.items()):
        if last_call > now or now - last_call > ai_idle_ttl:
            user_last_ai_call.pop(wa_id, None)

    notice_idle_ttl = max(
        300.0,
        float(USER_MSG_WINDOW),
        float(GLOBAL_REQ_WINDOW),
    )
    for key, last_sent in list(_rate_limit_notice_times.items()):
        if last_sent > now or now - last_sent > notice_idle_ttl:
            _rate_limit_notice_times.pop(key, None)

    _trim_oldest_keys(user_message_times, _oldest_message_time)
    _trim_oldest_keys(
        user_last_ai_call,
        lambda wa_id: user_last_ai_call[wa_id],
    )
    _trim_oldest_keys(
        _rate_limit_notice_times,
        lambda key: _rate_limit_notice_times[key],
    )
    _rate_limit_last_cleanup = now


def is_user_rate_limited(wa_id):
    now = time_module.time()
    with _rate_limit_guard:
        _prune_rate_limit_state(now)
        times = user_message_times[wa_id]

        while times and now - times[0] > USER_MSG_WINDOW:
            times.popleft()

        if len(times) >= USER_MSG_LIMIT:
            return True

        times.append(now)
        _trim_oldest_keys(user_message_times, _oldest_message_time)
        return False


def is_ai_rate_limited(wa_id):
    now = time_module.time()
    with _rate_limit_guard:
        last_call = user_last_ai_call.get(wa_id, 0)

        if now - last_call < AI_CALL_COOLDOWN:
            return True

        user_last_ai_call[wa_id] = now
        _trim_oldest_keys(
            user_last_ai_call,
            lambda key: user_last_ai_call[key],
        )
        return False


def is_global_rate_limited():
    now = time_module.time()
    with _rate_limit_guard:
        if global_request_times and global_request_times[-1] > now:
            global_request_times.clear()
        while (
            global_request_times
            and now - global_request_times[0] > GLOBAL_REQ_WINDOW
        ):
            global_request_times.popleft()

        if len(global_request_times) >= GLOBAL_REQ_LIMIT:
            return True

        global_request_times.append(now)
        return False


def should_send_rate_limit_notice(
    scope: str,
    wa_id: str,
    cooldown_seconds: float,
) -> bool:
    """Allow at most one rate-limit response per user and limit window."""

    now = time_module.time()
    key = (str(scope), str(wa_id))
    with _rate_limit_guard:
        last_sent = _rate_limit_notice_times.get(key, 0)
        if now - last_sent < max(1.0, float(cooldown_seconds)):
            return False
        _rate_limit_notice_times[key] = now
        _trim_oldest_keys(
            _rate_limit_notice_times,
            lambda notice_key: _rate_limit_notice_times[notice_key],
        )
        return True


def should_send_maintenance_notice(wa_id: str, now: float) -> bool:
    """Deduplicate and bound process-local maintenance acknowledgements."""

    with _rate_limit_guard:
        stale_before = now - max(60.0, MAINTENANCE_DEDUPE_SECONDS * 10)
        for key, last_sent in list(maintenance_last_sent.items()):
            if last_sent > now or last_sent < stale_before:
                maintenance_last_sent.pop(key, None)
        last_sent = maintenance_last_sent.get(wa_id, 0)
        if now - last_sent < MAINTENANCE_DEDUPE_SECONDS:
            return False
        maintenance_last_sent[wa_id] = now
        _trim_oldest_keys(
            maintenance_last_sent,
            lambda key: maintenance_last_sent[key],
        )
        return True

def _acquire_user_processing_lock(wa_id: str) -> Lock | None:
    """Acquire a bounded in-process lock for the configured one-worker topology."""

    with _user_processing_locks_guard:
        entry = _user_processing_locks.get(wa_id)
        if entry:
            lock, references = entry
            _user_processing_locks[wa_id] = (lock, references + 1)
        else:
            lock = Lock()
            _user_processing_locks[wa_id] = (lock, 1)

    acquired = lock.acquire(timeout=INBOUND_USER_LOCK_TIMEOUT_SECONDS)
    if acquired:
        return lock

    with _user_processing_locks_guard:
        current_lock, references = _user_processing_locks.get(
            wa_id,
            (lock, 1),
        )
        if references <= 1:
            _user_processing_locks.pop(wa_id, None)
        else:
            _user_processing_locks[wa_id] = (
                current_lock,
                references - 1,
            )
    return None


def _release_user_processing_lock(wa_id: str, lock: Lock | None) -> None:
    if lock is None:
        return

    lock.release()
    with _user_processing_locks_guard:
        current = _user_processing_locks.get(wa_id)
        if not current or current[0] is not lock:
            return
        references = current[1] - 1
        if references <= 0:
            _user_processing_locks.pop(wa_id, None)
        else:
            _user_processing_locks[wa_id] = (lock, references)


def claim_inbound_message(db, message_id: str | None) -> str:
    """Return CLAIMED, DONE, or BUSY for a durable inbound message ID."""

    if not message_id:
        return "CLAIMED"

    now = utc_now()
    lease_expires_at = now + timedelta(
        seconds=INBOUND_MESSAGE_LEASE_SECONDS
    )
    expires_at = now + timedelta(days=PROCESSED_MESSAGE_TTL_DAYS)

    event = (
        db.query(InboundMessageEvent)
        .filter(InboundMessageEvent.message_id == message_id)
        .with_for_update()
        .first()
    )
    if event:
        if event.status == "DONE":
            return "DONE"
        if (
            event.status == "PROCESSING"
            and event.lease_expires_at
            and event.lease_expires_at > now
        ):
            return "BUSY"

        event.status = "PROCESSING"
        event.attempts = (event.attempts or 0) + 1
        event.last_error = None
        event.lease_expires_at = lease_expires_at
        event.expires_at = expires_at
        db.commit()
        return "CLAIMED"

    event = InboundMessageEvent(
        message_id=message_id,
        status="PROCESSING",
        attempts=1,
        lease_expires_at=lease_expires_at,
        expires_at=expires_at,
    )
    db.add(event)
    try:
        db.commit()
        return "CLAIMED"
    except IntegrityError:
        db.rollback()
        concurrent = (
            db.query(InboundMessageEvent)
            .filter(InboundMessageEvent.message_id == message_id)
            .first()
        )
        if concurrent and concurrent.status == "DONE":
            return "DONE"
        return "BUSY"


def finish_inbound_message(message_id: str | None) -> bool:
    if not message_id:
        return True

    db = get_db()
    try:
        event = (
            db.query(InboundMessageEvent)
            .filter(InboundMessageEvent.message_id == message_id)
            .first()
        )
        if not event:
            return False
        now = utc_now()
        event.status = "DONE"
        event.last_error = None
        event.lease_expires_at = None
        event.processed_at = now
        event.expires_at = now + timedelta(days=PROCESSED_MESSAGE_TTL_DAYS)
        db.commit()
        return True
    except Exception:
        db.rollback()
        logger.exception(
            "Unable to complete inbound message claim | request_id=%s",
            getattr(g, "request_id", "unknown"),
        )
        return False
    finally:
        db.close()


def fail_inbound_message(
    message_id: str | None,
    reason: str,
) -> None:
    if not message_id:
        return

    db = get_db()
    try:
        event = (
            db.query(InboundMessageEvent)
            .filter(InboundMessageEvent.message_id == message_id)
            .first()
        )
        if event and event.status != "DONE":
            event.status = "FAILED"
            event.last_error = reason[:500]
            event.lease_expires_at = None
            event.expires_at = utc_now() + timedelta(
                days=PROCESSED_MESSAGE_TTL_DAYS
            )
            db.commit()
    except Exception:
        db.rollback()
        logger.exception(
            "Unable to fail inbound message claim | request_id=%s",
            getattr(g, "request_id", "unknown"),
        )
    finally:
        db.close()


def complete_inbound_after_delivery_failure(
    db,
    message_id: str | None,
    failure: WhatsAppDeliveryError,
) -> tuple[bool, int | None]:
    """Finish business processing and durably defer only a safe failed send."""

    if not message_id or not failure.operation or not failure.payload:
        return False, None

    try:
        event = (
            db.query(InboundMessageEvent)
            .filter(InboundMessageEvent.message_id == message_id)
            .with_for_update()
            .first()
        )
        if not event:
            return False, None

        job_id = None
        if failure.retryable:
            delivery_payload = dict(failure.payload)
            delivery_payload["operation"] = failure.operation
            message_digest = hashlib.sha256(message_id.encode()).hexdigest()
            job = enqueue_job(
                db,
                CONVERSATION_DELIVERY_KIND,
                delivery_payload,
                dedupe_key=f"inbound-delivery:{message_digest}",
            )
            job_id = job.id

        now = utc_now()
        event.status = "DONE"
        event.lease_expires_at = None
        event.processed_at = now
        event.expires_at = now + timedelta(days=PROCESSED_MESSAGE_TTL_DAYS)
        if failure.retryable:
            outcome = "OutboundDeliveryQueued"
        elif failure.ambiguous:
            outcome = "OutboundDeliveryAmbiguousNotRetried"
        else:
            outcome = "OutboundDeliveryRejected"
        event.last_error = f"{outcome}:{failure.error}"[:500]
        # This single transaction preserves any state mutation made immediately
        # before the failed send, the terminal inbox claim, and its retry job.
        db.commit()
        return True, job_id
    except Exception:
        db.rollback()
        logger.exception(
            "Unable to persist failed outbound delivery | request_id=%s",
            getattr(g, "request_id", "unknown"),
        )
        return False, None


# =================================================
# Name
# =================================================

BUSINESS_KEYWORDS = {"pvt", "ltd", "limited", "company", "llp", "inc", "com", "in", "gov"}

def normalize_name(raw: str):
    if not raw:
        return None

    # Normalize unicode (removes zero-width chars)
    name = unicodedata.normalize("NFKC", raw)

    # Remove leading/trailing spaces & punctuation
    name = name.strip(" .,-")

    # Collapse multiple spaces
    name = re.sub(r"\s+", " ", name)

    # Reject digits
    if re.search(r"\d", name):
        return None

    # Reject forbidden symbols
    if re.search(r"[\/@#!$%^&*_=+<>?{}[\]|\\]", name):
        return None

    # Allow only letters, spaces and dot
    if not re.fullmatch(r"[^\W\d_][\w\s.'-]*", name, re.UNICODE):
        return None

    # Reject business names
    lowered = name.lower()
    for word in BUSINESS_KEYWORDS:
        if word in lowered.split():
            return None

    # Optional: Title Case
    name = name.title()

    # Minimum length after cleanup
    if len(name) < 2:
        return None

    return name


def is_booking_intent(text: str) -> bool:
    """Match an explicit booking command without hijacking normal AI questions."""

    normalized = re.sub(r"[^a-z\s]", " ", (text or "").lower())
    normalized = " ".join(normalized.split())
    return normalized in BOOKING_KEYWORDS


def parse_advocate_intake(text: str) -> dict[str, str] | None:
    """Validate and parse the structured intake created by the public site."""

    normalized = unicodedata.normalize("NFKC", str(text or ""))
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not 1 <= len(normalized) <= 2_000:
        return None

    pattern = re.compile(
        rf"{re.escape(ADVOCATE_INTAKE_PREFIX)}\n\n"
        r"Category:\s*(?P<category>[^\n]{1,100})\n"
        r"Preferred language:\s*(?P<language>[^\n]{1,30})\n"
        r"Known timing:\s*(?P<timing>[^\n]{1,100})\n"
        r"Question summary:\s*(?P<summary>[\s\S]{5,600})\n\n"
        rf"{re.escape(ADVOCATE_INTAKE_NOTICE)}",
        re.IGNORECASE,
    )
    match = pattern.fullmatch(normalized)
    if not match:
        return None

    category_lookup = {
        value.casefold(): value for value in ADVOCATE_INTAKE_CATEGORIES
    }
    timing_lookup = {
        value.casefold(): value for value in ADVOCATE_INTAKE_TIMINGS
    }
    category = category_lookup.get(match.group("category").strip().casefold())
    language = match.group("language").strip().casefold()
    timing = timing_lookup.get(match.group("timing").strip().casefold())
    summary = match.group("summary").strip()
    if (
        category is None
        or language not in ADVOCATE_INTAKE_LANGUAGES
        or timing is None
        or not 5 <= len(summary) <= 600
    ):
        return None

    return {
        "category": category,
        "language": ADVOCATE_INTAKE_LANGUAGES[language],
        "timing": timing,
        "summary": summary,
        "message": normalized,
    }


def masked_identifier(value: str) -> str:
    value = str(value or "")
    if len(value) <= 6:
        return "***"
    return f"{value[:3]}***{value[-2:]}"


def _valid_whatsapp_message_id(value) -> bool:
    return bool(
        isinstance(value, str)
        and 1 <= len(value) <= 255
        and value == value.strip()
        and not any(character.isspace() for character in value)
        and all(ord(character) >= 32 for character in value)
    )


def _valid_whatsapp_sender(value: str) -> bool:
    return bool(re.fullmatch(r"\+?[0-9]{6,32}", str(value or "")))


def extract_whatsapp_messages(payload: dict) -> list[tuple[dict, dict, str]]:
    """Flatten Meta's batched entry/change/message envelope safely."""

    envelopes: list[tuple[dict, dict, str]] = []
    for entry in payload.get("entry", []) if isinstance(payload, dict) else []:
        for change in entry.get("changes", []) if isinstance(entry, dict) else []:
            value = change.get("value", {}) if isinstance(change, dict) else {}
            if not isinstance(value, dict):
                continue
            contacts = value.get("contacts") or []
            contact_wa_id = ""
            if contacts and isinstance(contacts[0], dict):
                contact_wa_id = str(contacts[0].get("wa_id") or "")
            for message in value.get("messages") or []:
                if not isinstance(message, dict):
                    continue
                wa_id = str(message.get("from") or contact_wa_id)
                if wa_id:
                    envelopes.append((value, message, wa_id))
    return envelopes


def clear_booking_draft(user) -> None:
    user.temp_date = None
    user.temp_slot = None
    user.last_payment_link = None


def send_home(wa_id, user) -> None:
    if document_studio_available(user):
        send_list_picker(
            wa_id,
            header=t(user, "home_service_header"),
            body=t(user, "home_menu"),
            section_title=t(user, "home_service_section"),
            rows=document_home_rows(user, t),
        )
        return
    send_buttons(
        wa_id,
        t(user, "home_menu"),
        home_buttons(user),
    )


def send_more_options(wa_id, user) -> None:
    send_list_picker(
        wa_id,
        header=t(user, "more_menu_header"),
        body=t(user, "more_menu_body"),
        section_title=t(user, "more_menu_section"),
        rows=more_menu_rows(user),
    )


def send_document_studio_home(wa_id, user) -> None:
    body = t(user, "document_landing_body")
    if beta_mode_enabled():
        body = t(user, "document_beta_overview", overview=body)
    send_list_picker(
        wa_id,
        header=t(user, "document_landing_header"),
        body=body,
        section_title=t(user, "document_landing_section"),
        rows=document_landing_rows(user, t),
    )


def send_cheque_notice_intake_flow(wa_id, user, order) -> None:
    if (
        not cheque_notice_beta_enabled(
            environment=ENV,
            staging_uat_enabled=CHEQUE_NOTICE_STAGING_UAT_ENABLED,
        )
        or not WHATSAPP_CHEQUE_NOTICE_FLOW_ID.isdigit()
        or (
            ENV == "production"
            and WHATSAPP_CHEQUE_NOTICE_FLOW_MODE != "published"
        )
        or order.state != "INTAKE"
    ):
        raise ChequeNoticeFlowError("cheque_notice_beta_not_configured")
    token = issue_notice_flow_token(order)
    send_flow(
        wa_id,
        flow_id=WHATSAPP_CHEQUE_NOTICE_FLOW_ID,
        flow_token=token,
        flow_action="data_exchange",
        mode=WHATSAPP_CHEQUE_NOTICE_FLOW_MODE,
        header=t(user, "document_cheque_flow_header"),
        body=t(user, "document_cheque_flow_body"),
        cta=t(user, "document_cheque_flow_cta"),
        footer=t(user, "document_cheque_flow_footer"),
    )


def send_document_question(wa_id, user, order) -> None:
    question = current_document_question(order, user, t)
    options = list(question.get("options") or ())
    progress = t(
        user,
        "document_section_progress",
        number=question["section_number"],
        total=question["section_total"],
        section=question["section_title"],
    )
    body = (
        f"{progress}\n\n{question['prompt']}\n\n"
        f"{t(user, 'document_save_hint')}"
    )
    if len(options) <= 2:
        buttons = [
            {
                "id": f"doc_answer::{question['key']}::{code}",
                "title": str(label)[:20],
            }
            for code, label in options
        ]
        buttons.append(
            {
                "id": DOCUMENT_STUDIO_IDS["save"],
                "title": t(user, "document_save_exit")[:20],
            }
        )
        send_buttons(wa_id, body, buttons)
    else:
        rows = [
            {
                "id": f"doc_answer::{question['key']}::{code}",
                "title": str(label)[:24],
                "description": t(user, "document_select_answer_desc"),
            }
            for code, label in options
        ]
        rows.append(
            {
                "id": DOCUMENT_STUDIO_IDS["save"],
                "title": t(user, "document_save_exit")[:24],
                "description": t(user, "document_save_exit_desc")[:72],
            }
        )
        send_list_picker(
            wa_id,
            header=str(question["section_title"])[:60],
            body=body,
            section_title=t(user, "document_answer_options")[:24],
            rows=rows,
        )


def send_document_edit_sections(wa_id, user) -> None:
    send_list_picker(
        wa_id,
        header=t(user, "document_edit_section_header")[:60],
        body=t(user, "document_edit_section_body"),
        section_title=t(user, "document_edit_section_title")[:24],
        rows=document_edit_section_rows(user, t),
    )


def send_document_review(wa_id, user, order) -> None:
    send_text(
        wa_id,
        document_review_message(order, user, t),
    )
    send_buttons(
        wa_id,
        t(user, "document_review_confirm_prompt"),
        [
            {
                "id": DOCUMENT_STUDIO_IDS["confirm"],
                "title": t(user, "document_uat_confirm")[:20],
            },
            {
                "id": DOCUMENT_STUDIO_IDS["edit"],
                "title": t(user, "document_uat_edit")[:20],
            },
            {
                "id": DOCUMENT_STUDIO_IDS["cancel"],
                "title": t(user, "document_uat_cancel")[:20],
            },
        ],
    )


def send_language_picker(wa_id, user) -> None:
    send_buttons(
        wa_id,
        t(user, "welcome", case_id=user.case_id),
        [
            {"id": "lang_en", "title": "English"},
            {"id": "lang_hi", "title": "Hindi / Hinglish"},
            {"id": "lang_mr", "title": "मराठी"},
        ],
    )


def begin_ai_consent(db, user, wa_id) -> None:
    user.ai_enabled = False
    user.flow_state = ASK_AI_CONSENT
    db.commit()
    send_buttons(
        wa_id,
        t(
            user,
            "ai_consent_prompt",
            policy_version=AI_CONSENT_VERSION,
            privacy_url=PRIVACY_POLICY_URL or "N/A",
        ),
        [
            {"id": BTN_AI_CONSENT, "title": t(user, "ai_consent_accept")},
            {"id": BTN_AI_DECLINE, "title": t(user, "ai_consent_decline")},
        ],
    )


def record_user_consent(
    db,
    user,
    *,
    purpose: str,
    policy_version: str,
) -> UserConsent:
    consent = (
        db.query(UserConsent)
        .filter(
            UserConsent.user_id == user.id,
            UserConsent.purpose == purpose,
            UserConsent.policy_version == policy_version,
        )
        .first()
    )
    if not consent:
        consent = UserConsent(
            user_id=user.id,
            purpose=purpose,
            policy_version=policy_version,
            source="whatsapp",
        )
        db.add(consent)
    consent.granted = True
    consent.consented_at = utc_now()
    consent.revoked_at = None
    db.flush()
    return consent


_CASE_BRIEF_DOCUMENTS = {
    "1": "Notice or legal letter",
    "2": "Agreement or contract",
    "3": "Receipt or payment proof",
    "4": "Court or police papers",
    "5": "Identity or address proof",
    "6": "Other relevant document",
}


def _latest_unattached_case_brief(db, user) -> CaseBrief | None:
    return (
        db.query(CaseBrief)
        .filter(
            CaseBrief.user_id == user.id,
            CaseBrief.booking_id.is_(None),
            CaseBrief.status.in_(("DRAFT", "CONFIRMED")),
        )
        .order_by(CaseBrief.created_at.desc(), CaseBrief.id.desc())
        .first()
    )


def _cancel_unattached_case_briefs(db, user) -> None:
    briefs = (
        db.query(CaseBrief)
        .filter(
            CaseBrief.user_id == user.id,
            CaseBrief.booking_id.is_(None),
            CaseBrief.status.in_(("DRAFT", "CONFIRMED")),
        )
        .all()
    )
    for brief in briefs:
        brief.status = "CANCELLED"


def _paid_case_brief(db, user) -> CaseBrief | None:
    booking = latest_booking_with_statuses(
        db,
        user.whatsapp_id,
        (BookingStatus.PAID,),
    )
    if not booking:
        return None
    return (
        db.query(CaseBrief)
        .filter(CaseBrief.booking_id == booking.id)
        .first()
    )


def begin_case_brief(db, user, wa_id) -> CaseBrief:
    _cancel_unattached_case_briefs(db, user)
    brief = CaseBrief(
        user_id=user.id,
        status="DRAFT",
        preferred_language=str(user.language or "en")[:32],
        documents_json="[]",
    )
    db.add(brief)
    user.flow_state = ASK_BRIEF_SUMMARY
    db.commit()
    send_text(wa_id, t(user, "brief_summary_prompt"))
    return brief


def send_case_brief_stage(db, user, wa_id, brief) -> None:
    user.flow_state = ASK_BRIEF_STAGE
    db.commit()
    send_list_picker(
        wa_id,
        header=t(user, "brief_stage_header"),
        body=t(user, "brief_stage_body"),
        section_title=t(user, "brief_stage_section"),
        rows=[
            {
                "id": "brief_stage::notice",
                "title": t(user, "brief_stage_notice")[:24],
                "description": t(user, "brief_stage_notice_desc")[:72],
            },
            {
                "id": "brief_stage::pre_litigation",
                "title": t(user, "brief_stage_pre_litigation")[:24],
                "description": t(
                    user, "brief_stage_pre_litigation_desc"
                )[:72],
            },
            {
                "id": "brief_stage::court",
                "title": t(user, "brief_stage_court")[:24],
                "description": t(user, "brief_stage_court_desc")[:72],
            },
            {
                "id": "brief_stage::appeal",
                "title": t(user, "brief_stage_appeal")[:24],
                "description": t(user, "brief_stage_appeal_desc")[:72],
            },
            {
                "id": "brief_stage::other",
                "title": t(user, "brief_stage_other")[:24],
                "description": t(user, "brief_stage_other_desc")[:72],
            },
        ],
    )


def send_case_brief_urgency(db, user, wa_id) -> None:
    user.flow_state = ASK_BRIEF_URGENCY
    db.commit()
    send_buttons(
        wa_id,
        t(user, "brief_urgency_prompt"),
        [
            {
                "id": "brief_urgency::standard",
                "title": t(user, "brief_urgency_standard")[:20],
            },
            {
                "id": "brief_urgency::time_sensitive",
                "title": t(user, "brief_urgency_time_sensitive")[:20],
            },
            {
                "id": "brief_urgency::immediate_safety",
                "title": t(user, "brief_urgency_safety")[:20],
            },
        ],
    )


def _case_brief_documents(brief) -> list[str]:
    try:
        values = json.loads(brief.documents_json or "[]")
    except (TypeError, ValueError):
        values = []
    return [str(value) for value in values] if isinstance(values, list) else []


def send_minimum_case_brief_review(db, user, wa_id, brief) -> None:
    user.flow_state = REVIEW_CASE_BRIEF
    db.commit()
    send_text(
        wa_id,
        t(
            user,
            "brief_minimum_review",
            summary=brief.issue_summary or "N/A",
            urgency=brief.urgency or "N/A",
            deadline=brief.important_dates or "None disclosed",
            safety=brief.safety_concerns or t(user, "brief_safety_not_assessed"),
        ),
    )
    send_buttons(
        wa_id,
        t(
            user,
            "brief_consent_prompt",
            consent_version=CASE_BRIEF_CONSENT_VERSION,
            privacy_url=PRIVACY_POLICY_URL or "N/A",
        ),
        [
            {
                "id": BTN_BRIEF_CONFIRM,
                "title": t(user, "brief_confirm")[:20],
            },
            {"id": BTN_BRIEF_EDIT, "title": t(user, "brief_edit")[:20]},
            {
                "id": BTN_BRIEF_CANCEL,
                "title": t(user, "brief_cancel")[:20],
            },
        ],
    )


def send_case_brief_review(
    db,
    user,
    wa_id,
    brief,
    *,
    flow_state=REVIEW_CASE_BRIEF,
) -> None:
    user.flow_state = flow_state
    db.commit()
    documents = _case_brief_documents(brief)
    # Keep the factual brief separate from the interactive consent message.
    # WhatsApp limits interactive button bodies to 1,024 characters; a long
    # client narrative must never push the consent terms out of that limit.
    send_text(
        wa_id,
        t(
            user,
            "brief_review",
            summary=brief.issue_summary or "N/A",
            stage=brief.legal_stage or "N/A",
            dates=brief.important_dates or "N/A",
            outcome=brief.desired_outcome or "N/A",
            urgency=brief.urgency or "N/A",
            safety=brief.safety_concerns or t(user, "brief_safety_not_assessed"),
            documents=", ".join(documents) if documents else "None",
            opposing_party=brief.opposing_party or "None disclosed",
        ),
    )
    buttons = (
        [
            {
                "id": BTN_PREP_BRIEF_CONFIRM,
                "title": t(user, "brief_preparation_confirm")[:20],
            },
            {
                "id": BTN_PREP_BRIEF_EDIT,
                "title": t(user, "brief_edit")[:20],
            },
            {
                "id": BTN_PREP_BRIEF_SKIP,
                "title": t(user, "brief_preparation_skip")[:20],
            },
        ]
        if flow_state == REVIEW_PREP_CASE_BRIEF
        else [
            {
                "id": BTN_BRIEF_CONFIRM,
                "title": t(user, "brief_confirm")[:20],
            },
            {"id": BTN_BRIEF_EDIT, "title": t(user, "brief_edit")[:20]},
            {
                "id": BTN_BRIEF_CANCEL,
                "title": t(user, "brief_cancel")[:20],
            },
        ]
    )
    send_buttons(
        wa_id,
        (
            t(user, "brief_preparation_review_prompt")
            if flow_state == REVIEW_PREP_CASE_BRIEF
            else t(
                user,
                "brief_consent_prompt",
                consent_version=CASE_BRIEF_CONSENT_VERSION,
                privacy_url=PRIVACY_POLICY_URL or "N/A",
            )
        ),
        buttons,
    )


def begin_paid_brief_preparation(db, user, wa_id) -> bool:
    brief = _paid_case_brief(db, user)
    if not brief:
        user.flow_state = PAYMENT_CONFIRMED
        db.commit()
        send_text(wa_id, t(user, "brief_preparation_unavailable"))
        return False
    if brief.status == "PREPARED":
        user.flow_state = PAYMENT_CONFIRMED
        db.commit()
        send_text(wa_id, t(user, "brief_preparation_already_complete"))
        return True

    if not brief.legal_stage:
        send_case_brief_stage(db, user, wa_id, brief)
    elif not brief.important_dates:
        user.flow_state = ASK_BRIEF_DATES
        db.commit()
        send_text(wa_id, t(user, "brief_preparation_dates_prompt"))
    elif not brief.desired_outcome:
        user.flow_state = ASK_BRIEF_OUTCOME
        db.commit()
        send_text(wa_id, t(user, "brief_preparation_outcome_prompt"))
    elif not brief.opposing_party:
        user.flow_state = ASK_BRIEF_DOCUMENTS
        db.commit()
        send_text(wa_id, t(user, "brief_documents_prompt"))
    else:
        send_case_brief_review(
            db,
            user,
            wa_id,
            brief,
            flow_state=REVIEW_PREP_CASE_BRIEF,
        )
    return True


def _parse_case_brief_documents(value: str) -> list[str] | None:
    normalized = re.sub(r"\s+", "", str(value or ""))
    if normalized == "0":
        return []
    if not re.fullmatch(r"[1-6](,[1-6]){0,5}", normalized):
        return None
    choices = list(dict.fromkeys(normalized.split(",")))
    return [_CASE_BRIEF_DOCUMENTS[choice] for choice in choices]


def _attach_confirmed_case_brief(db, user, booking) -> None:
    brief = (
        db.query(CaseBrief)
        .filter(
            CaseBrief.user_id == user.id,
            CaseBrief.booking_id.is_(None),
            CaseBrief.status == "CONFIRMED",
        )
        .order_by(CaseBrief.confirmed_at.desc(), CaseBrief.id.desc())
        .first()
    )
    if brief:
        brief.booking_id = booking.id
        brief.updated_at = utc_now()
        db.flush()


def begin_booking_scope_review(db, user, wa_id) -> None:
    user.ai_enabled = False
    _cancel_unattached_case_briefs(db, user)
    clear_booking_draft(user)
    user.flow_state = REVIEW_SERVICE
    db.commit()
    send_buttons(
        wa_id,
        t(user, "booking_scope", amount=BOOKING_PRICE),
        [
            {
                "id": BTN_BOOKING_SCOPE_CONTINUE,
                "title": t(user, "continue_booking"),
            },
            {
                "id": BTN_BOOKING_SCOPE_CANCEL,
                "title": t(user, "back_to_home"),
            },
        ],
    )


def send_booking_review(db, user, wa_id) -> bool:
    brief = _latest_unattached_case_brief(db, user)
    if not brief or not brief.issue_summary:
        user.flow_state = ASK_BRIEF_SUMMARY
        db.commit()
        send_text(wa_id, t(user, "brief_summary_prompt"))
        return False
    review = t(
        user,
        "review_before_payment",
        name=user.name or "N/A",
        category=get_category_label(user.category, user),
        district=user.district_name or "N/A",
        state=user.state_name or "N/A",
        date=format_date_readable(user.temp_date),
        slot=SLOT_MAP.get(user.temp_slot, "N/A"),
        amount=BOOKING_PRICE,
        terms_url=TERMS_OF_SERVICE_URL or "N/A",
        refund_url=REFUND_POLICY_URL or "N/A",
        cancellation_url=CANCELLATION_POLICY_URL or "N/A",
        privacy_url=PRIVACY_POLICY_URL or "N/A",
        policy_version=BOOKING_TERMS_VERSION,
    )
    review += "\n\n" + t(user, "booking_issue_summary", summary=brief.issue_summary)
    review += "\n\n" + t(
        user, "booking_brief_consent", consent_version=CASE_BRIEF_CONSENT_VERSION,
        privacy_url=PRIVACY_POLICY_URL or "N/A",
    )
    if len(review) > TEXT_BODY_MAX:
        # Never offer payment if a complete review cannot be displayed.
        user.flow_state = NORMAL
        db.commit()
        send_text(wa_id, t(user, "booking_review_too_long"))
        return False

    if len(review) > INTERACTIVE_BODY_MAX:
        # A text message allows the complete policy and consent to remain
        # visible when they cannot fit in an interactive-button body.
        send_text(wa_id, review)
        review = t(user, "booking_review_controls")
    user.flow_state = REVIEW_BOOKING
    db.commit()
    send_buttons(
        wa_id,
        review,
        [
            {"id": BTN_REVIEW_PAY, "title": t(user, "pay_now")},
            {
                "id": BTN_REVIEW_EDIT,
                "title": t(user, "booking_edit"),
            },
            {"id": BTN_REVIEW_CANCEL, "title": t(user, "cancel_booking")},
        ],
    )
    return True


def send_pending_payment_options(user, wa_id, booking=None) -> None:
    """Keep a pending payer oriented without discarding their payment link."""

    payment_link = user.last_payment_link
    if not payment_link and booking is not None:
        # The provider short URL is intentionally stored only on the user.
        # A missing URL therefore routes the user to support instead of
        # creating a second booking/payment request.
        send_buttons(
            wa_id,
            t(user, "payment_link_error"),
            [
                {
                    "id": MORE_MENU_IDS["status"],
                    "title": t(user, "check_payment_status"),
                },
                {
                    "id": "payment_help",
                    "title": t(user, "payment_help"),
                },
            ],
        )
        return

    if payment_link:
        send_text(
            wa_id,
            f"💳 {t(user, 'payment_link_text')}\n{payment_link}",
        )
    send_buttons(
        wa_id,
        t(user, "payment_waiting_help"),
        [
            {
                "id": MORE_MENU_IDS["status"],
                "title": t(user, "check_payment_status"),
            },
            {
                "id": "payment_help",
                "title": t(user, "payment_help"),
            },
        ],
    )


def send_available_dates(db, user, wa_id) -> bool:
    rows = generate_dates_calendar(skip_today=False, db=db)
    if not rows:
        send_text(wa_id, t(user, "no_slots"))
        return False
    send_list_picker(
        wa_id,
        header=t(user, "select_date"),
        body=t(user, "available_dates"),
        rows=rows,
        section_title=t(user, "next_7_days"),
    )
    return True


def send_available_slots(db, user, wa_id, date_str: str) -> bool:
    rows = generate_slots_calendar(date_str, db=db)
    if not rows:
        send_text(wa_id, t(user, "no_slots"))
        return False
    readable_date = format_date_readable(date_str)
    for row in rows:
        row["description"] = t(user, "available_on", date=readable_date)
    send_list_picker(
        wa_id,
        header=f"{t(user, 'select_slot')} {readable_date}",
        body=t(user, "available_slots"),
        rows=rows,
        section_title=t(user, "time_slots"),
    )
    return True


def feedback_rows(user, booking_id=None) -> list[dict[str, str]]:
    labels = {
        5: "5 ⭐ Excellent",
        4: "4 ⭐ Good",
        3: "3 ⭐ Okay",
        2: "2 ⭐ Needs work",
        1: "1 ⭐ Poor",
    }
    rows = [
        {
            "id": f"feedback::{booking_id}::{rating}" if booking_id else f"feedback::{rating}",
            "title": label,
            "description": t(user, "feedback_row_desc"),
        }
        for rating, label in labels.items()
    ]
    rows.append({"id": "feedback_skip", "title": t(user, "feedback_skip"), "description": ""})
    return rows

# =================================================
# CATEGORY & SUB-CATEGORY HELPERS
# =================================================

def send_category_list(wa_id, user):
    rows = [
        {
            "id": f"cat_{category.lower().replace(' ', '_').replace('&', 'and')}",
            "title": get_category_label(category, user),
        }
        for category in CATEGORY_SUBCATEGORIES.keys()
    ]

    send_list_picker(
        wa_id,
        header=t(user, "select_category"),
        body=t(user, "choose_category"),
        section_title=t(user, "select_category"),
        rows=rows,
    )

def send_subcategory_list(db, wa_id, user, category):
    """
    Sends sub-categories strictly from CATEGORY_SUBCATEGORIES.
    Adds 'General Legal Query' when the WhatsApp row limit permits it.
    Category MUST be canonical key like: banking_and_finance
    """

    # ===============================
    # SAFETY GUARD — NEVER CRASH
    # ===============================
    if not category:
        logger.error(
            "send_subcategory_list called with category=None | wa_id=%s | state=%s",
            masked_identifier(wa_id),
            user.flow_state,
        )
        save_state(db, user, ASK_CATEGORY)
        send_category_list(wa_id, user)
        return

    # ===============================
    # NORMALIZE CATEGORY (DEFENSIVE)
    # ===============================
    # Handle accidental prefixes like "cat_banking_and_finance"
    if category.startswith("cat_"):
        category = category.replace("cat_", "", 1)

    # Display label (safe now)
    category_key = category.replace("_", " ").title()

    # ===============================
    # FETCH SUB-CATEGORIES
    # ===============================
    subcats = CATEGORY_SUBCATEGORIES.get(category_key, []).copy()

    # ✅ Ensure "General Legal Query" always exists
    # WhatsApp list sections allow at most 10 rows. The curated source list
    # retains the important "Not Sure" escape hatch, so add the generic option
    # only when there is capacity and apply a final defensive cap.
    if "General Legal Query" not in subcats and len(subcats) < 10:
        subcats.append("General Legal Query")
    subcats = subcats[:10]

    # ===============================
    # BUILD WHATSAPP ROWS
    # ===============================
    rows = [
        {
            # ID FORMAT: subcat::<category_key>::<subcategory_key>
            "id": (
                "subcat::"
                f"{category}::"
                f"{sub.lower().replace(' ', '_').replace('/', '').replace('(', '').replace(')', '')}"
            ),
            # WhatsApp title limit = 24 chars
            "title": get_subcategory_label(sub, user)[:24],
        }
        for sub in subcats
    ]

    # ===============================
    # SEND LIST PICKER
    # ===============================
    send_list_picker(
        wa_id,
        header=t(user, "select_subcategory"),
        body=t(user, "choose_subcategory"),
        section_title=t(user, "select_subcategory"),
        rows=rows,
    )

def parse_subcategory_id(interactive_id: str):
    """
    Expected format:
    subcat::<category_key>::<subcategory_key>
    Example:
    subcat::banking_and_finance::not_sure_need_guidance
    """
    if not interactive_id.startswith("subcat::"):
        return None, None

    parts = interactive_id.split("::")
    if len(parts) != 3:
        return None, None

    _, category, subcategory = parts
    return category, subcategory

def get_category_label(category_key, user):
    """
    category_key: canonical key (e.g. banking_and_finance)
    """
    lang = user.language or "en"

    display_key = (
        category_key
        .replace("_and_", " & ")
        .replace("_", " ")
        .title()
    )

    return CATEGORY_LABELS.get(display_key, {}).get(lang, display_key)

def get_subcategory_label(subcategory, user):
    lang = user.language or "en"
    return SUBCATEGORY_LABELS.get(subcategory, {}).get(lang, subcategory)
    
def send_payment_receipt_again(db, user, wa_id):
    booking = (
        db.query(Booking)
        .filter(
            Booking.whatsapp_id == wa_id,
            Booking.status.in_(
                (BookingStatus.PAID, BookingStatus.COMPLETED)
            ),
        )
        .order_by(Booking.id.desc())
        .first()
    )

    if not booking:
        send_text(wa_id, t(user, "receipt_none"))
        return

    pdf_path = None
    try:
        pdf_path = generate_pdf_receipt(booking)
        send_payment_receipt_pdf(
            booking.whatsapp_id,
            pdf_path,
            booking_id=booking.id,
        )

        booking.receipt_sent = True
        db.commit()

    except Exception:
        db.rollback()
        logger.exception("Receipt resend failed | booking_id=%s", booking.id)
        send_text(
            wa_id,
            t(user, "receipt_resend_failed")
        )
    finally:
        if pdf_path and os.path.isfile(pdf_path):
            try:
                os.remove(pdf_path)
            except OSError:
                logger.warning(
                    "Temporary receipt cleanup failed | booking_id=%s",
                    booking.id,
                )

def send_verification_screen(db, user, wa_id):
    save_state(db, user, FLOW_VERIFY_DETAILS)
    send_buttons(
        wa_id,
        (
            f"{t(user, 'verify_details')}\n\n"
            f"👤 {user.name}\n"
            f"📍 {user.state_name}\n"
            f"🏙 {user.district_name}"
        ),
        [
            {"id": BTN_DETAILS_OK, "title": t(user, "verified_button")},
            {"id": BTN_DETAILS_EDIT, "title": t(user, "edit_details_button")},
        ],
    )
    
def get_booking_window(booking):
    """
    Returns timezone-aware (booking_start, booking_end) in Asia/Kolkata.
    or (None, None) if booking is invalid
    """

    # 1️⃣ Booking object must exist
    if not booking or not booking.date or not booking.slot_code:
        return None, None

    # 2️⃣ Normalize date
    booking_date = booking.date
    if isinstance(booking_date, str):
        try:
            booking_date = datetime.strptime(
                booking_date, "%Y-%m-%d"
            ).date()
        except ValueError:
            return None, None

    # 3️⃣ Resolve the 24-hour value from the canonical slot map. Parsing
    # "3_4" as an integer would incorrectly produce 03:00 instead of 15:00.
    start_hour = SLOT_START_HOUR.get(booking.slot_code)
    if start_hour is None:
        return None, None

    # 4️⃣ Compute window
    booking_start = datetime.combine(
        booking_date,
        dt_time(start_hour, 0),
        tzinfo=IST,
    )
    booking_end = booking_start + timedelta(hours=1)

    logger.debug(
        "BOOKING_WINDOW | booking_id=%s | date=%s | slot=%s | start=%s | end=%s",
        getattr(booking, "id", None),
        booking.date if booking else None,
        booking.slot_code if booking else None,
        booking_start,
        booking_end,
    )
    
    return booking_start, booking_end


def close_completed_consultation(db, user, wa_id) -> bool:
    """Request feedback only after an operator records actual fulfilment."""

    result = (
        db.query(BookingFulfillment, Booking)
        .join(Booking, Booking.id == BookingFulfillment.booking_id)
        .filter(
            Booking.whatsapp_id == wa_id,
            BookingFulfillment.status == "COMPLETED",
            BookingFulfillment.feedback_requested_at.is_(None),
        )
        .order_by(Booking.id.desc())
        .first()
    )
    if not result:
        return False
    fulfillment, completed_booking = result
    _, booking_end = get_booking_window(completed_booking)
    if booking_end is None or datetime.now(IST) < booking_end:
        return False

    try:
        send_list_picker(
            wa_id,
            header=t(user, "feedback_header"),
            body=t(user, "feedback_prompt"),
            section_title=t(user, "feedback_section"),
            rows=feedback_rows(user, completed_booking.id),
        )
    except WhatsAppDeliveryError as exc:
        if exc.retryable:
            # The webhook failure handler persists these changes together with
            # the queued delivery. Rejected/ambiguous sends stay eligible for
            # another offer on a later message.
            fulfillment.feedback_requested_at = utc_now()
            user.flow_state = ASK_FEEDBACK_RATING
            user.ai_enabled = False
            clear_booking_draft(user)
        raise

    fulfillment.feedback_requested_at = utc_now()
    user.flow_state = ASK_FEEDBACK_RATING
    user.ai_enabled = False
    clear_booking_draft(user)
    db.commit()
    record_event(
        "consultation_completed",
        {"booking_id": completed_booking.id, "category": completed_booking.category},
        user_id=user.id,
    )
    return True

def has_completed_consultation(db, wa_id):
    booking = (
        db.query(Booking)
        .filter(
            Booking.whatsapp_id == wa_id,
            Booking.status.in_(
                (BookingStatus.PAID, BookingStatus.COMPLETED)
            ),
        )
        .order_by(Booking.id.desc())
        .first()
    )

    booking_start, booking_end = get_booking_window(booking)

    # 🔒 HARD SAFETY CHECK — NEVER COMPARE None
    if not booking_start or not booking_end:
        logger.warning(
            "CONSULTATION_CHECK_INVALID | wa_id=%s | booking_id=%s | start=%s | end=%s",
            masked_identifier(wa_id),
            getattr(booking, "id", None),
            booking_start,
            booking_end,
        )
        return False

    now = datetime.now(IST)

    logger.debug(
        "CONSULTATION_CHECK | wa_id=%s | now=%s | booking_end=%s | completed=%s",
        masked_identifier(wa_id),
        now,
        booking_end,
        now > booking_end,
    )

    return now > booking_end

def safe_header(text: str) -> str:
    # WhatsApp list headers do NOT allow markdown
    return (
        text
        .replace("*", "")
        .replace("_", "")
        .replace("~", "")
    )


_EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,63}$"
)


def _valid_email(value: str) -> bool:
    normalized = str(value or "").strip()
    local_part = normalized.partition("@")[0]
    return bool(
        normalized
        and normalized.isascii()
        and len(normalized) <= 254
        and _EMAIL_PATTERN.fullmatch(normalized)
        and not local_part.startswith(".")
        and not local_part.endswith(".")
        and ".." not in local_part
    )


def _valid_ses_region(value: str) -> bool:
    """Accept standard AWS-style region identifiers without hard-coding one."""

    return bool(
        re.fullmatch(
            r"[a-z]{2}(?:-[a-z0-9]+)+-\d+",
            str(value or "").strip(),
        )
    )


def _valid_ses_configuration_set(value: str) -> bool:
    normalized = str(value or "").strip()
    return not normalized or bool(
        re.fullmatch(r"[A-Za-z0-9_-]{1,64}", normalized)
    )


def _valid_https_url(value: str) -> bool:
    try:
        parsed = urlsplit(str(value or "").strip())
    except ValueError:
        return False
    return bool(
        parsed.scheme == "https"
        and parsed.hostname
        and parsed.username is None
        and parsed.password is None
    )


def _valid_fernet_key(value: str) -> bool:
    try:
        decoded = base64.b64decode(
            str(value or "").strip().encode("ascii"),
            altchars=b"-_",
            validate=True,
        )
    except (ValueError, TypeError, UnicodeEncodeError):
        return False
    return len(decoded) == 32


def _valid_legal_review_date(value: str) -> bool:
    normalized = str(value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", normalized):
        return False
    try:
        reviewed_on = datetime.strptime(normalized, "%Y-%m-%d").date()
    except ValueError:
        return False
    return reviewed_on <= datetime.now(IST).date()


def _deployment_configuration_is_valid(
    *,
    payment_mode: str,
    payment_key_prefix: str,
    require_legal_review: bool,
) -> bool:
    required_configuration = (
        ADMIN_TOKEN,
        ADMIN_MFA_ENCRYPTION_KEY,
        SECRET_KEY,
        WHATSAPP_APP_SECRET,
        WHATSAPP_PHONE_ID,
        WHATSAPP_TOKEN,
        WHATSAPP_VERIFY_TOKEN,
        RAZORPAY_KEY_ID,
        RAZORPAY_KEY_SECRET,
        RAZORPAY_WEBHOOK_SECRET,
        AI_SAFETY_IDENTIFIER_SECRET,
        SUPPORT_EMAIL,
        PRIVACY_EMAIL,
        PRIVACY_POLICY_URL,
        TERMS_OF_SERVICE_URL,
        REFUND_POLICY_URL,
        CANCELLATION_POLICY_URL,
        AI_CONSENT_VERSION,
        BOOKING_TERMS_VERSION,
        CASE_BRIEF_CONSENT_VERSION,
        LEGAL_CONTENT_VERSION,
    )
    contact_email_values = (
        SUPPORT_EMAIL,
        PRIVACY_EMAIL,
    )
    email_configuration_ok = bool(
        not EMAIL_NOTIFICATIONS_ENABLED
        or (
            all(
                (
                    AWS_ACCESS_KEY_ID,
                    AWS_SECRET_ACCESS_KEY,
                    SES_CONFIGURATION_SET,
                    SES_FROM_EMAIL,
                    SES_REGION,
                    BOOKING_NOTIFICATION_EMAILS,
                    PAYMENT_RECONCILIATION_EMAILS,
                    SUPPORT_NOTIFICATION_EMAILS,
                )
            )
            and len(AWS_ACCESS_KEY_ID) >= 16
            and len(AWS_SECRET_ACCESS_KEY) >= 32
            and (
                not AWS_SESSION_TOKEN
                or len(AWS_SESSION_TOKEN) >= 16
            )
            and _valid_ses_region(SES_REGION)
            and _valid_ses_configuration_set(SES_CONFIGURATION_SET)
            and all(
                _valid_email(value)
                for value in (
                    SES_FROM_EMAIL,
                    *BOOKING_NOTIFICATION_EMAILS,
                    *PAYMENT_RECONCILIATION_EMAILS,
                    *SUPPORT_NOTIFICATION_EMAILS,
                )
            )
            and all(
                len(set(recipients)) <= 50
                for recipients in (
                    BOOKING_NOTIFICATION_EMAILS,
                    PAYMENT_RECONCILIATION_EMAILS,
                    SUPPORT_NOTIFICATION_EMAILS,
                )
            )
        )
    )
    policy_urls = (
        PRIVACY_POLICY_URL,
        TERMS_OF_SERVICE_URL,
        REFUND_POLICY_URL,
        CANCELLATION_POLICY_URL,
    )
    reviewed_version_is_current = bool(
        LEGAL_CONTENT_REVIEWED_VERSION
        and LEGAL_CONTENT_REVIEWED_VERSION == LEGAL_CONTENT_VERSION
        and _valid_legal_review_date(LEGAL_CONTENT_REVIEWED_ON)
    )
    if require_legal_review:
        legal_review_ok = reviewed_version_is_current
    else:
        legal_review_ok = (
            (
                not LEGAL_CONTENT_REVIEWED_VERSION
                and not LEGAL_CONTENT_REVIEWED_ON
            )
            or reviewed_version_is_current
        )
    bootstrap_password_ok = bool(
        ENV == "production"
        or (ADMIN_PASSWORD and len(ADMIN_PASSWORD) >= 16)
    )
    return bool(
        all(required_configuration)
        and RAZORPAY_MODE == payment_mode
        and RAZORPAY_KEY_ID.startswith(payment_key_prefix)
        and len(RAZORPAY_KEY_ID) >= 16
        and BOOKING_PRICE_CONFIGURED
        and LOG_LEVEL != "DEBUG"
        and not AUTO_CREATE_SCHEMA
        and not ALLOW_INSECURE_WEBHOOKS
        and len(ADMIN_TOKEN) >= 32
        and bootstrap_password_ok
        and _valid_fernet_key(ADMIN_MFA_ENCRYPTION_KEY)
        and len(SECRET_KEY) >= 32
        and len(AI_SAFETY_IDENTIFIER_SECRET) >= 32
        and len(WHATSAPP_APP_SECRET) >= 32
        and (
            not WHATSAPP_APP_SECRET_PREVIOUS
            or len(WHATSAPP_APP_SECRET_PREVIOUS) >= 32
        )
        and len(WHATSAPP_TOKEN) >= 32
        and len(WHATSAPP_VERIFY_TOKEN) >= 16
        and len(RAZORPAY_KEY_SECRET) >= 16
        and len(RAZORPAY_WEBHOOK_SECRET) >= 16
        and (
            not RAZORPAY_WEBHOOK_SECRET_PREVIOUS
            or len(RAZORPAY_WEBHOOK_SECRET_PREVIOUS) >= 16
        )
        and email_configuration_ok
        and WHATSAPP_PHONE_ID.isdigit()
        and all(_valid_email(value) for value in contact_email_values)
        and all(_valid_https_url(value) for value in policy_urls)
        and legal_review_ok
    )


def _production_configuration_is_valid() -> bool:
    catalogue = catalogue_configuration(enabled=DOCUMENT_STUDIO_ENABLED)
    cheque_notice_enabled = (
        CHEQUE_NOTICE_PRODUCT_CODE in catalogue.enabled_product_codes
    )
    cheque_notice_beta_ok = bool(
        not cheque_notice_enabled
        or (
            cheque_notice_beta_enabled(
                environment="production",
                staging_uat_enabled=False,
            )
            and WHATSAPP_CHEQUE_NOTICE_FLOW_ID.isdigit()
            and WHATSAPP_CHEQUE_NOTICE_FLOW_MODE == "published"
            and flow_private_key_is_valid(
                WHATSAPP_CHEQUE_NOTICE_FLOW_PRIVATE_KEY,
                WHATSAPP_CHEQUE_NOTICE_FLOW_PRIVATE_KEY_PASSPHRASE,
            )
        )
    )
    document_studio_ok = bool(
        not DOCUMENT_STUDIO_ENABLED
        or (
            DOCUMENT_STUDIO_CONSENT_VERSION
            and catalogue.ok
            and catalogue.reason_code == "CONFIGURED"
            and DOCUMENT_STUDIO_DAILY_CAPACITY > 0
            and (
                beta_mode_enabled()
                or (
                    DOCUMENT_STUDIO_S3_BUCKET
                    and len(DOCUMENT_STUDIO_S3_ACCESS_KEY_ID) >= 16
                    and len(DOCUMENT_STUDIO_S3_SECRET_ACCESS_KEY) >= 32
                )
            )
            and cheque_notice_beta_ok
        )
    )
    return document_studio_ok and _deployment_configuration_is_valid(
        payment_mode="live",
        payment_key_prefix="rzp_live_",
        require_legal_review=True,
    )


def _staging_configuration_is_valid() -> bool:
    catalogue = catalogue_configuration(enabled=DOCUMENT_STUDIO_ENABLED)
    cheque_notice_enabled = (
        CHEQUE_NOTICE_PRODUCT_CODE in catalogue.enabled_product_codes
    )
    cheque_notice_beta_ok = bool(
        not cheque_notice_enabled
        or (
            cheque_notice_beta_enabled(
                environment="staging",
                staging_uat_enabled=CHEQUE_NOTICE_STAGING_UAT_ENABLED,
            )
            and WHATSAPP_CHEQUE_NOTICE_FLOW_ID.isdigit()
            and WHATSAPP_CHEQUE_NOTICE_FLOW_MODE in {"draft", "published"}
            and flow_private_key_is_valid(
                WHATSAPP_CHEQUE_NOTICE_FLOW_PRIVATE_KEY,
                WHATSAPP_CHEQUE_NOTICE_FLOW_PRIVATE_KEY_PASSPHRASE,
            )
        )
    )
    document_studio_ok = bool(
        not DOCUMENT_STUDIO_ENABLED
        or (
            DOCUMENT_STUDIO_CONSENT_VERSION
            and catalogue.ok
            and catalogue.reason_code == "CONFIGURED"
            and DOCUMENT_STUDIO_DAILY_CAPACITY > 0
            and cheque_notice_beta_ok
        )
    )
    return document_studio_ok and _deployment_configuration_is_valid(
        payment_mode="test",
        payment_key_prefix="rzp_test_",
        require_legal_review=False,
    )


# ===============================
# ROUTES
# ===============================
@app.get("/")
def service_info():
    return jsonify(
        {
            "service": "nyaysetu-bot",
            "status": "running",
            "health": "/health/ready",
        }
    )


@app.get("/health/live")
def health_live():
    return jsonify({"ok": True, "service": "nyaysetu-bot"}), 200


@app.get("/health/ready")
def health_ready():
    database = get_db_health()
    strict_deployment = ENV in {"staging", "production"}
    database_compatible = bool(
        not strict_deployment or database.get("backend") == "postgresql"
    )
    database["deployment_compatible"] = database_compatible
    database["production_compatible"] = bool(
        ENV != "production" or database.get("backend") == "postgresql"
    )
    applied_schema_revision = (
        get_schema_revision() if strict_deployment else None
    )
    schema_ok = (
        applied_schema_revision == EXPECTED_SCHEMA_REVISION
        if strict_deployment
        else True
    )
    if ENV == "production":
        configuration_ok = _production_configuration_is_valid()
    elif ENV == "staging":
        configuration_ok = _staging_configuration_is_valid()
    else:
        configuration_ok = True
    admin_access = None
    if database.get("ok") and schema_ok:
        admin_db = SessionLocal()
        try:
            admin_access = admin_identity_readiness(admin_db)
        except Exception:
            logger.exception("Administrator identity readiness check failed")
            admin_access = {
                "mode": "unavailable",
                "active_named_operators": 0,
                "active_admins": 0,
                "production_compatible": False,
            }
        finally:
            admin_db.close()
        if ENV == "production":
            configuration_ok = bool(
                configuration_ok
                and admin_access["production_compatible"]
            )
    document_release = None
    if (
        DOCUMENT_STUDIO_ENABLED
        and not beta_mode_enabled()
        and database.get("ok")
        and schema_ok
    ):
        release_db = SessionLocal()
        try:
            document_release = release_readiness(release_db)
        except Exception:
            logger.exception("Draft Studio release readiness check failed")
            document_release = {
                "ok": False,
                "reason_code": "RELEASE_CHECK_FAILED",
            }
        finally:
            release_db.close()
        if strict_deployment:
            configuration_ok = bool(
                configuration_ok and document_release["ok"]
            )
    ready = bool(
        database["ok"]
        and database_compatible
        and schema_ok
        and configuration_ok
    )
    return (
        jsonify(
            {
                "ok": ready,
                "environment": ENV,
                "database": database,
                "schema": {
                    "ok": schema_ok,
                    "applied": applied_schema_revision,
                    "expected": EXPECTED_SCHEMA_REVISION,
                },
                "configuration": "ok" if configuration_ok else "incomplete",
                "admin_access": admin_access,
                "email_notifications": {
                    "enabled": EMAIL_NOTIFICATIONS_ENABLED,
                    "mode": (
                        "amazon_ses"
                        if EMAIL_NOTIFICATIONS_ENABLED
                        else "manual_operations"
                    ),
                },
                "document_studio_release": document_release,
            }
        ),
        200 if ready else 503,
    )


@app.route("/webhook", methods=["GET"])
def verify():
    supplied_token = request.args.get("hub.verify_token", "")
    if (
        WHATSAPP_VERIFY_TOKEN
        and supplied_token
        and hmac.compare_digest(supplied_token, WHATSAPP_VERIFY_TOKEN)
    ):
        challenge = request.args.get("hub.challenge")
        if challenge is None:
            return "Invalid challenge", 400
        safe_challenge = html.escape(challenge)
        if safe_challenge != challenge:
            return "Invalid challenge", 400
        return safe_challenge, 200, {"Content-Type": "text/plain; charset=utf-8"}
    return "Invalid token", 403


@app.post("/whatsapp/flows/cheque-notice")
def cheque_notice_flow_endpoint():
    """Process signed and encrypted Meta Flow section exchanges."""

    if not cheque_notice_beta_enabled(
        environment=ENV,
        staging_uat_enabled=CHEQUE_NOTICE_STAGING_UAT_ENABLED,
    ):
        return "Not found", 404
    if is_global_rate_limited():
        return "", 429
    payload = request.get_json(silent=True)
    try:
        decrypted = decrypt_flow_request(
            payload,
            private_key_pem=WHATSAPP_CHEQUE_NOTICE_FLOW_PRIVATE_KEY,
            passphrase=(
                WHATSAPP_CHEQUE_NOTICE_FLOW_PRIVATE_KEY_PASSPHRASE
            ),
        )
    except FlowEncryptionError as exc:
        reason = str(exc)
        status = (
            421
            if reason
            in {
                "flow_private_key_required",
                "invalid_flow_private_key",
                "flow_key_decryption_failed",
            }
            else 400
        )
        logger.warning(
            "WhatsApp Flow decryption rejected | request_id=%s | reason=%s",
            g.request_id,
            reason,
        )
        return "", status

    db = get_db()
    try:
        response = handle_notice_flow_request(db, decrypted.body)
        db.commit()
        encrypted = encrypt_flow_response(
            response,
            aes_key=decrypted.aes_key,
            initial_vector=decrypted.initial_vector,
        )
        return encrypted, 200, {"Content-Type": "text/plain"}
    except ChequeNoticeFlowError as exc:
        db.rollback()
        reason = str(exc)[:80]
        logger.warning(
            "WhatsApp Flow request rejected | request_id=%s | reason=%s",
            g.request_id,
            reason,
        )
        encrypted = encrypt_flow_response(
            {"error_msg": "This secure form is no longer available."},
            aes_key=decrypted.aes_key,
            initial_vector=decrypted.initial_vector,
        )
        return encrypted, 427, {"Content-Type": "text/plain"}
    except Exception:
        db.rollback()
        logger.exception(
            "WhatsApp Flow processing failed | request_id=%s",
            g.request_id,
        )
        return "", 500

@app.route("/webhook", methods=["POST"])
def webhook():
    # -------------------------------------------------
    # SECURITY: verify signatures by default. Local development must opt out.
    # -------------------------------------------------
    signature_required = not (
        ALLOW_INSECURE_WEBHOOKS and ENV in {"development", "test"}
    )
    if signature_required and not verify_whatsapp_signature():
        logger.warning("Invalid WhatsApp signature | request_id=%s", g.request_id)
        return "Forbidden", 403

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "invalid_json"}), 400

    envelopes = extract_whatsapp_messages(payload)
    if not envelopes:
        # Delivery/read status notifications are intentionally acknowledged.
        return jsonify({"status": "ignored"}), 200
    if any(
        not _valid_whatsapp_message_id(message.get("id"))
        or not _valid_whatsapp_sender(wa_id)
        for _, message, wa_id in envelopes
    ):
        # Every user message must have a bounded durable identity and a valid
        # sender before it can create inbox/user rows or trigger a reply.
        return jsonify({"error": "invalid_message_envelope"}), 400

    db = get_db()
    wa_id = "UNKNOWN"
    message_id = None
    processing_lock = None
    try:
        # Expiration uses the same caller-owned session and is bounded to one
        # indexed UPDATE.
        expire_old_pending_bookings(db)

        candidate_ids = [
            message["id"]
            for _, message, _ in envelopes
        ]
        processed_ids = set()
        if candidate_ids:
            processed_ids = {
                row[0]
                for row in (
                    db.query(InboundMessageEvent.message_id)
                    .filter(
                        InboundMessageEvent.message_id.in_(candidate_ids),
                        InboundMessageEvent.status == "DONE",
                    )
                    .all()
                )
            }

        pending_envelopes = [
            envelope
            for envelope in envelopes
            if envelope[1]["id"] not in processed_ids
        ]
        if not pending_envelopes:
            return jsonify({"status": "duplicate_ignored"}), 200

        value, message, wa_id = pending_envelopes[0]
        message_id = message.get("id")
        g.whatsapp_batch_has_more = len(pending_envelopes) > 1

        claim_result = claim_inbound_message(db, message_id)
        if claim_result == "DONE":
            return jsonify({"status": "duplicate_ignored"}), 200
        if claim_result == "BUSY":
            return jsonify({"status": "message_in_progress"}), 503
        g.inbound_message_id = message_id
        g.inbound_message_claimed = bool(message_id)

        processing_lock = _acquire_user_processing_lock(wa_id)
        if processing_lock is None:
            fail_inbound_message(message_id, "UserProcessingLockTimeout")
            return jsonify({"status": "user_processing_busy"}), 503

        # =================================================
        # GLOBAL MAINTENANCE MODE (SAFE & EARLY EXIT)
        # =================================================
        if MAINTENANCE_MODE and message.get("type") in ("text", "interactive"):
            if MAINTENANCE_ADMIN_BYPASS and wa_id == MAINTENANCE_ADMIN_BYPASS:
                logger.info(
                    "Maintenance bypass used | user=%s",
                    masked_identifier(wa_id),
                )
            else:
                now_ts = time_module.time()
                if not should_send_maintenance_notice(wa_id, now_ts):
                    return jsonify({"status": "maintenance_duplicate"}), 200

                maintenance_user = (
                    db.query(User)
                    .filter(User.whatsapp_id == wa_id)
                    .one_or_none()
                )
                if maintenance_user is None:
                    maintenance_user = User(language="en")
                send_text(
                    wa_id,
                    t(maintenance_user, "maintenance_message"),
                )
                return jsonify({"status": "maintenance"}), 200

        user = get_or_create_user(db, wa_id)

        # Apply abuse controls before any menu, support, paid-session, or media
        # branch can trigger database or external-message work. Check the
        # per-user budget first so one sender cannot consume the global budget
        # with traffic that should already have been rejected locally.
        if is_user_rate_limited(wa_id):
            if should_send_rate_limit_notice(
                "user",
                wa_id,
                USER_MSG_WINDOW,
            ):
                send_text(wa_id, t(user, "rate_limit_exceeded"))
            return jsonify({"status": "rate_limited"}), 200
        if is_global_rate_limited():
            if should_send_rate_limit_notice(
                "global",
                wa_id,
                GLOBAL_REQ_WINDOW,
            ):
                send_text(wa_id, t(user, "service_busy"))
            return jsonify({"status": "rate_limited"}), 200

        text_body = ""
        interactive_id = None
        flow_response = None
        flow_response_invalid = False

        if message.get("type") == "text":
            text_body = str((message.get("text") or {}).get("body") or "")
        elif message.get("type") == "interactive":
            interactive = message.get("interactive") or {}
            itype = interactive.get("type")
            if itype == "nfm_reply":
                reply = interactive.get("nfm_reply")
                raw_response = (
                    reply.get("response_json")
                    if isinstance(reply, dict)
                    else None
                )
                try:
                    flow_response = json.loads(str(raw_response or ""))
                except (TypeError, ValueError):
                    flow_response_invalid = True
                if not isinstance(flow_response, dict):
                    flow_response_invalid = True
                    flow_response = None
            else:
                selected = interactive.get(itype) if itype else None
                interactive_id = (
                    str(selected.get("id"))
                    if isinstance(selected, dict) and selected.get("id")
                    else None
                )
                text_body = interactive_id
        else:
            send_text(wa_id, t(user, "unsupported_message_type"))
            return jsonify({"status": "unsupported_message_type"}), 200

        text_body = text_body or ""
        lower_text = text_body.lower().strip()

        if flow_response_invalid:
            send_text(
                wa_id,
                t(user, "document_flow_invalid"),
            )
            return jsonify({"status": "invalid_flow_response"}), 200
        if flow_response is not None:
            try:
                order = cheque_notice_completion_for_user(
                    db,
                    flow_response,
                    user_id=user.id,
                )
            except ChequeNoticeFlowError:
                send_text(
                    wa_id,
                    t(user, "document_flow_expired"),
                )
                return jsonify({"status": "invalid_flow_response"}), 200
            user.flow_state = NORMAL
            db.commit()
            if order.state == "BETA_COMPLETE":
                send_text(
                    wa_id,
                    t(
                        user,
                        "document_cheque_beta_completed",
                        reference=order.public_ref,
                    ),
                )
            elif order.state == "EVIDENCE_PENDING":
                send_text(
                    wa_id,
                    t(
                        user,
                        "document_cheque_triage_saved",
                        reference=order.public_ref,
                    ),
                )
            else:
                send_text(
                    wa_id,
                    t(
                        user,
                        "document_cheque_route_stopped",
                        reference=order.public_ref,
                    ),
                )
            record_event(
                "cheque_notice_intake_completed",
                {
                    "product_code": order.product_code,
                    "result_state": order.state,
                },
                user_id=user.id,
            )
            send_home(wa_id, user)
            return jsonify({"status": "cheque_notice_intake_saved"}), 200

        advocate_intake = (
            parse_advocate_intake(text_body)
            if interactive_id is None
            else None
        )
        advocate_intake_candidate = (
            interactive_id is None
            and unicodedata.normalize("NFKC", text_body)
            .replace("\r\n", "\n")
            .replace("\r", "\n")
            .strip()
            .casefold()
            .startswith(ADVOCATE_INTAKE_PREFIX.casefold())
        )
        if advocate_intake:
            duplicate_cutoff = utc_now() - timedelta(minutes=10)
            support_request = (
                db.query(SupportRequest)
                .filter(
                    SupportRequest.user_id == user.id,
                    SupportRequest.request_type == "ADVOCATE_INTAKE",
                    SupportRequest.message == advocate_intake["message"],
                    SupportRequest.created_at >= duplicate_cutoff,
                )
                .order_by(SupportRequest.id.desc())
                .first()
            )
            job = None
            created = support_request is None
            if created:
                support_request = SupportRequest(
                    user_id=user.id,
                    case_id=user.case_id,
                    request_type="ADVOCATE_INTAKE",
                    subject=(
                        f"Advocate intake: {advocate_intake['category']}"
                    )[:160],
                    message=advocate_intake["message"],
                    sla_due_at=(
                        utc_now() + timedelta(hours=SUPPORT_SLA_HOURS)
                    ),
                )
                db.add(support_request)
                db.flush()
                if (
                    EMAIL_NOTIFICATIONS_ENABLED
                    and SUPPORT_NOTIFICATION_EMAILS
                ):
                    job = enqueue_job(
                        db,
                        "support_notification",
                        {"support_request_id": support_request.id},
                        dedupe_key=(
                            f"support:{support_request.id}:notification"
                        ),
                    )

            user.language = advocate_intake["language"]
            user.welcome_sent = True
            preserve_payment_flow = user.flow_state in {
                WAITING_PAYMENT,
                PAYMENT_CONFIRMED,
            }
            if not preserve_payment_flow:
                user.flow_state = NORMAL
            db.commit()

            ticket_id = f"NSH-{support_request.id:06d}"
            send_text(
                wa_id,
                t(user, "advocate_intake_saved", ticket_id=ticket_id),
            )
            if created:
                record_event(
                    "advocate_intake_created",
                    {
                        "category": advocate_intake["category"],
                        "timing": advocate_intake["timing"],
                    },
                    user_id=user.id,
                )
            if job:
                submit_outbox_job(job.id)
            if not preserve_payment_flow:
                send_home(wa_id, user)
            return jsonify(
                {
                    "status": (
                        "advocate_intake_recorded"
                        if created
                        else "advocate_intake_already_recorded"
                    )
                }
            ), 200

        if advocate_intake_candidate:
            # Do not silently reinterpret a malformed website hand-off as a
            # normal legal question. No support record is created here.
            send_text(wa_id, t(user, "advocate_intake_invalid"))
            send_home(wa_id, user)
            return jsonify({"status": "advocate_intake_invalid"}), 200

        feedback_eligible_state = user.flow_state == NORMAL
        if user.flow_state == PAYMENT_CONFIRMED:
            most_recent_booking = latest_booking(db, wa_id)
            paid_bookings = db.query(Booking).filter(
                Booking.whatsapp_id == wa_id, Booking.status == BookingStatus.PAID
            ).all()
            active_paid_booking = any(
                end is not None and datetime.now(IST) <= end
                for _, end in (get_booking_window(booking) for booking in paid_bookings)
            )
            feedback_eligible_state = bool(
                most_recent_booking
                and most_recent_booking.status == BookingStatus.COMPLETED
                and not active_paid_booking
            )
        if feedback_eligible_state and not interactive_id and close_completed_consultation(db, user, wa_id):
            return jsonify({"status": "ok"}), 200

        if user.flow_state in {ASK_FEEDBACK_RATING, ASK_FEEDBACK_COMMENT} and (
            interactive_id in set(HOME_BUTTON_IDS.values()) | {BTN_BOOK_CONSULT, BTN_ASK_AI, "book_now"}
            or lower_text in HOME_KEYWORDS
        ):
            user.flow_state = NORMAL
            db.commit()

        # =================================================
        # PERSISTENT HOME & SELF-SERVICE NAVIGATION
        # =================================================
        if user.flow_state == ASK_SUPPORT_MESSAGE and (
            interactive_id in {HOME_BUTTON_IDS["book"], BTN_BOOK_CONSULT, "book_now"}
            or (not interactive_id and is_booking_intent(lower_text))
        ):
            # Explicit navigation is not a support description. Reuse the
            # booking-menu handler below so pending/paid booking guards apply.
            user.flow_state = NORMAL
            if not interactive_id:
                interactive_id = HOME_BUTTON_IDS["book"]
            db.commit()

        if user.welcome_sent and lower_text in HOME_KEYWORDS:
            if user.flow_state in {
                ASK_SUPPORT_MESSAGE,
                DOCUMENT_STUDIO_QUESTION,
                DOCUMENT_STUDIO_REVIEW,
                DOCUMENT_NOTICE_FLOW_PENDING,
            }:
                # Leave support or a document conversation when returning home;
                # any saved document draft remains resumable.
                user.flow_state = NORMAL
                db.commit()
            send_home(wa_id, user)
            return jsonify({"status": "ok"}), 200

        if (
            interactive_id == HOME_BUTTON_IDS["documents"]
            or lower_text in DOCUMENT_STUDIO_KEYWORDS
        ):
            if not document_studio_available(user):
                send_text(wa_id, t(user, "document_studio_unavailable"))
                send_home(wa_id, user)
                return jsonify({"status": "document_studio_unavailable"}), 200
            user.flow_state = NORMAL
            db.commit()
            send_document_studio_home(wa_id, user)
            record_event("document_studio_opened", user_id=user.id)
            return jsonify({"status": "ok"}), 200

        if interactive_id == DOCUMENT_STUDIO_IDS["back"]:
            user.flow_state = NORMAL
            db.commit()
            send_home(wa_id, user)
            return jsonify({"status": "ok"}), 200

        if interactive_id == DOCUMENT_STUDIO_IDS["create"]:
            if not document_studio_available(user):
                send_text(wa_id, t(user, "document_studio_unavailable"))
                return jsonify({"status": "document_studio_unavailable"}), 200
            user.flow_state = document_product_selection_state(0)
            db.commit()
            send_list_picker(
                wa_id,
                header=t(user, "document_product_header"),
                body=t(user, "document_product_body"),
                section_title=t(user, "document_product_section"),
                rows=document_product_rows(user, t),
            )
            return jsonify({"status": "ok"}), 200

        requested_document_page = parse_document_product_page_id(
            interactive_id
        )
        if requested_document_page is not None:
            user.flow_state = document_product_selection_state(
                requested_document_page
            )
            db.commit()
            send_list_picker(
                wa_id,
                header=t(user, "document_product_header"),
                body=t(user, "document_product_body"),
                section_title=t(user, "document_product_section"),
                rows=document_product_rows(
                    user,
                    t,
                    page=requested_document_page,
                ),
            )
            return jsonify({"status": "ok"}), 200

        selected_document_product = parse_product_id(interactive_id)
        selection_page = document_product_selection_page(user.flow_state)
        if (
            selected_document_product is None
            and interactive_id is None
            and selection_page is not None
        ):
            selected_document_product = parse_document_product_number(
                text_body,
                page=selection_page,
            )
        if selected_document_product:
            if not document_studio_available(user):
                send_text(wa_id, t(user, "document_studio_unavailable"))
                return jsonify({"status": "document_studio_unavailable"}), 200
            overview, start_label = document_product_selection_details(
                user,
                t,
                selected_document_product,
            )
            send_buttons(
                wa_id,
                overview,
                [
                    {
                        "id": (
                            f"{DOCUMENT_START_ID_PREFIX}"
                            f"{selected_document_product}"
                        ),
                        "title": start_label[:20],
                    },
                    {
                        "id": DOCUMENT_STUDIO_IDS["back"],
                        "title": t(user, "document_back_home")[:20],
                    },
                ],
            )
            return jsonify({"status": "ok"}), 200

        started_document_product = parse_product_id(
            interactive_id,
            start=True,
        )
        if started_document_product:
            if not document_studio_available(user):
                send_text(wa_id, t(user, "document_studio_unavailable"))
                return jsonify({"status": "document_studio_unavailable"}), 200
            selected_product = resolve_product(started_document_product)
            if selected_product.output_classification == "ADVOCATE_ISSUED_NOTICE":
                try:
                    order = create_or_resume_notice_order(db, user.id)
                    user.flow_state = DOCUMENT_NOTICE_FLOW_PENDING
                    db.commit()
                    send_cheque_notice_intake_flow(wa_id, user, order)
                except ChequeNoticeFlowError:
                    db.rollback()
                    user.flow_state = NORMAL
                    db.commit()
                    send_text(
                        wa_id,
                        t(user, "document_cheque_unavailable"),
                    )
                    return jsonify(
                        {"status": "cheque_notice_beta_unavailable"}
                    ), 200
                record_event(
                    "document_studio_started",
                    {"product_code": started_document_product},
                    user_id=user.id,
                )
                return jsonify({"status": "cheque_notice_flow_sent"}), 200
            try:
                order = create_or_resume_order(
                    db,
                    user.id,
                    started_document_product,
                )
            except DocumentStudioCapacityExhausted:
                db.rollback()
                send_text(
                    wa_id,
                    t(user, "document_studio_capacity_reached"),
                )
                record_event(
                    "document_studio_capacity_exhausted",
                    user_id=user.id,
                )
                send_document_studio_home(wa_id, user)
                return jsonify(
                    {"status": "document_studio_capacity_reached"}
                ), 200
            user.flow_state = (
                DOCUMENT_STUDIO_REVIEW
                if order.current_step == "review"
                else DOCUMENT_STUDIO_QUESTION
            )
            db.commit()
            if user.flow_state == DOCUMENT_STUDIO_REVIEW:
                send_document_review(wa_id, user, order)
            else:
                send_document_question(wa_id, user, order)
            record_event(
                "document_studio_started",
                {"product_code": started_document_product},
                user_id=user.id,
            )
            return jsonify({"status": "ok"}), 200

        if interactive_id == DOCUMENT_STUDIO_IDS["continue"]:
            if not document_studio_available(user):
                send_text(wa_id, t(user, "document_studio_unavailable"))
                return jsonify({"status": "document_studio_unavailable"}), 200
            notice_order = latest_resumable_notice_order(db, user.id)
            order = latest_document_draft(db, user.id)
            if notice_order and (
                order is None or notice_order.updated_at >= order.updated_at
            ):
                order = notice_order
            if not order:
                send_text(wa_id, t(user, "document_uat_no_draft"))
                send_document_studio_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if order.output_classification == "ADVOCATE_ISSUED_NOTICE":
                if order.state != "INTAKE":
                    send_text(
                        wa_id,
                        t(user, "document_cheque_saved_summary"),
                    )
                    return jsonify(
                        {"status": "cheque_notice_beta_saved"}
                    ), 200
                try:
                    user.flow_state = DOCUMENT_NOTICE_FLOW_PENDING
                    db.commit()
                    send_cheque_notice_intake_flow(wa_id, user, order)
                except ChequeNoticeFlowError:
                    user.flow_state = NORMAL
                    db.commit()
                    send_text(
                        wa_id,
                        t(user, "document_cheque_secure_unavailable"),
                    )
                    return jsonify(
                        {"status": "cheque_notice_beta_unavailable"}
                    ), 200
                return jsonify({"status": "cheque_notice_flow_sent"}), 200
            order = create_or_resume_order(db, user.id, order.product_code)
            user.flow_state = (
                DOCUMENT_STUDIO_REVIEW
                if order.current_step == "review"
                else DOCUMENT_STUDIO_QUESTION
            )
            db.commit()
            if user.flow_state == DOCUMENT_STUDIO_REVIEW:
                send_document_review(wa_id, user, order)
            else:
                send_document_question(wa_id, user, order)
            return jsonify({"status": "ok"}), 200

        if interactive_id == DOCUMENT_STUDIO_IDS["mine"]:
            if not document_studio_available(user):
                send_text(wa_id, t(user, "document_studio_unavailable"))
                return jsonify({"status": "document_studio_unavailable"}), 200
            send_text(
                wa_id,
                recent_orders_message(db, user.id, user, t),
            )
            newest_order = latest_document_order(db, user.id)
            if newest_order and newest_order.state == "FINAL_AVAILABLE":
                link_result = document_download_links_for_user(
                    db,
                    newest_order,
                    user,
                )
                if link_result.ok:
                    links = link_result.value
                    db.commit()
                    send_text(
                        wa_id,
                        t(
                            user,
                            "document_download_links",
                            pdf_url=links["FINAL_PDF"],
                            docx_url=links["FINAL_DOCX"],
                        ),
                    )
                else:
                    db.rollback()
                    send_text(
                        wa_id,
                        t(user, "document_files_unavailable"),
                    )
            return jsonify({"status": "ok"}), 200

        if interactive_id == DOCUMENT_STUDIO_IDS["help"]:
            if not document_studio_available(user):
                send_text(wa_id, t(user, "document_studio_unavailable"))
                return jsonify({"status": "document_studio_unavailable"}), 200
            if beta_mode_enabled():
                send_text(
                    wa_id,
                    t(user, "document_beta_help"),
                )
                return jsonify({"status": "ok"}), 200
            send_text(
                wa_id,
                t(user, "document_live_help"),
            )
            return jsonify({"status": "ok"}), 200

        if user.flow_state in {
            DOCUMENT_STUDIO_QUESTION,
            DOCUMENT_STUDIO_REVIEW,
            DOCUMENT_STUDIO_EDIT_SECTION,
            DOCUMENT_NOTICE_FLOW_PENDING,
        } and interactive_id in set(HOME_BUTTON_IDS.values()):
            # Home selections always win over an unfinished document draft. The
            # draft remains available through Continue Draft.
            user.flow_state = NORMAL
            db.commit()

        if user.flow_state == DOCUMENT_STUDIO_EDIT_SECTION:
            if not document_studio_available(user):
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_studio_unavailable"))
                send_home(wa_id, user)
                return jsonify({"status": "document_studio_unavailable"}), 200
            order = latest_document_draft(db, user.id)
            if not order:
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_uat_no_draft"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if (
                interactive_id == DOCUMENT_STUDIO_IDS["save"]
                or lower_text in SAVE_KEYWORDS
            ):
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_progress_saved"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            section = parse_document_edit_section_id(interactive_id)
            if not section:
                send_text(wa_id, t(user, "document_edit_section_invalid"))
                send_document_edit_sections(wa_id, user)
                return jsonify({"status": "ok"}), 200
            reset_document_section_for_edit(db, order, section)
            user.flow_state = DOCUMENT_STUDIO_QUESTION
            db.commit()
            send_text(
                wa_id,
                t(
                    user,
                    "document_editing_section",
                    section=current_document_question(
                        order,
                        user,
                        t,
                    )["section_title"],
                ),
            )
            send_document_question(wa_id, user, order)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == DOCUMENT_STUDIO_QUESTION:
            if not document_studio_available(user):
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_studio_unavailable"))
                send_home(wa_id, user)
                return jsonify({"status": "document_studio_unavailable"}), 200
            order = latest_document_draft(db, user.id)
            if not order:
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_uat_no_draft"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if (
                interactive_id == DOCUMENT_STUDIO_IDS["cancel"]
                or lower_text in RESTART_KEYWORDS
            ):
                cancel_document_order(db, order)
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_uat_cancelled"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if (
                interactive_id == DOCUMENT_STUDIO_IDS["save"]
                or lower_text in SAVE_KEYWORDS
            ):
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_progress_saved"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            parsed_answer = parse_document_answer_id(interactive_id)
            if parsed_answer:
                answer_key, raw_answer = parsed_answer
                question = current_document_question(order, user, t)
                if answer_key != question["key"]:
                    send_text(wa_id, t(user, "document_uat_answer_invalid"))
                    send_document_question(wa_id, user, order)
                    return jsonify({"status": "ok"}), 200
                text_body = raw_answer
                interactive_id = None
            elif interactive_id:
                send_text(wa_id, t(user, "document_uat_answer_invalid"))
                send_document_question(wa_id, user, order)
                return jsonify({"status": "ok"}), 200
            question = current_document_question(order, user, t)
            answer = validate_document_answer(question["key"], text_body)
            if answer is None:
                send_text(wa_id, t(user, "document_uat_answer_invalid"))
                send_document_question(wa_id, user, order)
                return jsonify({"status": "ok"}), 200
            previous_section = str(question["section"])
            review_ready = save_document_answer(order, answer, db=db)
            if document_order_routed_out(order):
                reference = order.public_ref
                reason = order.exception_code
                user.flow_state = NORMAL
                db.commit()
                send_text(
                    wa_id,
                    t(
                        user,
                        "document_routed_out",
                        reference=reference,
                    ),
                )
                record_event(
                    "document_studio_routed_out",
                    {
                        "product_code": order.product_code,
                        "reason_code": reason,
                    },
                    user_id=user.id,
                )
                send_home(wa_id, user)
                return jsonify({"status": "document_studio_routed_out"}), 200
            user.flow_state = (
                DOCUMENT_STUDIO_REVIEW
                if review_ready
                else DOCUMENT_STUDIO_QUESTION
            )
            db.commit()
            if review_ready:
                send_text(wa_id, t(user, "document_all_sections_saved"))
                send_document_review(wa_id, user, order)
            else:
                next_question = current_document_question(order, user, t)
                if next_question["section"] != previous_section:
                    send_text(
                        wa_id,
                        t(
                            user,
                            "document_section_saved",
                            section=question["section_title"],
                            next_section=next_question["section_title"],
                        ),
                    )
                send_document_question(wa_id, user, order)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == DOCUMENT_STUDIO_REVIEW:
            if not document_studio_available(user):
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_studio_unavailable"))
                send_home(wa_id, user)
                return jsonify({"status": "document_studio_unavailable"}), 200
            order = latest_document_draft(db, user.id)
            if not order:
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_uat_no_draft"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if interactive_id == DOCUMENT_STUDIO_IDS["confirm"]:
                try:
                    confirm_document_answers(db, order)
                except DocumentStudioCapacityExhausted:
                    # A pre-capacity-migration draft can reach confirmation
                    # without a reservation. Keep it resumable and fail closed
                    # if today's global allocation is already full.
                    db.rollback()
                    user.flow_state = NORMAL
                    db.commit()
                    send_text(
                        wa_id,
                        t(user, "document_studio_capacity_reached"),
                    )
                    record_event(
                        "document_studio_capacity_exhausted",
                        user_id=user.id,
                    )
                    send_document_studio_home(wa_id, user)
                    return jsonify(
                        {"status": "document_studio_capacity_reached"}
                    ), 200
                user.flow_state = NORMAL
                reference = order.public_ref
                if order_is_beta(order):
                    db.commit()
                    send_text(
                        wa_id,
                        t(
                            user,
                            "document_beta_completed",
                            reference=reference,
                        ),
                    )
                    record_event(
                        "document_studio_beta_completed",
                        {"product_code": order.product_code},
                        user_id=user.id,
                    )
                    send_home(wa_id, user)
                    return jsonify(
                        {"status": "document_studio_beta_completed"}
                    ), 200
                try:
                    preview_result = build_document_preview(db, order)
                    if preview_result.ok:
                        link_result = document_preview_link_for_user(
                            db, order, user
                        )
                        payment_result = request_document_payment(
                            db, order, user
                        )
                    else:
                        link_result = None
                        payment_result = None
                except Exception:
                    logger.exception(
                        "Document preview preparation failed | order_id=%s",
                        order.id,
                    )
                    order.state = "NEEDS_ATTENTION"
                    order.exception_code = "PREVIEW_PREPARATION_FAILED"
                    preview_result = None
                    link_result = None
                    payment_result = None
                db.commit()
                if preview_result and preview_result.ok:
                    send_text(
                        wa_id,
                        t(
                            user,
                            "document_preview_ready",
                            preview_url=(
                                link_result.value
                                if link_result and link_result.ok
                                else t(
                                    user,
                                    "document_preview_link_unavailable",
                                )
                            ),
                        ),
                    )
                    if payment_result and payment_result.ok:
                        send_text(
                            wa_id,
                            t(
                                user,
                                "document_payment_ready",
                                payment_url=payment_result.value,
                            ),
                        )
                    else:
                        send_text(
                            wa_id,
                            t(user, "document_payment_unavailable"),
                        )
                else:
                    reason_code = (
                        preview_result.reason_code
                        if preview_result is not None
                        else order.exception_code
                    )
                    send_text(
                        wa_id,
                        t(
                            user,
                            "document_preview_blocked",
                            reference=reference,
                            reason_code=reason_code,
                        ),
                    )
                record_event(
                    "document_studio_answers_confirmed",
                    {"product_code": order.product_code},
                    user_id=user.id,
                )
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if interactive_id == DOCUMENT_STUDIO_IDS["edit"]:
                user.flow_state = DOCUMENT_STUDIO_EDIT_SECTION
                db.commit()
                send_document_edit_sections(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if (
                interactive_id == DOCUMENT_STUDIO_IDS["save"]
                or lower_text in SAVE_KEYWORDS
            ):
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_progress_saved"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if (
                interactive_id == DOCUMENT_STUDIO_IDS["cancel"]
                or lower_text in RESTART_KEYWORDS
            ):
                cancel_document_order(db, order)
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "document_uat_cancelled"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            send_document_review(wa_id, user, order)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == DOCUMENT_NOTICE_FLOW_PENDING:
            order = latest_resumable_notice_order(db, user.id)
            if (
                interactive_id == DOCUMENT_STUDIO_IDS["cancel"]
                or lower_text in RESTART_KEYWORDS
            ):
                if order:
                    cancel_notice_order(db, order)
                user.flow_state = NORMAL
                db.commit()
                send_text(
                    wa_id,
                    t(user, "document_cheque_cancelled"),
                )
                send_home(wa_id, user)
                return jsonify({"status": "cheque_notice_cancelled"}), 200
            if (
                interactive_id == DOCUMENT_STUDIO_IDS["save"]
                or lower_text in SAVE_KEYWORDS
            ):
                user.flow_state = NORMAL
                db.commit()
                send_text(
                    wa_id,
                    t(user, "document_cheque_saved"),
                )
                send_home(wa_id, user)
                return jsonify({"status": "cheque_notice_saved"}), 200
            send_text(
                wa_id,
                t(user, "document_cheque_pending"),
            )
            return jsonify({"status": "cheque_notice_flow_pending"}), 200

        if interactive_id in {
            HOME_BUTTON_IDS["more"],
            "home_more",
        }:
            send_more_options(wa_id, user)
            record_event("more_menu_opened", user_id=user.id)
            return jsonify({"status": "ok"}), 200

        if interactive_id == MORE_MENU_IDS["status"]:
            booking = latest_booking(db, wa_id)
            send_text(wa_id, booking_status_message(user, booking))
            if (
                booking
                and booking.status == BookingStatus.PENDING
                and user.last_payment_link
            ):
                send_text(
                    wa_id,
                    f"💳 {t(user, 'payment_link_text')}\n{user.last_payment_link}",
                )
            record_event(
                "appointment_status_viewed",
                {"booking_status": getattr(booking, "status", None)},
                user_id=user.id,
            )
            return jsonify({"status": "ok"}), 200

        if interactive_id == MORE_MENU_IDS["prepare"]:
            booking = latest_booking(db, wa_id)
            send_text(wa_id, preparation_message(user, booking))
            record_event(
                "consultation_checklist_viewed",
                {"category": getattr(booking, "category", user.category)},
                user_id=user.id,
            )
            return jsonify({"status": "ok"}), 200

        if interactive_id == MORE_MENU_IDS["guides"]:
            send_list_picker(
                wa_id,
                header=legal_ui(user, "guide_categories"),
                body=legal_ui(user, "guide_categories_body"),
                section_title=legal_ui(user, "guide_categories"),
                rows=legal_guide_rows(user),
            )
            record_event("legal_guides_opened", user_id=user.id)
            return jsonify({"status": "ok"}), 200

        if interactive_id and interactive_id.startswith("guidecat::"):
            category_key = interactive_id.split("::", 1)[1]
            rows = legal_guide_subcategory_rows(user, category_key)
            if not rows:
                send_text(wa_id, t(user, "invalid_selection"))
                return jsonify({"status": "ok"}), 200
            send_list_picker(
                wa_id,
                header=legal_ui(user, "guide_issues"),
                body=legal_ui(user, "guide_issues_body"),
                section_title=legal_ui(user, "guide_issues"),
                rows=rows,
            )
            record_event(
                "legal_guide_category_viewed",
                {"category": category_key},
                user_id=user.id,
            )
            return jsonify({"status": "ok"}), 200

        if interactive_id and interactive_id.startswith("guide::"):
            guide_category, guide_subcategory = parse_guide_id(interactive_id)
            if guide_category and guide_subcategory:
                send_text(
                    wa_id,
                    legal_guide_message(
                        user,
                        guide_category,
                        guide_subcategory,
                    ),
                )
                send_buttons(
                    wa_id,
                    legal_ui(user, "helpful"),
                    guide_feedback_buttons(
                        user,
                        guide_category,
                        guide_subcategory,
                    ),
                )
                record_event(
                    "legal_guide_viewed",
                    {
                        "category": guide_category,
                        "subcategory": guide_subcategory,
                    },
                    user_id=user.id,
                )
            else:
                send_text(wa_id, t(user, "invalid_selection"))
            return jsonify({"status": "ok"}), 200

        if interactive_id and interactive_id.startswith("guidefb::"):
            helpful, guide_category, guide_subcategory = (
                parse_guide_feedback_id(interactive_id)
            )
            if not helpful:
                send_text(wa_id, t(user, "invalid_selection"))
                return jsonify({"status": "ok"}), 200

            record_event(
                "legal_guide_feedback",
                {
                    "helpful": helpful == "yes",
                    "category": guide_category,
                    "subcategory": guide_subcategory,
                },
                user_id=user.id,
            )
            if helpful == "yes":
                send_buttons(
                    wa_id,
                    legal_ui(user, "thanks"),
                    [
                        {
                            "id": MORE_MENU_IDS["guides"],
                            "title": legal_ui(user, "guide_categories")[:20],
                        },
                        {
                            "id": "book_now",
                            "title": legal_ui(user, "book")[:20],
                        },
                    ],
                )
            else:
                send_buttons(
                    wa_id,
                    legal_ui(user, "more_help"),
                    [
                        {
                            "id": MORE_MENU_IDS["guides"],
                            "title": legal_ui(user, "guide_categories")[:20],
                        },
                        {
                            "id": MORE_MENU_IDS["support"],
                            "title": legal_ui(user, "support")[:20],
                        },
                        {
                            "id": "book_now",
                            "title": legal_ui(user, "book")[:20],
                        },
                    ],
                )
            return jsonify({"status": "ok"}), 200

        if interactive_id == MORE_MENU_IDS["privacy"]:
            send_text(wa_id, privacy_message(user))
            record_event("privacy_notice_viewed", user_id=user.id)
            return jsonify({"status": "ok"}), 200

        if interactive_id == MORE_MENU_IDS["language"]:
            user.flow_state = ASK_LANGUAGE
            db.commit()
            send_language_picker(wa_id, user)
            return jsonify({"status": "ok"}), 200

        if interactive_id in {
            MORE_MENU_IDS["support"],
            "payment_help",
        }:
            user.flow_state = ASK_SUPPORT_MESSAGE
            db.commit()
            latest_support = (
                db.query(SupportRequest)
                .filter(SupportRequest.user_id == user.id)
                .order_by(SupportRequest.id.desc())
                .first()
            )
            if latest_support:
                send_text(
                    wa_id,
                    t(
                        user,
                        "support_latest_status",
                        ticket_id=f"NSH-{latest_support.id:06d}",
                        status=latest_support.status,
                    ),
                )
            send_buttons(
                wa_id,
                support_contact_message(user),
                [
                    {
                        "id": BTN_SUPPORT_CANCEL,
                        "title": t(user, "support_cancel"),
                    }
                ],
            )
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_SUPPORT_MESSAGE:
            if (
                interactive_id == BTN_SUPPORT_CANCEL
                or lower_text in RESTART_KEYWORDS
            ):
                user.flow_state = NORMAL
                db.commit()
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200

            support_message = text_body.strip()
            if (
                interactive_id
                or len(support_message) < 5
                or len(support_message) > 2_000
            ):
                send_text(wa_id, t(user, "support_request_retry"))
                return jsonify({"status": "ok"}), 200

            support_request = SupportRequest(
                user_id=user.id,
                case_id=user.case_id,
                request_type="PAYMENT" if "payment" in lower_text else "GENERAL",
                subject=support_message[:120],
                message=support_message,
                sla_due_at=utc_now() + timedelta(hours=SUPPORT_SLA_HOURS),
            )
            db.add(support_request)
            db.flush()
            job = None
            if EMAIL_NOTIFICATIONS_ENABLED and SUPPORT_NOTIFICATION_EMAILS:
                job = enqueue_job(
                    db,
                    "support_notification",
                    {"support_request_id": support_request.id},
                    dedupe_key=(
                        f"support:{support_request.id}:notification"
                    ),
                )
            user.flow_state = NORMAL
            db.commit()
            send_text(
                wa_id,
                t(
                    user,
                    "support_request_saved",
                    ticket_id=f"NSH-{support_request.id:06d}",
                ),
            )
            record_event(
                "support_request_created",
                {"request_type": support_request.request_type},
                user_id=user.id,
            )
            if job:
                submit_outbox_job(job.id)
            send_home(wa_id, user)
            return jsonify({"status": "ok"}), 200

        # =================================================
        # PRIVATE POST-CONSULTATION FEEDBACK
        # =================================================
        if user.flow_state == ASK_FEEDBACK_RATING:
            if interactive_id == "feedback_skip":
                user.flow_state = NORMAL
                db.commit()
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if interactive_id and interactive_id.startswith("feedback::"):
                try:
                    parts = interactive_id.split("::")
                    if len(parts) not in (2, 3):
                        raise ValueError("invalid feedback selection")
                    rating = int(parts[-1])
                    booking_id = int(parts[1]) if len(parts) == 3 else None
                    if booking_id is not None and booking_id <= 0:
                        raise ValueError("invalid booking identifier")
                except (TypeError, ValueError):
                    rating = 0
                if rating not in range(1, 6):
                    send_text(wa_id, t(user, "invalid_selection"))
                    return jsonify({"status": "ok"}), 200

                booking = (db.query(Booking).join(BookingFulfillment)
                    .filter(Booking.whatsapp_id == wa_id,
                            Booking.status == BookingStatus.COMPLETED,
                            BookingFulfillment.feedback_requested_at.is_not(None))
                    .filter(Booking.id == booking_id if booking_id else True)
                    .order_by(BookingFulfillment.feedback_requested_at.desc()).first())
                if not booking:
                    send_text(wa_id, t(user, "invalid_selection"))
                    return jsonify({"status": "ok"}), 200
                for previous in db.query(Feedback).filter(Feedback.user_id == user.id).all():
                    try:
                        already_rated = json.loads(previous.context_json or "{}").get("booking_id") == booking.id
                    except (TypeError, ValueError, AttributeError):
                        already_rated = False
                    if already_rated:
                        user.flow_state = NORMAL
                        db.commit()
                        send_home(wa_id, user)
                        return jsonify({"status": "ok"}), 200
                feedback = Feedback(
                    user_id=user.id,
                    rating=rating,
                    context_json=json.dumps(
                        {"booking_id": getattr(booking, "id", None)},
                        separators=(",", ":"),
                    ),
                )
                db.add(feedback)
                user.flow_state = ASK_FEEDBACK_COMMENT
                db.commit()
                send_buttons(
                    wa_id,
                    t(user, "feedback_comment_prompt"),
                    [
                        {
                            "id": "feedback_skip",
                            "title": t(user, "feedback_skip"),
                        }
                    ],
                )
                return jsonify({"status": "ok"}), 200

            requested = (db.query(Booking).join(BookingFulfillment)
                .filter(Booking.whatsapp_id == wa_id, Booking.status == BookingStatus.COMPLETED,
                        BookingFulfillment.feedback_requested_at.is_not(None))
                .order_by(BookingFulfillment.feedback_requested_at.desc()).first())
            send_list_picker(
                wa_id,
                header=t(user, "feedback_header"),
                body=t(user, "feedback_body"),
                section_title=t(user, "feedback_section"),
                rows=feedback_rows(user, requested.id if requested else None),
            )
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_FEEDBACK_COMMENT:
            feedback = (
                db.query(Feedback)
                .filter(Feedback.user_id == user.id)
                .order_by(Feedback.id.desc())
                .first()
            )
            if feedback and interactive_id != "feedback_skip":
                comment = text_body.strip()
                if comment:
                    feedback.comment = comment[:1_000]
            if feedback:
                feedback.status = "COMPLETED"
            user.flow_state = NORMAL
            db.commit()
            send_text(wa_id, t(user, "feedback_thanks"))
            record_event(
                "consultation_feedback_submitted",
                {"rating": getattr(feedback, "rating", None)},
                user_id=user.id,
            )
            send_home(wa_id, user)
            return jsonify({"status": "ok"}), 200

        if interactive_id in {
            HOME_BUTTON_IDS["ask_ai"],
            BTN_ASK_AI,
        }:
            pending_booking = latest_booking_with_statuses(
                db,
                wa_id,
                (BookingStatus.PENDING,),
            )
            if pending_booking:
                user.flow_state = WAITING_PAYMENT
                db.commit()
                send_pending_payment_options(user, wa_id, pending_booking)
                return jsonify({"status": "ok"}), 200
            begin_ai_consent(db, user, wa_id)
            return jsonify({"status": "ok"}), 200

        if interactive_id in {
            HOME_BUTTON_IDS["book"],
            BTN_BOOK_CONSULT,
            "book_now",
        }:
            active_paid_booking = latest_booking_with_statuses(
                db,
                wa_id,
                (BookingStatus.PAID,),
            )
            _, paid_booking_end = get_booking_window(active_paid_booking)
            if paid_booking_end and datetime.now(IST) <= paid_booking_end:
                user.flow_state = PAYMENT_CONFIRMED
                db.commit()
                send_text(
                    wa_id,
                    booking_status_message(user, active_paid_booking),
                )
                send_text(wa_id, t(user, "post_payment_ai_start"))
                return jsonify({"status": "ok"}), 200

            pending_booking = latest_booking_with_statuses(
                db,
                wa_id,
                (BookingStatus.PENDING,),
            )
            if pending_booking:
                user.flow_state = WAITING_PAYMENT
                db.commit()
                send_pending_payment_options(user, wa_id, pending_booking)
                return jsonify({"status": "ok"}), 200
            begin_booking_scope_review(db, user, wa_id)
            return jsonify({"status": "ok"}), 200

        if interactive_id == BTN_PREPARE_ADVOCATE:
            begin_paid_brief_preparation(db, user, wa_id)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_AI_CONSENT:
            if interactive_id == BTN_AI_CONSENT:
                paid_booking = latest_booking_with_statuses(
                    db,
                    wa_id,
                    (BookingStatus.PAID,),
                )
                _, paid_booking_end = get_booking_window(paid_booking)
                paid_session_active = bool(
                    paid_booking_end
                    and datetime.now(IST) <= paid_booking_end
                )
                user.ai_enabled = True
                user.flow_state = (
                    PAYMENT_CONFIRMED if paid_session_active else NORMAL
                )
                record_user_consent(
                    db,
                    user,
                    purpose="AI_PROCESSING",
                    policy_version=AI_CONSENT_VERSION,
                )
                db.commit()
                record_event(
                    "ai_consent_granted",
                    {"context": "paid" if paid_session_active else "free"},
                    user_id=user.id,
                )
                send_text(
                    wa_id,
                    t(
                        user,
                        (
                            "post_payment_ai_start"
                            if paid_session_active
                            else "ask_ai_prompt"
                        ),
                    ),
                )
                return jsonify({"status": "ok"}), 200

            if interactive_id == BTN_AI_DECLINE:
                user.ai_enabled = False
                user.flow_state = NORMAL
                db.commit()
                record_event("ai_consent_declined", user_id=user.id)
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200

            begin_ai_consent(db, user, wa_id)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == REVIEW_SERVICE:
            if interactive_id == BTN_BOOKING_SCOPE_CONTINUE:
                record_event("booking_started", user_id=user.id)
                if user.name and user.state_name and user.district_name:
                    send_verification_screen(db, user, wa_id)
                else:
                    user.flow_state = ASK_NAME
                    db.commit()
                    send_text(wa_id, t(user, "ask_name"))
                return jsonify({"status": "ok"}), 200

            if interactive_id == BTN_BOOKING_SCOPE_CANCEL:
                user.flow_state = NORMAL
                db.commit()
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200

            begin_booking_scope_review(db, user, wa_id)
            return jsonify({"status": "ok"}), 200

        # =================================================
        # POST-PAYMENT SESSION CONTROL (CRITICAL)
        # =================================================
        paid_booking = None

        if user.flow_state in (WAITING_PAYMENT, PAYMENT_CONFIRMED):
            current_booking = latest_booking(db, wa_id)
            if (
                current_booking
                and current_booking.status == BookingStatus.PAID
            ):
                paid_booking = current_booking

        if paid_booking:
            logger.debug(
                "POST_PAYMENT_BLOCK_ENTER | wa_id=%s | booking_id=%s | state=%s",
                masked_identifier(wa_id),
                paid_booking.id,
                user.flow_state,
            )
            # -------------------------------
            # DEFENSIVE GUARD — NEVER CRASH
            # -------------------------------
            if not paid_booking.date or not paid_booking.slot_code:
                logger.warning(
                    "Incomplete paid booking | booking_id=%s | date=%s | slot=%s",
                    paid_booking.id,
                    paid_booking.date,
                    paid_booking.slot_code,
                )
                return jsonify({"status": "ignored"}), 200

            # -------------------------------
            # SAFE booking window (single source of truth)
            # -------------------------------
            booking_start, booking_end = get_booking_window(paid_booking)
            
            if not booking_start or not booking_end:
                logger.error(
                    "Invalid booking window | booking_id=%s | date=%s | slot=%s",
                    paid_booking.id,
                    paid_booking.date,
                    paid_booking.slot_code,
                )
                return jsonify({"status": "ignored"}), 200
            
            now = datetime.now(IST)

            # =================================================
            # 🔒 HARD GUARD: POST-PAYMENT SESSION (TIME-BOUND)
            # =================================================
            if now <= booking_end:
                logger.debug(
                    "POST_PAYMENT_ACTIVE | wa_id=%s | now=%s | booking_end=%s | state_before=%s",
                    masked_identifier(wa_id),
                    now,
                    booking_end,
                    user.flow_state,
                )
                
                # 🔒 Ensure state is aligned (webhook race-safe)
                if user.flow_state != PAYMENT_CONFIRMED:
                    set_flow_state(db, user, PAYMENT_CONFIRMED)

                message = (text_body or "").strip().lower()
            
                if message == "receipt":
                    send_payment_receipt_again(db, user, wa_id)
                    return jsonify({"status": "ok"}), 200

                if not user.ai_enabled:
                    begin_ai_consent(db, user, wa_id)
                    return jsonify({"status": "ok"}), 200

               
                # -------------------------------------------------
                # AI RATE LIMITING (POST-PAYMENT PROTECTION)
                # -------------------------------------------------
                if is_ai_rate_limited(wa_id):
                    send_text(
                        wa_id,
                        t(user, "ai_post_payment_cooldown")
                    )
                    return jsonify({"status": "ok"}), 200
                
                send_typing_on(wa_id)
                
                try:
                    reply = ai_reply_router(
                        message,
                        user,
                        context="post_payment"
                    )
                finally:
                    send_typing_off(wa_id)
                
                send_text(
                    wa_id,
                    f"🤖 {t(user, 'consultation_assistant_header')}\n\n{reply}"
                )
                
                return jsonify({"status": "ok"}), 200
            
        # ===============================
        # RESTART (BLOCKED AFTER PAYMENT)
        # ===============================
        if lower_text in RESTART_KEYWORDS:
            logger.debug(
                "RESTART_ATTEMPT | wa_id=%s | state=%s",
                masked_identifier(wa_id),
                user.flow_state,
            )
            # 🔒 Never allow restart after payment
            if user.flow_state == PAYMENT_CONFIRMED:
                send_text(
                    wa_id,
                    t(user, "consultation_already_confirmed")
                )
                return jsonify({"status": "ok"}), 200
        
            if user.flow_state == WAITING_PAYMENT:
                send_text(wa_id, t(user, "payment_in_progress"))
                return jsonify({"status": "ok"}), 200
        
            set_flow_state(db, user, NORMAL)
            user.ai_enabled = False
            user.temp_date = None
            user.temp_slot = None
            user.last_payment_link = None
            db.commit()
        
            send_text(wa_id, t(user, "restart"))
            return jsonify({"status": "ok"}), 200
            
        # ===============================
        # RETURNING USER HOME
        # ===============================
        if (
            user.flow_state == NORMAL
            and user.welcome_sent
            and has_completed_consultation(db, wa_id)
            and not user.ai_enabled
            and user.free_ai_count == 0
            and lower_text in WELCOME_KEYWORDS
        ):
            send_buttons(
                wa_id,
                t(user, "welcome_back", name=user.name),
                [
                    {"id": BTN_ASK_AI, "title": t(user, "ask_ai")},
                    {"id": BTN_BOOK_CONSULT, "title": t(user, "book_consult")},
                ],
            )
            return jsonify({"status": "ok"}), 200

        # ===============================
        # WELCOME (ONE-TIME ONLY)
        # ===============================
        logger.debug(
            "WELCOME_CHECK | wa_id=%s | state=%s | welcome_sent=%s",
            masked_identifier(wa_id),
            user.flow_state,
            user.welcome_sent,
        )
        # ===============================
        # WELCOME (ONE-TIME ONLY — RACE SAFE)
        # ===============================
        if (
            user.flow_state == NORMAL
            and not user.welcome_sent
        ):
        
            # 🔒 LOCK FIRST (atomic update before sending)
            user.welcome_sent = True
            user.flow_state = ASK_LANGUAGE
            db.commit()
        
            send_language_picker(wa_id, user)
            record_event("onboarding_started", user_id=user.id)
        
            return jsonify({"status": "ok"}), 200
            
        # ===============================
        # LANGUAGE SELECTION
        # ===============================
        if user.flow_state == ASK_LANGUAGE:
            if interactive_id in ("lang_en", "lang_hi", "lang_mr"):
                user.language = interactive_id.replace("lang_", "")
                db.commit()
        
                # ✅ Marathi (Greetings)
                #if user.language == "mr":
                
                #    if not getattr(user, "marathi_greeted", False):
                #        send_text(
                #            wa_id,
                #           "🙏 जय महाराष्ट्र! 🇮🇳\nआपण NyaySetu मध्ये स्वागत आहे ⚖️"
                #        )
                #        user.marathi_greeted = True
                
                #    db.commit()
                        
                save_state(db, user, ASK_AI_OR_BOOK)
        
                send_buttons(
                    wa_id,
                    t(user, "ask_ai_or_book"),
                    [
                        {"id": "opt_ai", "title": t(user, "ask_ai")},
                        {"id": "opt_book", "title": t(user, "book_consult")},
                    ],
                )
            else:
                send_language_picker(wa_id, user)

            return jsonify({"status": "ok"}), 200       

        # ===============================
        # AI OR BOOK
        # ===============================
        if user.flow_state == ASK_AI_OR_BOOK:
            if interactive_id == "opt_book" or is_booking_intent(lower_text):
                begin_booking_scope_review(db, user, wa_id)
                return jsonify({"status": "ok"}), 200

            if interactive_id == "opt_ai" or (
                interactive_id is None and bool(lower_text)
            ):
                begin_ai_consent(db, user, wa_id)
                return jsonify({"status": "ok"}), 200

        # ===============================
        # BOOKING KEYWORD (GLOBAL)
        # ===============================
        if (
            is_booking_intent(lower_text)
            or interactive_id == "book_now"
        ) and user.flow_state == NORMAL:    
            begin_booking_scope_review(db, user, wa_id)
            return jsonify({"status": "ok"}), 200

        # ===============================
        # FREE AI CHAT
        # ===============================
        if user.flow_state == NORMAL and user.ai_enabled:
        
            if not text_body:
                return jsonify({"status": "ignored"}), 200
        
            # -------------------------------------------------
            # FREE LIMIT CHECK
            # -------------------------------------------------
            if user.free_ai_count >= FREE_AI_LIMIT:
                send_buttons(
                    wa_id,
                    t(user, "free_limit_reached"),
                    [{"id": "book_now", "title": t(user, "book_consult")}],
                )
                return jsonify({"status": "ok"}), 200
        
            # -------------------------------------------------
            # AI RATE LIMITING
            # -------------------------------------------------
            if is_ai_rate_limited(wa_id):
                send_text(wa_id, t(user, "ai_cooldown"))
                return jsonify({"status": "ok"}), 200
        
            send_typing_on(wa_id)
        
            try:
                reply = ai_reply_router(text_body, user)
            finally:
                send_typing_off(wa_id)
        
            user.free_ai_count += 1
            db.commit()
        
            # -------------------------------------------------
            # SOFT BOOKING PROMPT (WITH BUTTON)
            # -------------------------------------------------
            if user.free_ai_count == FREE_AI_SOFT_PROMPT_AT:
            
                send_text(wa_id, reply)            
                send_buttons(
                    wa_id,
                    t(user, "soft_booking_prompt"),
                    [
                        {"id": "book_now", "title": t(user, "book_consult")}
                    ],
                )
            
                return jsonify({"status": "ok"}), 200
            
            # Normal reply
            send_text(wa_id, reply)
            return jsonify({"status": "ok"}), 200

        # =================================================
        # BOOKING FLOW CONTINUATION
        # =================================================     
        if (
            user.flow_state == FLOW_VERIFY_DETAILS
            and interactive_id == BTN_DETAILS_OK
        ):
            save_state(db, user, ASK_CATEGORY)
            send_category_list(wa_id, user)
            return jsonify({"status": "ok"}), 200
        if (
            user.flow_state == FLOW_VERIFY_DETAILS
            and interactive_id == BTN_DETAILS_EDIT
        ):
            save_state(db, user, ASK_NAME)
            send_text(wa_id, t(user, "ask_name"))
            return jsonify({"status": "ok"}), 200

        # -------------------------------
        # Ask Name
        # -------------------------------
        if user.flow_state == ASK_NAME:
            if not text_body or len(text_body.strip()) < 2:
                send_text(wa_id, t(user, "ask_name_retry"))
                return jsonify({"status": "ok"}), 200
        
            clean_name = normalize_name(text_body)
            
            if not clean_name:
                send_text(
                    wa_id,
                    t(user, "name_invalid")
                )
                return jsonify({"status": "ok"}), 200
            
            user.name = clean_name
            db.commit()        
        
            # ✅ ALL users → ask DISTRICT directly
            save_state(db, user, ASK_DISTRICT)
        
            send_text(
                wa_id,
                t(user, "ask_district_text")            
            )
        
            return jsonify({"status": "ok"}), 200

        # -------------------------------
        # Ask District (SMART FLOW)
        # -------------------------------
        if user.flow_state == ASK_DISTRICT:
            if interactive_id and interactive_id.startswith("loc::"):
                parts = interactive_id.split("::", 2)
                if len(parts) == 3 and all(parts[1:]):
                    user.temp_district = parts[1]
                    user.temp_state = parts[2]
                    user.flow_state = CONFIRM_LOCATION
                    db.commit()
                    send_buttons(
                        wa_id,
                        (
                            f"{t(user, 'location_found')}\n"
                            f"*{parts[1]}, {parts[2]}*\n\n"
                            f"{t(user, 'confirm_location')}"
                        ),
                        [
                            {
                                "id": "loc_yes",
                                "title": f"✅ {t(user, 'confirm_yes')}",
                            },
                            {
                                "id": "loc_change",
                                "title": f"✏️ {t(user, 'confirm_change')}",
                            },
                        ],
                    )
                    return jsonify({"status": "ok"}), 200

            if not text_body:
                send_text(
                    wa_id,
                    t(user, "ask_district_text")            
                )
                return jsonify({"status": "ok"}), 200
        
            district, state, confidence = detect_district_and_state(text_body)
        
            # -------------------------------
            # HIGH CONFIDENCE
            # -------------------------------
            if confidence == "HIGH":
                user.temp_district = district
                user.temp_state = state
                db.commit()
        
                save_state(db, user, CONFIRM_LOCATION)
        
                msg = (
                    f"{t(user, 'location_found')}\n"
                    f"*{district}, {state}*\n\n"
                    f"{t(user, 'confirm_location')}"
                )
                
                send_buttons(
                    wa_id,
                    msg,
                    [
                        {"id": "loc_yes", "title": f"✅ {t(user, 'confirm_yes')}"},
                        {"id": "loc_change", "title": f"✏️ {t(user, 'confirm_change')}"},
                    ],
                )

                return jsonify({"status": "ok"}), 200
        
            # -------------------------------
            # MULTIPLE MATCHES
            # -------------------------------
            if confidence == "MULTIPLE":
                rows = [
                    {
                        "id": f"loc::{match_district}::{match_state}",
                        "title": match_district,
                        "description": match_state,
                    }
                    for _, match_district, match_state in district[:10]
                ]
                send_list_picker(
                    wa_id,
                    header=t(user, "choose_district"),
                    body=t(user, "district_multiple_matches"),
                    section_title=t(user, "choose_district"),
                    rows=rows,
                )
                return jsonify({"status": "ok"}), 200
        
            # -------------------------------
            # LOW CONFIDENCE
            # -------------------------------
            send_text(
                wa_id,
                t(user, "district_not_identified")
            )
            return jsonify({"status": "ok"}), 200

        # -------------------------------
        # Confirm Location
        # -------------------------------
        if user.flow_state == CONFIRM_LOCATION:
        
            if interactive_id == "loc_yes":
                user.district_name = user.temp_district
                user.state_name = user.temp_state
        
                user.temp_district = None
                user.temp_state = None
                db.commit()
        
                save_state(db, user, ASK_CATEGORY)
                send_category_list(wa_id, user)
                return jsonify({"status": "ok"}), 200
        
            if interactive_id == "loc_change":
                user.temp_district = None
                user.temp_state = None
                db.commit()
        
                save_state(db, user, ASK_DISTRICT)
                send_text(
                    wa_id,
                    t(user, "district_retry")
                )
                return jsonify({"status": "ok"}), 200        

            if user.temp_district and user.temp_state:
                send_buttons(
                    wa_id,
                    (
                        f"{t(user, 'location_found')}\n"
                        f"*{user.temp_district}, {user.temp_state}*\n\n"
                        f"{t(user, 'confirm_location')}"
                    ),
                    [
                        {"id": "loc_yes", "title": f"✅ {t(user, 'confirm_yes')}"},
                        {
                            "id": "loc_change",
                            "title": f"✏️ {t(user, 'confirm_change')}",
                        },
                    ],
                )
            else:
                user.flow_state = ASK_DISTRICT
                db.commit()
                send_text(wa_id, t(user, "district_retry"))
            return jsonify({"status": "ok"}), 200
        
        # -------------------------------
        # Category (STRICT & SAFE)
        # -------------------------------
        if user.flow_state == ASK_CATEGORY:
            category = None
        
            # ---------------------------------
            # Category selected from list
            # ---------------------------------
            if interactive_id and interactive_id.startswith("cat_"):
                category = interactive_id.replace("cat_", "")
        
            # ---------------------------------
            # Ignore empty / status events
            # ---------------------------------
            if not category and not text_body:
                return jsonify({"status": "ignored"}), 200
        
            # ---------------------------------
            # Still invalid → ask again
            # ---------------------------------
            if not category:
                send_text(wa_id, t(user, "category_retry"))
                send_category_list(wa_id, user)
                return jsonify({"status": "ok"}), 200
        
            # ---------------------------------
            # Save category & move forward
            # ---------------------------------
            
            user.category = category
            db.commit()
            
            save_state(db, user, ASK_SUBCATEGORY)
            
            # category is already normalized key
            send_subcategory_list(
                db,
                wa_id,
                user,
                user.category
            )

            return jsonify({"status": "ok"}), 200

        # -------------------------------
        # Sub Category (STRICT & SAFE)
        # -------------------------------
        if user.flow_state == ASK_SUBCATEGORY:
        
            if not interactive_id:
                send_text(wa_id, t(user, "subcategory_retry"))
                send_subcategory_list(db, wa_id, user, user.category)
                return jsonify({"status": "ok"}), 200
        
            if not interactive_id.startswith("subcat::"):
                logger.info(
                    "Invalid subcategory input | wa_id=%s | id=%s",
                    masked_identifier(wa_id),
                    interactive_id,
                )
                send_text(wa_id, t(user, "subcategory_retry"))
                send_subcategory_list(db, wa_id, user, user.category)
                return jsonify({"status": "ok"}), 200
        
            # Parse ID
            parsed_category, subcategory = parse_subcategory_id(interactive_id)
            expected_category = user.category
        
            if not expected_category:
                logger.error(
                    "Category missing during ASK_SUBCATEGORY | wa_id=%s",
                    masked_identifier(wa_id),
                )
                save_state(db, user, ASK_CATEGORY)
                send_category_list(wa_id, user)
                return jsonify({"status": "ok"}), 200
        
            if not parsed_category or parsed_category != expected_category:
                send_text(wa_id, t(user, "subcategory_mismatch"))
                send_subcategory_list(db, wa_id, user, expected_category)
                return jsonify({"status": "ok"}), 200
        
            # Save subcategory
            user.subcategory = subcategory
            db.commit()
        
            # Analytics
            record = (
                db.query(CategoryAnalytics)
                .filter_by(category=parsed_category, subcategory=subcategory)
                .first()
            )
        
            if record:
                record.count += 1
            else:
                db.add(CategoryAnalytics(
                    category=parsed_category,
                    subcategory=subcategory,
                    count=1,
                ))
        
            db.commit()
        
            begin_case_brief(db, user, wa_id)
        
            return jsonify({"status": "ok"}), 200

        # -------------------------------
        # Structured case brief
        # -------------------------------
        if user.flow_state in {ASK_BRIEF_SUMMARY, EDIT_BOOKING_SUMMARY}:
            brief = _latest_unattached_case_brief(db, user)
            summary = (text_body or "").strip()
            if not brief:
                begin_case_brief(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id or not 1 <= len(summary) <= 700:
                send_text(wa_id, t(user, "brief_summary_retry"))
                return jsonify({"status": "ok"}), 200
            brief.issue_summary = summary
            brief.urgency = None
            brief.safety_concerns = None
            if user.flow_state == EDIT_BOOKING_SUMMARY:
                db.commit()
                send_booking_review(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            user.flow_state = ASK_DATE
            db.commit()
            send_available_dates(db, user, wa_id)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_BRIEF_DEADLINE:
            brief = _latest_unattached_case_brief(db, user)
            value = (text_body or "").strip()
            if not brief:
                begin_case_brief(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id or not 2 <= len(value) <= 300:
                send_text(wa_id, t(user, "brief_dates_retry"))
                return jsonify({"status": "ok"}), 200
            brief.important_dates = value
            send_minimum_case_brief_review(db, user, wa_id, brief)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_BRIEF_STAGE:
            brief = _paid_case_brief(db, user)
            if not brief:
                begin_paid_brief_preparation(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            stage_values = {
                "notice": "Notice or demand received",
                "pre_litigation": "Before court or formal filing",
                "court": "Court or authority proceeding",
                "appeal": "Appeal or post-order stage",
                "other": "Other or unsure",
            }
            stage_key = (
                interactive_id.removeprefix("brief_stage::")
                if interactive_id
                and interactive_id.startswith("brief_stage::")
                else ""
            )
            if stage_key not in stage_values:
                send_text(wa_id, t(user, "brief_stage_retry"))
                send_case_brief_stage(db, user, wa_id, brief)
                return jsonify({"status": "ok"}), 200
            brief.legal_stage = stage_values[stage_key]
            user.flow_state = ASK_BRIEF_DATES
            db.commit()
            send_text(wa_id, t(user, "brief_preparation_dates_prompt"))
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_BRIEF_DATES:
            brief = _paid_case_brief(db, user)
            value = (text_body or "").strip()
            if not brief:
                begin_paid_brief_preparation(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id or not 2 <= len(value) <= 300:
                send_text(wa_id, t(user, "brief_dates_retry"))
                return jsonify({"status": "ok"}), 200
            brief.important_dates = value
            user.flow_state = ASK_BRIEF_OUTCOME
            db.commit()
            send_text(wa_id, t(user, "brief_preparation_outcome_prompt"))
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_BRIEF_OUTCOME:
            brief = _paid_case_brief(db, user)
            value = (text_body or "").strip()
            if not brief:
                begin_paid_brief_preparation(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id or not 10 <= len(value) <= 500:
                send_text(wa_id, t(user, "brief_outcome_retry"))
                return jsonify({"status": "ok"}), 200
            brief.desired_outcome = value
            user.flow_state = ASK_BRIEF_DOCUMENTS
            db.commit()
            send_text(wa_id, t(user, "brief_documents_prompt"))
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_BRIEF_URGENCY:
            brief = _latest_unattached_case_brief(db, user)
            if not brief:
                begin_case_brief(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            urgency_values = {
                "standard": "Standard",
                "time_sensitive": "Time-sensitive",
                "immediate_safety": "Immediate safety concern",
            }
            urgency_key = (
                interactive_id.removeprefix("brief_urgency::")
                if interactive_id
                and interactive_id.startswith("brief_urgency::")
                else ""
            )
            if urgency_key not in urgency_values:
                send_case_brief_urgency(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            brief.urgency = urgency_values[urgency_key]
            if urgency_key == "immediate_safety":
                user.flow_state = ASK_BRIEF_SAFETY
                db.commit()
                send_text(wa_id, t(user, "brief_safety_prompt"))
            elif urgency_key == "time_sensitive":
                brief.safety_concerns = "None disclosed"
                user.flow_state = ASK_BRIEF_DEADLINE
                db.commit()
                send_text(wa_id, t(user, "brief_deadline_prompt"))
            else:
                brief.safety_concerns = "None disclosed"
                send_minimum_case_brief_review(db, user, wa_id, brief)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_BRIEF_SAFETY:
            brief = _latest_unattached_case_brief(db, user)
            value = (text_body or "").strip()
            if not brief:
                begin_case_brief(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id or not 10 <= len(value) <= 500:
                send_text(wa_id, t(user, "brief_safety_retry"))
                return jsonify({"status": "ok"}), 200
            brief.safety_concerns = value
            send_minimum_case_brief_review(db, user, wa_id, brief)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_BRIEF_DOCUMENTS:
            brief = _paid_case_brief(db, user)
            documents = _parse_case_brief_documents(text_body or "")
            if not brief:
                begin_paid_brief_preparation(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id or documents is None:
                send_text(wa_id, t(user, "brief_documents_retry"))
                return jsonify({"status": "ok"}), 200
            brief.documents_json = json.dumps(documents, ensure_ascii=False)
            user.flow_state = ASK_BRIEF_OPPOSING_PARTY
            db.commit()
            send_text(wa_id, t(user, "brief_opposing_prompt"))
            return jsonify({"status": "ok"}), 200

        if user.flow_state == ASK_BRIEF_OPPOSING_PARTY:
            brief = _paid_case_brief(db, user)
            value = (text_body or "").strip()
            if not brief:
                begin_paid_brief_preparation(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id or not 2 <= len(value) <= 240:
                send_text(wa_id, t(user, "brief_opposing_retry"))
                return jsonify({"status": "ok"}), 200
            if value.casefold() in {
                "skip", "none", "na", "n/a", "nahi", "नाही", "नहीं"
            }:
                value = "None disclosed"
            brief.opposing_party = value
            send_case_brief_review(
                db,
                user,
                wa_id,
                brief,
                flow_state=REVIEW_PREP_CASE_BRIEF,
            )
            return jsonify({"status": "ok"}), 200

        if user.flow_state == REVIEW_CASE_BRIEF:
            brief = _latest_unattached_case_brief(db, user)
            if not brief:
                begin_case_brief(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id == BTN_BRIEF_EDIT:
                brief.issue_summary = None
                brief.legal_stage = None
                brief.important_dates = None
                brief.desired_outcome = None
                brief.urgency = None
                brief.safety_concerns = None
                brief.opposing_party = None
                brief.documents_json = "[]"
                user.flow_state = ASK_BRIEF_SUMMARY
                db.commit()
                send_text(wa_id, t(user, "brief_summary_prompt"))
                return jsonify({"status": "ok"}), 200
            if interactive_id == BTN_BRIEF_CANCEL:
                brief.status = "CANCELLED"
                clear_booking_draft(user)
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "brief_cancelled"))
                send_home(wa_id, user)
                return jsonify({"status": "ok"}), 200
            if interactive_id != BTN_BRIEF_CONFIRM:
                send_minimum_case_brief_review(db, user, wa_id, brief)
                return jsonify({"status": "ok"}), 200
            now = utc_now()
            brief.status = "CONFIRMED"
            brief.consent_version = CASE_BRIEF_CONSENT_VERSION
            brief.consented_at = now
            brief.confirmed_at = now
            record_user_consent(
                db,
                user,
                purpose="ADVOCATE_CASE_BRIEF_SHARING",
                policy_version=CASE_BRIEF_CONSENT_VERSION,
            )
            user.flow_state = ASK_DATE
            db.commit()
            send_text(wa_id, t(user, "brief_confirmed"))
            send_available_dates(db, user, wa_id)
            return jsonify({"status": "ok"}), 200

        if user.flow_state == REVIEW_PREP_CASE_BRIEF:
            brief = _paid_case_brief(db, user)
            if not brief:
                begin_paid_brief_preparation(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id == BTN_PREP_BRIEF_EDIT:
                brief.legal_stage = None
                brief.important_dates = None
                brief.desired_outcome = None
                brief.opposing_party = None
                brief.documents_json = "[]"
                db.commit()
                send_case_brief_stage(db, user, wa_id, brief)
                return jsonify({"status": "ok"}), 200
            if interactive_id == BTN_PREP_BRIEF_SKIP:
                user.flow_state = PAYMENT_CONFIRMED
                db.commit()
                send_text(wa_id, t(user, "brief_preparation_saved"))
                return jsonify({"status": "ok"}), 200
            if interactive_id != BTN_PREP_BRIEF_CONFIRM:
                send_case_brief_review(
                    db,
                    user,
                    wa_id,
                    brief,
                    flow_state=REVIEW_PREP_CASE_BRIEF,
                )
                return jsonify({"status": "ok"}), 200
            brief.status = "PREPARED"
            brief.updated_at = utc_now()
            user.flow_state = PAYMENT_CONFIRMED
            db.commit()
            send_text(wa_id, t(user, "brief_preparation_complete"))
            return jsonify({"status": "ok"}), 200

        
        # -------------------------------
        # Date (STRICT & SAFE)
        # -------------------------------
        if user.flow_state == ASK_DATE:
            # ---------------------------------
            # Ignore empty / status events
            # ---------------------------------
            if not interactive_id:
                send_text(wa_id, t(user, "select_date_retry"))
                send_available_dates(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
        
            # ---------------------------------
            # Date selected from list
            # ---------------------------------
            if not interactive_id.startswith("date_"):
                send_text(wa_id, t(user, "select_date_retry"))
                return jsonify({"status": "ok"}), 200
        
            date_str = interactive_id.replace("date_", "").strip()
        
            # ---------------------------------
            # Validate date format
            # ---------------------------------
        
            try:
                selected_date = datetime.strptime(date_str, "%Y-%m-%d").date()
                today = datetime.now(IST).date()
            
                if selected_date < today:
                    send_text(wa_id, t(user, "past_date_error"))
                    send_available_dates(db, user, wa_id)
                    return jsonify({"status": "ok"}), 200
            
            except ValueError:
                send_text(wa_id, t(user, "invalid_date"))
                return jsonify({"status": "ok"}), 200
            # ---------------------------------
            # Save date & move forward
            # ---------------------------------
            
            user.temp_date = date_str
            user.flow_state = ASK_SLOT
            db.commit()
            if not send_available_slots(db, user, wa_id, date_str):
                user.flow_state = ASK_DATE
                db.commit()
                send_available_dates(db, user, wa_id)
        
            return jsonify({"status": "ok"}), 200
            
        # -------------------------------
        # Slot (STRICT & SAFE)
        # -------------------------------
        if user.flow_state == ASK_SLOT:
            # ---------------------------------
            # Ignore empty / status events
            # ---------------------------------
            if not interactive_id:
                send_text(wa_id, t(user, "slot_retry"))
                send_available_slots(db, user, wa_id, user.temp_date)
                return jsonify({"status": "ok"}), 200

            # ---------------------------------
            # SAFETY: User clicked a DATE again
            # ---------------------------------
            if interactive_id.startswith("date_"):
                save_state(db, user, ASK_DATE)
                return jsonify({"status": "ok"}), 200
        
            # ---------------------------------
            # Validate slot selection
            # ---------------------------------
            if not interactive_id.startswith("slot_"):
                send_text(wa_id, t(user, "slot_retry"))
                return jsonify({"status": "ok"}), 200
        
            slot_code = interactive_id.replace("slot_", "").strip()
        
            # ---------------------------------
            # Validate slot exists
            # ---------------------------------
            if slot_code not in SLOT_MAP:
                send_text(wa_id, t(user, "invalid_slot"))
                send_available_slots(db, user, wa_id, user.temp_date)
                return jsonify({"status": "ok"}), 200
        
            required_fields = [
                user.name,
                user.state_name,
                user.district_name,
                user.category,
                user.temp_date,
            ]
            if not all(required_fields):
                user.flow_state = ASK_NAME
                db.commit()
                send_text(wa_id, t(user, "booking_missing"))
                return jsonify({"status": "ok"}), 200

            user.temp_slot = slot_code
            db.commit()
            if send_booking_review(db, user, wa_id):
                record_event(
                    "booking_review_viewed",
                    {
                        "category": user.category,
                        "date": user.temp_date,
                        "slot": slot_code,
                    },
                    user_id=user.id,
                )
            return jsonify({"status": "ok"}), 200

        # -------------------------------
        # Review before creating payment link
        # -------------------------------
        if user.flow_state in {REVIEW_BOOKING, REVIEW_BOOKING_EDIT}:
            if interactive_id == BTN_REVIEW_EDIT:
                user.flow_state = REVIEW_BOOKING_EDIT
                db.commit()
                send_buttons(wa_id, t(user, "booking_edit_prompt"), [
                    {"id": BTN_REVIEW_EDIT_ISSUE, "title": t(user, "booking_edit_issue")},
                    {"id": BTN_REVIEW_CHANGE_TIME, "title": t(user, "change_time")},
                    {"id": BTN_REVIEW_EDIT_BACK, "title": t(user, "booking_edit_back")},
                ])
                return jsonify({"status": "ok"}), 200
            if user.flow_state == REVIEW_BOOKING_EDIT and interactive_id == BTN_REVIEW_EDIT_ISSUE:
                user.flow_state = EDIT_BOOKING_SUMMARY
                db.commit()
                send_text(wa_id, t(user, "brief_summary_prompt"))
                return jsonify({"status": "ok"}), 200
            if interactive_id == BTN_REVIEW_EDIT_BACK:
                send_booking_review(db, user, wa_id)
                return jsonify({"status": "ok"}), 200
            if interactive_id == BTN_REVIEW_CHANGE_TIME:
                user.temp_slot = None
                user.flow_state = ASK_DATE
                db.commit()
                send_available_dates(db, user, wa_id)
                return jsonify({"status": "ok"}), 200

            if interactive_id == BTN_REVIEW_CANCEL:
                _cancel_unattached_case_briefs(db, user)
                clear_booking_draft(user)
                user.flow_state = NORMAL
                db.commit()
                send_text(wa_id, t(user, "booking_cancelled_before_payment"))
                send_home(wa_id, user)
                record_event("booking_cancelled_before_payment", user_id=user.id)
                return jsonify({"status": "ok"}), 200

            if user.flow_state != REVIEW_BOOKING or interactive_id != BTN_REVIEW_PAY:
                send_booking_review(db, user, wa_id)
                return jsonify({"status": "ok"}), 200

            brief = _latest_unattached_case_brief(db, user)
            if not brief or not brief.issue_summary:
                user.flow_state = ASK_BRIEF_SUMMARY
                db.commit()
                send_text(wa_id, t(user, "brief_summary_prompt"))
                return jsonify({"status": "ok"}), 200
            now = utc_now()
            brief.status = "CONFIRMED"
            brief.consent_version = CASE_BRIEF_CONSENT_VERSION
            brief.consented_at = now
            brief.confirmed_at = now
            record_user_consent(db, user, purpose="ADVOCATE_CASE_BRIEF_SHARING",
                                policy_version=CASE_BRIEF_CONSENT_VERSION)

            record_user_consent(
                db,
                user,
                purpose="BOOKING_PAYMENT",
                policy_version=BOOKING_TERMS_VERSION,
            )
            booking, payment_link = create_booking_temp(
                db=db,
                user=user,
                name=user.name,
                state=user.state_name,
                district=user.district_name,
                category=user.category,
                subcategory=user.subcategory,
                date=user.temp_date,
                slot_code=user.temp_slot,
            )

            if not booking:
                user.temp_slot = None
                user.flow_state = ASK_DATE
                db.commit()
                send_text(wa_id, f"⚠️ {payment_link}")
                send_available_dates(db, user, wa_id)
                return jsonify({"status": "ok"}), 200

            _attach_confirmed_case_brief(db, user, booking)
            user.last_payment_link = payment_link
            user.flow_state = WAITING_PAYMENT
            db.commit()
            send_pending_payment_options(user, wa_id, booking)
            record_event(
                "payment_link_created",
                {
                    "booking_id": booking.id,
                    "category": booking.category,
                    "amount": booking.amount,
                },
                user_id=user.id,
            )
            return jsonify({"status": "ok"}), 200

        # ===============================
        # WAITING PAYMENT (SAFE MODE)
        # ===============================
        if user.flow_state == WAITING_PAYMENT:
        
            # Ignore delivery/status callbacks
            if not text_body:
                return jsonify({"status": "ignored"}), 200
        
            booking = latest_booking(db, wa_id)
            if booking and booking.status == BookingStatus.EXPIRED:
                clear_booking_draft(user)
                user.flow_state = ASK_DATE
                db.commit()
                send_text(wa_id, t(user, "booking_status_expired"))
                send_available_dates(db, user, wa_id)
                return jsonify({"status": "ok"}), 200

            # Resend payment options without trapping the user away from help.
            send_pending_payment_options(user, wa_id, booking)

            return jsonify({"status": "ok"}), 200

                
        # -------------------------------
        # Default fallback (safe)
        # -------------------------------
        if user.flow_state == NORMAL and text_body:
            send_text(wa_id, t(user, "recovery_menu"))
            send_home(wa_id, user)
            return jsonify({"status": "recovery_menu_sent"}), 200

        return jsonify({"status": "ignored"}), 200
    except WhatsAppDeliveryError as exc:
        completed, job_id = complete_inbound_after_delivery_failure(
            db,
            message_id,
            exc,
        )
        if completed:
            # after_request must not overwrite the delivery outcome or perform
            # a second terminal-state transaction.
            g.inbound_message_claimed = False
            if job_id is not None:
                submit_outbox_job(job_id)
            logger.warning(
                "Inbound business state preserved after outbound failure | "
                "request_id=%s | retry_queued=%s | ambiguous=%s",
                g.request_id,
                job_id is not None,
                exc.ambiguous,
            )
            return (
                jsonify(
                    {
                        "status": (
                            "delivery_queued"
                            if job_id is not None
                            else "delivery_not_retried"
                        )
                    }
                ),
                200,
            )

        db.rollback()
        fail_inbound_message(message_id, "OutboundDeliveryPersistenceError")
        logger.exception(
            "Failed outbound delivery could not be persisted | request_id=%s",
            g.request_id,
        )
        return jsonify({"status": "retry"}), 503
    except Exception:
        # Roll back partial work and fail the lease-aware claim. Meta can retry
        # a transient failure instead of the event being lost forever.
        try:
            db.rollback()
        except Exception:
            pass

        fail_inbound_message(message_id, "InboundProcessingError")
    
        try:
            if wa_id and wa_id != "UNKNOWN":
                safe_wa_id = wa_id[:5] + "*****" + wa_id[-2:]
            else:
                safe_wa_id = "UNKNOWN"
        except Exception:
            safe_wa_id = "UNKNOWN"
    
        logger.exception(
            "Webhook processing failed; provider retry requested | wa_id=%s",
            safe_wa_id,
        )
        return jsonify({"status": "retry"}), 503
    finally:
        _release_user_processing_lock(wa_id, processing_lock)
        db.close()

_CLOSED_PAYMENT_RECONCILIATION_STATUSES = frozenset(
    {
        "AUTO_RESOLVED",
        "RESOLVED",
        "REFUND_INITIATED",
        "REFUNDED",
        "IGNORED",
    }
)
_MANUAL_PAYMENT_RECONCILIATION_STATUSES = frozenset(
    {
        "RESOLVED",
        "REFUND_INITIATED",
        "REFUNDED",
        "IGNORED",
    }
)
_RAZORPAY_PAYMENT_ID_PATTERN = re.compile(r"pay_[A-Za-z0-9]{1,251}")
_RAZORPAY_PAYMENT_LINK_ID_PATTERN = re.compile(
    r"plink_[A-Za-z0-9]{1,249}"
)


def _find_manual_payment_disposition(
    db,
    *,
    payment_id: str,
    payment_link_id: str,
) -> PaymentReconciliation | None:
    return next(
        (
            item
            for item in lock_matching_payment_reconciliations(
                db,
                payment_id=payment_id,
                payment_link_id=payment_link_id,
            )
            if item.status
            in _MANUAL_PAYMENT_RECONCILIATION_STATUSES
        ),
        None,
    )


def _persist_manual_disposition_event(
    db,
    *,
    event_id: str,
    event_type: str,
    payload_hash: str,
    disposition: PaymentReconciliation,
) -> None:
    """Record the replay without changing an operator's terminal decision."""

    event = (
        db.query(WebhookEvent)
        .filter(
            WebhookEvent.provider == "razorpay",
            WebhookEvent.event_id == event_id,
        )
        .with_for_update()
        .first()
    )
    if not event:
        event = WebhookEvent(
            provider="razorpay",
            event_id=event_id,
            received_at=utc_now(),
        )
        db.add(event)
    now = utc_now()
    event.event_type = event_type
    event.payload_hash = payload_hash
    event.status = "MANUAL_DISPOSITION"
    event.attempts = (event.attempts or 0) + 1
    event.last_error = (
        f"TERMINAL_RECONCILIATION_{disposition.status}"
    )[:500]
    event.processed_at = now
    # Financial/manual evidence is intentionally retained.
    event.expires_at = None
    db.commit()


def _upsert_payment_reconciliation(
    db,
    *,
    payment_id: str,
    payment_link_id: str,
    reason: str,
    booking=None,
    received_amount=None,
    currency: str | None = None,
) -> PaymentReconciliation:
    reconciliation = (
        db.query(PaymentReconciliation)
        .filter(
            PaymentReconciliation.provider == "razorpay",
            PaymentReconciliation.payment_id == payment_id,
        )
        .with_for_update()
        .first()
    )
    if (
        reconciliation
        and reconciliation.status
        in _CLOSED_PAYMENT_RECONCILIATION_STATUSES
    ):
        # Provider retries must never reopen or rewrite an operator/system
        # disposition, especially after a refund has been initiated.
        return reconciliation

    if not reconciliation:
        reconciliation = PaymentReconciliation(
            provider="razorpay",
            payment_id=payment_id,
        )
        db.add(reconciliation)

    reconciliation.payment_link_id = (
        payment_link_id or reconciliation.payment_link_id
    )
    if booking is not None:
        reconciliation.booking_id = booking.id
    reconciliation.reason = reason
    reconciliation.status = "OPEN"
    if booking is not None:
        reconciliation.expected_amount = int(booking.amount) * 100
    if isinstance(received_amount, int) and not isinstance(
        received_amount,
        bool,
    ):
        reconciliation.received_amount = int(received_amount)
    if currency:
        reconciliation.currency = str(currency)[:8]
    if booking is not None or not reconciliation.details_json:
        reconciliation.details_json = json.dumps(
            {
                "booking_status": (
                    getattr(getattr(booking, "status", None), "value", None)
                    or str(getattr(booking, "status", "") or "")
                )[:40],
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    db.flush()
    return reconciliation


def _persist_payment_review(
    db,
    *,
    event_id: str,
    event_type: str,
    payload_hash: str,
    webhook_status: str,
    payment_link_id: str,
    reason: str,
    booking=None,
    received_amount=None,
    currency: str | None = None,
) -> PaymentReconciliation:
    event = (
        db.query(WebhookEvent)
        .filter(
            WebhookEvent.provider == "razorpay",
            WebhookEvent.event_id == event_id,
        )
        .first()
    )
    if not event:
        event = WebhookEvent(
            provider="razorpay",
            event_id=event_id,
            received_at=utc_now(),
        )
        db.add(event)
    event.event_type = event_type
    event.payload_hash = payload_hash
    event.status = webhook_status
    event.attempts = (event.attempts or 0) + 1
    event.last_error = reason[:500]
    event.processed_at = None
    # Financial exceptions remain until an operator explicitly resolves them.
    event.expires_at = None

    reconciliation = _upsert_payment_reconciliation(
        db,
        payment_id=event_id,
        payment_link_id=payment_link_id,
        reason=reason,
        booking=booking,
        received_amount=received_amount,
        currency=currency,
    )
    if (
        reconciliation.status == "OPEN"
        and PAYMENT_RECONCILIATION_EMAILS
    ):
        enqueue_job(
            db,
            "payment_reconciliation_alert",
            {"payment_reconciliation_id": reconciliation.id},
            dedupe_key=(
                f"payment-review:{reconciliation.id}:"
                f"{reason[:64]}"
            ),
        )
    db.commit()
    return reconciliation


def _ensure_booking_fulfillment(
    db,
    booking,
    *,
    capacity_conflict: str | None = None,
) -> BookingFulfillment:
    return ensure_booking_fulfillment(
        db,
        booking,
        capacity_conflict=capacity_conflict,
    )


# ===============================
# PAYMENT WEBHOOK
# ===============================
@app.route("/payment/webhook", methods=["POST"])
def payment_webhook():
    db = get_db()
    event_id = None
    event_type = None
    payload_hash = None
    try:
        # Verify the exact raw bytes before parsing attacker-controlled JSON.
        raw_payload = request.get_data(cache=True)
        signature = request.headers.get("X-Razorpay-Signature", "").strip()

        if RAZORPAY_MODE not in {"test", "live"}:
            logger.critical("Invalid RAZORPAY_MODE configuration")
            return "Server misconfiguration", 500
        razorpay_webhook_secrets = tuple(
            secret
            for secret in (
                RAZORPAY_WEBHOOK_SECRET,
                RAZORPAY_WEBHOOK_SECRET_PREVIOUS,
            )
            if secret
        )
        if not razorpay_webhook_secrets:
            logger.critical("RAZORPAY_WEBHOOK_SECRET is not configured")
            return "Server misconfiguration", 500
        if not signature:
            logger.warning("Missing Razorpay signature")
            return "Signature missing", 400

        signature_valid = any(
            hmac.compare_digest(
                hmac.new(
                    secret.encode("utf-8"),
                    raw_payload,
                    hashlib.sha256,
                ).hexdigest(),
                signature,
            )
            for secret in razorpay_webhook_secrets
        )
        if not signature_valid:
            logger.warning(
                "Invalid Razorpay signature | request_id=%s",
                getattr(g, "request_id", "unknown"),
            )
            return "Invalid signature", 400

        try:
            data = json.loads(raw_payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return "Invalid JSON", 400
        if not isinstance(data, dict):
            return "Invalid payload", 400

        event_type = str(data.get("event") or "")
        if event_type != "payment_link.paid":
            return "Ignored", 200

        # A signed event ID is the primary replay control. The timestamp window
        # is a configurable secondary guard and may be disabled with zero.
        event_created_at = data.get("created_at")
        now = utc_now()
        if event_created_at is not None:
            try:
                event_time = datetime.fromtimestamp(
                    int(event_created_at),
                    tz=timezone.utc,
                ).replace(tzinfo=None)
            except (TypeError, ValueError, OSError, OverflowError):
                return "Invalid timestamp", 400
            if event_time > now + timedelta(minutes=5):
                return "Invalid future timestamp", 400
            if (
                WEBHOOK_REPLAY_WINDOW_SECONDS
                and (now - event_time).total_seconds()
                > WEBHOOK_REPLAY_WINDOW_SECONDS
            ):
                # A valid captured payment must not be discarded solely
                # because delivery was delayed. The durable event/payment ID
                # remains the replay control.
                logger.warning(
                    "Delayed signed payment event accepted for reconciliation"
                )

        payload = data.get("payload")
        payment = (
            payload.get("payment", {}).get("entity")
            if isinstance(payload, dict)
            else None
        )
        payment_link = (
            payload.get("payment_link", {}).get("entity")
            if isinstance(payload, dict)
            else None
        )
        if not isinstance(payment, dict) or not isinstance(payment_link, dict):
            return "Invalid payment payload", 400

        raw_payment_id = payment.get("id")
        raw_payment_link_id = payment_link.get("id")
        if (
            not isinstance(raw_payment_id, str)
            or not isinstance(raw_payment_link_id, str)
        ):
            return "Missing payment identifiers", 400
        payment_id = raw_payment_id.strip()
        payment_link_id = raw_payment_link_id.strip()
        if (
            not _RAZORPAY_PAYMENT_ID_PATTERN.fullmatch(payment_id)
            or not _RAZORPAY_PAYMENT_LINK_ID_PATTERN.fullmatch(
                payment_link_id
            )
        ):
            return "Invalid payment identifiers", 400

        event_id = payment_id
        payload_hash = hashlib.sha256(raw_payload).hexdigest()

        # A final operator disposition is authoritative even when the payment
        # never matched a booking or Razorpay is temporarily unavailable.
        # Recheck after the provider lookup below to close the concurrent
        # operator-resolution race before entitlement can be granted.
        manual_disposition = _find_manual_payment_disposition(
            db,
            payment_id=payment_id,
            payment_link_id=payment_link_id,
        )
        if manual_disposition:
            _persist_manual_disposition_event(
                db,
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                disposition=manual_disposition,
            )
            logger.warning(
                "Delayed payment event preserved terminal disposition | "
                "reconciliation_id=%s | status=%s",
                manual_disposition.id,
                manual_disposition.status,
            )
            return "Terminal disposition preserved", 202

        payment_status = str(payment.get("status") or "").lower()
        payment_link_status = str(payment_link.get("status") or "").lower()
        paid_amount = payment.get("amount")
        paid_currency = str(payment.get("currency") or "").upper()

        existing_event = (
            db.query(WebhookEvent)
            .filter(
                WebhookEvent.provider == "razorpay",
                WebhookEvent.event_id == event_id,
            )
            .first()
        )
        if existing_event and existing_event.status == "DONE":
            return "OK", 200

        if not (
            payment_status == "captured"
            and payment_link_status == "paid"
        ):
            logger.warning(
                "Payment event is not final | payment_status=%s | link_status=%s",
                payment_status,
                payment_link_status,
            )
            return "Not finalized", 409

        document_order = (
            db.query(DocumentOrder)
            .filter(
                DocumentOrder.razorpay_payment_link_id
                == payment_link_id
            )
            .with_for_update()
            .one_or_none()
        )
        if document_order is not None:
            if document_order.payment_processed:
                if (
                    document_order.razorpay_payment_id == payment_id
                    and (
                        document_order.state == "FINAL_AVAILABLE"
                        or document_order.output_classification
                        == "ADVOCATE_ISSUED_NOTICE"
                    )
                ):
                    if not existing_event:
                        existing_event = WebhookEvent(
                            provider="razorpay",
                            event_id=event_id,
                            event_type=event_type,
                            payload_hash=payload_hash,
                            status="DONE",
                            attempts=1,
                            processed_at=now,
                            expires_at=now
                            + timedelta(days=WEBHOOK_EVENT_TTL_DAYS),
                        )
                        db.add(existing_event)
                        try:
                            db.commit()
                        except IntegrityError:
                            db.rollback()
                    return "OK", 200
                document_order.state = "NEEDS_ATTENTION"
                document_order.exception_code = "DOCUMENT_PAYMENT_CONFLICT"
                db.commit()
                return "Accepted for review", 202

            try:
                current_link, current_payment = (
                    fetch_current_razorpay_capture(
                        payment_link_id,
                        payment_id,
                    )
                )
            except Exception:
                logger.exception(
                    "Current Razorpay document payment lookup failed | "
                    "order_ref=%s",
                    document_order.public_ref,
                )
                return "Provider verification unavailable", 503

            accepted_quote = None
            if (
                document_order.output_classification
                == "ADVOCATE_ISSUED_NOTICE"
            ):
                accepted_quote = (
                    db.query(DocumentQuote)
                    .filter(
                        DocumentQuote.document_order_id
                        == document_order.id,
                        DocumentQuote.status == "ACCEPTED",
                    )
                    .order_by(DocumentQuote.quote_version.desc())
                    .first()
                )

            document_payment_error = validate_current_document_capture(
                document_order,
                payment_id,
                current_link,
                current_payment,
                quote=accepted_quote,
            )
            if document_commerce_disabled(document_order):
                document_payment_error = "BETA_COMMERCE_DISABLED"
            if (
                document_payment_error is None
                and (
                    isinstance(paid_amount, bool)
                    or not isinstance(paid_amount, int)
                    or paid_amount != document_order.price_minor
                    or paid_currency != document_order.currency
                )
            ):
                document_payment_error = "DOCUMENT_WEBHOOK_AMOUNT_MISMATCH"

            existing_event = (
                db.query(WebhookEvent)
                .filter(
                    WebhookEvent.provider == "razorpay",
                    WebhookEvent.event_id == event_id,
                )
                .with_for_update()
                .first()
            )
            if existing_event and existing_event.status == "DONE":
                return "OK", 200
            if existing_event:
                existing_event.status = "PROCESSING"
                existing_event.attempts = (
                    existing_event.attempts or 0
                ) + 1
                existing_event.last_error = None
                existing_event.payload_hash = payload_hash
            else:
                existing_event = WebhookEvent(
                    provider="razorpay",
                    event_id=event_id,
                    event_type=event_type,
                    payload_hash=payload_hash,
                    status="PROCESSING",
                    attempts=1,
                    expires_at=now
                    + timedelta(days=WEBHOOK_EVENT_TTL_DAYS),
                )
                db.add(existing_event)
                try:
                    db.flush()
                except IntegrityError:
                    db.rollback()
                    return "Event is being processed", 503

            if document_payment_error:
                document_order.state = "NEEDS_ATTENTION"
                document_order.exception_code = document_payment_error
                existing_event.status = "REVIEW"
                existing_event.last_error = document_payment_error[:500]
                existing_event.processed_at = now
                db.commit()
                logger.critical(
                    "Document payment requires review | order_ref=%s | "
                    "reason=%s",
                    document_order.public_ref,
                    document_payment_error,
                )
                return "Accepted for review", 202

            advocate_issued = (
                document_order.output_classification
                == "ADVOCATE_ISSUED_NOTICE"
            )
            if advocate_issued:
                document_result = execute_notice_command(
                    db,
                    document_order,
                    actor=WorkflowActor("PROVIDER", 0),
                    command=RecordVerifiedPayment(
                        payment_id=payment_id,
                        amount_minor=paid_amount,
                        currency=paid_currency,
                    ),
                )
                document_result_reason = document_result.code
            else:
                document_result = apply_verified_document_payment(
                    db,
                    document_order,
                    payment_id=payment_id,
                    payment_amount=paid_amount,
                    payment_currency=paid_currency,
                )
                document_result_reason = document_result.reason_code
            if not document_result.ok:
                existing_event.status = "REVIEW"
                existing_event.last_error = document_result_reason[:500]
                existing_event.processed_at = now
                db.commit()
                logger.critical(
                    "Paid document release requires review | order_ref=%s | "
                    "reason=%s",
                    document_order.public_ref,
                    document_result_reason,
                )
                return "Accepted for review", 202

            document_user = (
                db.query(User)
                .filter(User.id == document_order.user_id)
                .one()
            )
            delivery_job = None
            if not advocate_issued:
                delivery_job = enqueue_final_delivery(
                    db,
                    document_order,
                    dedupe_key=(
                        f"document-payment:{payment_id}:final-delivery"
                    ),
                )
            existing_event.status = "DONE"
            existing_event.processed_at = now
            existing_event.last_error = None
            existing_event.expires_at = now + timedelta(
                days=WEBHOOK_EVENT_TTL_DAYS
            )
            db.commit()
            if delivery_job is not None:
                submit_outbox_job(delivery_job.id)
            record_event(
                "document_studio_payment_confirmed",
                {
                    "product_code": document_order.product_code,
                    "amount_minor": document_order.price_minor,
                    "mode": RAZORPAY_MODE,
                },
                user_id=document_user.id,
            )
            return "OK", 200

        booking = (
            db.query(Booking)
            .filter(Booking.razorpay_payment_link_id == payment_link_id)
            .first()
        )
        if not booking:
            reconciliation = _persist_payment_review(
                db,
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                webhook_status="UNMATCHED",
                payment_link_id=payment_link_id,
                reason="BOOKING_NOT_FOUND",
                received_amount=paid_amount,
                currency=paid_currency,
            )
            logger.error(
                "Captured payment requires reconciliation | reconciliation_id=%s",
                reconciliation.id,
            )
            # Keep requesting Razorpay retries in case a transaction/link race
            # is resolved shortly after this event.
            return "Booking not found", 503

        expected_amount = int(booking.amount) * 100
        if (
            isinstance(paid_amount, bool)
            or not isinstance(paid_amount, int)
            or paid_currency != "INR"
            or paid_amount != expected_amount
        ):
            reconciliation = _persist_payment_review(
                db,
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                webhook_status="AMOUNT_MISMATCH",
                payment_link_id=payment_link_id,
                reason="AMOUNT_OR_CURRENCY_MISMATCH",
                booking=booking,
                received_amount=paid_amount,
                currency=paid_currency,
            )
            logger.critical(
                "Captured payment amount requires review | "
                "booking_id=%s | reconciliation_id=%s",
                booking.id,
                reconciliation.id,
            )
            # The exception is durable, so stop an endless provider retry
            # storm while leaving the booking unpaid pending operator review.
            return "Accepted for review", 202

        # The signed webhook is an event snapshot, not proof of the payment's
        # current refund/capture state. Release the read transaction before
        # making two bounded authenticated provider calls, then lock and
        # validate the current booking again before any entitlement change.
        db.rollback()
        (
            current_payment_link,
            current_payment,
        ) = fetch_current_razorpay_capture(
            payment_link_id,
            payment_id,
        )
        booking = (
            db.query(Booking)
            .filter(Booking.razorpay_payment_link_id == payment_link_id)
            .with_for_update()
            .first()
        )
        if not booking:
            reconciliation = _persist_payment_review(
                db,
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                webhook_status="UNMATCHED",
                payment_link_id=payment_link_id,
                reason="BOOKING_NOT_FOUND_AFTER_PROVIDER_LOOKUP",
                received_amount=paid_amount,
                currency=paid_currency,
            )
            logger.error(
                "Captured payment requires reconciliation after provider "
                "verification | reconciliation_id=%s",
                reconciliation.id,
            )
            return "Booking not found", 503

        expected_amount = int(booking.amount) * 100
        if (
            paid_currency != "INR"
            or paid_amount != expected_amount
        ):
            _persist_payment_review(
                db,
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                webhook_status="AMOUNT_MISMATCH",
                payment_link_id=payment_link_id,
                reason="BOOKING_CHANGED_DURING_PROVIDER_LOOKUP",
                booking=booking,
                received_amount=paid_amount,
                currency=paid_currency,
            )
            return "Accepted for review", 202

        manual_disposition = _find_manual_payment_disposition(
            db,
            payment_id=payment_id,
            payment_link_id=payment_link_id,
        )
        if manual_disposition:
            _persist_manual_disposition_event(
                db,
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                disposition=manual_disposition,
            )
            logger.warning(
                "Delayed payment event preserved terminal disposition | "
                "reconciliation_id=%s | status=%s",
                manual_disposition.id,
                manual_disposition.status,
            )
            return "Terminal disposition preserved", 202

        current_validation_error = validate_current_razorpay_capture(
            booking,
            payment_id,
            current_payment_link,
            current_payment,
        )
        if current_validation_error:
            reconciliation = _persist_payment_review(
                db,
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                webhook_status="CURRENT_STATE_REVIEW",
                payment_link_id=payment_link_id,
                reason=current_validation_error,
                booking=booking,
                received_amount=paid_amount,
                currency=paid_currency,
            )
            logger.critical(
                "Current Razorpay state requires review | "
                "booking_id=%s | reconciliation_id=%s | reason=%s",
                booking.id,
                reconciliation.id,
                current_validation_error,
            )
            return "Accepted for review", 202

        existing_event = (
            db.query(WebhookEvent)
            .filter(
                WebhookEvent.provider == "razorpay",
                WebhookEvent.event_id == event_id,
            )
            .with_for_update()
            .first()
        )
        if existing_event and existing_event.status == "DONE":
            return "OK", 200

        if booking.payment_processed:
            if (
                booking.razorpay_payment_id == payment_id
                and booking.status
                in (BookingStatus.PAID, BookingStatus.COMPLETED)
            ):
                # Backfill a durable inbox record for payments handled by the
                # previous production version.
                if not existing_event:
                    existing_event = WebhookEvent(
                        provider="razorpay",
                        event_id=event_id,
                        event_type=event_type,
                        payload_hash=payload_hash,
                        status="DONE",
                        attempts=1,
                        processed_at=now,
                        expires_at=now
                        + timedelta(days=WEBHOOK_EVENT_TTL_DAYS),
                    )
                    db.add(existing_event)
                    try:
                        db.commit()
                    except IntegrityError:
                        db.rollback()
                return "OK", 200
            logger.error(
                "Payment link was already processed with a different payment "
                "| booking_id=%s",
                booking.id,
            )
            reconciliation = _persist_payment_review(
                db,
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                webhook_status="PAYMENT_CONFLICT",
                payment_link_id=payment_link_id,
                reason="BOOKING_ALREADY_PAID_WITH_DIFFERENT_PAYMENT",
                booking=booking,
                received_amount=paid_amount,
                currency=paid_currency,
            )
            logger.critical(
                "Captured payment conflict requires review | "
                "reconciliation_id=%s",
                reconciliation.id,
            )
            return "Accepted for review", 202

        if existing_event:
            existing_event.status = "PROCESSING"
            existing_event.attempts = (existing_event.attempts or 0) + 1
            existing_event.last_error = None
            existing_event.payload_hash = payload_hash
        else:
            existing_event = WebhookEvent(
                provider="razorpay",
                event_id=event_id,
                event_type=event_type,
                payload_hash=payload_hash,
                status="PROCESSING",
                attempts=1,
                expires_at=now + timedelta(days=WEBHOOK_EVENT_TTL_DAYS),
            )
            db.add(existing_event)
            try:
                db.flush()
            except IntegrityError:
                # Another worker completed or claimed the same signed event.
                db.rollback()
                concurrent_event = (
                    db.query(WebhookEvent)
                    .filter(
                        WebhookEvent.provider == "razorpay",
                        WebhookEvent.event_id == event_id,
                    )
                    .first()
                )
                if concurrent_event and concurrent_event.status == "DONE":
                    return "OK", 200
                return "Event is being processed", 503

        capacity_conflict = payment_capacity_conflict(db, booking)

        booking = mark_booking_as_paid(
            db=db,
            payment_link_id=payment_link_id,
            payment_id=payment_id,
            payment_mode=RAZORPAY_MODE,
            commit=False,
        )
        if not booking:
            raise RuntimeError("payment_update_conflict")

        _ensure_booking_fulfillment(
            db,
            booking,
            capacity_conflict=capacity_conflict,
        )

        user = (
            db.query(User)
            .filter(User.whatsapp_id == booking.whatsapp_id)
            .first()
        )
        if user:
            user.flow_state = PAYMENT_CONFIRMED
            user.last_payment_link = None

        prior_reconciliation = (
            db.query(PaymentReconciliation)
            .filter(
                PaymentReconciliation.provider == "razorpay",
                PaymentReconciliation.payment_id == payment_id,
                PaymentReconciliation.status == "OPEN",
            )
            .first()
        )
        if prior_reconciliation and not capacity_conflict:
            prior_reconciliation.status = "AUTO_RESOLVED"
            prior_reconciliation.resolved_at = now
            prior_reconciliation.resolved_by = "payment_webhook"
            prior_reconciliation.resolution_note = (
                "Booking and amount matched on a later signed delivery."
            )
        elif capacity_conflict:
            _upsert_payment_reconciliation(
                db,
                payment_id=payment_id,
                payment_link_id=payment_link_id,
                reason="CAPACITY_CONFLICT_AFTER_CAPTURE",
                booking=booking,
                received_amount=paid_amount,
                currency=paid_currency,
            )

        job_ids = [
            enqueue_job(
                db,
                "payment_success_message",
                {"booking_id": booking.id},
                dedupe_key=f"payment:{payment_id}:success-message",
            ).id
        ]
        if EMAIL_NOTIFICATIONS_ENABLED and BOOKING_NOTIFICATION_EMAILS:
            job_ids.append(
                enqueue_job(
                    db,
                    "booking_notification",
                    {"booking_id": booking.id},
                    dedupe_key=f"payment:{payment_id}:booking-notification",
                ).id
            )
        if AUTO_SEND_RECEIPTS:
            job_ids.append(
                enqueue_job(
                    db,
                    "payment_receipt",
                    {"booking_id": booking.id},
                    dedupe_key=f"payment:{payment_id}:receipt",
                ).id
            )

        existing_event.status = "DONE"
        existing_event.processed_at = now
        existing_event.last_error = None
        existing_event.expires_at = now + timedelta(
            days=WEBHOOK_EVENT_TTL_DAYS
        )
        db.commit()

        # The committed outbox is the source of truth. This fast path reduces
        # user-visible latency; a worker safely handles anything left behind.
        for job_id in job_ids:
            submit_outbox_job(job_id)

        record_event(
            "payment_confirmed",
            {
                "booking_id": booking.id,
                "amount": booking.amount,
                "mode": RAZORPAY_MODE,
                "capacity_conflict": bool(capacity_conflict),
            },
            user_id=getattr(user, "id", None),
        )
        logger.info("Payment confirmed | booking_id=%s", booking.id)
        return "OK", 200

    except Exception as exc:
        db.rollback()
        logger.exception(
            "Razorpay webhook processing failed; retry requested | "
            "request_id=%s",
            getattr(g, "request_id", "unknown"),
        )

        # Persist a privacy-minimised failure marker when the database is
        # available. A later signed retry can safely resume this event.
        if event_id:
            try:
                failed_event = (
                    db.query(WebhookEvent)
                    .filter(
                        WebhookEvent.provider == "razorpay",
                        WebhookEvent.event_id == event_id,
                    )
                    .first()
                )
                if failed_event and failed_event.status != "DONE":
                    failed_event.status = "FAILED"
                    failed_event.attempts = (failed_event.attempts or 0) + 1
                    failed_event.last_error = type(exc).__name__[:500]
                    failed_event.expires_at = utc_now() + timedelta(
                        days=WEBHOOK_EVENT_TTL_DAYS
                    )
                elif not failed_event:
                    db.add(
                        WebhookEvent(
                            provider="razorpay",
                            event_id=event_id,
                            event_type=event_type,
                            payload_hash=payload_hash,
                            status="FAILED",
                            attempts=1,
                            last_error=type(exc).__name__[:500],
                            expires_at=utc_now()
                            + timedelta(days=WEBHOOK_EVENT_TTL_DAYS),
                        )
                    )
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("Unable to record failed payment webhook")

        return "Temporary processing failure", 503

    finally:
        db.close()
        
