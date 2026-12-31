# Copyright © 2023 Province of British Columbia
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

"""Tests to verify the invitations API end-point.

Test-Suite to ensure that the /affiliationsInvitations endpoint is working as expected.
"""

import json
from datetime import datetime, timedelta
from http import HTTPStatus
from unittest.mock import patch

import pytest
from freezegun import freeze_time

from auth_api.exceptions.errors import Error
from auth_api.models import Affiliation as AffiliationModel
from auth_api.models import AffiliationInvitation as AffiliationInvitationModel
from auth_api.schemas import utils as schema_utils
from auth_api.services import AffiliationInvitation as AffiliationInvitationService
from auth_api.services import Entity as EntityService
from auth_api.services.keycloak import KeycloakService
from auth_api.utils.enums import AffiliationInvitationType, InvitationStatus, QueueMessageType
from auth_api.utils.util import mask_email
from tests.utilities.factory_scenarios import TestContactInfo, TestEntityInfo, TestJwtClaims, TestOrgInfo
from tests.utilities.factory_utils import factory_affiliation_invitation, factory_auth_header

KEYCLOAK_SERVICE = KeycloakService()


@pytest.mark.parametrize(
    "from_org_info, to_org_info, entity_info, role, claims",
    [
        (
            TestOrgInfo.affiliation_from_org,
            TestOrgInfo.affiliation_to_org,
            TestEntityInfo.entity_lear_mock,
            "ADMIN",
            TestJwtClaims.public_user_role,
        ),
        (
            TestOrgInfo.affiliation_from_org,
            TestOrgInfo.affiliation_to_org,
            TestEntityInfo.entity_lear_mock,
            "USER",
            TestJwtClaims.public_user_role,
        ),
        (
            TestOrgInfo.affiliation_from_org,
            TestOrgInfo.affiliation_to_org,
            TestEntityInfo.entity_lear_mock,
            "COORDINATOR",
            TestJwtClaims.public_user_role,
        ),
        (
            TestOrgInfo.affiliation_from_org,
            TestOrgInfo.affiliation_to_org,
            TestEntityInfo.entity_lear_mock,
            "ADMIN",
            TestJwtClaims.public_bceid_user,
        ),
        (
            TestOrgInfo.affiliation_from_org,
            TestOrgInfo.affiliation_to_org,
            TestEntityInfo.entity_lear_mock,
            "USER",
            TestJwtClaims.public_bceid_user,
        ),
        (
            TestOrgInfo.affiliation_from_org,
            TestOrgInfo.affiliation_to_org,
            TestEntityInfo.entity_lear_mock,
            "COORDINATOR",
            TestJwtClaims.public_bceid_user,
        ),
    ],
)
def test_add_affiliation_invitation(
    client, jwt, session, keycloak_mock, business_mock, from_org_info, to_org_info, entity_info, role, claims
):  # pylint:disable=unused-argument
    """Assert that an affiliation invitation can be POSTed."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock, from_org_info, to_org_info, entity_info, claims
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )
    dictionary = json.loads(rv_invitation.data)

    assert rv_invitation.status_code == HTTPStatus.CREATED
    assert dictionary.get("token") is None
    result_json = rv_invitation.json

    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    assert result_json["fromOrg"]
    assert result_json["fromOrg"]["id"] == from_org_id
    assert result_json["toOrg"]
    assert result_json["toOrg"]["id"] == to_org_id
    assert result_json["businessIdentifier"] == business_identifier
    assert result_json["status"] == "PENDING"

    # Defaults to EMAIL affiliation invitation type
    assert result_json["type"] == "EMAIL"

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], result_json["recipientEmail"])


@pytest.mark.parametrize(
    "from_org_info, entity_info, role, claims",
    [
        (TestOrgInfo.affiliation_from_org, TestEntityInfo.entity_lear_mock, "ADMIN", TestJwtClaims.public_user_role),
        (TestOrgInfo.affiliation_from_org, TestEntityInfo.entity_lear_mock, "USER", TestJwtClaims.public_user_role),
        (
            TestOrgInfo.affiliation_from_org,
            TestEntityInfo.entity_lear_mock,
            "COORDINATOR",
            TestJwtClaims.public_user_role,
        ),
        (TestOrgInfo.affiliation_from_org, TestEntityInfo.entity_lear_mock, "ADMIN", TestJwtClaims.public_bceid_user),
        (TestOrgInfo.affiliation_from_org, TestEntityInfo.entity_lear_mock, "USER", TestJwtClaims.public_bceid_user),
        (
            TestOrgInfo.affiliation_from_org,
            TestEntityInfo.entity_lear_mock,
            "COORDINATOR",
            TestJwtClaims.public_bceid_user,
        ),
    ],
)
def test_add_affiliation_invitation_exclude_to_org(
    client, jwt, session, keycloak_mock, business_mock, from_org_info, entity_info, role, claims
):  # pylint:disable=unused-argument
    """Assert that an affiliation invitation can be POSTed without a to_org."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client=client,
        jwt=jwt,
        session=session,
        keycloak_mock=keycloak_mock,
        from_org_info=from_org_info,
        entity_info=entity_info,
        claims=claims,
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=None, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    dictionary = json.loads(rv_invitation.data)

    assert rv_invitation.status_code == HTTPStatus.CREATED
    assert dictionary.get("token") is None
    result_json = rv_invitation.json

    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    assert result_json["fromOrg"]
    assert result_json["fromOrg"]["id"] == from_org_id
    assert not result_json.get("toOrg")
    assert result_json["businessIdentifier"] == business_identifier
    assert result_json["status"] == "PENDING"

    # Defaults to EMAIL affiliation invitation type
    assert result_json["type"] == "EMAIL"

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], result_json["recipientEmail"])


def test_affiliation_invitation_already_exists(client, jwt, session, keycloak_mock, business_mock):
    """Assert that POSTing an already existing affiliation invitation returns a 400."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    assert rv_invitation.status_code == HTTPStatus.BAD_REQUEST
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["message"] == "The data you want to insert already exists."


def test_affiliation_invitation_business_not_found(client, jwt, session, keycloak_mock, business_exception_mock):
    """Assert that POSTing with a business identifier not found in LEAR raises the appropriate exception."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    assert rv_invitation.status_code == HTTPStatus.BAD_REQUEST
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["message"] == "The business specified for the affiliation invitation could not be found."
    assert dictionary["code"] == "AFFILIATION_INVITATION_BUSINESS_NOT_FOUND"


def test_affiliation_invitation_already_exists_exclude_to_org(client, jwt, session, keycloak_mock, business_mock):
    """Assert that POSTing an already existing affiliation invitation returns a 400."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=None, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=None, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    assert rv_invitation.status_code == HTTPStatus.BAD_REQUEST
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["message"] == "The data you want to insert already exists."


def test_affiliation_invitation_missing_contact(client, jwt, session, keycloak_mock, business_mock):
    """Assert that creating an invitation with a missing contact email returns a 400."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client=client, jwt=jwt, session=session, keycloak_mock=keycloak_mock, create_contact=False
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=None, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    assert rv_invitation.status_code == HTTPStatus.BAD_REQUEST
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["message"] == "Business contact email not valid."


def test_delete_affiliation_invitation(client, jwt, session, keycloak_mock, business_mock):
    """Assert that an affiliation invitation can be deleted."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    rv_invitation = client.delete(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        headers=headers,
        content_type="application/json",
    )
    assert rv_invitation.status_code == HTTPStatus.OK

    rv_invitation = client.get(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        headers=factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role),
        content_type="application/json",
    )
    assert rv_invitation.status_code == HTTPStatus.NOT_FOUND
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["message"] == "The requested affiliation invitation could not be found."


def test_delete_accepted_affiliation_inv(client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock):
    """Assert that an accepted affiliation invitation can be deleted."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    affiliation_invitation_token = AffiliationInvitationService.generate_confirmation_token(
        affiliation_invitation_id, from_org_id, to_org_id, business_identifier
    )

    assert affiliation_invitation_token is not None

    # Accept invitation
    rv_invitation = client.put(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}/token/{affiliation_invitation_token}",
        headers=headers,
        content_type="application/json",
    )

    dictionary = json.loads(rv_invitation.data)

    assert rv_invitation.status_code == HTTPStatus.OK
    assert dictionary["status"] == InvitationStatus.ACCEPTED.value

    # Delete the accepted invitation
    rv_invitation = client.delete(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        headers=headers,
        content_type="application/json",
    )
    assert rv_invitation.status_code == HTTPStatus.OK

    rv_invitation = client.get(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        headers=factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role),
        content_type="application/json",
    )
    assert rv_invitation.status_code == HTTPStatus.NOT_FOUND
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["message"] == "The requested affiliation invitation could not be found."


def test_add_affiliation_invitation_invalid(client, jwt, session, business_mock):
    """Assert that POSTing an invalid affiliation invitation returns a 400."""
    headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.public_user_role)
    rv = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(factory_affiliation_invitation(from_org_id=None, to_org_id=None, business_identifier=None)),
        headers=headers,
        content_type="application/json",
    )
    assert rv.status_code == HTTPStatus.BAD_REQUEST


def test_get_affiliation_invitation_by_id(client, jwt, session, keycloak_mock, business_mock):
    """Assert that an invitation can be retrieved."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    rv = client.get(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        headers=factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role),
        content_type="application/json",
    )

    result_json = rv.json
    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    assert rv.status_code == HTTPStatus.OK
    assert result_json["id"] == affiliation_invitation_id

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], result_json["recipientEmail"])


def test_update_affiliation_invitation(client, jwt, session, keycloak_mock, business_mock):
    """Assert that an affiliation invitation can be updated."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    updated_affiliation_invitation = {}

    rv_invitation = client.patch(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        data=json.dumps(updated_affiliation_invitation),
        headers=headers,
        content_type="application/json",
    )

    result_json = rv_invitation.json

    assert rv_invitation.status_code == HTTPStatus.OK
    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["status"] == "PENDING"

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], result_json["recipientEmail"])


def test_update_affiliation_invitation_exclude_to_org(client, jwt, session, keycloak_mock, business_mock):
    """Assert that an affiliation invitation can be updated."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=None, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    updated_affiliation_invitation = {}

    rv_invitation = client.patch(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        data=json.dumps(updated_affiliation_invitation),
        headers=headers,
        content_type="application/json",
    )

    result_json = rv_invitation.json

    assert rv_invitation.status_code == HTTPStatus.OK
    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["status"] == "PENDING"

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], result_json["recipientEmail"])


def test_expire_affiliation_invitation(client, jwt, session, keycloak_mock, business_mock):
    """Assert that an affiliation invitation can be expired."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    updated_affiliation_invitation = {"status": "EXPIRED"}

    rv_invitation = client.patch(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        data=json.dumps(updated_affiliation_invitation),
        headers=headers,
        content_type="application/json",
    )

    result_json = rv_invitation.json

    assert rv_invitation.status_code == HTTPStatus.OK
    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["status"] == "EXPIRED"

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], result_json["recipientEmail"])


def test_expire_affiliation_invitation_exclude_to_org(client, jwt, session, keycloak_mock, business_mock):
    """Assert that an affiliation invitation can be expired."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=None, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    updated_affiliation_invitation = {"status": "EXPIRED"}

    rv_invitation = client.patch(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        data=json.dumps(updated_affiliation_invitation),
        headers=headers,
        content_type="application/json",
    )

    result_json = rv_invitation.json

    assert rv_invitation.status_code == HTTPStatus.OK
    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["status"] == "EXPIRED"

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], result_json["recipientEmail"])


def test_accept_affiliation_invitation(client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock):
    """Assert that an affiliation invitation can be accepted."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    affiliation_invitation_token = AffiliationInvitationService.generate_confirmation_token(
        affiliation_invitation_id, from_org_id, to_org_id, business_identifier
    )

    assert affiliation_invitation_token is not None

    rv_invitation = client.put(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}/token/{affiliation_invitation_token}",
        headers=headers,
        content_type="application/json",
    )

    dictionary = json.loads(rv_invitation.data)

    assert rv_invitation.status_code == HTTPStatus.OK
    assert dictionary["status"] == "ACCEPTED"

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], dictionary["recipientEmail"])

    # Assert from org affiliation is created
    rv_affiliations = client.get(f"/api/v1/orgs/{from_org_id}/affiliations", headers=headers)
    assert rv_affiliations.status_code == HTTPStatus.OK

    assert schema_utils.validate(rv_affiliations.json, "affiliations_response")[0]
    affiliations = json.loads(rv_affiliations.data)
    assert affiliations is not None
    assert len(affiliations["entities"]) == 1
    assert affiliations["entities"][0]["businessIdentifier"] == business_identifier

    # Assert to org affiliation is empty
    rv_affiliations = client.get(f"/api/v1/orgs/{to_org_id}/affiliations", headers=headers)
    assert rv_affiliations.status_code == HTTPStatus.OK

    assert schema_utils.validate(rv_affiliations.json, "affiliations_response")[0]
    affiliations = json.loads(rv_affiliations.data)
    assert affiliations is not None
    assert len(affiliations["entities"]) == 0


def test_get_affiliation_invitations(client, jwt, session, keycloak_mock, business_mock):
    """Assert that affiliation invitations can be retrieved."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.staff_admin_role)
    rv_invitations = client.get(
        f"/api/v1/affiliationInvitations?fromOrgId={from_org_id}",
        headers=headers,
        content_type="application/json",
    )

    result_json = rv_invitations.json

    assert rv_invitations.status_code == HTTPStatus.OK
    assert result_json["affiliationInvitations"]
    assert len(result_json["affiliationInvitations"]) == 1

    # Assert email is masked
    assert_masked_email(TestContactInfo.contact1["email"], result_json["affiliationInvitations"][0]["recipientEmail"])


def test_get_affiliation_invitations_deleted(client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock):
    """Assert that affiliation invitations that are soft deleted are not returned."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    affiliation_invitation_token = AffiliationInvitationService.generate_confirmation_token(
        affiliation_invitation_id, from_org_id, to_org_id, business_identifier
    )

    assert affiliation_invitation_token is not None

    # Accept invitation
    rv_invitation = client.put(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}/token/{affiliation_invitation_token}",
        headers=headers,
        content_type="application/json",
    )

    dictionary = json.loads(rv_invitation.data)

    assert rv_invitation.status_code == HTTPStatus.OK
    assert dictionary["status"] == InvitationStatus.ACCEPTED.value

    # Delete invitation - soft delete
    client.delete(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        headers=headers,
        content_type="application/json",
    )
    assert rv_invitation.status_code == HTTPStatus.OK

    # Confirm soft deleted invitation does not return on search with fromOrgId
    rv_invitations = client.get(
        f"/api/v1/affiliationInvitations?fromOrgId={from_org_id}",
        headers=headers,
        content_type="application/json",
    )

    result_json = rv_invitations.json

    assert rv_invitations.status_code == HTTPStatus.OK
    assert len(result_json["affiliationInvitations"]) == 0

    # Confirm soft deleted invitation does not return on search with orgId
    rv_invitations = client.get(
        f"/api/v1/affiliationInvitations?orgId={from_org_id}", headers=headers, content_type="application/json"
    )

    result_json = rv_invitations.json

    assert rv_invitations.status_code == HTTPStatus.OK
    assert len(result_json["affiliationInvitations"]) == 0


def setup_affiliation_invitation_data(
    client,
    jwt,
    session,
    keycloak_mock,
    from_org_info=TestOrgInfo.affiliation_from_org,
    to_org_info=TestOrgInfo.affiliation_to_org,
    entity_info=TestEntityInfo.entity_lear_mock,
    claims=TestJwtClaims.public_user_role,
    create_contact=True,
):  # pylint:disable=unused-argument
    """Set up seed data for an affiliation invitation."""
    headers = factory_auth_header(jwt=jwt, claims=claims)
    client.post("/api/v1/users", headers=headers, content_type="application/json")
    rv_from_org = client.post(
        "/api/v1/orgs", data=json.dumps(from_org_info), headers=headers, content_type="application/json"
    )
    # if you run into this, it's likely it's to a pay-api call. Make sure your secrets are correct.
    assert rv_from_org.status_code != HTTPStatus.INTERNAL_SERVER_ERROR

    rv_to_org = client.post(
        "/api/v1/orgs", data=json.dumps(to_org_info), headers=headers, content_type="application/json"
    )

    headers_entity = factory_auth_header(jwt=jwt, claims=TestJwtClaims.passcode)

    rv_entity = client.post(
        "/api/v1/entities", data=json.dumps(entity_info), headers=headers_entity, content_type="application/json"
    )

    if create_contact:
        client.post(
            "/api/v1/entities/{}/contacts".format(entity_info["businessIdentifier"]),
            headers=headers_entity,
            data=json.dumps(TestContactInfo.contact1),
            content_type="application/json",
        )
    dictionary_from_org = json.loads(rv_from_org.data)
    dictionary_to_org = json.loads(rv_to_org.data)
    dictionary_entity = json.loads(rv_entity.data)

    from_org_id = dictionary_from_org["id"]
    to_org_id = dictionary_to_org["id"]
    business_identifier = dictionary_entity["businessIdentifier"]

    return headers, from_org_id, to_org_id, business_identifier


def _get_entity_json_for_post(counter):
    return {
        "businessIdentifier": f"CP000{counter}",
        "businessNumber": f"791861078BC{counter}",
        "name": f"Testing entity {counter}",
        "passCode": "222222222",
        "corpTypeCode": "CP",
    }


def setup_additional_affiliation_invitation_data(
    client, jwt, session, keycloak_mock, claims=TestJwtClaims.public_user_role, new_org_count=5, new_entity_count=1
):  # pylint:disable=unused-argument
    """Set up additional data for testing affiliation invitations."""
    headers = factory_auth_header(jwt=jwt, claims=claims)
    headers_entity = factory_auth_header(jwt=jwt, claims=TestJwtClaims.passcode)

    new_org_ids = []
    new_entity_business_identifiers = []

    for i in range(new_org_count):
        new_org_json = client.post(
            "/api/v1/orgs",
            data=json.dumps({"name": f"Test Affiliation Invitation Org {i}"}),
            headers=headers,
            content_type="application/json",
        )
        new_org: dict = json.loads(new_org_json.data)
        new_org_ids.append(new_org.get("id"))

    for i in range(new_entity_count):
        new_entity_info = _get_entity_json_for_post(i)
        client.post(
            "/api/v1/entities",
            data=json.dumps(new_entity_info),
            headers=headers_entity,
            content_type="application/json",
        )

        new_entity_business_identifiers.append(new_entity_info["businessIdentifier"])

    return new_org_ids, new_entity_business_identifiers


def test_authorize_affiliation_invitation(client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock):
    """Assert that an affiliation invitation (type REQUEST) can be authorized."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    rv_invitation = client.patch(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}/authorization/accept",
        headers=headers,
        content_type="application/json",
    )

    result_json = rv_invitation.json

    assert rv_invitation.status_code == HTTPStatus.OK
    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["status"] == "ACCEPTED"


def test_reject_authorize_affiliation_invitation(client, jwt, session, keycloak_mock, business_mock):
    """Assert that an affiliation invitation (type REQUEST) can be refused to be authorized."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )
    # create affiliation invitation in test
    sample_invite = factory_affiliation_invitation(
        from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(sample_invite),
        headers=headers,
        content_type="application/json",
    )

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    rv_invitation = client.patch(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}/authorization/refuse",
        headers=headers,
        content_type="application/json",
    )

    result_json = rv_invitation.json

    assert rv_invitation.status_code == HTTPStatus.OK
    assert schema_utils.validate(result_json, "affiliation_invitation_response")[0]
    dictionary = json.loads(rv_invitation.data)
    assert dictionary["status"] == "FAILED"


def test_accept_rejected_then_deleted_affiliation_invitation_returns_bad_request(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock
):
    """Assert that accepting an invitation that was rejected then deleted returns 400, not 404."""
    headers, from_org_id, to_org_id, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    rv_invitation = client.post(
        "/api/v1/affiliationInvitations",
        data=json.dumps(
            factory_affiliation_invitation(
                from_org_id=from_org_id, to_org_id=to_org_id, business_identifier=business_identifier
            )
        ),
        headers=headers,
        content_type="application/json",
    )
    assert rv_invitation.status_code == HTTPStatus.CREATED

    invitation_dictionary = json.loads(rv_invitation.data)
    affiliation_invitation_id = invitation_dictionary["id"]

    # Reject the invitation (sets status to FAILED)
    rv_refuse = client.patch(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}/authorization/refuse",
        headers=headers,
        content_type="application/json",
    )
    assert rv_refuse.status_code == HTTPStatus.OK
    assert json.loads(rv_refuse.data)["status"] == "FAILED"

    rv_delete = client.delete(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}",
        headers=headers,
        content_type="application/json",
    )
    assert rv_delete.status_code == HTTPStatus.OK

    # Try to accept the deleted invitation — should return 400, not 404
    rv_accept = client.patch(
        f"/api/v1/affiliationInvitations/{affiliation_invitation_id}/authorization/accept",
        headers=headers,
        content_type="application/json",
    )
    assert rv_accept.status_code == HTTPStatus.BAD_REQUEST


def _create_affiliations_for_test(
    client, headers, org_id1, org_id2, org_id3, org_id4, business_identifier1, business_identifier2
):
    sample_invites = [
        factory_affiliation_invitation(
            from_org_id=org_id1, to_org_id=org_id2, business_identifier=business_identifier1, invitation_type="REQUEST"
        ),
        factory_affiliation_invitation(
            from_org_id=org_id2, to_org_id=org_id3, business_identifier=business_identifier1, invitation_type="REQUEST"
        ),
        factory_affiliation_invitation(
            from_org_id=org_id3, to_org_id=org_id4, business_identifier=business_identifier1, invitation_type="REQUEST"
        ),
        factory_affiliation_invitation(
            from_org_id=org_id4, to_org_id=org_id1, business_identifier=business_identifier1, invitation_type="REQUEST"
        ),
        factory_affiliation_invitation(
            from_org_id=org_id4, to_org_id=org_id1, business_identifier=business_identifier2, invitation_type="REQUEST"
        ),
    ]

    # create affiliation invitation in test
    for i in range(len(sample_invites)):
        data = json.dumps(sample_invites[i])
        client.post("/api/v1/affiliationInvitations", data=data, headers=headers, content_type="application/json")


def test_getting_affiliation_invitations_for_the_org(app, client, jwt, session, keycloak_mock, business_mock):
    """Assert that correct count of affiliation invitations is returned for provided org id."""
    orig_val_max_number_of_orgs = app.config.get("MAX_NUMBER_OF_ORGS")
    app.config.update(MAX_NUMBER_OF_ORGS=10)
    # setup all the required data
    headers, org_id_0a, org_id_0b, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )
    new_org_ids, new_business_identifiers = setup_additional_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    _create_affiliations_for_test(
        client,
        headers,
        org_id1=new_org_ids[0],
        org_id2=new_org_ids[1],
        org_id3=new_org_ids[2],
        org_id4=new_org_ids[3],
        business_identifier1=business_identifier,
        business_identifier2=new_business_identifiers[0],
    )

    expected_org_id = new_org_ids[1]
    url = f"/api/v1/affiliationInvitations?orgId={expected_org_id}&businessDetails=True"
    affiliation_invitations_response = client.get(url, headers=headers)
    affiliation_invitations_dict: dict = json.loads(affiliation_invitations_response.data)
    affiliation_invitations = affiliation_invitations_dict["affiliationInvitations"]

    assert len(affiliation_invitations) == 2  # should be two, one for 'toOrg' other for 'fromOrg'
    assert (
        affiliation_invitations[0]["toOrg"]["id"] == expected_org_id
        or affiliation_invitations[0]["fromOrg"]["id"] == expected_org_id
    )
    assert (
        affiliation_invitations[1]["toOrg"]["id"] == expected_org_id
        or affiliation_invitations[1]["fromOrg"]["id"] == expected_org_id
    )

    app.config.update(MAX_NUMBER_OF_ORGS=orig_val_max_number_of_orgs)


def test_getting_affiliation_invitations_sent_to_org_for_entity(
    app, client, jwt, session, keycloak_mock, business_mock
):
    """Assert that correct count of affiliation invitations is returned for provided org id and business identifier."""
    # setup all the required data
    orig_val_max_number_of_orgs = app.config.get("MAX_NUMBER_OF_ORGS")
    app.config.update(MAX_NUMBER_OF_ORGS=10)
    headers, org_id_0a, org_id_0b, business_identifier = setup_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )
    new_org_ids, new_business_identifiers = setup_additional_affiliation_invitation_data(
        client, jwt, session, keycloak_mock
    )

    _create_affiliations_for_test(
        client,
        headers,
        org_id1=new_org_ids[0],
        org_id2=new_org_ids[1],
        org_id3=new_org_ids[2],
        org_id4=new_org_ids[3],
        business_identifier1=new_business_identifiers[0],
        business_identifier2=business_identifier,
    )

    expected_org_id = new_org_ids[0]
    url = (
        f"/api/v1/affiliationInvitations?toOrgId="
        f"{expected_org_id}&businessIdentifier={business_identifier}&businessDetails=True"
    )
    affiliation_invitations_response = client.get(url, headers=headers)
    affiliation_invitations_dict: dict = json.loads(affiliation_invitations_response.data)
    affiliation_invitations = affiliation_invitations_dict["affiliationInvitations"]

    assert len(affiliation_invitations) == 1  # should be only one to org and business identifier match
    assert affiliation_invitations[0]["toOrg"]["id"] == expected_org_id
    assert affiliation_invitations[0]["entity"]["businessIdentifier"] == business_identifier

    app.config.update(MAX_NUMBER_OF_ORGS=orig_val_max_number_of_orgs)


def assert_masked_email(unmasked_email: str, masked_email: str):
    """Assert the recipient email is masked."""
    assert masked_email != unmasked_email
    assert masked_email == mask_email(unmasked_email)


def setup_entity_with_contact(client, jwt, entity_info=TestEntityInfo.entity_lear_mock):
    """Set up an entity with a contact for unaffiliated email invitation tests."""
    headers_entity = factory_auth_header(jwt=jwt, claims=TestJwtClaims.passcode)
    rv_entity = client.post(
        "/api/v1/entities", data=json.dumps(entity_info), headers=headers_entity, content_type="application/json"
    )
    client.post(
        "/api/v1/entities/{}/contacts".format(entity_info["businessIdentifier"]),
        headers=headers_entity,
        data=json.dumps(TestContactInfo.contact1),
        content_type="application/json",
    )
    return json.loads(rv_entity.data)["businessIdentifier"]


@pytest.mark.parametrize(
    "body, expects_reminder_prefix",
    [
        (None, False),
        ({"isReminder": False}, False),
        ({"isReminder": True}, True),
        ({"sendEmail": False, "isReminder": True}, True),
    ],
)
def test_send_unaffiliated_email_invitation(
    client,
    jwt,
    session,
    keycloak_mock,
    business_mock,
    mock_service_account_token,
    body,
    expects_reminder_prefix,
):
    """Assert that an unaffiliated email invitation can be created via POST, honouring isReminder."""
    business_identifier = setup_entity_with_contact(client, jwt)
    headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)

    rv = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        data=json.dumps(body) if body else None,
        headers=headers,
        content_type="application/json",
    )
    assert rv.status_code == HTTPStatus.CREATED

    entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
    invitations = AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)
    assert invitations[0].additional_message.startswith("Reminder:") is expects_reminder_prefix


def test_send_unaffiliated_email_invitation_returns_context_url(
    client, jwt, session, keycloak_mock, business_mock, mock_service_account_token
):
    """Assert the unaffiliated POST returns the SAF link built from the stored invitation token."""
    business_identifier = setup_entity_with_contact(client, jwt)
    headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)

    rv = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        headers=headers,
        content_type="application/json",
    )
    assert rv.status_code == HTTPStatus.CREATED

    entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
    invitation = AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)[0]
    registry_home_url = client.application.config["REGISTRY_HOME_URL"]
    body = json.loads(rv.data)
    assert body["contextUrl"] == f"{registry_home_url}?preset=bcscUser&token={invitation.token}"
    assert body["expiresOn"]
    assert body["recipientEmail"] == TestContactInfo.contact1["email"]


@pytest.mark.parametrize(
    "body, expected_query",
    [
        ({}, "?preset=bcscUser&token="),
        ({"preset": "bcscUser"}, "?preset=bcscUser&token="),
        ({"preset": None}, "?token="),
    ],
    ids=["default-bcscUser", "explicit-bcscUser", "no-preset"],
)
def test_send_unaffiliated_email_invitation_context_url_preset(
    client, jwt, session, keycloak_mock, business_mock, mock_service_account_token, body, expected_query
):
    """Assert the preset in the request body controls the login page preset on the returned SAF link."""
    business_identifier = setup_entity_with_contact(client, jwt)
    headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)

    rv = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        data=json.dumps({"sendEmail": False, **body}),
        headers=headers,
        content_type="application/json",
    )
    assert rv.status_code == HTTPStatus.CREATED

    entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
    invitation = AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)[0]
    registry_home_url = client.application.config["REGISTRY_HOME_URL"]
    assert json.loads(rv.data)["contextUrl"] == f"{registry_home_url}{expected_query}{invitation.token}"


def test_send_unaffiliated_email_invitation_send_email_false_skips_mailer(client, jwt, session, keycloak_mock):
    """Assert sendEmail=false creates the tokenized invitation without mailing or looking up the business."""
    business_identifier = setup_entity_with_contact(client, jwt)
    headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)

    with (
        patch("auth_api.services.affiliation_invitation.publish_to_mailer") as mock_mailer,
        patch("auth_api.services.affiliation_invitation.AffiliationInvitation._get_business_details") as mock_business,
    ):
        rv = client.post(
            f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
            data=json.dumps({"sendEmail": False}),
            headers=headers,
            content_type="application/json",
        )

    assert rv.status_code == HTTPStatus.CREATED
    mock_mailer.assert_not_called()
    mock_business.assert_not_called()

    entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
    invitation = AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)[0]
    assert invitation.invitation_status_code == InvitationStatus.PENDING.value
    assert invitation.token
    assert json.loads(rv.data)["contextUrl"].endswith(f"token={invitation.token}")


def test_send_unaffiliated_email_invitation_skips_business_check_with_role(client, jwt, session, keycloak_mock):
    """Assert that business details service calls are skipped when SKIP_UNAFFILIATED_BUSINESS_CHECK role is present."""
    business_identifier = setup_entity_with_contact(client, jwt)
    claims = {
        **TestJwtClaims.system_role,
        "realm_access": {"roles": ["system", "skip_unaffiliated_business_check"]},
    }
    headers = factory_auth_header(jwt=jwt, claims=claims)

    with (
        patch("auth_api.services.affiliation_invitation.RestService.get_service_account_token") as mock_token,
        patch("auth_api.services.affiliation_invitation.AffiliationInvitation._get_business_details") as mock_business,
    ):
        rv = client.post(
            f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
            headers=headers,
            content_type="application/json",
        )

    assert rv.status_code == HTTPStatus.CREATED
    mock_token.assert_not_called()
    mock_business.assert_not_called()


def test_send_unaffiliated_email_invitation_idempotent(
    client, jwt, session, keycloak_mock, business_mock, mock_service_account_token
):
    """Assert that calling send twice returns CREATED both times (idempotent)."""
    business_identifier = setup_entity_with_contact(client, jwt)
    headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)

    rv1 = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        headers=headers,
        content_type="application/json",
    )
    assert rv1.status_code == HTTPStatus.CREATED

    rv2 = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        headers=headers,
        content_type="application/json",
    )
    assert rv2.status_code == HTTPStatus.CREATED


def test_send_unaffiliated_email_invitation_reminder_on_existing_invitation(
    client, jwt, session, keycloak_mock, business_mock, mock_service_account_token
):
    """Assert that resending with isReminder=True updates both the message and sent_date on an existing invitation."""
    business_identifier = setup_entity_with_contact(client, jwt)
    headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)

    with freeze_time("2026-04-21 12:00:00"):
        rv1 = client.post(
            f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
            headers=headers,
            content_type="application/json",
        )
    assert rv1.status_code == HTTPStatus.CREATED

    entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
    invitations = AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)
    assert not invitations[0].additional_message.startswith("Reminder:")
    assert invitations[0].sent_date == datetime(2026, 4, 21, 12, 0, 0)

    with freeze_time("2026-04-22 08:30:00"):
        rv2 = client.post(
            f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
            data=json.dumps({"isReminder": True}),
            headers=headers,
            content_type="application/json",
        )
    assert rv2.status_code == HTTPStatus.CREATED

    invitations = AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)
    assert invitations[0].additional_message.startswith("Reminder:")
    assert invitations[0].sent_date == datetime(2026, 4, 22, 8, 30, 0)


def test_accept_unaffiliated_email_invitation(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert that an unaffiliated email invitation can be accepted via token endpoint."""
    business_identifier = setup_entity_with_contact(client, jwt)
    system_headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)
    rv = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        headers=system_headers,
        content_type="application/json",
    )
    assert rv.status_code == HTTPStatus.CREATED

    user_claims = {**TestJwtClaims.public_user_role, "loginSource": "BCSC"}
    user_headers = factory_auth_header(jwt=jwt, claims=user_claims)
    client.post("/api/v1/users", headers=user_headers, content_type="application/json")
    rv_org = client.post(
        "/api/v1/orgs",
        data=json.dumps(TestOrgInfo.org1),
        headers=user_headers,
        content_type="application/json",
    )
    org_id = json.loads(rv_org.data)["id"]

    entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
    invitations = AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)
    invitation_id = invitations[0].id

    affiliation_invitation_token = AffiliationInvitationService.generate_confirmation_token(
        invitation_id, None, None, business_identifier
    )

    accept_headers = {**factory_auth_header(jwt=jwt, claims=user_claims), "Account-Id": str(org_id)}
    rv_accept = client.put(
        f"/api/v1/affiliationInvitations/{invitation_id}/token/{affiliation_invitation_token}",
        headers=accept_headers,
        content_type="application/json",
    )
    assert rv_accept.status_code == HTTPStatus.OK
    result = json.loads(rv_accept.data)
    assert result["status"] == InvitationStatus.ACCEPTED.value


def test_send_after_accept_raises_affiliation_exists(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert that send after acceptance raises AFFILIATION_ALREADY_EXISTS and expired invitations cannot be accepted."""
    business_identifier = setup_entity_with_contact(client, jwt)
    system_headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)
    headers_entity = factory_auth_header(jwt=jwt, claims=TestJwtClaims.passcode)

    # Send invitation #1 (email: foo@bar.com)
    rv = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        headers=system_headers,
        content_type="application/json",
    )
    assert rv.status_code == HTTPStatus.CREATED

    # Change contact email and send invitation #2 (email: bar@foo.com) — creates a new row
    client.put(
        f"/api/v1/entities/{business_identifier}/contacts",
        headers=headers_entity,
        data=json.dumps(TestContactInfo.contact2),
        content_type="application/json",
    )
    rv = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        headers=system_headers,
        content_type="application/json",
    )
    assert rv.status_code == HTTPStatus.CREATED

    user_claims = {**TestJwtClaims.public_user_role, "loginSource": "BCSC"}
    user_headers = factory_auth_header(jwt=jwt, claims=user_claims)
    client.post("/api/v1/users", headers=user_headers, content_type="application/json")
    rv_org = client.post(
        "/api/v1/orgs",
        data=json.dumps(TestOrgInfo.org1),
        headers=user_headers,
        content_type="application/json",
    )
    org_id = json.loads(rv_org.data)["id"]

    entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
    invitations = AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)
    invitation_1 = next(i for i in invitations if i.recipient_email == TestContactInfo.contact1["email"])
    invitation_2 = next(i for i in invitations if i.recipient_email == TestContactInfo.contact2["email"])

    token_1 = invitation_1.token
    token_2 = invitation_2.token

    # Accept invitation #1 — should expire invitation #2
    accept_headers = {**factory_auth_header(jwt=jwt, claims=user_claims), "Account-Id": str(org_id)}
    rv_accept = client.put(
        f"/api/v1/affiliationInvitations/{invitation_1.id}/token/{token_1}",
        headers=accept_headers,
        content_type="application/json",
    )
    assert rv_accept.status_code == HTTPStatus.OK

    # Send again — should fail because affiliation exists
    rv_send = client.post(
        f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
        headers=system_headers,
        content_type="application/json",
    )
    assert rv_send.status_code == HTTPStatus.CONFLICT
    result = json.loads(rv_send.data)
    assert result["code"] == Error.AFFILIATION_ALREADY_EXISTS.name

    rv_delete = client.delete(
        f"/api/v1/orgs/{org_id}/affiliations/{business_identifier}",
        headers=user_headers,
        content_type="application/json",
    )
    assert rv_delete.status_code == HTTPStatus.OK

    # Try to accept invitation #2 — should be rejected because it was expired
    rv_accept_2 = client.put(
        f"/api/v1/affiliationInvitations/{invitation_2.id}/token/{token_2}",
        headers=accept_headers,
        content_type="application/json",
    )
    assert rv_accept_2.status_code == HTTPStatus.BAD_REQUEST
    result = json.loads(rv_accept_2.data)
    assert result["code"] == Error.EXPIRED_AFFILIATION_INVITATION.name


def _send_shared_token_invitations(client, jwt, business_identifiers):
    """Send one unaffiliated invitation per business, then point them all at the first invitation's token.

    Until #35611 issues shared tokens, this simulates what a multi-business invitation email will contain.
    """
    system_headers = factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role)
    invitations = []
    for business_identifier in business_identifiers:
        setup_entity_with_contact(
            client, jwt, {**TestEntityInfo.entity_lear_mock, "businessIdentifier": business_identifier}
        )
        rv = client.post(
            f"/api/v1/affiliationInvitations/unaffiliated/{business_identifier}",
            headers=system_headers,
            content_type="application/json",
        )
        assert rv.status_code == HTTPStatus.CREATED
        entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
        invitations.append(AffiliationInvitationModel.find_invitations_by_entity(entity.identifier)[0])

    primary = invitations[0]
    for invitation in invitations[1:]:
        invitation.token = primary.token
        invitation.save()
    return primary, invitations


def _create_bcsc_org(client, jwt, org_info=TestOrgInfo.org1):
    """Create a BCSC user and an org, returning the org id and headers to accept invitations into it."""
    user_claims = {**TestJwtClaims.public_user_role, "loginSource": "BCSC"}
    user_headers = factory_auth_header(jwt=jwt, claims=user_claims)
    client.post("/api/v1/users", headers=user_headers, content_type="application/json")
    rv_org = client.post(
        "/api/v1/orgs", data=json.dumps(org_info), headers=user_headers, content_type="application/json"
    )
    org_id = json.loads(rv_org.data)["id"]
    return org_id, {**factory_auth_header(jwt=jwt, claims=user_claims), "Account-Id": str(org_id)}


def _accept(client, invitation, headers):
    return client.put(
        f"/api/v1/affiliationInvitations/{invitation.id}/token/{invitation.token}",
        headers=headers,
        content_type="application/json",
    )


def _org_ids_for_entity(entity_id):
    return {affiliation.org_id for affiliation in AffiliationModel.find_affiliations_by_entity_id(entity_id)}


def test_accept_shared_token_affiliates_all_businesses(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert one accept affiliates every business sharing the token, with one mapping sync."""
    identifiers = ["CP0002201", "CP0002202", "CP0002203"]
    primary, invitations = _send_shared_token_invitations(client, jwt, identifiers)
    org_id, accept_headers = _create_bcsc_org(client, jwt)

    with (
        patch("auth_api.services.affiliation_invitation.flags.is_on", return_value=True),
        patch(
            "auth_api.services.affiliation_invitation.EntityMappingService.populate_entity_mappings_for_identifiers"
        ) as mock_mapping,
    ):
        rv = _accept(client, primary, accept_headers)

    assert rv.status_code == HTTPStatus.OK
    for invitation in invitations:
        refreshed = AffiliationInvitationModel.find_invitation_by_id(invitation.id)
        assert refreshed.invitation_status_code == InvitationStatus.ACCEPTED.value
        assert refreshed.from_org_id == org_id
        assert refreshed.affiliation.org_id == org_id
    mock_mapping.assert_called_once()
    assert sorted(mock_mapping.call_args.args[0]) == identifiers


def test_accept_single_token_when_business_affiliated_to_another_account(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert single-business tokens keep the original blocker: an affiliated business can't be accepted."""
    primary, _ = _send_shared_token_invitations(client, jwt, ["CP0002231"])
    other_org_id, _ = _create_bcsc_org(client, jwt, TestOrgInfo.org2)
    AffiliationModel(org_id=other_org_id, entity_id=primary.entity_id).save()
    _, accept_headers = _create_bcsc_org(client, jwt, TestOrgInfo.org3)

    rv = _accept(client, primary, accept_headers)

    assert rv.status_code == HTTPStatus.CONFLICT
    assert json.loads(rv.data)["code"] == Error.AFFILIATION_ALREADY_EXISTS.name
    assert _org_ids_for_entity(primary.entity_id) == {other_org_id}


def test_accept_shared_token_affiliates_business_already_on_another_account(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert one affiliated business doesn't block a multi-business token: it is affiliated to this account too."""
    primary, invitations = _send_shared_token_invitations(client, jwt, ["CP0002232", "CP0002233"])
    already_affiliated = invitations[1]
    other_org_id, _ = _create_bcsc_org(client, jwt, TestOrgInfo.org2)
    AffiliationModel(org_id=other_org_id, entity_id=already_affiliated.entity_id).save()
    org_id, accept_headers = _create_bcsc_org(client, jwt, TestOrgInfo.org3)

    rv = _accept(client, primary, accept_headers)

    assert rv.status_code == HTTPStatus.OK
    assert _org_ids_for_entity(already_affiliated.entity_id) == {other_org_id, org_id}
    assert _org_ids_for_entity(primary.entity_id) == {org_id}


def test_accept_shared_token_reuses_affiliation_on_same_account(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert a business already on the accepting account is accepted without a duplicate affiliation."""
    primary, invitations = _send_shared_token_invitations(client, jwt, ["CP0002234", "CP0002235"])
    already_affiliated = invitations[1]
    org_id, accept_headers = _create_bcsc_org(client, jwt)
    existing = AffiliationModel(org_id=org_id, entity_id=already_affiliated.entity_id)
    existing.save()

    rv = _accept(client, primary, accept_headers)

    assert rv.status_code == HTTPStatus.OK
    affiliations = AffiliationModel.find_affiliations_by_entity_id(already_affiliated.entity_id)
    assert [affiliation.id for affiliation in affiliations] == [existing.id]
    refreshed = AffiliationInvitationModel.find_invitation_by_id(already_affiliated.id)
    assert refreshed.invitation_status_code == InvitationStatus.ACCEPTED.value
    assert refreshed.affiliation_id == existing.id


def _setup_entity_with_contact_email(client, jwt, business_identifier, contact=TestContactInfo.contact1):
    """Set up an entity, with a contact using the given contact info (contact=None for no contact)."""
    headers_entity = factory_auth_header(jwt=jwt, claims=TestJwtClaims.passcode)
    entity_info = {**TestEntityInfo.entity_lear_mock, "businessIdentifier": business_identifier}
    client.post(
        "/api/v1/entities", data=json.dumps(entity_info), headers=headers_entity, content_type="application/json"
    )
    if contact:
        client.post(
            f"/api/v1/entities/{business_identifier}/contacts",
            headers=headers_entity,
            data=json.dumps(contact),
            content_type="application/json",
        )
    return EntityService.find_by_business_identifier(business_identifier, skip_auth=True)


def _post_batch(client, jwt, body):
    return client.post(
        "/api/v1/affiliationInvitations/unaffiliated/batch",
        data=json.dumps(body),
        headers=factory_auth_header(jwt=jwt, claims=TestJwtClaims.system_role),
        content_type="application/json",
    )


def test_send_unaffiliated_batch_groups_by_contact_email(
    client, jwt, session, keycloak_mock, business_mock, mock_service_account_token
):
    """Assert one email per contact email, a shared token for multi-business contacts, and a result per identifier."""
    shared_1 = _setup_entity_with_contact_email(client, jwt, "CP0002301")
    shared_2 = _setup_entity_with_contact_email(client, jwt, "CP0002302")
    single = _setup_entity_with_contact_email(client, jwt, "CP0002303", TestContactInfo.contact2)
    _setup_entity_with_contact_email(client, jwt, "CP0002304", contact=None)
    affiliated = _setup_entity_with_contact_email(client, jwt, "CP0002305")
    org_id, _ = _create_bcsc_org(client, jwt)
    AffiliationModel(org_id=org_id, entity_id=affiliated.identifier).save()

    with patch("auth_api.services.affiliation_invitation.publish_to_mailer") as mock_mailer:
        rv = _post_batch(
            client,
            jwt,
            {"identifiers": ["CP0002301", "CP0002302", "CP0002303", "CP0002304", "CP0002305", "CP9999999"]},
        )

    assert rv.status_code == HTTPStatus.OK
    contact1_email = TestContactInfo.contact1["email"]
    contact2_email = TestContactInfo.contact2["email"]
    assert json.loads(rv.data)["results"] == [
        {"identifier": "CP0002301", "status": "SENT", "recipientEmail": contact1_email},
        {"identifier": "CP0002302", "status": "SENT", "recipientEmail": contact1_email},
        {"identifier": "CP0002303", "status": "SENT", "recipientEmail": contact2_email},
        {"identifier": "CP0002304", "status": "NO_EMAIL"},
        {"identifier": "CP0002305", "status": "ALREADY_AFFILIATED"},
        {"identifier": "CP9999999", "status": "NOT_FOUND"},
    ]

    # One email per contact: the multi-business one carries the count, the single one is the existing email.
    assert mock_mailer.call_count == 2
    mailer_data = {call.kwargs["data"]["emailAddresses"]: call.kwargs["data"] for call in mock_mailer.call_args_list}
    assert mailer_data[contact1_email]["businessCount"] == 2
    assert mailer_data[contact2_email]["businessIdentifier"] == "CP0002303"

    # The two businesses sharing an email share one token, signed with the first invitation's id.
    first = AffiliationInvitationModel.find_invitations_by_entity(shared_1.identifier)[0]
    second = AffiliationInvitationModel.find_invitations_by_entity(shared_2.identifier)[0]
    assert first.token == second.token
    assert mailer_data[contact1_email]["contextUrl"].endswith(f"token={first.token}")
    AffiliationInvitationService.validate_token(first.token, first.id)
    pending = AffiliationInvitationModel.find_pending_invitations_by_token(
        first.token, AffiliationInvitationType.UNAFFILIATED_EMAIL.value
    )
    assert {invitation.id for invitation in pending} == {first.id, second.id}

    single_invitation = AffiliationInvitationModel.find_invitations_by_entity(single.identifier)[0]
    assert single_invitation.token != first.token


def test_send_unaffiliated_batch_refreshes_existing_invitations(
    client, jwt, session, keycloak_mock, business_mock, mock_service_account_token
):
    """Assert a repeat (reminder) batch refreshes the pending invitations with a new shared token, no duplicates."""
    entity_1 = _setup_entity_with_contact_email(client, jwt, "CP0002311")
    entity_2 = _setup_entity_with_contact_email(client, jwt, "CP0002312")
    identifiers = ["CP0002311", "CP0002312"]

    with patch("auth_api.services.affiliation_invitation.publish_to_mailer"):
        assert _post_batch(client, jwt, {"identifiers": identifiers}).status_code == HTTPStatus.OK
    first_token = AffiliationInvitationModel.find_invitations_by_entity(entity_1.identifier)[0].token

    with (
        freeze_time(datetime.now() + timedelta(seconds=5)),
        patch("auth_api.services.affiliation_invitation.publish_to_mailer"),
    ):
        assert _post_batch(client, jwt, {"identifiers": identifiers, "isReminder": True}).status_code == HTTPStatus.OK

    invitations_1 = AffiliationInvitationModel.find_invitations_by_entity(entity_1.identifier)
    invitations_2 = AffiliationInvitationModel.find_invitations_by_entity(entity_2.identifier)
    assert len(invitations_1) == len(invitations_2) == 1
    assert invitations_1[0].token == invitations_2[0].token != first_token
    assert invitations_1[0].additional_message.startswith("Reminder:")


@pytest.mark.parametrize("body", [{}, {"identifiers": []}, {"identifiers": "CP0002321"}])
def test_send_unaffiliated_batch_requires_identifier_list(client, jwt, session, keycloak_mock, body):
    """Assert the batch endpoint rejects a missing, empty or non-list identifiers value."""
    assert _post_batch(client, jwt, body).status_code == HTTPStatus.BAD_REQUEST


def test_accept_shared_token_returns_count_and_sends_one_batch_confirmation(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert a batch accept returns acceptedCount and publishes one confirmation email for the whole batch."""
    identifiers = ["CP0002301", "CP0002302", "CP0002303"]
    primary, _ = _send_shared_token_invitations(client, jwt, identifiers)
    org_id, accept_headers = _create_bcsc_org(client, jwt)

    with (
        patch(
            "auth_api.services.affiliation_invitation.AffiliationInvitation.get_affiliation_confirmation_recipients",
            return_value="accepter@test.com",
        ),
        patch("auth_api.services.affiliation_invitation.publish_to_mailer") as mock_mailer,
    ):
        rv = _accept(client, primary, accept_headers)

    assert rv.status_code == HTTPStatus.OK
    assert rv.json["acceptedCount"] == len(identifiers)
    mock_mailer.assert_called_once()
    assert mock_mailer.call_args.kwargs["notification_type"] == QueueMessageType.AFFILIATION_CONFIRMATION_EMAIL.value
    data = mock_mailer.call_args.kwargs["data"]
    assert data["emailAddresses"] == "accepter@test.com"
    assert data["businessCount"] == len(identifiers)
    assert data["accountNumber"] == org_id
    assert data["accountName"] == TestOrgInfo.org1["name"]


def test_accept_shared_token_does_not_expire(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert a batch magic link is still accepted well after its expiry date."""
    with freeze_time(datetime.now() - timedelta(days=30)):
        primary, _ = _send_shared_token_invitations(client, jwt, ["CP0002311", "CP0002312"])
    _, accept_headers = _create_bcsc_org(client, jwt)

    rv = _accept(client, primary, accept_headers)

    assert rv.status_code == HTTPStatus.OK
    assert rv.json["acceptedCount"] == 2


def test_accept_single_token_returns_accepted_count_of_one(
    client, jwt, session, keycloak_mock, business_mock, entity_mapping_mock, mock_service_account_token
):
    """Assert a single-business accept returns acceptedCount of 1."""
    primary, _ = _send_shared_token_invitations(client, jwt, ["CP0002321"])
    _, accept_headers = _create_bcsc_org(client, jwt)

    rv = _accept(client, primary, accept_headers)

    assert rv.status_code == HTTPStatus.OK
    assert rv.json["acceptedCount"] == 1
