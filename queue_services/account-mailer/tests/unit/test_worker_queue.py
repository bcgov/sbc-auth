# Copyright © 2019 Province of British Columbia
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Test Suite to ensure the worker routines are working as expected."""

import base64
import os
import types
from datetime import datetime
from unittest.mock import patch

import pytest
from auth_api.services.rest_service import RestService
from google.cloud import storage
from sbc_common_components.utils.enums import QueueMessageTypes

from account_mailer.auth_utils import get_product_settings_url
from account_mailer.email_processors.pad_confirmation import _get_admin_emails
from account_mailer.enums import SubjectType
from account_mailer.services import notification_service

from . import (
    factory_membership_model,
    factory_org_model,
    factory_user_model_for_email_test,
    factory_user_model_with_contact,
)
from .utils import helper_add_event_to_queue


def delete_all_objects(bucket_name):
    """Delete all objects in a bucket."""
    # Set the environment variable for the GCS emulator
    os.environ["CLOUD_STORAGE_EMULATOR_HOST"] = "http://localhost:4443"

    # Initialize the storage client
    storage_client = storage.Client()

    # Get the bucket
    bucket = storage_client.bucket(bucket_name)

    # Delete all objects in the bucket
    for blob in bucket.list_blobs():
        blob.delete()


def create_bucket(bucket_name):
    """Create a bucket in the Fake GCS Server."""
    # Set the environment variable for the GCS emulator
    os.environ["CLOUD_STORAGE_EMULATOR_HOST"] = "http://localhost:4443"

    # Initialize the storage client
    storage_client = storage.Client()

    # Create the bucket
    bucket = storage_client.create_bucket(bucket_name)

    return bucket


def delete_bucket(bucket_name):
    """Delete a bucket from the Fake GCS Server."""
    # Set the environment variable for the GCS emulator
    os.environ["CLOUD_STORAGE_EMULATOR_HOST"] = "http://localhost:4443"

    # Initialize the storage client
    storage_client = storage.Client()
    delete_all_objects(bucket_name)

    # Get the bucket
    bucket = storage_client.bucket(bucket_name)

    bucket.delete()


def test_refund_request(app, session, client):
    """Assert that the refund request event works."""
    mail_details = {
        "identifier": "NR 123456789",
        "orderNumber": "1",
        "transactionDateTime": "2020-12-12 14:10:20",
        "transactionAmount": 50.00,
        "transactionId": "REG1234",
        "refundDate": "20000101",
        "bcolAccount": "12345",
        "bcolUser": "009900",
    }
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client,
            QueueMessageTypes.REFUND_DRAWDOWN_REQUEST.value,
            mail_details=mail_details,
        )
        mock_send.assert_called()


def test_duplicate_messages(app, session, client):
    """Assert that duplicate messages are handled by the queue.."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id
    mail_details = {"accountId": id, "accountName": org.name}

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.NSF_LOCK_ACCOUNT.value,
            mail_details=mail_details,
            message_id="f76e5ca9-93f3-44ee-a0f8-f47ee83b1971",
        )
        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.NSF_LOCK_ACCOUNT_SUBJECT.value
        assert mock_send.call_args.args[0].get("attachments") is None
        assert True

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.NSF_LOCK_ACCOUNT.value,
            mail_details=mail_details,
            message_id="f76e5ca9-93f3-44ee-a0f8-f47ee83b1971",
        )
        mock_send.assert_not_called()


def test_lock_account_mailer_queue(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id
    mail_details = {"accountId": id, "accountName": org.name}
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.NSF_LOCK_ACCOUNT.value,
            mail_details=mail_details,
        )
        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.NSF_LOCK_ACCOUNT_SUBJECT.value
        assert mock_send.call_args.args[0].get("attachments") is None
        assert True


@pytest.mark.parametrize(
    "additional_emails, expected_recipients",
    [(None, "foo@bar.com"), ("rev@gov.bc.ca", "foo@bar.com,rev@gov.bc.ca")],
)
def test_unlock_account_mailer_queue(app, session, client, additional_emails, expected_recipients):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    response = types.SimpleNamespace()
    response.status_code = 200
    response.content = bytes("foo", "utf-8")
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        with patch.object(RestService, "post", return_value=response):
            # Note: This payload should work with report-api.
            mail_details = {
                "accountId": id,
                "accountName": org.name,
                "invoiceNumber": "REG0123456",
                "receiptNumber": "99123",
                "paymentMethodDescription": "Credit Card",
                "invoice": {
                    "_links": {
                        "self": "http://auth-web.dev.com/api/v1/payment-requests/2",
                        "collection": "http://auth-web.dev.com/api/v1/payment-requests?invoice_id=2",
                    },
                    "bcolAccount": "TEST",
                    "corpTypeCode": "CP",
                    "createdName": "test name",
                    "id": 2,
                    "createdBy": "test",
                    "paymentAccount": {"accountId": "1234", "billable": True},
                    "paymentDate": "2024-02-27T09:52:03+00:00",
                    "total": 130.0,
                    "paymentMethod": "CC",
                    "overdueDate": "2024-03-01T09:52:02+00:00",
                    "paid": 30.0,
                    "details": [{"label": "label", "value": "value"}],
                    "serviceFees": 0.0,
                    "updatedOn": "2024-02-27T09:52:03+00:00",
                    "lineItems": [
                        {
                            "waivedFees": None,
                            "waivedBy": None,
                            "gst": 0.0,
                            "pst": 0.0,
                            "filingFees": 10.0,
                            "id": 2,
                            "serviceFees": 0.0,
                            "priorityFees": 0.0,
                            "futureEffectiveFees": 0.0,
                            "quantity": 1,
                            "statusCode": "ACTIVE",
                            "total": 10.0,
                            "description": "NSF Fee",
                        },
                        {
                            "waivedFees": None,
                            "waivedBy": None,
                            "gst": 0.0,
                            "pst": 0.0,
                            "filingFees": 10.0,
                            "id": 1,
                            "serviceFees": 0.0,
                            "priorityFees": 0.0,
                            "futureEffectiveFees": 0.0,
                            "quantity": 1,
                            "statusCode": "ACTIVE",
                            "total": 10.0,
                            "description": "Name Request",
                        },
                    ],
                    "createdOn": "2024-02-27T09:51:55+00:00",
                    "references": [
                        {
                            "invoiceNumber": "REG00001",
                            "id": 2,
                            "statusCode": "COMPLETED",
                        }
                    ],
                    "receipts": [
                        {
                            "receiptAmount": 100.0,
                            "id": 2,
                            "receiptDate": "2024-02-27T09:52:03.018524",
                            "receiptNumber": "1234567890",
                        }
                    ],
                    "statusCode": "COMPLETED",
                    "folioNumber": "1234567890",
                },
            }
            if additional_emails:
                mail_details["additionalEmails"] = additional_emails
            helper_add_event_to_queue(
                client,
                message_type=QueueMessageTypes.NSF_UNLOCK_ACCOUNT.value,
                mail_details=mail_details,
            )
            mock_send.assert_called()
            assert mock_send.call_args.args[0].get("recipients") == expected_recipients
            assert (
                mock_send.call_args.args[0].get("content").get("subject")
                == SubjectType.NSF_UNLOCK_ACCOUNT_SUBJECT.value
            )
            assert mock_send.call_args.args[0].get("attachments") is None
            body = mock_send.call_args.args[0].get("content").get("body")
            assert body is not None
            # The account number and name must be filled in, not rendered as "None: None".
            assert f"{id}: {org.name}" in body
            assert "None" not in body


def test_account_conf_mailer_queue(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        # add an event to queue
        mail_details = {"accountId": id, "nsfFee": "30"}
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.CONFIRMATION_PERIOD_OVER.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.ACCOUNT_CONF_OVER_SUBJECT.value
        assert mock_send.call_args.args[0].get("attachments") is None
        assert mock_send.call_args.args[0].get("content").get("body") is not None


def test_account_pad_invoice_mailer_queue(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        # add an event to queue, these are provided by cfs_create_invoice_task.
        mail_details = {
            "accountId": id,
            "credit_total": "20",
            "nsfFee": "30",
            "invoice_total": "100",
            "invoice_process_date": f"{datetime.now()}",
            "withdraw_total": "80",
            "invoice_number": "1234567890",
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.PAD_INVOICE_CREATED.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.PAD_INVOICE_CREATED.value
        assert mock_send.call_args.args[0].get("attachments") is None

        email_body = mock_send.call_args.args[0].get("content").get("body")
        assert email_body is not None
        assert "This email confirms recent transaction(s) on your account" in email_body
        assert "Invoice reference number: 1234567890" in email_body
        assert "Transaction date:" in email_body
        assert "Log in to view transaction details" in email_body
        assert f"/account/{org.id}/settings/transactions" in email_body


def test_account_admin_removed(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        email = "foo@testbar.com"
        mail_details = {"accountId": id, "recipientEmail": email}
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ADMIN_REMOVED.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == email
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.ADMIN_REMOVED_SUBJECT.value
        assert mock_send.call_args.args[0].get("attachments") is None
        assert mock_send.call_args.args[0].get("content").get("body") is not None


def test_account_team_modified(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "accountId": id,
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.TEAM_MEMBER_INVITED.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.TEAM_MODIFIED_SUBJECT.value
        assert mock_send.call_args.args[0].get("attachments") is None
        assert mock_send.call_args.args[0].get("content").get("body") is not None


def test_online_banking_emails(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {"amount": "100.00", "creditAmount": "10.00", "accountId": id}
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ONLINE_BANKING_UNDER_PAYMENT.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert (
            mock_send.call_args.args[0].get("content").get("subject")
            == SubjectType.ONLINE_BANKING_PAYMENT_SUBJECT.value
        )
        assert mock_send.call_args.args[0].get("attachments") is None
        assert mock_send.call_args.args[0].get("content").get("body") is not None

        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ONLINE_BANKING_OVER_PAYMENT.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert (
            mock_send.call_args.args[0].get("content").get("subject")
            == SubjectType.ONLINE_BANKING_PAYMENT_SUBJECT.value
        )
        assert mock_send.call_args.args[0].get("attachments") is None
        assert mock_send.call_args.args[0].get("content").get("body") is not None

        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ONLINE_BANKING_PAYMENT.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert (
            mock_send.call_args.args[0].get("content").get("subject")
            == SubjectType.ONLINE_BANKING_PAYMENT_SUBJECT.value
        )
        assert mock_send.call_args.args[0].get("attachments") is None
        assert mock_send.call_args.args[0].get("content").get("body") is not None


def test_pad_failed_emails(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {"accountId": id}
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.PAD_SETUP_FAILED.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.PAD_SETUP_FAILED.value
        assert mock_send.call_args.args[0].get("attachments") is None
        assert mock_send.call_args.args[0].get("content").get("body") is not None

        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.PAD_SETUP_FAILED.value,
            mail_details=mail_details,
        )


def test_payment_pending_emails(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "accountId": id,
            "cfsAccountId": "12345678",
            "transactionAmount": 20.00,
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.PAYMENT_PENDING.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.PAYMENT_PENDING.value
        assert mock_send.call_args.args[0].get("attachments") is None
        assert mock_send.call_args.args[0].get("content").get("body") is not None

        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.PAYMENT_PENDING.value,
            mail_details=mail_details,
        )
        assert "Must be paid by" not in mock_send.call_args.args[0].get("content").get("body")

        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.PAYMENT_PENDING.value,
            mail_details={**mail_details, "paymentDueDate": "December 15, 2026"},
        )
        body = mock_send.call_args.args[0].get("content").get("body")
        assert "Must be paid by December 15, 2026." in body
        assert "Submit your payment for the balance due" in body


def test_passcode_reset_email(app, session, client):
    """Assert that events can be retrieved and decoded from the Queue."""
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        msg_payload = {
            "emailAddresses": "test@test.com",
            "passCode": "1234",
            "businessIdentifier": "CP1234",
            "businessName": "TEST",
            "isStaffInitiated": True,
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.RESET_PASSCODE.value,
            mail_details=msg_payload,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "test@test.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.RESET_PASSCODE.value

        # add an event to queue - staff initiated reset
        msg_payload = {
            "emailAddresses": "test@test.com",
            "passCode": "1234",
            "businessIdentifier": "CP1234",
            "businessName": "TEST",
            "isStaffInitiated": False,
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.RESET_PASSCODE.value,
            mail_details=msg_payload,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "test@test.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.RESET_PASSCODE.value


def test_statement_notification_email(app, session, client):
    """Assert that statement notification events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        msg_payload = {
            "accountId": id,
            "fromDate": "2023-09-15 00:00:00",
            "toDate": "2023-10-15 00:00:00",
            "emailAddresses": "test@test.com",
            "statementFrequency": "MONTHLY",
            "totalAmountOwing": 351.5,
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.STATEMENT_NOTIFICATION.value,
            mail_details=msg_payload,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "test@test.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.STATEMENT_NOTIFICATION.value


def test_payment_reminder_notification_email(app, session, client):
    """Assert that payment reminder notification events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        msg_payload = {
            "accountId": id,
            "dueDate": "2023-09-15 00:00:00",
            "emailAddresses": "test@test.com",
            "statementFrequency": "MONTHLY",
            "statementMonth": "August",
            "statementNumber": 12345,
            "totalAmountOwing": 351.5,
            "shortNameLinksCount": 1,
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.PAYMENT_REMINDER_NOTIFICATION.value,
            mail_details=msg_payload,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "test@test.com"
        assert (
            mock_send.call_args.args[0].get("content").get("subject") == SubjectType.PAYMENT_REMINDER_NOTIFICATION.value
        )


def test_online_banking_removed_email(app, session, client):
    """Assert the email names the product, goes to the admins, and links the product settings page."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    admin_email = user.contacts[0].contact.email

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ONLINE_BANKING_REMOVED.value,
            mail_details={
                "accountId": org.id,
                "accountName": org.name,
                "productCode": "STRR",
            },
        )

        mock_send.assert_called_once()
        email = mock_send.call_args.args[0]
        assert email.get("recipients") == admin_email
        assert email.get("content").get("subject") == SubjectType.ONLINE_BANKING_REMOVED.value
        body = email.get("content").get("body")
        assert str(org.id) in body
        assert "The Short Term Rental Registry is no longer accepting online banking payments." in body
        assert f"/account/{org.id}/settings/product-settings" in body


@pytest.mark.parametrize("mail_details_extra", [{}, {"productCode": "NOT_A_PRODUCT"}])
def test_online_banking_removed_email_skipped_without_known_product(app, session, client, mail_details_extra):
    """Assert nothing is sent when the product code is missing or unknown."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ONLINE_BANKING_REMOVED.value,
            mail_details={"accountId": org.id, "accountName": org.name, **mail_details_extra},
        )

        mock_send.assert_not_called()


def test_online_banking_removed_email_skipped_without_admins(app, session, client):
    """Assert nothing is sent when the org has no admin emails."""
    org = factory_org_model()

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ONLINE_BANKING_REMOVED.value,
            mail_details={"accountId": org.id, "accountName": org.name, "productCode": "STRR"},
        )

        mock_send.assert_not_called()


def test_payment_due_notification_email(app, session, client):
    """Assert that payment due notification events can be retrieved and decoded from the Queue."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        msg_payload = {
            "accountId": id,
            "dueDate": "2023-09-15 00:00:00",
            "emailAddresses": "test@test.com",
            "statementFrequency": "MONTHLY",
            "statementMonth": "August",
            "statementNumber": 12345,
            "totalAmountOwing": 351.5,
            "shortNameLinksCount": 1,
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.PAYMENT_DUE_NOTIFICATION.value,
            mail_details=msg_payload,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "test@test.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.PAYMENT_DUE_NOTIFICATION.value


def test_affiliation_invitation_email(app, session, client):
    """Assert that the affiliation invitation sends the correct email content."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "accountId": org.id,
            "businessName": "Test Business",
            "emailAddresses": "test@example.com",
            "orgName": org.name,
            "businessIdentifier": "BC1234567",
            "expiryText": "12 hours",
            "userFirstName": "John",
            "userLastName": "Doe",
            "contextUrl": "https://localhost.com/affiliationInvitation/acceptToken",
        }

        helper_add_event_to_queue(
            client,
            QueueMessageTypes.AFFILIATION_INVITATION.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        call_args = mock_send.call_args.args[0]
        assert call_args.get("recipients") == "test@example.com"
        assert call_args.get("content").get("subject") == SubjectType.AFFILIATION_INVITATION.value

        email_body = call_args.get("content").get("body")
        assert "John Doe" in email_body
        assert "Test Business" in email_body
        assert "https://localhost.com/affiliationInvitation/acceptToken" in email_body
        assert org.name in email_body


def test_affiliation_invitation_email_request(app, session, client):
    """Assert that the affiliation invitation request sends the correct email content."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)

    identifier = "BC1234567"
    name = "Test Business"
    to_org_id = 123
    message_type = QueueMessageTypes.AFFILIATION_INVITATION_REQUEST.value
    subject = SubjectType[QueueMessageTypes(message_type).name].value.format(business_name=name)

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "businessName": name,
            "businessIdentifier": identifier,
            "toOrgId": to_org_id,
            "fromOrgName": "From Org",
            "toOrgName": "To Org",
            "emailAddresses": "test@example.com",
            "isAuthorized": False,
            "additionalMessage": "Some Additional Text",
        }

        helper_add_event_to_queue(
            client,
            QueueMessageTypes.AFFILIATION_INVITATION_REQUEST.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        call_args = mock_send.call_args.args[0]
        assert call_args.get("recipients") == "test@example.com"
        assert call_args.get("content").get("subject") == subject

        email_body = call_args.get("content").get("body")
        assert "From Org" in email_body
        assert "To Org" in email_body
        assert "Test Business" in email_body
        assert "Some Additional Text" in email_body
        assert f"{identifier}?accountid={to_org_id}" in email_body


UNAFFILIATED_EMAIL_ONLY_TEXT = "BC Registry Services has moved your company from Corporate Online"
UNAFFILIATED_REMINDER_ONLY_TEXT = "Our records show that you have not yet completed these steps."


def _send_unaffiliated_email_invitation(client, mail_details):
    """Publish an unaffiliated email invitation event and return the sent email dict."""
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.AFFILIATION_INVITATION_UNAFFILIATED_EMAIL.value,
            mail_details=mail_details,
        )
        mock_send.assert_called()
        return mock_send.call_args.args[0]


@pytest.mark.parametrize(
    "mail_details,expected_subject",
    [
        (
            {
                "businessName": "Test Corp.",
                "emailAddresses": "test@test.com",
                "businessIdentifier": "CP1234567",
                "token": "ABC123",
                "contextUrl": "https://localhost.com?preset=bcscUser&token=ABC123",
                "expiryDate": f"{datetime(2026, 4, 16, 12, 0, 0)}",
                "isReminder": False,
            },
            SubjectType.AFFILIATION_INVITATION_UNAFFILIATED_EMAIL.value,
        ),
        (
            {
                "businessName": "Test Corp.",
                "emailAddresses": "test@test.com",
                "businessIdentifier": "CP1234567",
                "token": "ABC123",
                "contextUrl": "https://localhost.com?preset=bcscUser&token=ABC123",
                "expiryDate": f"{datetime(2026, 4, 16, 12, 0, 0)}",
            },
            SubjectType.AFFILIATION_INVITATION_UNAFFILIATED_EMAIL.value,
        ),
        (
            {
                "businessName": "Test Corp.",
                "emailAddresses": "test@test.com",
                "businessIdentifier": "CP1234567",
                "token": "ABC123",
                "contextUrl": "https://localhost.com?preset=bcscUser&token=ABC123",
                "expiryDate": f"{datetime(2026, 4, 16, 12, 0, 0)}",
                "isReminder": True,
            },
            SubjectType.AFFILIATION_INVITATION_UNAFFILIATED_REMINDER_EMAIL.value,
        ),
    ],
)
def test_unaffiliated_email_invitation(app, session, client, mail_details, expected_subject):
    """Assert that unaffiliated email invitation uses context_url, expiry_date, and isReminder from message data."""
    email = _send_unaffiliated_email_invitation(client, mail_details)

    assert email.get("recipients") == "test@test.com"
    assert email.get("content").get("subject") == expected_subject
    email_body = email.get("content").get("body")
    assert email_body is not None
    assert "Test Corp." in email_body
    assert "CP1234567" in email_body
    assert "https://localhost.com?preset=bcscUser&amp;token=ABC123" in email_body
    assert "April 16, 2026" in email_body


def test_unaffiliated_email_invitation_uses_standard_template(app, session, client):
    """Assert that a non-reminder invitation renders the standard (non-reminder) template."""
    mail_details = {
        "businessName": "Test Corp.",
        "emailAddresses": "test@test.com",
        "businessIdentifier": "CP1234567",
        "contextUrl": "https://localhost.com?preset=bcscUser&token=ABC123",
        "expiryDate": f"{datetime(2026, 4, 16, 12, 0, 0)}",
        "isReminder": False,
    }
    email = _send_unaffiliated_email_invitation(client, mail_details)

    email_body = email.get("content").get("body")
    assert "# Managing your company and access to the BC Business Registry" in email_body
    assert UNAFFILIATED_EMAIL_ONLY_TEXT in email_body
    assert UNAFFILIATED_REMINDER_ONLY_TEXT not in email_body
    assert "Action Required:" not in email_body


def test_unaffiliated_email_invitation_uses_reminder_template(app, session, client):
    """Assert that a reminder invitation renders the reminder template."""
    mail_details = {
        "businessName": "Test Corp.",
        "emailAddresses": "test@test.com",
        "businessIdentifier": "CP1234567",
        "contextUrl": "https://localhost.com?preset=bcscUser&token=ABC123",
        "expiryDate": f"{datetime(2026, 4, 16, 12, 0, 0)}",
        "isReminder": True,
    }
    email = _send_unaffiliated_email_invitation(client, mail_details)

    email_body = email.get("content").get("body")
    assert UNAFFILIATED_REMINDER_ONLY_TEXT in email_body
    assert UNAFFILIATED_EMAIL_ONLY_TEXT not in email_body
    assert "Corporation Name: **Test Corp.**" in email_body
    # Reminder-only support details.
    assert "**Need Help?**" in email_body


@pytest.mark.parametrize(
    "business_count, bucket_text, support_email",
    [
        (3, "**What you need to do:**", "bcrossupport@gov.bc.ca"),
        (10, "**Your BC Registries account administrator must:**", "bcolhelp@gov.bc.ca"),
    ],
)
def test_unaffiliated_email_invitation_uses_bucket_template(
    app, session, client, business_count, bucket_text, support_email
):
    """Assert a batch invitation uses the small business template for 2-9 businesses and law firm for 10+."""
    mail_details = {
        "emailAddresses": "test@test.com",
        "businessCount": business_count,
        "token": "ABC123",
        "contextUrl": "https://localhost.com?preset=bcscUser&token=ABC123",
        "expiryDate": f"{datetime(2026, 4, 16, 12, 0, 0)}",
        "isReminder": False,
    }
    email = _send_unaffiliated_email_invitation(client, mail_details)

    assert email.get("recipients") == "test@test.com"
    email_body = email.get("content").get("body")
    assert "# Action Required: Access Your Companies in the BC Business Registry" in email_body
    assert f"**{business_count}** companies associated with **test@test.com**" in email_body
    assert "Action required by: **April 16, 2026**" in email_body
    assert "https://localhost.com?preset=bcscUser&amp;token=ABC123" in email_body
    assert bucket_text in email_body
    assert support_email in email_body
    assert UNAFFILIATED_EMAIL_ONLY_TEXT not in email_body


def test_affiliation_confirmation_email(app, session, client):
    """Assert that unaffiliated email invitation uses context_url and completion_date from message data."""
    context_url = "https://localhost.com/login"
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "businessName": "Test Corp.",
            "emailAddresses": "test@test.com",
            "businessIdentifier": "CP1234567",
            "token": "ABC123",
            "contextUrl": context_url,
            "completionDate": f"{datetime(2026, 4, 16, 12, 0, 0)}",
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.AFFILIATION_CONFIRMATION_EMAIL.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "test@test.com"
        assert (
            mock_send.call_args.args[0].get("content").get("subject")
            == SubjectType.AFFILIATION_CONFIRMATION_EMAIL.value
        )
        email_body = mock_send.call_args.args[0].get("content").get("body")
        assert email_body is not None
        assert "https://localhost.com/login" in email_body
        assert "April 16, 2026" in email_body


@pytest.mark.parametrize(
    "business_count, bucket_text",
    [
        (3, "Associated Office Email Address: **office@test.com**"),
        (12, "Managing Company Name: **Test Law Firm**"),
    ],
)
def test_affiliation_confirmation_email_uses_bucket_template(app, session, client, business_count, bucket_text):
    """Assert a batch accept confirmation uses the small business template for 2-9 businesses and law firm for 10+."""
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "emailAddresses": "test@test.com",
            "businessCount": business_count,
            "officeEmail": "office@test.com",
            "accountNumber": 1234,
            "accountName": "Test Law Firm",
            "contextUrl": "https://localhost.com/login",
            "completionDate": f"{datetime(2026, 4, 16, 12, 0, 0)}",
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.AFFILIATION_CONFIRMATION_EMAIL.value,
            mail_details=mail_details,
        )

        email_body = mock_send.call_args.args[0].get("content").get("body")
        assert f"Managed Businesses: **{business_count}**" in email_body
        assert "BC Registry Account Number: **1234**" in email_body
        assert "Completion Date: **April 16, 2026**" in email_body
        assert bucket_text in email_body


def test_account_link_created_email(app, session, client):
    """Assert that the account link created event sends the correct email content."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "accountId": id,
            "serviceProviderName": "Test Provider",
            "linkDate": "2026-04-16",
            "expiryDate": "2027-04-16",
            "linkedByName": "Jane Doe",
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ACCOUNT_LINK_CREATED.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.ACCOUNT_LINK_CREATED.value
        assert mock_send.call_args.args[0].get("attachments") is None
        email_body = mock_send.call_args.args[0].get("content").get("body")
        assert email_body is not None
        assert "Test Provider" in email_body
        assert "**Date Added:** 2026-04-16 by **Jane Doe**" in email_body
        assert "will expire on 2027-04-16." in email_body
        assert f"/account/{org.id}/settings/vendor-connections" in email_body


def test_account_link_removed_email(app, session, client):
    """Assert that the account link removed event sends the correct email content."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "accountId": id,
            "serviceProviderName": "Test Provider",
            "linkRemovalDate": "2026-04-16",
            "removedByName": "John Smith",
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ACCOUNT_LINK_REMOVED.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.ACCOUNT_LINK_REMOVED.value
        assert mock_send.call_args.args[0].get("attachments") is None
        email_body = mock_send.call_args.args[0].get("content").get("body")
        assert email_body is not None
        assert "Test Provider" in email_body
        assert "**Date Removed:** 2026-04-16 by **John Smith**" in email_body
        assert f"/account/{org.id}/settings/vendor-connections" in email_body


def test_account_link_expiry_reminder_email(app, session, client):
    """Assert that the account link expiry event sends a reminder email when isReminder is True."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "accountId": id,
            "serviceProviderName": "Test Provider",
            "linkDate": "2025-04-16",
            "expiryDate": "2026-05-16",
            "isReminder": True,
            "daysUntilExpiry": 7,
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ACCOUNT_LINK_EXPIRY.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert (
            mock_send.call_args.args[0].get("content").get("subject") == SubjectType.ACCOUNT_LINK_EXPIRY_REMINDER.value
        )
        email_body = mock_send.call_args.args[0].get("content").get("body")
        assert email_body is not None
        assert "Test Provider" in email_body
        assert "will expire in 7 days" in email_body
        assert "is expired" not in email_body
        assert "please log in to extend this connection" in email_body
        assert "If you did not authorize this action" in email_body
        assert SubjectType.ACCOUNT_LINK_EXPIRED.value not in email_body
        assert "**Date Added:** 2025-04-16" in email_body
        assert "**Expiration Date:** 2026-05-16" in email_body


def test_account_link_expiry_expired_email(app, session, client):
    """Assert that the account link expiry event sends an expired email when isReminder is False."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "accountId": id,
            "serviceProviderName": "Test Provider",
            "linkDate": "2025-04-16",
            "expiryDate": "2026-04-16",
            "isReminder": False,
            "linkedByName": "Jane Doe",
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ACCOUNT_LINK_EXPIRY.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("recipients") == "foo@bar.com"
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.ACCOUNT_LINK_EXPIRED.value
        email_body = mock_send.call_args.args[0].get("content").get("body")
        assert email_body is not None
        assert "Test Provider" in email_body
        assert "is expired" in email_body
        assert "will expire" not in email_body
        assert SubjectType.ACCOUNT_LINK_EXPIRY_REMINDER.value not in email_body
        assert "**Date Added:** 2025-04-16 by **Jane Doe**" in email_body
        assert "**Expiration Date:** 2026-04-16" in email_body
        assert "please log in to extend this connection" not in email_body
        assert "If you did not authorize this action" not in email_body


def test_account_link_expiry_email_default_is_reminder_false(app, session, client):
    """Assert that isReminder defaults to False when omitted from the message."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)
    id = org.id

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        mail_details = {
            "accountId": id,
            "serviceProviderName": "Test Provider",
        }
        helper_add_event_to_queue(
            client,
            message_type=QueueMessageTypes.ACCOUNT_LINK_EXPIRY.value,
            mail_details=mail_details,
        )

        mock_send.assert_called()
        assert mock_send.call_args.args[0].get("content").get("subject") == SubjectType.ACCOUNT_LINK_EXPIRED.value


def test_get_admin_emails_null_firstname(app, session):
    """Assert that a user with a null firstname does not raise TypeError."""
    factory_user_model_for_email_test(
        username="bcsc/nullfirst",
        firstname=None,
        lastname="Smith",
        with_contact=True,
    )

    emails, name = _get_admin_emails("bcsc/nullfirst")
    assert emails == "foo@bar.com"
    assert name == "Smith"


def test_get_admin_emails_no_email_raises(app, session):
    """Assert that a user with no contact and no user email raises ValueError."""
    factory_user_model_for_email_test(
        username="bcsc/noemail",
        firstname="John",
        lastname="Smith",
    )

    with pytest.raises(ValueError, match="No email address found for user bcsc/noemail"):
        _get_admin_emails("bcsc/noemail")


def test_get_admin_emails_falls_back_to_user_email_when_contact_email_blank(app, session):
    """Assert that blank contact email falls back to users.email."""
    factory_user_model_for_email_test(
        username="bcsc/fallback",
        firstname="John",
        lastname="Smith",
        user_email="john.smith@example.com",
        with_contact=True,
        contact_email="",
    )

    emails, name = _get_admin_emails("bcsc/fallback")
    assert emails == "john.smith@example.com"
    assert name == "John Smith"


def test_get_admin_emails_user_not_found_raises(app, session):
    """Assert that a missing username raises ValueError."""
    with pytest.raises(ValueError, match="Admin user not found for username"):
        _get_admin_emails("bcsc/doesnotexist")


RECEIPT_MESSAGE = {
    "invoiceId": 42,
    "amount": "30.00",
    "invoiceNumber": "REG0123456",
    "paymentMethod": "CC",
    "transactionDetail": "Annual Report",
    "transactionDate": "September 23, 2026",
    "templateVars": {"invoiceNumber": "REG0123456", "invoice": {"id": 42}},
}


def _pdf_response():
    response = types.SimpleNamespace()
    response.status_code = 200
    response.content = b"%PDF-fake"
    return response


def test_payment_receipt_goes_to_account_members_with_the_pdf(app, session, client):
    """An account payment reaches its admins and carries the receipt report-api rendered."""
    user = factory_user_model_with_contact()
    org = factory_org_model()
    factory_membership_model(user.id, org.id)

    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        with patch.object(RestService, "post", return_value=_pdf_response()) as mock_report:
            helper_add_event_to_queue(
                client,
                message_type=QueueMessageTypes.PAYMENT_RECEIPT.value,
                mail_details={**RECEIPT_MESSAGE, "accountId": org.id},
            )

    assert mock_report.call_args.kwargs["data"]["templateVars"] == RECEIPT_MESSAGE["templateVars"]
    email = mock_send.call_args.args[0]
    assert email["recipients"] == "foo@bar.com"
    assert email["content"]["subject"] == "Payment received for invoice 42"
    assert f"Account number: {org.id}" in email["content"]["body"]
    assert f"/account/{org.id}/settings/transactions" in email["content"]["body"]
    assert email["content"]["attachments"] == [
        {
            "fileName": "bcregistry-receipt-42.pdf",
            "fileBytes": base64.b64encode(b"%PDF-fake").decode("utf-8"),
            "attachOrder": "1",
        }
    ]


def test_payment_receipt_goes_to_the_guest_email(app, session, client):
    """A guest has no account, so the partner-supplied address gets it without account rows."""
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        with patch.object(RestService, "post", return_value=_pdf_response()):
            helper_add_event_to_queue(
                client,
                message_type=QueueMessageTypes.PAYMENT_RECEIPT.value,
                mail_details={**RECEIPT_MESSAGE, "emailAddresses": "payer@example.com"},
            )

    email = mock_send.call_args.args[0]
    assert email["recipients"] == "payer@example.com"
    assert "Account number" not in email["content"]["body"]


def test_payment_receipt_skipped_when_nobody_to_tell(app, session, client):
    """No account and no guest address — nothing is sent."""
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        helper_add_event_to_queue(
            client, message_type=QueueMessageTypes.PAYMENT_RECEIPT.value, mail_details=RECEIPT_MESSAGE
        )

    mock_send.assert_not_called()


def test_payment_receipt_still_sends_when_report_api_fails(app, session, client):
    """report-api failing must not cost the payer their confirmation email."""
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        with patch.object(RestService, "post", side_effect=Exception("report-api down")):
            helper_add_event_to_queue(
                client,
                message_type=QueueMessageTypes.PAYMENT_RECEIPT.value,
                mail_details={**RECEIPT_MESSAGE, "emailAddresses": "payer@example.com"},
            )

    assert mock_send.call_args.args[0]["content"]["attachments"] == []


def test_payment_receipt_without_template_vars_skips_the_pdf(app, session, client):
    """pay-api couldn't describe the receipt, so report-api isn't called and the email still goes."""
    with patch.object(notification_service, "send_email", return_value=None) as mock_send:
        with patch.object(RestService, "post") as mock_report:
            helper_add_event_to_queue(
                client,
                message_type=QueueMessageTypes.PAYMENT_RECEIPT.value,
                mail_details={**RECEIPT_MESSAGE, "templateVars": None, "emailAddresses": "payer@example.com"},
            )

    mock_report.assert_not_called()
    assert mock_send.call_args.args[0]["content"]["attachments"] == []


def test_get_product_settings_url(app):
    """Assert the products and payment settings url points at the org's product-settings page."""
    with app.app_context(), patch.dict(app.config, {"WEB_APP_URL": "https://test.bcregistry.gov.bc.ca"}):
        assert (
            get_product_settings_url("123") == "https://test.bcregistry.gov.bc.ca/account/123/settings/product-settings"
        )
