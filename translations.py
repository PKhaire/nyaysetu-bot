TRANSLATIONS = {

    # =====================================================
    # 🇬🇧 ENGLISH (DEFAULT)
    # =====================================================
    "en": {
        # ---------- GENERAL ----------
        "welcome": (
            "🙏 Welcome to NyaySetu\n"
            "⚖️ The Bridge To Justice\n\n"
            "🆔 Case ID: {case_id}\n\n"
            "Please select your preferred language:"
        ),
        "restart": "Your session has been reset.\nPlease type \"Hi\" to start again.",

        # ---------- LEGAL GUIDANCE ----------
        "ask_ai_or_book": "How would you like to proceed?",
        "ask_ai": "Ask a Legal Question",
        "ai_paused_notice": ("*Important notice*\n\nAI legal questions are temporarily unavailable. AI answers may be incorrect or incomplete, so we’re working to improve this service.\n\nFor advice about your legal matter, you can book a paid consultation with an advocate."),
        "ai_paused_book": "Book consultation",
        "ai_paused_home": "Return home",
        "ask_ai_prompt": "Please type your legal query",
        "ai_cooldown": "Please wait for a moment before sending another message.",
        "book_consult": "Book Consultation",

        "rate_limit_exceeded": (
            "You are sending messages too quickly.\n"
            "Please wait for a moment and try again."
        ),
        # ---------- SYSTEM / STATUS ----------
        
        "ai_temporarily_unavailable": (
            "⚠️ AI service is temporarily unavailable.\n\n"
            "For personalised advice from a verified lawyer,\n"
            "type Book to continue with a paid consultation."
        ),
                
        "post_payment_ai_start": (
            "Your consultation is confirmed. Type RECEIPT for your receipt."
        ),
        
        "consultation_expired": (
            "⏳ Your consultation window has ended.\n\n"
            "If you still need help, please book a new consultation."
        ),
        
        "consultation_already_confirmed": (
            "✅ Your consultation is confirmed.\n\n"
            "📄 Type RECEIPT for your receipt.\n"
            "Please keep your appointment details for the consultation."
        ),
        "consultation_assistant_header": "Consultation Assistant",  
        "soft_booking_prompt": (
            "⚖️ Need personalised advice from a lawyer?"
        ),
        
        "ai_post_payment_cooldown": (
            "⏳ Please wait before asking another question."
        ),
        
        "receipt_pending": (
            "📄 Receipt will be available soon.\n"
            "Please contact support if required."
        ),
        
        "name_invalid": (
            "❌ Please enter a valid personal name.\n"
            "Example: Rahul Sharma"
        ),
        
        "verify_details": "Please verify your details:",
        
        "verified_button": "Verified",
        "edit_details_button": "Edit Details",
        
        "welcome_back": (
            "👋 Welcome back, {name}!\n\n"
            "What would you like to do today?"
        ),
        

        # ---------- USER DETAILS ----------
        "ask_name": "Please enter your full name.",
        "ask_name_retry": "Please enter your full name.",
        
        "ask_state": "Please select the state you are currently residing in.",
        "ask_state_retry": "Please select your state from the list below.",
        "choose_state": "Select State",
        "choose_state_or_more": "Select your state or tap More",
        "thanks_state": "Thank you.\nPlease confirm your state.",
        "select_state": "Select State",
        "indian_states": "Indian States",
        
        "ask_district": "Select District",
        "choose_district": "Select your district",
        "select_district_in": "Select district in {state}",
        "district_invalid": (
            "The district \"{district}\" could not be identified in {state}.\n"
            "Please select a valid district from the list below."
        ),
        
        "ask_district_text": (
            "Please type the district where the concerned court is located "
            "(for example: Pune, Lucknow)."
        ),
        "district_not_identified": (
            "I couldn’t identify that district.\n"
            "Please type your district name (for example: Pune, Lucknow)."
        ),
        "district_multiple_matches": (
            "We found multiple matching districts.\n"
            "Please type the full district name."
        ),
        "district_retry": (
            "No problem 🙂\nPlease type your district again."
        ),
        
        # ---------- LOCATION CONFIRMATION ----------
        "location_found": "We found:",
        "confirm_location": "Is this correct?",
        "confirm_yes": "Yes",
        "confirm_change": "Change",

        # ---------- CATEGORY ----------
        "select_category": "Select Legal Category",
        "choose_category": "Please select the category that best describes your legal matter.",
        "category_retry": "Please select a legal category from the list below.",
        
        # ---------- SUB-CATEGORY ----------
        "select_subcategory": "Select Sub-Category",
        "choose_subcategory": "Please select the option that best describes your legal matter.",
        "subcategory_retry": "Please select a sub-category from the list below.",
        "subcategory_mismatch": (
            "The selected sub-category does not correspond to the chosen legal category.\n"
            "Please select a valid sub-category."
        ),

        # ---------- DATE ----------
        "select_date": "Select appointment date",
        "select_date_retry": "Please select an appointment date from the list below.",
        "available_dates": "Available Dates",
        "invalid_date": "The selected date is invalid. Please select again.",
        "past_date_error": (
            "You cannot select a past or same-day appointment.\n"
            "Please select a future date."
        ),
        "available_on": "Available on {date}",
        "next_7_days": "Next Available Days",
        
        # ---------- SLOT ----------
        "select_slot": "Select Time Slot",
        "available_slots": "Available Time Slots (IST)",
        "time_slots": "Time Slots",
        "slot_retry": "Please select a time slot from the list below.",
        "invalid_slot": "The selected time slot is invalid. Please select again.",
        "no_slots": (
            "No time slots are available for the selected date.\n"
            "Please select another date."
        ),

        # ---------- BOOKING / PAYMENT ----------
        "booking_missing": (
            "Some booking details are missing.\n"
            "Please restart the booking process."
        ),
        "free_limit_reached": (
            "The free legal guidance limit has been reached.\n"
            "Please book a consultation."
        ),
        "payment_in_progress": (
            "Payment is currently in progress.\n"
            "Please wait."
        ),
        "payment_success": (
            "✅ Payment Successful\n\n"
            "Your legal consultation has been confirmed.\n\n"
            "📅 Date: {date}\n"
            "⏰ Time: {slot}\n"
            "💰 Fee Paid: ₹{amount}\n\n"
            "You will be contacted by the legal expert before the scheduled session.\n\n"
            "Thank you for choosing NyaySetu."
        ),
        "payment_success_reschedule_review": (
            "✅ Payment received\n\n"
            "Your payment of ₹{amount} is secure. The originally selected slot "
            "({date}, {slot}) became unavailable while payment confirmation was "
            "delayed, so our support team must arrange another slot or review a "
            "refund with you. Please do not make another payment. We will contact "
            "you using this WhatsApp number."
        ),

        "session_start": (
            "Payment received successfully.\n\n"
            "You may now submit your legal queries here.\n"
            "Our legal expert will contact you on the scheduled date and time."
        ),
        "payment_link_text": "Please use the secure link below to complete your payment:",
        "payment_link_error": "⚠️ Unable to generate payment link. Please try again.",
    
        "appointment_summary": (
            "📋 Appointment Summary\n\n"
            "Name: {name}\n"
            "Service Category: {category}\n"
            "Location: {district}, {state}\n"
            "Date: {date}\n"
            "Time: {slot}\n"
            "Consultation Fee: ₹{amount} (one-time)\n\n"
            "To confirm your appointment, please complete the payment below."
        ),
        "receipt_help": "If you have not received the receipt, please type RECEIPT.",

        # ---------- HOME & SELF-SERVICE ----------
        "home_menu": (
            "How can I help today?\n\n"
            "You can book a consultation or open self-service options. "
            "AI legal questions are temporarily unavailable."
        ),
        "more_options": "More Options",
        "more_menu_header": "NyaySetu Services",
        "more_menu_body": "Choose an option. You can type MENU at any time to return home.",
        "more_menu_section": "Self-service",
        "my_appointment": "My Appointment",
        "my_appointment_desc": "View your latest booking",
        "prepare_consultation": "Prepare for Lawyer",
        "prepare_consultation_desc": "Documents and question checklist",
        "legal_guides": "Legal Guides",
        "legal_guides_desc": "Practical first-step information",
        "talk_to_support": "Talk to Support",
        "talk_to_support_desc": "Create a support request",
        "privacy_and_data": "Privacy & My Data",
        "privacy_and_data_desc": "How your information is used",
        "change_language": "Change Language",
        "change_language_desc": "English, Hindi/Hinglish, or Marathi",

        # ---------- BOOKING STATUS & PREPARATION ----------
        "no_appointment_found": (
            "No appointment was found yet. Choose Book Consultation from the home menu "
            "when you are ready."
        ),
        "booking_status_pending": "Awaiting payment",
        "booking_status_paid": "Confirmed and paid",
        "booking_status_expired": "Payment link expired",
        "booking_status_cancelled": "Cancelled",
        "booking_status_refunded": "Payment refunded",
        "booking_status_completed": "Consultation completed",
        "booking_status_unknown": "Status unavailable",
        "booking_status_summary": (
            "📅 *Appointment #{booking_id}*\n\n"
            "Status: {status}\n"
            "Matter: {category}\n"
            "Date: {date}\n"
            "Time: {slot} IST\n"
            "Fee: ₹{amount}"
        ),
        "preparation_checklist_message": (
            "🗂️ *Consultation preparation — {category}*\n\n{checklist}\n\n"
            "Do not send OTPs, passwords, complete identity numbers, or original "
            "documents in chat. Your lawyer will confirm what is actually required."
        ),

        # ---------- GUIDES, PRIVACY & SUPPORT ----------
        "guide_row_description": "General information and next steps",
        "guide_language_note": (
            "This guide is currently shown in English. Contact support if you "
            "need help navigating the service."
        ),
        "guide_disclaimer": (
            "General legal information only—not legal advice. Rules and deadlines can "
            "depend on the facts and current law; a qualified lawyer should verify them."
        ),
        "privacy_notice_short": (
            "🔐 NyaySetu uses your contact, matter details, booking, and payment status "
            "to provide this service. Please do not share OTPs, passwords, full Aadhaar/"
            "PAN numbers, bank credentials, or intimate evidence in chat. AI questions "
            "may be processed by a configured AI provider after you consent. You may "
            "ask support for access, correction, or deletion; some payment records may "
            "need to be retained for legal or accounting duties."
        ),
        "privacy_notice_link": "Full privacy notice",
        "support_phone": "Support phone",
        "support_email": "Support email",
        "support_prompt": (
            "Tell us briefly what you need help with. Do not include passwords, OTPs, "
            "bank credentials, or complete identity numbers. Your request will be saved "
            "for the NyaySetu support team."
        ),
        "support_request_saved": (
            "✅ Your support request *{ticket_id}* has been recorded. The team can use "
            "this reference when following up."
        ),
        "advocate_intake_saved": (
            "Your advocate-intake request *{ticket_id}* has been recorded. This is "
            "not a confirmed booking or advocate-client relationship. The NyaySetu "
            "team will review availability, scope, and conflict-check requirements "
            "before any consultation is offered."
        ),
        "support_request_retry": "Please describe the support issue in at least a few words.",
        "support_latest_status": "Latest support ticket {ticket_id}: {status}",
        "support_cancel": "Cancel",

        # ---------- AI CONSENT & BOOKING REVIEW ----------
        "ai_consent_prompt": (
            "Before using AI: NyaySetu provides general legal information, not legal "
            "advice. Your question may be processed by the configured AI provider. "
            "Please remove names, phone numbers, identity numbers, bank details, and "
            "other sensitive facts.\n\n"
            "Privacy notice: {privacy_url}\n"
            "Consent version: {policy_version}\n\n"
            "Do you consent to continue?"
        ),
        "ai_consent_accept": "I Consent",
        "ai_consent_decline": "No, Go Back",
        "booking_scope": (
            "A NyaySetu consultation costs *₹{amount}*. The booking connects you with "
            "the legal-support team for the selected date and time; outcomes are never "
            "guaranteed. Booking normally takes about 3 minutes. Before payment, we "
            "collect only a short issue summary and urgency details. Detailed advocate "
            "preparation is optional after payment.\n\n"
            "Would you like to continue?"
        ),
        "continue_booking": "Continue",
        "back_to_home": "Back to Home",
        "review_before_payment": (
            "Please review before we create the payment link.\n\n"
            "Name: {name}\n"
            "Matter: {category}\n"
            "Location: {district}, {state}\n"
            "Date: {date}\n"
            "Time: {slot} IST\n"
            "Fee: ₹{amount}\n\n"
            "Terms: {terms_url}\n"
            "Refund policy: {refund_url}\n"
            "Cancellation policy: {cancellation_url}\n"
            "Privacy: {privacy_url}\n"
            "Policy version: {policy_version}\n\n"
            "By choosing Accept & Pay, you accept these policies. You can change "
            "the date/time or cancel before paying."
        ),
        "pay_now": "Accept & Pay",
        "change_time": "Change Date/Time",
        "cancel_booking": "Cancel",
        "booking_cancelled_before_payment": "Booking cancelled. No payment link was created.",
        "payment_waiting_help": (
            "Your appointment is being held while payment is pending. Use the secure "
            "link above, check the latest status, or create a support request."
        ),
        "check_payment_status": "Check Status",
        "payment_help": "Payment Help",

        # ---------- FEEDBACK ----------
        "feedback_prompt": (
            "We hope your consultation was useful. Please rate your experience; your "
            "private feedback helps improve NyaySetu."
        ),
        "feedback_header": "Rate Consultation",
        "feedback_body": "Choose a rating from 1 to 5.",
        "feedback_section": "Your rating",
        "feedback_row_desc": "Tap to submit this rating",
        "feedback_comment_prompt": (
            "Thank you. You may type one short private comment, or choose Skip."
        ),
        "feedback_skip": "Skip",
        "feedback_thanks": "Thank you—your feedback has been saved.",
        
        # ---------- COMMON ----------
        "invalid_selection": "The selected option is invalid. Please try again.",
        "service_busy": (
            "NyaySetu is handling unusually high traffic. "
            "Please wait a moment and try again."
        ),
        "unsupported_message_type": (
            "I can currently handle text and menu selections. "
            "Please type your question, or type Support if you need help."
        ),
    },

    # =====================================================
    # 🇮🇳 HINGLISH
    # =====================================================
    "hi": {
        "welcome": (
            "🙏 NyaySetu mein aapka swagat hai\n"
            "⚖️ The Bridge To Justice\n\n"
            "🆔 Case ID: {case_id}\n\n"
            "Kripya apni pasand ki bhasha select karein:"
        ),
        "restart": "Aapka session reset ho gaya hai.\nKripya \"Hi\" type karke dobara shuru karein.",

        # ---------- LEGAL GUIDANCE ----------
        "ask_ai_or_book": "Aap kaise aage badhna chahenge?",
        "ask_ai": "Legal Sawal Poochho",
        "ai_paused_notice": ("*Zaruri soochna*\n\nAI se legal sawaal poochhne ki suvidha filhaal uplabdh nahi hai. AI ke jawab galat ya adhure ho sakte hain, isliye hum is suvidha ko behtar banane par kaam kar rahe hain.\n\nApne legal matter par salah ke liye aap paid advocate consultation book kar sakte hain."),
        "ai_paused_book": "Salah book karein",
        "ai_paused_home": "Home par wapas",
        "ask_ai_prompt": "Kripya apna legal prashn darj karein",
        "ai_cooldown": "Kripya agla message bhejne se pehle thoda intezaar karein.",
        "book_consult": "Book Consultation",

        "rate_limit_exceeded": (
            "Aap bahut tezi se messages bhej rahe hain.\n"
            "Kripya thoda intezaar karke dobara koshish karein."
        ),
        # ---------- SYSTEM / STATUS ----------
        
        "ai_temporarily_unavailable": (
            "⚠️ AI service filhaal uplabdh nahi hai.\n\n"
            "Verified lawyer se personalised salah ke liye,\n"
            "Book type karein aur paid consultation continue karein."
        ),
        
        "post_payment_ai_start": (
            "Aapki consultation confirm hai. Receipt ke liye RECEIPT type karein."
        ),
        
        "consultation_expired": (
            "⏳ Aapki consultation window samapt ho gayi hai.\n\n"
            "Agar abhi bhi madad chahiye, kripya nayi consultation book karein."
        ),
        
        "consultation_already_confirmed": (
            "✅ Aapki consultation confirm ho chuki hai.\n\n"
            "📄 Receipt ke liye RECEIPT type karein.\n"
            "Consultation ke liye apni appointment details sambhal kar rakhein."
        ),
        "consultation_assistant_header": "Consultation Taiyari Assistant",        
        "soft_booking_prompt": (
            "⚖️ Personalised salah chahte hain?"
        ),
        
        "ai_post_payment_cooldown": (
            "⏳ Kripya agla prashn bhejne se pehle thoda intezaar karein."
        ),
        
        "receipt_pending": (
            "📄 Receipt jald uplabdh hogi.\n"
            "Zarurat ho to support se sampark karein."
        ),
        
        "name_invalid": (
            "❌ Kripya ek valid personal naam darj karein.\n"
            "Udaharan: Rahul Sharma"
        ),
        
        "verify_details": "Kripya apni details verify karein:",
        
        "verified_button": "Verified",
        "edit_details_button": "Edit Karein",
        
        "welcome_back": (
            "👋 Swagat hai, {name}!\n\n"
            "Aaj aap kya karna chahenge?"
        ),
        
        # ---------- USER DETAILS ----------
        "ask_name": "Kripya apna poora naam darj karein.",
        "ask_name_retry": "Kripya apna poora naam darj karein.",
        
        "ask_state": "Kripya batayein aap vartamaan mein kis rajya mein rehte hain.",
        "ask_state_retry": "Kripya neeche di gayi list se apna rajya select karein.",
        "choose_state": "Rajya Select Karein",
        "choose_state_or_more": "Apna rajya select karein ya More par tap karein",
        "thanks_state": "Dhanyavaad.\nKripya apna rajya confirm karein.",
        "select_state": "Rajya Select Karein",
        "indian_states": "Bharatiya Rajya",
        
        "ask_district": "Zila Select Karein",
        "choose_district": "Apna zila select karein",
        "select_district_in": "{state} mein zila select karein",
        "district_invalid": (
            "\"{district}\" zila {state} mein pehchana nahi ja saka.\n"
            "Kripya neeche di gayi list se sahi zila select karein."
        ),
        "ask_district_text": (
            "Kripya us zile ka naam likhein jahan sambandhit court sthit hai "
            "(jaise: Pune, Lucknow)."
        ),
        "district_not_identified": (
            "Yeh zila pehchana nahi ja saka.\n"
            "Kripya apne zile ka naam likhein (jaise: Pune, Lucknow)."
        ),
        "district_multiple_matches": (
            "Humein kai milte-julte zilon ke naam mile hain.\n"
            "Kripya poora zila naam likhein."
        ),
        "district_retry": (
            "Koi baat nahi 🙂\nKripya apna zila dobara likhein."
        ),
        
        # ---------- LOCATION CONFIRMATION ----------
        "location_found": "Humein yeh jagah mili hai:",
        "confirm_location": "Kya yeh sahi hai?",
        "confirm_yes": "Haan",
        "confirm_change": "Badlein",

        # ---------- CATEGORY ----------
        "select_category": "Legal Category",
        "choose_category": "Kripya apne legal matter se sabse zyada milti-julti category select karein.",
        "category_retry": "Kripya neeche di gayi list se ek legal category select karein.",
        
        # ---------- SUB-CATEGORY ----------
        "select_subcategory": "Sub-Category",
        "choose_subcategory": "Kripya apne legal matter ko sabse achchhe se describe karne wala option select karein.",
        "subcategory_retry": "Kripya neeche di gayi list se ek sub-category select karein.",
        "subcategory_mismatch": (
            "Select ki gayi sub-category, chuni hui legal category se sambandhit nahi hai.\n"
            "Kripya ek valid sub-category select karein."
        ),

        # ---------- DATE ----------
        "select_date": "Appointment ki date select karein",
        "select_date_retry": "Kripya neeche di gayi list se appointment ki date select karein.",
        "available_dates": "Available Dates",
        "invalid_date": "Select ki gayi date valid nahi hai. Kripya dobara select karein.",
        "past_date_error": (
            "Aap pichhli ya aaj ki date ke liye appointment select nahi kar sakte.\n"
            "Kripya future ki date select karein."
        ),
        "available_on": "{date} ko uplabdh",
        "next_7_days": "Agale uplabdh din",
        
        # ---------- SLOT ----------
        "select_slot": "Time Slot Select Karein",
        "available_slots": "Available Time Slots (IST)",
        "time_slots": "Time Slots",
        "slot_retry": "Kripya neeche di gayi list se time slot select karein.",
        "invalid_slot": "Select kiya gaya time slot valid nahi hai. Kripya dobara select karein.",
        "no_slots": (
            "Is date ke liye koi time slot uplabdh nahi hai.\n"
            "Kripya kisi aur date ko select karein."
        ),

        # ---------- BOOKING / PAYMENT ----------
        "booking_missing": (
            "Kuch booking details uplabdh nahi hain.\n"
            "Kripya booking process dobara shuru karein."
        ),
        "free_limit_reached": (
            "Free legal guidance ki limit poori ho chuki hai.\n"
            "Kripya consultation book karein."
        ),
        "payment_in_progress": (
            "Payment process chal rahi hai.\n"
            "Kripya thoda intezaar karein."
        ),
        "payment_success": (
            "✅ Payment Successful\n\n"
            "Aapki legal consultation confirm ho chuki hai.\n\n"
            "📅 Tareekh: {date}\n"
            "⏰ Time: {slot}\n"
            "💰 Fee Paid: ₹{amount}\n\n"
            "Nirdharit session se pehle legal expert aapse sampark karenge.\n\n"
            "NyaySetu chunne ke liye dhanyavaad."
        ),
        "payment_success_reschedule_review": (
            "✅ Payment mil gaya\n\n"
            "Aapka ₹{amount} payment secure hai. Confirmation delay ke dauran "
            "pehle chuna slot ({date}, {slot}) unavailable ho gaya. Support team "
            "naya slot arrange karegi ya refund review karegi. Dobara payment na "
            "karein; hum isi WhatsApp number par contact karenge."
        ),

        "session_start": (
            "Payment safalta se prapt ho gaya hai.\n\n"
            "Ab aap apne legal prashn yahan darj kar sakte hain.\n"
            "Hamare legal expert nirdharit tareekh aur samay par aapse sampark karenge."
        ),
        "payment_link_text": "Kripya payment poori karne ke liye neeche diya gaya surakshit link use karein:",
        "payment_link_error": "⚠️ Payment link generate nahi ho pa raha hai. Kripya dobara koshish karein.",


        "appointment_summary": (
            "📋 Appointment Summary\n\n"
            "Naam: {name}\n"
            "Service Category: {category}\n"
            "Location: {district}, {state}\n"
            "Tareekh: {date}\n"
            "Time: {slot}\n"
            "Consultation Fee: ₹{amount} (one-time)\n\n"
            "Appointment confirm karne ke liye kripya payment poori karein."
        ),
        "receipt_help": "Agar aapko receipt prapt nahi hui hai, to kripya RECEIPT type karein.",

        # ---------- HOME & SELF-SERVICE ----------
        "home_menu": (
            "Aaj main aapki kaise madad kar sakta hoon?\n\n"
            "Aap consultation book kar sakte hain ya self-service options khol sakte hain. "
            "AI legal sawaal filhaal uplabdh nahi hain."
        ),
        "more_options": "More Options",
        "more_menu_header": "NyaySetu Services",
        "more_menu_body": "Ek option choose karein. Home ke liye kabhi bhi MENU type karein.",
        "more_menu_section": "Self-service",
        "my_appointment": "My Appointment",
        "my_appointment_desc": "Apni latest booking dekhein",
        "prepare_consultation": "Lawyer Ke Liye Taiyari",
        "prepare_consultation_desc": "Documents aur questions checklist",
        "legal_guides": "Legal Guides",
        "legal_guides_desc": "Practical pehle steps",
        "talk_to_support": "Support Se Baat",
        "talk_to_support_desc": "Support request banayein",
        "privacy_and_data": "Privacy & My Data",
        "privacy_and_data_desc": "Aapki information ka use",
        "change_language": "Language Badlein",
        "change_language_desc": "English, Hindi/Hinglish ya Marathi",

        # ---------- BOOKING STATUS & PREPARATION ----------
        "no_appointment_found": (
            "Abhi koi appointment nahi mili. Ready hone par home menu se Book "
            "Consultation choose karein."
        ),
        "booking_status_pending": "Payment ka intezaar",
        "booking_status_paid": "Confirmed aur paid",
        "booking_status_expired": "Payment link expire ho gaya",
        "booking_status_cancelled": "Cancelled",
        "booking_status_refunded": "Payment refund ho gaya",
        "booking_status_completed": "Consultation complete",
        "booking_status_unknown": "Status available nahi",
        "booking_status_summary": (
            "📅 *Appointment #{booking_id}*\n\n"
            "Status: {status}\n"
            "Matter: {category}\n"
            "Date: {date}\n"
            "Time: {slot} IST\n"
            "Fee: ₹{amount}"
        ),
        "preparation_checklist_message": (
            "🗂️ *Consultation ki taiyari — {category}*\n\n{checklist}\n\n"
            "Chat mein OTP, password, poore identity numbers ya original documents "
            "mat bhejein. Lawyer confirm karega ki kya zaroori hai."
        ),

        # ---------- GUIDES, PRIVACY & SUPPORT ----------
        "guide_row_description": "General information aur next steps",
        "guide_language_note": (
            "Yeh guide abhi English mein hai. Service samajhne ke liye support se "
            "sampark karein."
        ),
        "guide_disclaimer": (
            "Yeh sirf general legal information hai, legal advice nahi. Facts aur current "
            "law ke hisaab se rules/deadlines badal sakti hain; lawyer se verify karein."
        ),
        "privacy_notice_short": (
            "🔐 NyaySetu service dene ke liye aapka contact, matter details, booking aur "
            "payment status use karta hai. Chat mein OTP, password, poora Aadhaar/PAN, "
            "bank credentials ya intimate evidence mat bhejein. Consent ke baad AI "
            "questions configured AI provider process kar sakta hai. Access, correction "
            "ya deletion ke liye support se poochh sakte hain; kuch payment records legal "
            "ya accounting duties ke liye rakhne pad sakte hain."
        ),
        "privacy_notice_link": "Full privacy notice",
        "support_phone": "Support phone",
        "support_email": "Support email",
        "support_prompt": (
            "Short mein batayein ki kis help ki zaroorat hai. Password, OTP, bank "
            "credentials ya poore identity numbers mat likhein. Request NyaySetu support "
            "team ke liye save hogi."
        ),
        "support_request_saved": (
            "✅ Aapki support request *{ticket_id}* record ho gayi hai. Follow-up mein "
            "team ko yeh reference batayein."
        ),
        "advocate_intake_saved": (
            "Aapki advocate-intake request *{ticket_id}* record ho gayi hai. Yeh "
            "confirmed booking ya advocate-client relationship nahi hai. NyaySetu "
            "team kisi consultation ko offer karne se pehle availability, scope aur "
            "conflict-check requirements review karegi."
        ),
        "support_request_retry": "Kripya support issue ko kuch shabdon mein samjhaayein.",
        "support_latest_status": "Latest support ticket {ticket_id}: {status}",
        "support_cancel": "Cancel",

        # ---------- AI CONSENT & BOOKING REVIEW ----------
        "ai_consent_prompt": (
            "AI use karne se pehle: NyaySetu general legal information deta hai, legal "
            "advice nahi. Aapka sawaal configured AI provider process kar sakta hai. "
            "Names, phone numbers, identity numbers, bank details aur sensitive facts "
            "hata dein.\n\n"
            "Privacy notice: {privacy_url}\n"
            "Consent version: {policy_version}\n\n"
            "Kya aap continue karne ki consent dete hain?"
        ),
        "ai_consent_accept": "I Consent",
        "ai_consent_decline": "Nahi, Wapas",
        "booking_scope": (
            "NyaySetu consultation ki fee *₹{amount}* hai. Booking selected date/time "
            "par legal-support team se connect karti hai; outcome ki guarantee kabhi "
            "nahi hoti. Booking mein lagbhag 3 minutes lagte hain. Payment se pehle "
            "sirf short issue summary aur urgency lenge. Detailed advocate preparation "
            "payment ke baad optional hai.\n\n"
            "Kya aap continue karna chahenge?"
        ),
        "continue_booking": "Continue",
        "back_to_home": "Home Par Wapas",
        "review_before_payment": (
            "Payment link banane se pehle details check karein.\n\n"
            "Naam: {name}\n"
            "Matter: {category}\n"
            "Location: {district}, {state}\n"
            "Date: {date}\n"
            "Time: {slot} IST\n"
            "Fee: ₹{amount}\n\n"
            "Terms: {terms_url}\n"
            "Refund policy: {refund_url}\n"
            "Cancellation policy: {cancellation_url}\n"
            "Privacy: {privacy_url}\n"
            "Policy version: {policy_version}\n\n"
            "Accept & Pay chun kar aap in policies ko accept karte hain. Pay karne "
            "se pehle date/time badal ya booking cancel kar sakte hain."
        ),
        "pay_now": "Accept & Pay",
        "change_time": "Date/Time Badlein",
        "cancel_booking": "Cancel",
        "booking_cancelled_before_payment": "Booking cancel ho gayi. Payment link nahi banaya gaya.",
        "payment_waiting_help": (
            "Payment pending hone tak appointment hold hai. Secure link use karein, "
            "latest status check karein, ya support request banayein."
        ),
        "check_payment_status": "Check Status",
        "payment_help": "Payment Help",

        # ---------- FEEDBACK ----------
        "feedback_prompt": (
            "Umeed hai consultation useful rahi. Private rating dein—isse NyaySetu ko "
            "behtar banane mein madad milti hai."
        ),
        "feedback_header": "Rate Consultation",
        "feedback_body": "1 se 5 tak rating choose karein.",
        "feedback_section": "Aapki rating",
        "feedback_row_desc": "Rating submit karne ke liye tap karein",
        "feedback_comment_prompt": "Dhanyavaad. Ek short private comment type karein ya Skip choose karein.",
        "feedback_skip": "Skip",
        "feedback_thanks": "Dhanyavaad—aapka feedback save ho gaya hai.",
        
        # ---------- COMMON ----------
        "invalid_selection": "Select kiya gaya option valid nahi hai. Kripya dobara koshish karein.",
        "service_busy": (
            "NyaySetu par abhi traffic zyada hai. "
            "Kripya thoda intezaar karke dobara koshish karein."
        ),
        "unsupported_message_type": (
            "Abhi main text aur menu selection samajh sakta hoon. "
            "Apna sawal type karein, ya madad ke liye Support type karein."
        ),

    },

    # =====================================================
    # 🇮🇳 MARATHI
    # =====================================================
    "mr": {
        "welcome": (
            "🙏 न्यायसेतू मध्ये आपले स्वागत आहे\n"
            "⚖️ न्यायकडे नेणारा मार्ग\n\n"
            "🆔 केस आयडी: {case_id}\n\n"
            "कृपया आपली पसंतीची भाषा निवडा:"
        ),
        "restart": "आपले सत्र रीसेट करण्यात आले आहे.\nकृपया \"Hi\" टाइप करून पुन्हा सुरू करा.",
        
        # ---------- LEGAL GUIDANCE ----------
        "ask_ai_or_book": "आपण पुढे कसे जायचे आहे?",
        "ask_ai": "कायदेशीर प्रश्न",
        "ai_paused_notice": ("*महत्त्वाची सूचना*\n\nAI ला कायदेशीर प्रश्न विचारण्याची सुविधा सध्या उपलब्ध नाही. AI ची उत्तरे चुकीची किंवा अपुरी असू शकतात, त्यामुळे आम्ही ही सुविधा सुधारण्यावर काम करत आहोत.\n\nतुमच्या कायदेशीर प्रकरणाबाबत सल्ल्यासाठी तुम्ही शुल्क भरून वकिलांची सल्लामसलत बुक करू शकता."),
        "ai_paused_book": "सल्ला बुक करा",
        "ai_paused_home": "मुख्य मेनू",
        "ask_ai_prompt": "कृपया आपला कायदेशीर प्रश्न लिहा",
        "ai_cooldown": "कृपया पुढील संदेश पाठवण्यापूर्वी थोडा वेळ थांबा.",
        "book_consult": "सल्लामसलत बुक करा",

        "rate_limit_exceeded": (
            "आपण खूप वेगाने संदेश पाठवत आहात.\n"
            "कृपया थोडा वेळ थांबून पुन्हा प्रयत्न करा."
        ),
        # ---------- SYSTEM / STATUS ----------
        
        "ai_temporarily_unavailable": (
            "⚠️ AI सेवा सध्या उपलब्ध नाही.\n\n"
            "प्रमाणित वकिलाकडून वैयक्तिक सल्ल्यासाठी,\n"
            "कृपया Book टाइप करा आणि सशुल्क सल्लामसलत सुरू ठेवा."
        ),
        
        "post_payment_ai_start": (
            "आपली सल्लामसलत निश्चित आहे. पावतीसाठी RECEIPT टाइप करा."
        ),
        
        "consultation_expired": (
            "⏳ आपली सल्लामसलत वेळ संपली आहे.\n\n"
            "आपल्याला अजून मदत हवी असल्यास, कृपया नवी सल्लामसलत बुक करा."
        ),
        
        "consultation_already_confirmed": (
            "✅ आपली सल्लामसलत निश्चित झाली आहे.\n\n"
            "📄 पावतीसाठी RECEIPT टाइप करा.\n"
            "सल्लामसलतीसाठी अपॉइंटमेंटचे तपशील जपून ठेवा."
        ),
        "consultation_assistant_header": "सल्लामसलत तयारी सहाय्यक",
        
        "soft_booking_prompt": (
            "⚖️ वैयक्तिक कायदेशीर सल्ला हवा आहे का?"
        ),
        
        "ai_post_payment_cooldown": (
            "⏳ कृपया पुढील प्रश्न विचारण्यापूर्वी थोडा वेळ थांबा."
        ),
        
        "receipt_pending": (
            "📄 पावती लवकरच उपलब्ध होईल.\n"
            "गरज असल्यास सपोर्टशी संपर्क साधा."
        ),
        
        "name_invalid": (
            "❌ कृपया वैध वैयक्तिक नाव नोंदवा.\n"
            "उदाहरण: Rahul Sharma"
        ),
        
        "verify_details": "कृपया आपली माहिती तपासा:",
        
        "verified_button": "तपासले",
        "edit_details_button": "माहिती बदला",
        
        "welcome_back": (
            "👋 स्वागत आहे, {name}!\n\n"
            "आज आपण काय करू इच्छिता?"
        ),
        
        # ---------- USER DETAILS ----------
        "ask_name": "कृपया आपले पूर्ण नाव नोंदवा.",
        "ask_name_retry": "कृपया आपले पूर्ण नाव नोंदवा.",
        
        "ask_state": "कृपया आपण सध्या कोणत्या राज्यात राहता ते निवडा.",
        "ask_state_retry": "कृपया खाली दिलेल्या यादीतून आपले राज्य निवडा.",
        "choose_state": "राज्य निवडा",
        "choose_state_or_more": "आपले राज्य निवडा किंवा More वर टॅप करा",
        "thanks_state": "धन्यवाद.\nकृपया आपले राज्य निश्चित करा.",
        "select_state": "राज्य निवडा",
        "indian_states": "भारतीय राज्ये",
        
        "ask_district": "जिल्हा निवडा",
        "choose_district": "आपला जिल्हा निवडा",
        "select_district_in": "{state} मधील जिल्हा निवडा",
        "district_invalid": (
            "\"{district}\" हा जिल्हा {state} मध्ये आढळला नाही.\n"
            "कृपया खालील यादीतून वैध जिल्हा निवडा."
        ),
          "ask_district_text": (
            "कृपया संबंधित न्यायालय ज्या जिल्ह्यात आहे तो जिल्हा लिहा "
            "(उदा.: Pune, Nagpur)."
        ),
        "district_not_identified": (
            "हा जिल्हा ओळखता आला नाही.\n"
            "कृपया आपला जिल्हा लिहा (उदा.: Pune, Lucknow)."
        ),
         "district_multiple_matches": (
            "एकाहून अधिक जुळणारे जिल्हे सापडले आहेत.\n"
            "कृपया पूर्ण जिल्ह्याचे नाव लिहा."
        ),
           "district_retry": (
            "काही हरकत नाही 🙂\nकृपया आपला जिल्हा पुन्हा लिहा."
        ),
        
        # ---------- LOCATION CONFIRMATION ----------
        "location_found": "आम्हाला खालील ठिकाण सापडले आहे:",
        "confirm_location": "हे बरोबर आहे का?",
        "confirm_yes": "होय",
        "confirm_change": "बदला",
  
        # ---------- CATEGORY ----------
        "select_category": "कायदेशीर श्रेणी निवडा",
        "choose_category": "कृपया आपल्या कायदेशीर विषयाशी संबंधित श्रेणी निवडा",
        "category_retry": "कृपया खाली दिलेल्या यादीतून कायदेशीर श्रेणी निवडा.",
        
        # ---------- SUB-CATEGORY ----------
        "select_subcategory": "उप-श्रेणी निवडा",
        "choose_subcategory": "कृपया आपल्या प्रकरणाशी संबंधित पर्याय निवडा.",
        "subcategory_retry": "कृपया खाली दिलेल्या यादीतून उप-श्रेणी निवडा.",
        "subcategory_mismatch": (
            "निवडलेली उप-श्रेणी निवडलेल्या कायदेशीर श्रेणीशी संबंधित नाही.\n"
            "कृपया वैध उप-श्रेणी निवडा."
        ),

        # ---------- DATE ----------
        "select_date": "अपॉइंटमेंटची तारीख निवडा",
        "select_date_retry": "कृपया खाली दिलेल्या यादीतून अपॉइंटमेंटची तारीख निवडा.",
        "available_dates": "उपलब्ध तारखा",
        "invalid_date": "निवडलेली तारीख वैध नाही. कृपया पुन्हा निवडा.",
        "past_date_error": (
            "मागील किंवा आजच्या तारखेसाठी अपॉइंटमेंट निवडता येणार नाही.\n"
            "कृपया भविष्यातील तारीख निवडा."
        ),
        "available_on": "{date} रोजी उपलब्ध",
        "next_7_days": "पुढील उपलब्ध दिवस",
        
        # ---------- SLOT ----------
        "select_slot": "वेळेचा स्लॉट निवडा",
        "available_slots": "उपलब्ध वेळेचे स्लॉट (IST)",
        "time_slots": "वेळेचे स्लॉट",
        "slot_retry": "कृपया खाली दिलेल्या यादीतून वेळेचा स्लॉट निवडा.",
        "invalid_slot": "निवडलेला वेळेचा स्लॉट वैध नाही. कृपया पुन्हा निवडा.",
        "no_slots": (
            "या तारखेसाठी कोणतेही वेळेचे स्लॉट उपलब्ध नाहीत.\n"
            "कृपया दुसरी तारीख निवडा."
        ),

        # ---------- BOOKING / PAYMENT ----------
        "booking_missing": (
            "काही बुकिंग तपशील उपलब्ध नाहीत.\n"
            "कृपया बुकिंग प्रक्रिया पुन्हा सुरू करा."
        ),
        "free_limit_reached": (
            "मोफत कायदेशीर मार्गदर्शनाची मर्यादा पूर्ण झाली आहे.\n"
            "कृपया सल्लामसलत बुक करा."
        ),
        "payment_in_progress": (
            "पेमेंट प्रक्रिया सुरू आहे.\n"
            "कृपया थोडा वेळ थांबा."
        ),
        "payment_success": (
            "✅ पेमेंट यशस्वी\n\n"
            "आपली कायदेशीर सल्लामसलत निश्चित झाली आहे.\n\n"
            "📅 तारीख: {date}\n"
            "⏰ वेळ: {slot}\n"
            "💰 भरलेली रक्कम: ₹{amount}\n\n"
            "निश्चित केलेल्या सत्रापूर्वी कायदेशीर तज्ञ आपल्याशी संपर्क करतील.\n\n"
            "न्यायसेतू निवडल्याबद्दल धन्यवाद."
        ),
        "payment_success_reschedule_review": (
            "✅ पेमेंट प्राप्त झाले\n\n"
            "आपले ₹{amount} पेमेंट सुरक्षित आहे. पेमेंट पुष्टीस विलंब झाल्यामुळे "
            "मूळ वेळ ({date}, {slot}) उपलब्ध राहिली नाही. सपोर्ट टीम नवीन वेळ "
            "ठरवेल किंवा परताव्याचा आढावा घेईल. पुन्हा पेमेंट करू नका; आम्ही "
            "याच WhatsApp क्रमांकावर संपर्क करू."
        ),

        "session_start": (
            "पेमेंट यशस्वीरीत्या प्राप्त झाले आहे.\n\n"
            "आता आपण आपले कायदेशीर प्रश्न येथे नोंदवू शकता.\n"
            "आमचे कायदेशीर तज्ञ निश्चित केलेल्या तारीख आणि वेळेला आपल्याशी संपर्क साधतील."
        ),
        "payment_link_text": "कृपया पेमेंट पूर्ण करण्यासाठी खाली दिलेला सुरक्षित लिंक वापरा:",
        "payment_link_error": "⚠️ पेमेंट लिंक तयार करता आली नाही. कृपया पुन्हा प्रयत्न करा.",

        "appointment_summary": (
            "📋 अपॉइंटमेंट सारांश\n\n"
            "नाव: {name}\n"
            "सेवा श्रेणी: {category}\n"
            "ठिकाण: {district}, {state}\n"
            "तारीख: {date}\n"
            "वेळ: {slot}\n"
            "सल्लामसलत शुल्क: ₹{amount} (एकदाच)\n\n"
            "अपॉइंटमेंट निश्चित करण्यासाठी कृपया खालील पेमेंट पूर्ण करा."
        ),

        "receipt_help": "आपल्याला पावती प्राप्त झाली नसेल तर कृपया RECEIPT टाइप करा.",

        # ---------- HOME & SELF-SERVICE ----------
        "home_menu": (
            "आज मी आपली कशी मदत करू शकतो?\n\n"
            "आपण सल्लामसलत बुक करू शकता किंवा स्वयं-सेवा पर्याय उघडू शकता. "
            "AI ला कायदेशीर प्रश्न विचारण्याची सुविधा सध्या उपलब्ध नाही."
        ),
        "more_options": "अधिक पर्याय",
        "more_menu_header": "न्यायसेतू सेवा",
        "more_menu_body": "एक पर्याय निवडा. मुख्य मेनूसाठी कधीही MENU टाइप करा.",
        "more_menu_section": "स्वयं-सेवा",
        "my_appointment": "माझी अपॉइंटमेंट",
        "my_appointment_desc": "नवीनतम बुकिंग पहा",
        "prepare_consultation": "वकिलांसाठी तयारी",
        "prepare_consultation_desc": "कागदपत्रे व प्रश्नांची यादी",
        "legal_guides": "कायदेशीर मार्गदर्शक",
        "legal_guides_desc": "व्यावहारिक पहिले टप्पे",
        "talk_to_support": "सपोर्टशी बोला",
        "talk_to_support_desc": "सपोर्ट विनंती तयार करा",
        "privacy_and_data": "गोपनीयता व माझा डेटा",
        "privacy_and_data_desc": "माहिती कशी वापरली जाते",
        "change_language": "भाषा बदला",
        "change_language_desc": "English, Hindi/Hinglish किंवा मराठी",

        # ---------- BOOKING STATUS & PREPARATION ----------
        "no_appointment_found": (
            "अद्याप कोणतीही अपॉइंटमेंट आढळली नाही. तयार झाल्यावर मुख्य मेनूमधून "
            "सल्लामसलत बुक करा."
        ),
        "booking_status_pending": "पेमेंट प्रलंबित",
        "booking_status_paid": "निश्चित आणि पेमेंट झाले",
        "booking_status_expired": "पेमेंट लिंकची मुदत संपली",
        "booking_status_cancelled": "रद्द",
        "booking_status_refunded": "पेमेंट परत केले",
        "booking_status_completed": "सल्लामसलत पूर्ण",
        "booking_status_unknown": "स्थिती उपलब्ध नाही",
        "booking_status_summary": (
            "📅 *अपॉइंटमेंट #{booking_id}*\n\n"
            "स्थिती: {status}\n"
            "विषय: {category}\n"
            "तारीख: {date}\n"
            "वेळ: {slot} IST\n"
            "शुल्क: ₹{amount}"
        ),
        "preparation_checklist_message": (
            "🗂️ *सल्लामसलतीची तयारी — {category}*\n\n{checklist}\n\n"
            "चॅटमध्ये OTP, पासवर्ड, पूर्ण ओळख क्रमांक किंवा मूळ कागदपत्रे पाठवू नका. "
            "प्रत्यक्षात काय आवश्यक आहे ते वकील निश्चित करतील."
        ),

        # ---------- GUIDES, PRIVACY & SUPPORT ----------
        "guide_row_description": "सामान्य माहिती आणि पुढील टप्पे",
        "guide_language_note": (
            "हा मार्गदर्शक सध्या इंग्रजीत आहे. सेवा वापरण्यास मदत हवी असल्यास "
            "सपोर्टशी संपर्क साधा."
        ),
        "guide_disclaimer": (
            "ही फक्त सामान्य कायदेशीर माहिती आहे, कायदेशीर सल्ला नाही. तथ्ये आणि "
            "सध्याच्या कायद्यानुसार नियम/मुदती बदलू शकतात; वकिलांकडून पडताळणी करा."
        ),
        "privacy_notice_short": (
            "🔐 सेवा देण्यासाठी न्यायसेतू आपला संपर्क, प्रकरणाचे तपशील, बुकिंग व "
            "पेमेंट स्थिती वापरते. चॅटमध्ये OTP, पासवर्ड, पूर्ण आधार/PAN क्रमांक, "
            "बँक तपशील किंवा अतिसंवेदनशील पुरावे पाठवू नका. संमतीनंतर AI प्रश्न "
            "कॉन्फिगर केलेल्या AI प्रदात्याकडून प्रक्रिया होऊ शकतात. प्रवेश, दुरुस्ती "
            "किंवा हटवण्याबाबत सपोर्टला विचारू शकता; काही पेमेंट नोंदी कायदेशीर किंवा "
            "लेखा कर्तव्यांसाठी ठेवाव्या लागू शकतात."
        ),
        "privacy_notice_link": "संपूर्ण गोपनीयता सूचना",
        "support_phone": "सपोर्ट फोन",
        "support_email": "सपोर्ट ईमेल",
        "support_prompt": (
            "आपल्याला कोणती मदत हवी आहे ते थोडक्यात लिहा. पासवर्ड, OTP, बँक तपशील "
            "किंवा पूर्ण ओळख क्रमांक लिहू नका. विनंती न्यायसेतू सपोर्ट टीमसाठी जतन होईल."
        ),
        "support_request_saved": (
            "✅ आपली सपोर्ट विनंती *{ticket_id}* नोंदवली आहे. पुढील संपर्कासाठी हा "
            "संदर्भ वापरा."
        ),
        "advocate_intake_saved": (
            "आपली वकील-सल्ला विनंती *{ticket_id}* नोंदवली आहे. ही निश्चित बुकिंग "
            "किंवा वकील-अशील नाते नाही. कोणतेही सल्लामसलत सत्र देण्यापूर्वी "
            "न्यायसेतू टीम उपलब्धता, कामाची व्याप्ती आणि हितसंबंध-विरोध "
            "तपासणीची गरज पाहील."
        ),
        "support_request_retry": "कृपया सपोर्ट समस्या काही शब्दांत स्पष्ट करा.",
        "support_latest_status": "नवीनतम सपोर्ट तिकीट {ticket_id}: {status}",
        "support_cancel": "रद्द करा",

        # ---------- AI CONSENT & BOOKING REVIEW ----------
        "ai_consent_prompt": (
            "AI वापरण्यापूर्वी: न्यायसेतू सामान्य कायदेशीर माहिती देते, कायदेशीर "
            "सल्ला नाही. आपला प्रश्न कॉन्फिगर केलेला AI प्रदाता प्रक्रिया करू शकतो. "
            "नावे, फोन, ओळख क्रमांक, बँक तपशील आणि संवेदनशील तथ्ये काढून टाका.\n\n"
            "गोपनीयता सूचना: {privacy_url}\n"
            "संमती आवृत्ती: {policy_version}\n\n"
            "पुढे जाण्यास आपली संमती आहे का?"
        ),
        "ai_consent_accept": "मी संमती देतो/देते",
        "ai_consent_decline": "नाही, मागे जा",
        "booking_scope": (
            "न्यायसेतू सल्लामसलतीचे शुल्क *₹{amount}* आहे. बुकिंग निवडलेल्या तारीख/"
            "वेळी कायदेशीर-सपोर्ट टीमशी जोडते; निकालाची हमी कधीही दिली जात नाही. "
            "बुकिंगला साधारण 3 मिनिटे लागतात. पेमेंटपूर्वी फक्त थोडक्यात समस्या आणि "
            "तातडीची माहिती घेतली जाईल. सविस्तर वकील-तयारी पेमेंटनंतर ऐच्छिक आहे."
            "\n\nपुढे जायचे आहे का?"
        ),
        "continue_booking": "पुढे चला",
        "back_to_home": "मुख्य मेनू",
        "review_before_payment": (
            "पेमेंट लिंक तयार करण्यापूर्वी तपशील तपासा.\n\n"
            "नाव: {name}\n"
            "विषय: {category}\n"
            "ठिकाण: {district}, {state}\n"
            "तारीख: {date}\n"
            "वेळ: {slot} IST\n"
            "शुल्क: ₹{amount}\n\n"
            "अटी: {terms_url}\n"
            "परतावा धोरण: {refund_url}\n"
            "रद्द धोरण: {cancellation_url}\n"
            "गोपनीयता: {privacy_url}\n"
            "धोरण आवृत्ती: {policy_version}\n\n"
            "स्वीकारा आणि पेमेंट करा निवडून आपण ही धोरणे स्वीकारता. पेमेंटपूर्वी "
            "तारीख/वेळ बदलू किंवा बुकिंग रद्द करू शकता."
        ),
        "pay_now": "स्वीकारा व पेमेंट",
        "change_time": "तारीख/वेळ बदला",
        "cancel_booking": "रद्द करा",
        "booking_cancelled_before_payment": "बुकिंग रद्द झाले. पेमेंट लिंक तयार केली नाही.",
        "payment_waiting_help": (
            "पेमेंट प्रलंबित असताना अपॉइंटमेंट राखीव आहे. सुरक्षित लिंक वापरा, नवीनतम "
            "स्थिती तपासा किंवा सपोर्ट विनंती तयार करा."
        ),
        "check_payment_status": "स्थिती तपासा",
        "payment_help": "पेमेंट मदत",

        # ---------- FEEDBACK ----------
        "feedback_prompt": (
            "आपली सल्लामसलत उपयुक्त ठरली अशी आशा आहे. खाजगी रेटिंग द्या—यामुळे "
            "न्यायसेतू सुधारण्यास मदत होते."
        ),
        "feedback_header": "सल्लामसलत रेट करा",
        "feedback_body": "१ ते ५ रेटिंग निवडा.",
        "feedback_section": "आपले रेटिंग",
        "feedback_row_desc": "रेटिंग सबमिट करण्यासाठी टॅप करा",
        "feedback_comment_prompt": "धन्यवाद. छोटा खाजगी अभिप्राय लिहा किंवा वगळा.",
        "feedback_skip": "वगळा",
        "feedback_thanks": "धन्यवाद—आपला अभिप्राय जतन केला आहे.",
        
        # ---------- COMMON ----------
        "invalid_selection": "निवडलेला पर्याय वैध नाही. कृपया पुन्हा प्रयत्न करा.",
        "service_busy": (
            "न्यायसेतूवर सध्या जास्त रहदारी आहे. "
            "कृपया थोडा वेळ थांबून पुन्हा प्रयत्न करा."
        ),
        "unsupported_message_type": (
            "सध्या मी मजकूर आणि मेनू निवड हाताळू शकतो. "
            "आपला प्रश्न लिहा किंवा मदतीसाठी Support लिहा."
        ),

    },
}

# Visible recovery messages shared by the website hand-off and WhatsApp
# fallback paths. Keeping these together makes the safety behaviour easy to
# audit across all supported languages.
TRANSLATIONS["en"].update(
    {
        "advocate_intake_invalid": (
            "We could not submit that advocate request because some details "
            "were missing or invalid. Please return to Ask an Advocate and "
            "send the prepared message again. No request was recorded."
        ),
        "recovery_menu": (
            "I could not match that message to the current options. Your "
            "progress is safe; please choose an option below or type MENU."
        ),
    }
)
TRANSLATIONS["hi"].update(
    {
        "advocate_intake_invalid": (
            "Kuch details missing ya invalid hone ke karan advocate request "
            "submit nahi ho saki. Ask an Advocate page par jaakar prepared "
            "message dobara bhejein. Koi request record nahi hui."
        ),
        "recovery_menu": (
            "Yeh message current options se match nahi hua. Aapki progress "
            "safe hai; neeche option choose karein ya MENU type karein."
        ),
    }
)
TRANSLATIONS["mr"].update(
    {
        "advocate_intake_invalid": (
            "Kahi mahiti apurna kinva chukichi aslyamule advocate request "
            "submit zali nahi. Ask an Advocate page varun prepared message "
            "punha pathva. Kontihi request record zali nahi."
        ),
        "recovery_menu": (
            "Ha message sadhyachya options shi julala nahi. Tumchi progress "
            "safe aahe; khalil option nivda kinva MENU type kara."
        ),
    }
)

# Draft Studio product copy. Paid release remains fail-closed behind the
# authenticated template-package gate; visibility is global, never per-user.
_DOCUMENT_STUDIO_EN = {
    "home_service_header": "NyaySetu Services",
    "home_service_section": "Choose a service",
    "home_ai_desc": "General legal information",
    "home_book_desc": "Paid advocate consultation",
    "home_more_desc": "Status, guides, support and privacy",
    "document_studio": "Draft Studio",
    "document_studio_desc": "Prepare a guided self-service draft",
    "document_studio_unavailable": (
        "Draft Studio is not available in this environment. No document or "
        "payment has been created."
    ),
    "document_studio_capacity_reached": (
        "Draft Studio has reached today's drafting capacity. Your place was "
        "not reserved and no payment was created. Please try again tomorrow."
    ),
    "document_landing_header": "Draft Studio",
    "document_landing_body": (
        "Answer a guided questionnaire, review your facts and prepare a "
        "self-service draft. The shortest path takes about 5-7 minutes and you "
        "can save and continue later. NyaySetu does not verify identity, title "
        "or facts."
    ),
    "document_landing_section": "Document actions",
    "document_create_test": "Create a Document",
    "document_create_test_desc": "Start the guided questionnaire",
    "document_continue": "Continue Draft",
    "document_continue_desc": "Resume your latest saved answers",
    "document_my_tests": "My Documents",
    "document_my_tests_desc": "View document references and availability",
    "document_help": "How It Works",
    "document_help_desc": "Scope, exclusions, payment and delivery",
    "document_product_header": "Choose a Document",
    "document_product_body": (
        "Select the draft you need, or reply with its displayed number."
    ),
    "document_product_section": "Available drafts",
    "document_uat_product": "Residential Leave & Licence",
    "document_uat_product_desc": "Maharashtra, 11-month, English draft",
    "document_mh_ll_product_desc": (
        "Self-service | Maharashtra | English | INR {price_inr} | instant"
    ),
    "document_products_previous": "Previous drafts",
    "document_products_previous_desc": "Show the previous catalogue page",
    "document_products_next": "More drafts",
    "document_products_next_desc": "Show the next catalogue page",
    "document_uat_overview": (
        "For one adult licensor and one adult licensee, one completed "
        "residential premises in Maharashtra, and an 11-month term. "
        "Unsupported matters are routed to an advocate."
    ),
    "document_product_start": "Check eligibility",
    "document_start_uat": "Start Questionnaire",
    "document_back_home": "Back to Home",
    "document_uat_answer_invalid": "That answer is invalid. Please follow the stated format.",
    "document_section_progress": "Section {number} of {total} · {section}",
    "document_save_hint": "Choose Save & Exit, or type SAVE, to continue later.",
    "document_save_exit": "Save & Exit",
    "document_save_exit_desc": "Keep your answers and return to the home menu",
    "document_answer_options": "Choose an answer",
    "document_progress_saved": (
        "Your draft is saved. Use Draft Studio > Continue Draft whenever "
        "you are ready."
    ),
    "document_section_saved": (
        "✓ {section} saved. Next section: {next_section}."
    ),
    "document_all_sections_saved": (
        "✓ All five sections are saved. Please review the complete draft facts."
    ),
    "document_edit_section_header": "Edit one section",
    "document_edit_section_body": (
        "Choose only the section you want to correct. Answers in the other "
        "sections will remain saved."
    ),
    "document_edit_section_title": "Draft sections",
    "document_edit_section_invalid": "Please choose a section from the list.",
    "document_editing_section": "Editing: {section}. Other sections remain saved.",
    "document_review_confirm_prompt": (
        "Confirm only if every fact shown above is accurate. Preview and "
        "payment remain blocked unless all release and private-storage "
        "checks pass. Type SAVE to review it later."
    ),
    "document_uat_confirm": "Confirm Facts",
    "document_uat_edit": "Edit Answers",
    "document_uat_cancel": "Cancel Draft",
    "document_uat_completed": (
        "Answers confirmed. Reference: {reference}. Follow the next message for "
        "preview or release status."
    ),
    "document_uat_cancelled": "Draft Studio draft cancelled.",
    "document_uat_no_draft": "No unfinished Draft Studio draft was found.",
    "document_uat_help_text": (
        "The first product is an English self-service Maharashtra residential "
        "Leave & Licence draft for the supported facts shown in the questionnaire. "
        "Preview, payment and final files are enabled only after the exact template "
        "package is approved and private storage is ready. Do not enter Aadhaar, PAN, "
        "bank credentials, signatures or identity-document images. Stamping, signing, "
        "registration and case-specific legal advice are outside this flow."
    ),
}

TRANSLATIONS["en"].update(_DOCUMENT_STUDIO_EN)
TRANSLATIONS["hi"].update(
    {
        **_DOCUMENT_STUDIO_EN,
        "home_service_section": "Service choose karein",
        "home_more_desc": "Status, guides, support aur privacy",
        "document_studio_desc": "Guided self-service draft taiyar karein",
        "document_studio_capacity_reached": (
            "Draft Studio ki aaj ki drafting capacity poori ho gayi hai. "
            "Aapka place reserve nahi hua aur koi payment nahi bana. Kripya "
            "kal phir try karein."
        ),
        "document_create_test": "Document Banayein",
        "document_continue": "Draft Continue Karein",
        "document_my_tests": "Mere Documents",
        "document_start_uat": "Questionnaire Shuru Karein",
        "document_back_home": "Home Par Jayein",
        "document_uat_confirm": "Facts Confirm Karein",
        "document_uat_edit": "Answers Edit Karein",
        "document_uat_cancel": "Draft Cancel Karein",
    }
)
TRANSLATIONS["mr"].update(
    {
        **_DOCUMENT_STUDIO_EN,
        "home_service_header": "NyaySetu Seva",
        "home_service_section": "Seva nivda",
        "home_more_desc": "Status, guides, support ani privacy",
        "document_studio_desc": "Guided self-service draft tayar kara",
        "document_studio_capacity_reached": (
            "Draft Studio chi aajchi drafting capacity purna zali aahe. "
            "Tumchi jaga reserve zali nahi ani payment tayar zalele nahi. "
            "Kripaya udya punha prayatna kara."
        ),
        "document_create_test": "Document Tayar Kara",
        "document_continue": "Draft Pudhe Chalu Theva",
        "document_my_tests": "Maze Documents",
        "document_start_uat": "Questionnaire Suru Kara",
        "document_back_home": "Home Var Ja",
        "document_uat_confirm": "Facts Confirm Kara",
        "document_uat_edit": "Answers Edit Kara",
        "document_uat_cancel": "Draft Cancel Kara",
    }
)

# Structured pre-consultation brief. The same placeholder contract is kept in
# every language so review and consent messages cannot silently lose facts.
TRANSLATIONS["en"].update(
    {
        "brief_summary_prompt": (
            "Before selecting a time, briefly explain what happened and what "
            "the legal issue is. Use 20-700 characters. Do not send Aadhaar, "
            "PAN, passwords, bank details or document images."
        ),
        "brief_summary_retry": "Please enter a 20-700 character issue summary.",
        "brief_minimum_review": (
            "BOOKING BRIEF REVIEW\n\nIssue: {summary}\nUrgency: {urgency}\n"
            "Known deadline: {deadline}\nSafety note: {safety}\n\n"
            "The detailed advocate-preparation brief is optional after payment."
        ),
        "brief_stage_header": "Current legal stage",
        "brief_stage_body": "Select the stage that best matches your matter.",
        "brief_stage_section": "Stage",
        "brief_stage_notice": "Notice received",
        "brief_stage_notice_desc": "A notice, demand or legal letter was received",
        "brief_stage_pre_litigation": "Before filing",
        "brief_stage_pre_litigation_desc": "No court or authority case has been filed yet",
        "brief_stage_court": "Case in progress",
        "brief_stage_court_desc": "A court, police or authority matter is already active",
        "brief_stage_appeal": "Appeal or order",
        "brief_stage_appeal_desc": "An order exists or an appeal may be needed",
        "brief_stage_other": "Other or unsure",
        "brief_stage_other_desc": "The stage is different or you are not sure",
        "brief_stage_retry": "Please select the legal stage from the list.",
        "brief_dates_prompt": (
            "List important dates or deadlines, for example notice date or "
            "next hearing. Type None if there is no known date."
        ),
        "brief_dates_retry": "Please enter important dates or type None.",
        "brief_deadline_prompt": (
            "Enter the exact known deadline or hearing/notice date. Type Unknown "
            "if you do not know it."
        ),
        "brief_preparation_dates_prompt": (
            "Give a short chronology with the important dates. Type None if no "
            "date is known."
        ),
        "brief_outcome_prompt": (
            "What help or outcome do you want from the advocate? Use 10-500 characters."
        ),
        "brief_outcome_retry": "Please describe the help you want in 10-500 characters.",
        "brief_preparation_outcome_prompt": (
            "What result or help do you want? You may also include up to three "
            "questions for the advocate. Use 10-500 characters."
        ),
        "brief_urgency_prompt": "How urgent is this matter?",
        "brief_urgency_standard": "Standard",
        "brief_urgency_time_sensitive": "Time-sensitive",
        "brief_urgency_safety": "Safety concern",
        "brief_safety_prompt": (
            "If anyone is in immediate danger, contact emergency services or "
            "police now. NyaySetu is not an emergency service. Briefly state the "
            "safety concern without unnecessary sensitive details."
        ),
        "brief_safety_retry": "Please describe the safety concern in 10-500 characters.",
        "brief_documents_prompt": (
            "Which documents are available? Reply with numbers separated by commas:\n"
            "1 Notice/legal letter\n2 Agreement/contract\n3 Receipt/payment proof\n"
            "4 Court/police papers\n5 ID/address proof\n6 Other relevant document\n"
            "Reply 0 if none. Do not upload files here."
        ),
        "brief_documents_retry": "Reply with unique numbers 1-6 separated by commas, or 0.",
        "brief_opposing_prompt": (
            "Enter the other party's name for conflict checking, or type Skip "
            "if you do not want to disclose it now."
        ),
        "brief_opposing_retry": "Please enter 2-240 characters or type Skip.",
        "brief_review": (
            "CASE BRIEF REVIEW\n\nIssue: {summary}\nStage: {stage}\nImportant dates: "
            "{dates}\nHelp requested: {outcome}\nUrgency: {urgency}\nSafety note: "
            "{safety}\nDocuments available: {documents}\nOther party: {opposing_party}\n\n"
            "Please check that these facts are accurate."
        ),
        "brief_consent_prompt": (
            "By confirming, you allow NyaySetu to share this brief with the registered "
            "advocate assigned after payment. No document files are uploaded. Consent "
            "version: {consent_version}\nPrivacy: {privacy_url}"
        ),
        "brief_confirm": "Confirm brief",
        "brief_edit": "Edit brief",
        "brief_cancel": "Cancel",
        "brief_cancelled": "The draft brief was cancelled and will not be assigned.",
        "brief_confirmed": "Brief confirmed. Now select an appointment date.",
        "prepare_for_advocate": "Prepare for advocate",
        "brief_preparation_review_prompt": (
            "Confirm this advocate-preparation brief, edit it, or save it "
            "incomplete. Your paid appointment is not affected."
        ),
        "brief_preparation_confirm": "Confirm preparation",
        "brief_preparation_skip": "Save incomplete",
        "brief_preparation_saved": (
            "Your answers are saved. The preparation brief remains incomplete, "
            "but your paid appointment is confirmed."
        ),
        "brief_preparation_complete": (
            "Your advocate-preparation brief is complete and attached to your "
            "paid appointment."
        ),
        "brief_preparation_unavailable": (
            "We could not find a paid appointment with an attached brief. "
            "Your payment or appointment status has not been changed."
        ),
        "brief_preparation_already_complete": (
            "Your advocate-preparation brief is already complete."
        ),
    }
)

TRANSLATIONS["hi"].update(
    {
        "brief_summary_prompt": (
            "Time select karne se pehle, 20-700 characters mein batayein kya hua "
            "aur legal issue kya hai. Aadhaar, PAN, password, bank details ya document "
            "image na bhejein."
        ),
        "brief_summary_retry": "Kripya 20-700 characters mein issue summary likhein.",
        "brief_minimum_review": (
            "BOOKING BRIEF REVIEW\n\nIssue: {summary}\nUrgency: {urgency}\n"
            "Known deadline: {deadline}\nSafety note: {safety}\n\n"
            "Detailed advocate-preparation brief payment ke baad optional hai."
        ),
        "brief_stage_header": "Matter ka current stage",
        "brief_stage_body": "Apne matter se sabse milta stage select karein.",
        "brief_stage_section": "Stage",
        "brief_stage_notice": "Notice mila hai",
        "brief_stage_notice_desc": "Notice, demand ya legal letter mila hai",
        "brief_stage_pre_litigation": "Filing se pehle",
        "brief_stage_pre_litigation_desc": "Court ya authority mein case abhi file nahi hua",
        "brief_stage_court": "Case chal raha hai",
        "brief_stage_court_desc": "Court, police ya authority matter active hai",
        "brief_stage_appeal": "Appeal ya order",
        "brief_stage_appeal_desc": "Order aa chuka hai ya appeal karni ho sakti hai",
        "brief_stage_other": "Other ya unsure",
        "brief_stage_other_desc": "Stage alag hai ya aap sure nahi hain",
        "brief_stage_retry": "Kripya list se legal stage select karein.",
        "brief_dates_prompt": (
            "Important dates/deadlines likhein, jaise notice date ya next hearing. "
            "Koi known date nahi ho to None likhein."
        ),
        "brief_dates_retry": "Important dates likhein ya None type karein.",
        "brief_deadline_prompt": (
            "Exact known deadline ya hearing/notice date likhein. Pata nahi ho "
            "to Unknown type karein."
        ),
        "brief_preparation_dates_prompt": (
            "Important dates ke saath short chronology likhein. Koi date known "
            "nahi ho to None type karein."
        ),
        "brief_outcome_prompt": (
            "Advocate se kya help ya outcome chahiye? 10-500 characters mein likhein."
        ),
        "brief_outcome_retry": "10-500 characters mein required help batayein.",
        "brief_preparation_outcome_prompt": (
            "Aapko kya result ya help chahiye? Advocate ke liye teen tak "
            "questions bhi likh sakte hain. 10-500 characters use karein."
        ),
        "brief_urgency_prompt": "Yeh matter kitna urgent hai?",
        "brief_urgency_standard": "Standard",
        "brief_urgency_time_sensitive": "Time-sensitive",
        "brief_urgency_safety": "Safety concern",
        "brief_safety_prompt": (
            "Kisi ko immediate danger ho to abhi emergency services ya police se "
            "contact karein. NyaySetu emergency service nahi hai. Bina unnecessary "
            "sensitive details ke safety concern briefly likhein."
        ),
        "brief_safety_retry": "Safety concern 10-500 characters mein likhein.",
        "brief_documents_prompt": (
            "Kaunse documents available hain? Comma se numbers reply karein:\n"
            "1 Notice/legal letter\n2 Agreement/contract\n3 Receipt/payment proof\n"
            "4 Court/police papers\n5 ID/address proof\n6 Other relevant document\n"
            "Koi nahi ho to 0. Yahan files upload na karein."
        ),
        "brief_documents_retry": "Unique numbers 1-6 commas ke saath, ya 0 reply karein.",
        "brief_opposing_prompt": (
            "Conflict check ke liye doosri party ka naam likhein, ya abhi nahi "
            "batana ho to Skip type karein."
        ),
        "brief_opposing_retry": "2-240 characters likhein ya Skip type karein.",
        "brief_review": (
            "CASE BRIEF REVIEW\n\nIssue: {summary}\nStage: {stage}\nImportant dates: "
            "{dates}\nHelp requested: {outcome}\nUrgency: {urgency}\nSafety note: "
            "{safety}\nDocuments available: {documents}\nOther party: {opposing_party}\n\n"
            "Kripya check karein ki yeh facts sahi hain."
        ),
        "brief_consent_prompt": (
            "Confirm karke aap NyaySetu ko yeh brief payment ke baad assigned registered "
            "advocate ke saath share karne ki permission dete hain. Document files upload "
            "nahi hoti. Consent version: {consent_version}\nPrivacy: {privacy_url}"
        ),
        "brief_confirm": "Confirm brief",
        "brief_edit": "Edit brief",
        "brief_cancel": "Cancel",
        "brief_cancelled": "Draft brief cancel hua aur assign nahi kiya jayega.",
        "brief_confirmed": "Brief confirm hua. Ab appointment date select karein.",
        "prepare_for_advocate": "Advocate ke liye prep",
        "brief_preparation_review_prompt": (
            "Preparation brief confirm/edit karein ya incomplete save karein. "
            "Aapki paid appointment par koi asar nahi padega."
        ),
        "brief_preparation_confirm": "Preparation confirm",
        "brief_preparation_skip": "Incomplete save",
        "brief_preparation_saved": (
            "Answers save ho gaye. Preparation brief incomplete hai, lekin "
            "paid appointment confirmed hai."
        ),
        "brief_preparation_complete": (
            "Advocate-preparation brief complete hai aur paid appointment se "
            "attach ho gaya hai."
        ),
        "brief_preparation_unavailable": (
            "Attached brief wali paid appointment nahi mili. Payment ya "
            "appointment status change nahi hua."
        ),
        "brief_preparation_already_complete": (
            "Advocate-preparation brief pehle se complete hai."
        ),
    }
)
TRANSLATIONS["mr"].update(
    {
        "brief_summary_prompt": (
            "Vel nivadnyapurvi, 20-700 aksharant kay ghadale ani legal issue kay "
            "aahe te liha. Aadhaar, PAN, password, bank details kinva document image "
            "pathvu naka."
        ),
        "brief_summary_retry": "Kripaya 20-700 aksharant issue summary liha.",
        "brief_minimum_review": (
            "BOOKING BRIEF REVIEW\n\nIssue: {summary}\nUrgency: {urgency}\n"
            "Known deadline: {deadline}\nSafety note: {safety}\n\n"
            "Detailed advocate-preparation brief payment nantar optional aahe."
        ),
        "brief_stage_header": "Matter chi sadhyachi stage",
        "brief_stage_body": "Tumchya matter la julnari stage nivda.",
        "brief_stage_section": "Stage",
        "brief_stage_notice": "Notice milali",
        "brief_stage_notice_desc": "Notice, demand kinva legal letter milale aahe",
        "brief_stage_pre_litigation": "Filing purvi",
        "brief_stage_pre_litigation_desc": "Court kinva authority madhe case file zali nahi",
        "brief_stage_court": "Case suru aahe",
        "brief_stage_court_desc": "Court, police kinva authority matter active aahe",
        "brief_stage_appeal": "Appeal kinva order",
        "brief_stage_appeal_desc": "Order aahe kinva appeal karavi lagu shakte",
        "brief_stage_other": "Other kinva unsure",
        "brief_stage_other_desc": "Stage vegli aahe kinva tumhala mahit nahi",
        "brief_stage_retry": "Kripaya list madhun legal stage nivda.",
        "brief_dates_prompt": (
            "Mahatvachya dates/deadlines liha, udaharan notice date kinva next hearing. "
            "Known date nasel tar None liha."
        ),
        "brief_dates_retry": "Mahatvachya dates liha kinva None type kara.",
        "brief_deadline_prompt": (
            "Exact known deadline kinva hearing/notice date liha. Mahit nasel "
            "tar Unknown type kara."
        ),
        "brief_preparation_dates_prompt": (
            "Mahatvachya dates sah short chronology liha. Date mahit nasel "
            "tar None type kara."
        ),
        "brief_outcome_prompt": (
            "Advocate kadun konti madat kinva outcome hava? 10-500 aksharant liha."
        ),
        "brief_outcome_retry": "Havi asleli madat 10-500 aksharant liha.",
        "brief_preparation_outcome_prompt": (
            "Tumhala konta result kinva madat havi? Advocate sathi teen paryant "
            "prashna pan lihu shakta. 10-500 akshare vapra."
        ),
        "brief_urgency_prompt": "Ha matter kiti urgent aahe?",
        "brief_urgency_standard": "Standard",
        "brief_urgency_time_sensitive": "Time-sensitive",
        "brief_urgency_safety": "Safety concern",
        "brief_safety_prompt": (
            "Konala tatkal dhoka asel tar ata emergency services kinva police shi "
            "sampark kara. NyaySetu emergency service nahi. Anavashyak sensitive "
            "details na deta safety concern thodkyat liha."
        ),
        "brief_safety_retry": "Safety concern 10-500 aksharant liha.",
        "brief_documents_prompt": (
            "Konte documents available aahet? Comma vaprun numbers reply kara:\n"
            "1 Notice/legal letter\n2 Agreement/contract\n3 Receipt/payment proof\n"
            "4 Court/police papers\n5 ID/address proof\n6 Other relevant document\n"
            "Kahi nasel tar 0. Yethe files upload karu naka."
        ),
        "brief_documents_retry": "Unique numbers 1-6 commas sah, kinva 0 reply kara.",
        "brief_opposing_prompt": (
            "Conflict check sathi dusrya party che nav liha, kinva ata disclose "
            "karayche nasel tar Skip type kara."
        ),
        "brief_opposing_retry": "2-240 akshare liha kinva Skip type kara.",
        "brief_review": (
            "CASE BRIEF REVIEW\n\nIssue: {summary}\nStage: {stage}\nImportant dates: "
            "{dates}\nHelp requested: {outcome}\nUrgency: {urgency}\nSafety note: "
            "{safety}\nDocuments available: {documents}\nOther party: {opposing_party}\n\n"
            "Kripaya he facts barobar aahet ka te tapaasa."
        ),
        "brief_consent_prompt": (
            "Confirm karun tumhi NyaySetu la payment nantar assigned registered advocate "
            "sobat ha brief share karaychi permission deta. Document files upload hot "
            "nahit. Consent version: {consent_version}\nPrivacy: {privacy_url}"
        ),
        "brief_confirm": "Confirm brief",
        "brief_edit": "Edit brief",
        "brief_cancel": "Cancel",
        "brief_cancelled": "Draft brief cancel zala ani assign honar nahi.",
        "brief_confirmed": "Brief confirm zala. Ata appointment date nivda.",
        "prepare_for_advocate": "Advocate sathi tayari",
        "brief_preparation_review_prompt": (
            "Preparation brief confirm/edit kara kinva incomplete save kara. "
            "Paid appointment var parinam honar nahi."
        ),
        "brief_preparation_confirm": "Preparation confirm",
        "brief_preparation_skip": "Incomplete save",
        "brief_preparation_saved": (
            "Answers save zale. Preparation brief incomplete aahe, pan paid "
            "appointment confirmed aahe."
        ),
        "brief_preparation_complete": (
            "Advocate-preparation brief complete aahe ani paid appointment la "
            "attach zala aahe."
        ),
        "brief_preparation_unavailable": (
            "Attached brief asleli paid appointment sapadli nahi. Payment kinva "
            "appointment status badalalela nahi."
        ),
        "brief_preparation_already_complete": (
            "Advocate-preparation brief adhich complete aahe."
        ),
    }
)

# Presentation-only Draft Studio and case-brief overrides live separately so
# the immutable document questionnaire remains easy to audit.
from document_translations import (  # noqa: E402
    APP_DOCUMENT_TRANSLATION_OVERRIDES,
    BRIEF_TRANSLATION_OVERRIDES,
    DOCUMENT_TRANSLATION_OVERRIDES,
    GENERAL_TRANSLATION_OVERRIDES,
)

for _locale in ("en", "hi", "mr"):
    TRANSLATIONS[_locale].update(
        DOCUMENT_TRANSLATION_OVERRIDES.get(_locale, {})
    )
    TRANSLATIONS[_locale].update(
        BRIEF_TRANSLATION_OVERRIDES.get(_locale, {})
    )
    TRANSLATIONS[_locale].update(
        GENERAL_TRANSLATION_OVERRIDES.get(_locale, {})
    )
    TRANSLATIONS[_locale].update(
        APP_DOCUMENT_TRANSLATION_OVERRIDES.get(_locale, {})
    )

# Streamlined consultation booking copy, applied after other overrides.
TRANSLATIONS["en"].update({
    "brief_safety_not_assessed": "Not asked or assessed",
    "booking_edit": "Edit booking",
    "booking_edit_prompt": "What would you like to change?",
    "booking_edit_issue": "Issue description",
    "booking_edit_back": "Back to review",
    "brief_summary_prompt": "Please briefly describe your legal issue. Do not share identity numbers, passwords, bank details or document images.",
    "brief_summary_retry": "Please enter a brief description. If it is very long, shorten it and try again.",
    "booking_issue_summary": "Issue: {summary}",
    "booking_brief_consent": "By choosing Accept & Pay, you allow NyaySetu to share this issue summary with the registered advocate assigned after payment. Consent version: {consent_version}\nPrivacy: {privacy_url}",
    "booking_scope": "A NyaySetu consultation costs *₹{amount}*. The booking connects you with the legal-support team for your selected date and time; outcomes are not guaranteed. NyaySetu is not an emergency service. In immediate danger, contact local emergency services. Would you like to continue?",
})
TRANSLATIONS["hi"].update({
    "brief_safety_not_assessed": "न पूछा गया, न आकलन हुआ",
    "booking_edit": "बुकिंग बदलें",
    "booking_edit_prompt": "आप क्या बदलना चाहेंगे?",
    "booking_edit_issue": "समस्या विवरण",
    "booking_edit_back": "समीक्षा पर लौटें",
    "brief_summary_prompt": "कृपया अपनी कानूनी समस्या संक्षेप में बताएं। पहचान नंबर, पासवर्ड, बैंक विवरण या दस्तावेज़ की तस्वीरें न भेजें।",
    "brief_summary_retry": "कृपया समस्या का संक्षिप्त विवरण लिखें। विवरण बहुत लंबा हो तो उसे छोटा करके फिर भेजें।",
    "booking_issue_summary": "समस्या: {summary}",
    "booking_brief_consent": "Accept & Pay चुनकर आप भुगतान के बाद नियुक्त पंजीकृत वकील के साथ यह विवरण साझा करने की अनुमति देते हैं। सहमति संस्करण: {consent_version}\nगोपनीयता: {privacy_url}",
    "booking_scope": "NyaySetu परामर्श का शुल्क *₹{amount}* है। बुकिंग आपको चुने हुए दिन और समय पर कानूनी सहायता टीम से जोड़ती है; परिणाम की गारंटी नहीं है। NyaySetu आपातकालीन सेवा नहीं है। तत्काल खतरे में स्थानीय आपातकालीन सेवा से संपर्क करें। क्या आप आगे बढ़ना चाहते हैं?",
})
TRANSLATIONS["mr"].update({
    "brief_safety_not_assessed": "विचारलेले किंवा तपासलेले नाही",
    "booking_edit": "बुकिंग बदला",
    "booking_edit_prompt": "तुम्हाला काय बदलायचे आहे?",
    "booking_edit_issue": "समस्येचे वर्णन",
    "booking_edit_back": "पुनरावलोकनाकडे",
    "brief_summary_prompt": "कृपया तुमची कायदेशीर समस्या थोडक्यात सांगा. ओळख क्रमांक, पासवर्ड, बँक तपशील किंवा कागदपत्रांचे फोटो पाठवू नका.",
    "brief_summary_retry": "कृपया समस्येचे थोडक्यात वर्णन करा. वर्णन खूप मोठे असल्यास ते कमी करून पुन्हा पाठवा.",
    "booking_issue_summary": "समस्या: {summary}",
    "booking_brief_consent": "Accept & Pay निवडून तुम्ही पेमेंटनंतर नियुक्त नोंदणीकृत वकिलासोबत ही माहिती शेअर करण्यास संमती देता. संमती आवृत्ती: {consent_version}\nगोपनीयता: {privacy_url}",
    "booking_scope": "न्यायसेतू सल्लामसलतीचे शुल्क *₹{amount}* आहे. निवडलेल्या तारखेला आणि वेळी बुकिंग तुम्हाला कायदेशीर-सहाय्य टीमशी जोडते; निकालाची हमी नाही. न्यायसेतू ही आपत्कालीन सेवा नाही. तातडीचा धोका असल्यास स्थानिक आपत्कालीन सेवेशी संपर्क करा. पुढे जायचे आहे का?",
})
