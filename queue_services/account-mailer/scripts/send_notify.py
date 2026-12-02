# ruff: noqa: T201
"""Ad hoc: render an email template with a test payload and POST it to the notify API.

Usage (from queue_services/account-mailer):
    python scripts/send_notify.py                                  # send all templates in TEMPLATES
    python scripts/send_notify.py account_created_notification     # render + send one (or more)

Reads from env (or .env):
JWT_OIDC_ISSUER=
SBC_AUTH_ADMIN_CLIENT_ID=
SBC_AUTH_ADMIN_CLIENT_SECRET=
NOTIFY_API_URL=
NOTIFY_API_VERSION=
REPORT_API_URL=
REPORT_API_VERSION=
NOTIFY_ADHOC_TEST_RECIPIENT=
"""

import base64
import os
import sys
from datetime import datetime
from pathlib import Path

import requests
from jinja2 import Template

from account_mailer.email_processors import generate_template

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

RECIPIENT = os.getenv("NOTIFY_ADHOC_TEST_RECIPIENT", "")
INCLUDE_ATTACHMENTS = False  # True to build and send PDF attachments (report API / GCS bucket)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = str(PROJECT_ROOT / os.getenv("TEMPLATE_PATH", "src/account_mailer/email_templates"))
PDF_TEMPLATE_PATH = str(PROJECT_ROOT / os.getenv("PDF_TEMPLATE_PATH", "src/account_mailer/pdf_templates"))
REPORT_API_URL = os.getenv("REPORT_API_URL", "") + os.getenv("REPORT_API_VERSION", "") + "/reports"
ACCOUNT_MAILER_BUCKET = os.getenv("ACCOUNT_MAILER_BUCKET", "auth-account-mailer-dev")
PAD_TOS_FILE = os.getenv("PAD_TOS_FILE", "BCROS-Business-Pre-Authorized-Debit-Agreement.pdf")
MHR_QS_AGREEMENT_FILE = os.getenv("MHR_QS_AGREEMENT_FILE", "MHR_QualifiedSuppliersAgreement.pdf")

WEB_APP_URL = os.getenv("WEB_APP_URL", "https://dev.account.bcregistry.gov.bc.ca")
DASHBOARD_URL = os.getenv("DASHBOARD_URL", "https://dev.business.bcregistry.gov.bc.ca/")
BUSINESS_REGISTRY_URL = os.getenv("BUSINESS_REGISTRY_URL", "https://dev.business.bcregistry.gov.bc.ca/")

ACCOUNT_ID = 1234
ACCOUNT_NAME = "Test Account - Main Branch"
ACCOUNT_URL = f"{WEB_APP_URL}/account/{ACCOUNT_ID}"
BUSINESS_NAME = "Test Business Ltd."
BUSINESS_IDENTIFIER = "BC1234567"

# Vars common_mailer adds to every email; each template's own vars override these.
BASE_VARS = {
    "account_name": ACCOUNT_NAME,
    "account_name_with_branch": ACCOUNT_NAME,
    "account_number": ACCOUNT_ID,
    "url": WEB_APP_URL,
    "dashboard_url": DASHBOARD_URL,
    "payment_statement_url": f"{ACCOUNT_URL}/settings/statements",
    "vendor_connections_url": f"{ACCOUNT_URL}/settings/vendor-connections",
    "brd_url": BUSINESS_REGISTRY_URL,
}

# Sample report-api templateVars for its built-in payment_receipt template (NSF unlock + payment receipt).
RECEIPT_TEMPLATE_VARS = {
    "accountId": ACCOUNT_ID,
    "accountName": ACCOUNT_NAME,
    "invoiceNumber": "REG0123456",
    "receiptNumber": "99123",
    "paymentMethodDescription": "Credit Card",
    "invoice": {
        "id": 42,
        "bcolAccount": "TEST",
        "corpTypeCode": "CP",
        "createdName": "test name",
        "createdBy": "test",
        "paymentAccount": {"accountId": str(ACCOUNT_ID), "billable": True},
        "paymentDate": "2026-12-02T09:52:03+00:00",
        "total": 30.0,
        "paymentMethod": "CC",
        "paid": 30.0,
        "details": [{"label": "label", "value": "value"}],
        "serviceFees": 0.0,
        "lineItems": [
            {
                "gst": 0.0,
                "pst": 0.0,
                "filingFees": 30.0,
                "id": 1,
                "serviceFees": 0.0,
                "priorityFees": 0.0,
                "futureEffectiveFees": 0.0,
                "quantity": 1,
                "statusCode": "ACTIVE",
                "total": 30.0,
                "description": "NSF Fee",
            }
        ],
        "createdOn": "2026-12-02T09:51:55+00:00",
        "references": [{"invoiceNumber": "REG0123456", "id": 1, "statusCode": "COMPLETED"}],
        "receipts": [{"receiptAmount": 30.0, "id": 1, "receiptDate": "2026-12-02T09:52:03", "receiptNumber": "99123"}],
        "statusCode": "COMPLETED",
        "folioNumber": "1234567890",
    },
}


def report_pdf(label: str, report_payload: dict, token: str, file_name: str, order: str) -> list:
    """Render a PDF via the report API; returns [attachment] or [] on failure."""
    print(f"[debug] requesting {label} from {REPORT_API_URL}")
    resp = requests.post(
        REPORT_API_URL,
        json=report_payload,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/pdf"},
        timeout=60,
    )
    if not resp.ok:
        print(f"[FAILED] {label}: HTTP {resp.status_code} {resp.text}")
        return []
    print(f"[debug] {label}: HTTP {resp.status_code}, {len(resp.content)} bytes")
    return [
        {
            "fileName": file_name,
            "fileBytes": base64.b64encode(resp.content).decode("utf-8"),
            "fileUrl": "",
            "attachOrder": order,
        }
    ]


def bucket_pdf(file_name: str, order: str) -> list:
    """Download a PDF from the account mailer GCS bucket; returns [attachment] or [] on failure."""
    try:
        from google.cloud import storage  # pylint: disable=import-outside-toplevel

        print(f"[debug] downloading gs://{ACCOUNT_MAILER_BUCKET}/{file_name}")
        data = storage.Client().bucket(ACCOUNT_MAILER_BUCKET).blob(file_name).download_as_bytes()
    except Exception as e:  # noqa: BLE001
        print(f"[FAILED] {file_name} download: {e}")
        return []
    print(f"[debug] {file_name}: {len(data)} bytes")
    return [
        {
            "fileName": file_name,
            "fileBytes": base64.b64encode(data).decode("utf-8"),
            "fileUrl": "",
            "attachOrder": order,
        }
    ]


def pad_confirmation_attachments(token: str) -> list:
    """PAD confirmation letter (report API) + PAD TOS (bucket)."""
    template_vars = {
        "accountName": ACCOUNT_NAME,
        "generatedDate": datetime.now().strftime("%m-%d-%Y"),
        "accountAddress": {
            "street": "123 Test St",
            "city": "Victoria",
            "region": "BC",
            "postal_code": "V8V 1A1",
            "country": "CA",
        },
        "paymentInfo": {
            "bankInstitutionNumber": "001",
            "bankTransitNumber": "12345",
            "bankAccountNumber": "1234567",
            "paymentStartDate": "December 05, 2026",
        },
    }
    filled = generate_template(PDF_TEMPLATE_PATH, "pad_confirmation")
    letter = report_pdf(
        "PAD confirmation letter",
        {
            "reportName": "PAD_Confirmation_Letter",
            "template": "'" + base64.b64encode(filled.encode("utf-8")).decode() + "'",
            "templateVars": template_vars,
            "populatePageNumber": True,
        },
        token,
        "PAD_Confirmation_Letter.pdf",
        "1",
    )
    return letter + bucket_pdf(PAD_TOS_FILE, "2")


def account_unlock_attachments(token: str) -> list:
    """NSF fee receipt (report API payment_receipt template)."""
    return report_pdf(
        "account unlock receipt",
        {
            "reportName": "NSF_Fee_Receipt",
            "templateVars": RECEIPT_TEMPLATE_VARS,
            "populatePageNumber": True,
            "templateName": "payment_receipt",
        },
        token,
        "Account_Unlock_Receipt.pdf",
        "1",
    )


def payment_receipt_attachments(token: str) -> list:
    """Payment receipt (report API payment_receipt template)."""
    return report_pdf(
        "payment receipt",
        {
            "templateName": "payment_receipt",
            "reportName": "bcregistry-receipt-42",
            "templateVars": RECEIPT_TEMPLATE_VARS,
        },
        token,
        "bcregistry-receipt-42.pdf",
        "1",
    )


def product_confirmation_attachments(token: str) -> list:  # noqa: ARG001
    """MHR Qualified Supplier agreement (bucket)."""
    return bucket_pdf(MHR_QS_AGREEMENT_FILE, "1")


# Template file name (without .html) -> subject + jinja vars for the test send (merged over BASE_VARS).
TEMPLATES = {
    "account_created_notification": {
        "subject": "Your BC Registries Account Has Been Created",
        "vars": {
            "account_number": 1234,
            "account_name_with_branch": "Test Account - Main Branch",
            "login_source": "BCSC",
            "context_url": "https://dev.bcregistry.gov.bc.ca/account/1234/settings",
        },
    },
    "pad_confirmation_email": {
        "subject": "Confirmation of Pre-Authorized Debit (PAD) Sign-up",
        "vars": {
            "account_number": 1234,
            "account_name_with_branch": "Test Account - Main Branch",
        },
        "attachments": pad_confirmation_attachments,
    },
    "pad_invoice_email": {
        "subject": "[BC Registries and Online Services] Your PAD Transaction Details",
        "vars": {
            "account_number": 1234,
            "account_name_with_branch": "Test Account - Main Branch",
            "invoice_number": "INV-0001",
            "invoice_process_date": "December 02, 2026",
            "invoice_total": "100.00",
            "credit_total": "20.00",
            "withdraw_total": "80.00",
            "nsf_fee": "30.00",
            "transaction_url": "https://dev.bcregistry.gov.bc.ca/account/1234/settings/transactions",
        },
    },
    "pad_setup_failed": {
        "subject": "[BC Registries and Online Services] Your Account is Temporarily Suspended",
        "vars": {
            "account_number": 1234,
            "account_name_with_branch": "Test Account - Main Branch",
            "url": "https://dev.bcregistry.gov.bc.ca/business/auth/signin/bcsc",
        },
    },
    # --- Account / org ---
    "account_suspended_email": {
        "subject": "[BC Registries and Online Services] Your account has been suspended",
        "vars": {},
    },
    "account_unlocked_email": {
        "subject": "Your Account Was Successfully Restored",
        "vars": {
            "restrict_pad": True,
            "product_settings_url": f"{ACCOUNT_URL}/settings/product-settings",
        },
        "attachments": account_unlock_attachments,
    },
    "account_conf_over_email": {
        "subject": "[BC Registries and Online Services] Your account is now active",
        "vars": {"nsf_fee": "30.00"},
    },
    "admin_notification_email": {
        "subject": (
            "[BC Registries and Online Services] Jane Doe has responded for the invitation to join the account "
            f"{ACCOUNT_NAME}"
        ),
        "vars": {"user_first_name": "Jane", "user_last_name": "Doe", "context_url": f"{ACCOUNT_URL}/settings"},
    },
    "admin_removed_email": {
        "subject": "[BC Registries and Online Services] You have been removed as an administrator",
        "vars": {},
    },
    "staff_review_account_email": {
        "subject": "[BC Registries and Online Services] An out of province account needs to be approved.",
        "vars": {
            "user_first_name": "Jane",
            "user_last_name": "Doe",
            "context_url": f"{WEB_APP_URL}/review-account/{ACCOUNT_ID}",
        },
    },
    "nonbcsc_org_approved_notification_email": {
        "subject": "Welcome to BC Registries and Online Services",
        "vars": {"login_source": "BCeID", "context_url": WEB_APP_URL},
    },
    "nonbcsc_org_rejected_notification_email": {
        "subject": "Account Creation Declined",
        "vars": {"login_source": "BCeID"},
    },
    "resubmit_bceid_org": {
        "subject": "[BC Registries and Online Services] YOUR ACTION REQUIRED: Update your information.",
        "vars": {
            "applicationDate": "December 01, 2026",
            "remarks": ["Uploaded document is illegible.", "Name does not match the ID provided."],
            "context_url": WEB_APP_URL,
        },
    },
    "resubmit_bceid_admin": {
        "subject": "[BC Registries and Online Services] YOUR ACTION REQUIRED: Update your information.",
        "vars": {
            "applicationDate": "December 01, 2026",
            "remarks": ["Uploaded document is illegible.", "Name does not match the ID provided."],
            "context_url": WEB_APP_URL,
        },
    },
    "otp_authenticator_reset_notification_email": {
        "subject": "[BC Registries and Online Services] Authenticator Has Been Reset",
        "vars": {"context_url": WEB_APP_URL},
    },
    # --- Membership / team ---
    "membership_approved_notification_email": {
        "subject": "Team member access approved",
        "vars": {"context_url": WEB_APP_URL},
    },
    "membership_rejected_notification_email": {
        "subject": "Team member access rejected",
        "vars": {},
    },
    "role_changed_notification_email": {
        "subject": "[BC Registries and Online Services] Your Role Has Been Changed",
        "vars": {"role": "Account Coordinator", "label": "an Account Coordinator", "context_url": WEB_APP_URL},
    },
    "team_modified_email": {
        "subject": "[BC Registries and Online Services] Change in Team members",
        "vars": {},
    },
    # --- Account links ---
    "account_link_created_email": {
        "subject": "New Third-Party Service Provider Connected",
        "vars": {
            "service_provider_name": "Test Provider Inc.",
            "link_date": "December 02, 2026",
            "expiry_date": "December 02, 2027",
            "linked_by_name": "Jane Doe",
            "context_url": f"{ACCOUNT_URL}/settings/vendor-connections",
        },
    },
    "account_link_removed_email": {
        "subject": "Third-Party Service Provider Removed",
        "vars": {
            "service_provider_name": "Test Provider Inc.",
            "link_removal_date": "December 02, 2026",
            "removed_by_name": "Jane Doe",
            "context_url": f"{ACCOUNT_URL}/settings/vendor-connections",
        },
    },
    "account_link_expiry_email": {
        "subject": "Action Required: Upcoming Expiry of Third-Party Service Provider Connection",
        "vars": {
            "is_reminder": True,
            "days_until_expiry": 30,
            "service_provider_name": "Test Provider Inc.",
            "link_date": "January 01, 2026",
            "expiry_date": "January 01, 2027",
            "linked_by_name": "Jane Doe",
            "context_url": f"{ACCOUNT_URL}/settings/vendor-connections",
        },
    },
    # --- Affiliations / business invitations ---
    "affiliation_confirmation_email": {
        "subject": (
            "[BC Registries and Online Services] You’re Ready to Manage Your Business in the BC Business Registry"
        ),
        "vars": {
            "business_name": BUSINESS_NAME,
            "business_identifier": BUSINESS_IDENTIFIER,
            "completion_date": "December 02, 2026",
            "context_url": f"{DASHBOARD_URL}{BUSINESS_IDENTIFIER}",
        },
    },
    "affiliation_invitation_email": {
        "subject": "[BC Registries and Online Services] Authorise Access to Manage Your Business",
        "vars": {
            "business_name": BUSINESS_NAME,
            "business_identifier": BUSINESS_IDENTIFIER,
            "user_first_name": "Jane",
            "user_last_name": "Doe",
            "expiry_text": "This invitation expires in 15 days.",
            "context_url": f"{DASHBOARD_URL}{BUSINESS_IDENTIFIER}",
        },
    },
    "affiliation_invitation_request": {
        "subject": f"[BC Registries and Online Services] Request to manage {BUSINESS_NAME}",
        "vars": {
            "business_name": BUSINESS_NAME,
            "requesting_account": "Requesting Org - Head Office",
            "account": ACCOUNT_NAME,
            "additional_message": "Please grant us access to file on your behalf.",
            "context_url": f"{DASHBOARD_URL}{BUSINESS_IDENTIFIER}?accountid={ACCOUNT_ID}",
        },
    },
    "affiliation_invitation_request_authorization": {
        "subject": f"[BC Registries and Online Services] Request to manage {BUSINESS_NAME}",
        "vars": {
            "is_authorized": True,
            "business_name": BUSINESS_NAME,
            "requesting_account": "Requesting Org - Head Office",
        },
    },
    "affiliation_invitation_unaffiliated_email": {
        "subject": "[BC Registries and Online Services] Manage Your Business on BC Registries",
        "vars": {
            "business_name": BUSINESS_NAME,
            "business_identifier": BUSINESS_IDENTIFIER,
            "expiry_date": "December 09, 2026",
            "context_url": f"{DASHBOARD_URL}{BUSINESS_IDENTIFIER}",
        },
    },
    "affiliation_invitation_unaffiliated_reminder_email": {
        "subject": "Action Required: Managing your company and access to the BC Business Registry",
        "vars": {
            "business_name": BUSINESS_NAME,
            "business_identifier": BUSINESS_IDENTIFIER,
            "expiry_date": "December 09, 2026",
            "context_url": f"{DASHBOARD_URL}{BUSINESS_IDENTIFIER}",
        },
    },
    "business_invitation_email": {
        "subject": "[BC Registries and Online Services] Jane Doe has invited you to join an account",
        "vars": {"user_first_name": "Jane", "user_last_name": "Doe", "context_url": WEB_APP_URL},
    },
    "business_invitation_email_for_bceid": {
        "subject": "[BC Registries and Online Services] Jane Doe has invited you to join an account",
        "vars": {
            "user_first_name": "Jane",
            "user_last_name": "Doe",
            "role": "Account Administrator",
            "context_url": WEB_APP_URL,
        },
    },
    "dirsearch_business_invitation_email": {
        "subject": "Your BC Registries Account has been created",
        "vars": {"context_url": WEB_APP_URL},
    },
    "reset_passcode": {
        "subject": "BC Registries Account Passcode Reset",
        "vars": {"businessIdentifier": BUSINESS_IDENTIFIER, "businessName": BUSINESS_NAME, "passCode": "123456789"},
    },
    # --- GovM ---
    "govm_approved_notification": {
        "subject": "Welcome to BC Registries and Online Services",
        "vars": {"login_source": "IDIR", "context_url": WEB_APP_URL},
    },
    "govm_rejected_notification": {
        "subject": "Account Creation Declined",
        "vars": {"login_source": "IDIR"},
    },
    "govm_business_invitation_email": {
        "subject": "[BC Registries and Online Services] You’ve been invited to create a BC Registries account",
        "vars": {"context_url": WEB_APP_URL},
    },
    "govm_member_invitation_email": {
        "subject": "[BC Registries and Online Services] You have been added as a team member",
        "vars": {"role": "User", "context_url": WEB_APP_URL},
    },
    # --- Products ---
    "prod_package_approved_notification": {
        "subject": "[BC Registries and Online Services] Your Product Request Business Search Has Been Approved",
        "vars": {"product_name": "Business Search"},
    },
    "prod_package_rejected_notification": {
        "subject": (
            "[BC Registries and Online Services] YOUR ACTION REQUIRED: "
            "Your Product Request Business Search Has Been Rejected"
        ),
        "vars": {"product_name": "Business Search"},
    },
    "product_approved_notification_detailed": {
        "subject": "[BC Registries and Online Services] Your Qualified Supplier Access Has Been Approved",
        "vars": {
            "is_reapproved": False,
            "product_name": "Manufactured Home Registry",
            "product_access_descriptor": "Qualified Supplier",
            "category_descriptor": "Manufacturers",
        },
    },
    "product_rejected_notification_detailed": {
        "subject": "[BC Registries and Online Services] Your Qualified Supplier Access Has Been Rejected",
        "vars": {
            "product_name": "Manufactured Home Registry",
            "product_access_descriptor": "Qualified Supplier",
            "category_descriptor": "Manufacturers",
            "access_disclaimer": True,
            "contact_type": "BCREG",
            "remarks": "Supporting documents were not provided.",
        },
    },
    "product_confirmation_notification": {
        "subject": "[BC Registries and Online Services] Qualified Supplier Application Confirmation",
        "vars": {
            "product_name": "Manufactured Home Registry",
            "product_access_descriptor": "Qualified Supplier",
            "category_descriptor": "Manufacturers",
            "contact_type": "BCREG",
            "has_agreement_attachment": True,
        },
        "attachments": product_confirmation_attachments,
    },
    "express_checkout_reminder": {
        "subject": "[BC Registries and Online Services] Your payment is pending",
        "vars": {
            "payment_url": f"{WEB_APP_URL}/pay/42",
            "total": "50.00",
            "description": "Annual Report",
            "expiry_days": 3,
            "expiry_date": "December 05, 2026",
        },
    },
    # --- Payments / statements ---
    "bcol_refund_request_email": {
        "subject": "BC Registries and Online Services Refunds for 2026-12-02",
        "vars": {
            "refund_data": {
                "bcolAccount": "12345",
                "filingDescription": "Annual Report",
                "transactionAmount": 50.00,
                "transactionDateTime": "2026-12-02 14:10:20",
                "transactionId": "REG1234",
            }
        },
    },
    "eft_available_notification": {
        "subject": "New Payment Method Available",
        "vars": {"context_url": f"{ACCOUNT_URL}/settings/payment-option"},
    },
    "online_banking_payment": {
        "subject": "[BC Registries and Online Services] Online Banking payment has been received",
        "vars": {"paid_amount": "100.00"},
    },
    "online_banking_over_payment": {
        "subject": "[BC Registries and Online Services] Online Banking payment has been received",
        "vars": {"paid_amount": "120.00", "credit_amount": "20.00"},
    },
    "online_banking_under_payment": {
        "subject": "[BC Registries and Online Services] Online Banking payment has been received",
        "vars": {"paid_amount": "80.00"},
    },
    "paymanet_pending": {
        "subject": ("[BC Registries and Online Services] Payment is now due for pending transaction on your account"),
        "vars": {"cfsAccountId": "CFS-0001", "transactionAmount": "50.00"},
    },
    "payment_receipt_notification": {
        "subject": "Payment received for invoice 42",
        "vars": {
            "amount": "30.00",
            "invoice_number": "REG0123456",
            "payment_method": "CC",
            "transaction_detail": "Annual Report",
            "transaction_date": "December 02, 2026",
            "transactions_url": f"{ACCOUNT_URL}/settings/transactions",
        },
        "attachments": payment_receipt_attachments,
    },
    "statement_notification": {
        "subject": "Your BC Registries statement is available",
        "vars": {
            "from_date": "November 1st",
            "to_date": "November 30th",
            "total_amount_owing": "250.00",
            "statement_frequency": "monthly",
        },
    },
    "payment_reminder_notification": {
        "subject": "Your BC Registries payment reminder",
        "vars": {
            "due_date": "December 15th 2026",
            "total_amount_owing": "250.00",
            "statement_frequency": "monthly",
            "statement_month": "November",
            "statement_number": 101,
            "short_name_links_count": 1,
        },
    },
    "payment_due_notification": {
        "subject": "Your BC Registries payment is due",
        "vars": {
            "due_date": "December 15th 2026",
            "total_amount_owing": "250.00",
            "statement_frequency": "monthly",
            "statement_month": "November",
            "statement_number": 101,
            "short_name_links_count": 1,
        },
    },
    "online_banking_removed": {
        "subject": "[BC Registries and Online Services] Your Payment Method has Changed to Credit Card",
        "vars": {
            "product_name": "Short Term Rental Registry",
            "has_other_products": True,  # False for the single-product version
            "product_settings_url": f"{ACCOUNT_URL}/settings/product-settings",
            "payment_guide_url": os.getenv("PAYMENT_GUIDE_URL", ""),
        },
    },
}


def get_token() -> str:
    """Get a service account token via client credentials."""
    resp = requests.post(
        os.environ["JWT_OIDC_ISSUER"] + "/protocol/openid-connect/token",
        auth=(os.environ["SBC_AUTH_ADMIN_CLIENT_ID"], os.environ["SBC_AUTH_ADMIN_CLIENT_SECRET"]),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data="grant_type=client_credentials",
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def build_payload(name: str, token: str) -> dict:
    """Render the template with its test vars into a notify payload."""
    entry = TEMPLATES[name]
    template_vars = {**BASE_VARS, **entry["vars"]}
    body = Template(generate_template(TEMPLATE_PATH, name), autoescape=True).render(template_vars)
    attachments = entry["attachments"](token) if INCLUDE_ATTACHMENTS and "attachments" in entry else []
    return {
        "recipients": RECIPIENT,
        "content": {"subject": f"ADHOC {entry['subject']}", "body": body, "attachments": attachments},
    }


def main():
    """Send each named template."""
    if not RECIPIENT:
        sys.exit("NOTIFY_ADHOC_TEST_RECIPIENT is not set; set it to the address that should receive the test emails.")
    names = sys.argv[1:] or list(TEMPLATES)

    url = os.environ["NOTIFY_API_URL"] + os.getenv("NOTIFY_API_VERSION", "") + "/notify/"
    print(f"[debug] notify url: {url}")
    print(f"[debug] recipient: {RECIPIENT}")
    print(f"[debug] include attachments: {INCLUDE_ATTACHMENTS}")
    token = get_token()
    print("[debug] service account token acquired")
    for name in names:
        payload = build_payload(name, token)
        content = payload["content"]
        print(
            f"[debug] {name}: subject={content['subject']!r}, body={len(content['body'])} chars, "
            f"attachments={[a['fileName'] for a in content['attachments']]}"
        )
        resp = requests.post(url, json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=30)
        status = "SUCCESS" if resp.ok else "FAILED"
        print(f"[{status}] {name}: HTTP {resp.status_code} {resp.reason}")
        print(f"[debug] response: {resp.text}")


if __name__ == "__main__":
    main()
