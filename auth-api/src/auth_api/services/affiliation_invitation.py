# Copyright © 2023 Province of British Columbia
#
# Licensed under the Apache License, Version 2.0 (the 'License');
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an 'AS IS' BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Service for managing Affiliation Invitation data."""

from dataclasses import fields
from datetime import UTC, datetime
from urllib.parse import urlencode

from flask import current_app
from itsdangerous import URLSafeTimedSerializer
from jinja2 import Environment, FileSystemLoader
from requests.exceptions import HTTPError
from sbc_common_components.utils.enums import QueueMessageTypes
from sqlalchemy.exc import DataError

from auth_api.config import get_named_config
from auth_api.exceptions import BusinessException, ServiceUnavailableException
from auth_api.exceptions.errors import Error
from auth_api.models import AccountLoginOptions as AccountLoginOptionsModel
from auth_api.models import AffiliationInvitation as AffiliationInvitationModel
from auth_api.models import ContactLink as ContactLinkModel
from auth_api.models import InvitationStatus as InvitationStatusModel
from auth_api.models import Membership as MembershipModel
from auth_api.models import db
from auth_api.models.affiliation import Affiliation as AffiliationModel
from auth_api.models.dataclass import (
    AffiliationInvitationData,
    AffiliationInvitationSearch,
    BatchConfirmationEmailData,
    UnaffiliatedBatchEmailInvitationData,
    UnaffiliatedEmailInvitationData,
)
from auth_api.models.entity import Entity as EntityModel  # noqa: I001
from auth_api.models.org import Org as OrgModel
from auth_api.models.user import User as UserModel
from auth_api.schemas import AffiliationInvitationSchema
from auth_api.schemas.affiliation_invitation import AffiliationInvitationSchemaPublic
from auth_api.services.affiliation import Affiliation as AffiliationService
from auth_api.services.entity import Entity as EntityService
from auth_api.services.entity_mapping import EntityMappingService
from auth_api.services.flags import flags
from auth_api.services.org import Org as OrgService
from auth_api.services.user import User as UserService
from auth_api.utils.account_mailer import publish_to_mailer
from auth_api.utils.enums import (
    AccessType,
    AffiliationInvitationAction,
    AffiliationInvitationType,
    InvitationStatus,
    LoginSource,
    QueueMessageType,
    Status,
)
from auth_api.utils.roles import ADMIN, CLIENT_AUTH_ROLES, COORDINATOR, STAFF, USER, Role
from auth_api.utils.user_context import UserContext, user_context
from auth_api.utils.util import escape_wam_friendly_url

from .authorization import check_auth
from .rest_service import RestService

ENV = Environment(loader=FileSystemLoader("."), autoescape=True)
CONFIG = get_named_config()


class AffiliationInvitation:
    """Manages Affiliation Invitation data.

    This service manages creating, updating, and retrieving Affiliation Invitation data via
    the Affiliation Invitation model.
    """

    # login sources allowed to accept an UNAFFILIATED_EMAIL (SAF) invitation token (all login page options)
    UNAFFILIATED_ACCEPT_LOGIN_SOURCES = (LoginSource.BCSC.value, LoginSource.BCEID.value, LoginSource.IDIR.value)

    # Invitations accepted by a batch accept call
    accepted_count = 1

    def __init__(self, model):
        """Return an affiliation invitation service instance."""
        self._model = model

    def as_dict(self, mask_email=False):
        """Return the Affiliation Invitation model as a dictionary."""
        affiliation_invitation_schema = self.get_affiliation_invitation_schema(mask_email)
        obj = affiliation_invitation_schema.dump(self._model, many=False)
        return obj

    @classmethod
    def get_affiliation_invitation_schema(cls, mask_email: bool):
        """Return the appropriate affiliation invitation schema."""
        return AffiliationInvitationSchemaPublic() if mask_email else AffiliationInvitationSchema()

    @classmethod
    def affiliation_invitations_to_dict_list(
        cls, models: list[AffiliationInvitationModel], mask_email=True
    ) -> list[dict]:
        """Return list of AffiliationInvitationModels converted to list dicts."""
        schema = cls.get_affiliation_invitation_schema(mask_email)
        return [schema.dump(model) for model in models]

    @classmethod
    def enrich_affiliation_invitations_dict_list_with_business_data(
        cls, affiliation_invitation_dicts: list[dict]
    ) -> list[AffiliationInvitationData]:
        """Enrich affiliation invitation model data with business details."""
        if not affiliation_invitation_dicts:
            return []

        business_entities = AffiliationInvitation._get_multiple_business_details(
            business_identifiers=[afi["business_identifier"] for afi in affiliation_invitation_dicts],
            token=RestService.get_service_account_token(
                config_id="ENTITY_SVC_CLIENT_ID",
                config_secret="ENTITY_SVC_CLIENT_SECRET",  # noqa: S106
            ),
        )
        result = []

        def _init_dict_for_dataclass_from_dict(dataclass, initial_dict: dict):
            return {field.name: initial_dict.get(field.name) for field in fields(dataclass)}

        for affiliation_invitation_dict in affiliation_invitation_dicts:
            from_org = AffiliationInvitationData.OrgDetails(
                **_init_dict_for_dataclass_from_dict(
                    AffiliationInvitationData.OrgDetails, affiliation_invitation_dict["from_org"]
                )
            )
            if to_org_dict := affiliation_invitation_dict.get("to_org"):
                to_org = AffiliationInvitationData.OrgDetails(
                    **_init_dict_for_dataclass_from_dict(AffiliationInvitationData.OrgDetails, to_org_dict)
                )
            else:
                to_org = None

            business_entity = next(
                (
                    be
                    for be in business_entities
                    if affiliation_invitation_dict["business_identifier"] == be["identifier"]
                ),
                None,
            )

            entity_details = None
            if business_entity:
                entity_name_to_display = business_entity.get("legalName")
                entity_legal_type = business_entity.get("legalType")
                business_identifier = business_entity.get("identifier")

                if entity_legal_type in ["SP", "GP"]:
                    entity_name_to_display = AffiliationInvitation.get_business_name_from_alternative_name(
                        business_entity, entity_name_to_display, business_identifier
                    )

                entity_details = AffiliationInvitationData.EntityDetails(
                    business_identifier=business_identifier,
                    name=entity_name_to_display,
                    state=business_entity.get("state"),
                    corp_type=entity_legal_type,
                    corp_sub_type=business_entity.get("legalSubType", None),
                )
            elif (
                entity_model := EntityModel.find_by_business_identifier(
                    affiliation_invitation_dict["business_identifier"]
                )
            ) and not entity_model.is_loaded_lear:
                # a business not loaded in LEAR (eg. still managed in COLIN) can't be enriched
                # from legal-api - serve the auth entity data instead of a null entity
                entity_details = AffiliationInvitationData.EntityDetails(
                    business_identifier=entity_model.business_identifier,
                    name=entity_model.name,
                    state=entity_model.status,
                    corp_type=entity_model.corp_type_code,
                    corp_sub_type=entity_model.corp_sub_type_code,
                )

            aid = AffiliationInvitationData(
                **{
                    **_init_dict_for_dataclass_from_dict(AffiliationInvitationData, affiliation_invitation_dict),
                    "from_org": from_org,
                    "to_org": to_org,
                    "entity": entity_details,
                }
            )
            result.append(aid)

        return result

    @staticmethod
    def _validate_and_get_org_id(
        affiliation_invitation: AffiliationInvitationModel,
        user_from_context: UserContext,
    ) -> int:
        """Validate invitation state and resolve the org_id for acceptance."""
        if affiliation_invitation is None:
            raise BusinessException(Error.DATA_NOT_FOUND, None)
        if affiliation_invitation.invitation_status_code == InvitationStatus.ACCEPTED.value:
            raise BusinessException(Error.ACTIONED_AFFILIATION_INVITATION, None)
        if affiliation_invitation.invitation_status_code == InvitationStatus.EXPIRED.value:
            raise BusinessException(Error.EXPIRED_AFFILIATION_INVITATION, None)
        if affiliation_invitation.invitation_status_code == InvitationStatus.FAILED.value:
            raise BusinessException(Error.INVALID_AFFILIATION_INVITATION_STATE, None)

        if affiliation_invitation.type == AffiliationInvitationType.UNAFFILIATED_EMAIL.value:
            # The link offers BCSC, BCeID and IDIR logins; API/passcode logins are rejected.
            if user_from_context.login_source not in AffiliationInvitation.UNAFFILIATED_ACCEPT_LOGIN_SOURCES:
                raise BusinessException(Error.INVALID_USER_CREDENTIALS, None)
            check_auth(org_id=user_from_context.account_id, one_of_roles=(ADMIN, COORDINATOR, USER))
            org_id = user_from_context.account_id
        else:
            org_id = affiliation_invitation.from_org_id

        if not org_id:
            raise BusinessException(Error.DATA_NOT_FOUND, None)

        return int(org_id)

    @staticmethod
    def _validate_prerequisites(
        business_identifier,
        from_org_id,
        to_org_id,
        affiliation_invitation_type=AffiliationInvitationType.EMAIL,
    ):
        # Validate from organizations exists
        if not (from_org := OrgModel.find_by_org_id(from_org_id)):
            raise BusinessException(Error.DATA_NOT_FOUND, None)

        # Validate to organization exists if it is provided
        if to_org_id and not OrgModel.find_by_org_id(to_org_id):
            raise BusinessException(Error.DATA_NOT_FOUND, None)

        # COLIN businesses are created in auth on demand, and refreshed on every affiliation to prevent stale data
        entity = EntityService.find_by_business_identifier(business_identifier, skip_auth=True)
        if (
            business_identifier
            and (entity is None or not entity.is_loaded_lear)
            and affiliation_invitation_type != AffiliationInvitationType.REQUEST
        ):
            entity = EntityService.sync_from_colin(business_identifier) or entity

        # Validate that entity exists
        if not entity:
            raise BusinessException(Error.DATA_NOT_FOUND, None)

        # A business not loaded in LEAR must be affiliated with its passcode or email.
        if not entity.is_loaded_lear and affiliation_invitation_type == AffiliationInvitationType.REQUEST:
            raise BusinessException(Error.INVALID_AFFILIATION_INVITATION_TYPE, None)

        if not entity.is_loaded_lear:
            # Not in LEAR, so there are no business details to fetch - use what COLIN gave us.
            business = {
                "business": {
                    "legalName": entity.name,
                    "legalType": entity.corp_type,
                    "identifier": entity.business_identifier,
                }
            }
        else:
            # Validate business exists in LEAR
            # Fetch the up-to-date business details from legal API - Business exception raised if failure
            token = RestService.get_service_account_token(
                config_id="ENTITY_SVC_CLIENT_ID",
                config_secret="ENTITY_SVC_CLIENT_SECRET",  # noqa: S106
            )
            business = AffiliationInvitation._get_business_details(business_identifier, token)

        # Validate that entity contact exists
        if not (contact := entity.get_contact()) and affiliation_invitation_type != AffiliationInvitationType.REQUEST:
            raise BusinessException(Error.INVALID_BUSINESS_EMAIL, None)

        # Validate that entity contact email exists
        if (contact and not contact.email) and affiliation_invitation_type != AffiliationInvitationType.REQUEST:
            raise BusinessException(Error.INVALID_BUSINESS_EMAIL, None)

        # Check if affiliation already exists
        if AffiliationModel.find_affiliation_by_org_and_entity_ids(from_org_id, entity.identifier):
            raise BusinessException(Error.DATA_ALREADY_EXISTS, None)

        # Check if an affiliation invitation already exists
        if AffiliationInvitationModel.find_invitations_by_org_entity_ids(
            from_org_id=from_org_id, entity_id=entity.identifier
        ):
            raise BusinessException(Error.DATA_ALREADY_EXISTS, None)
        return entity, from_org, business

    @staticmethod
    def get_invitation_email(
        affiliation_invitation_type: AffiliationInvitationType,
        entity: EntityService | None = None,
        org_id: int | None = None,
    ) -> str | None:
        """Get affiliation invitation email based on provided params."""
        if affiliation_invitation_type == AffiliationInvitationType.REQUEST:
            admin_emails = UserService.get_admin_emails_for_org(org_id)
            if admin_emails != "":
                current_app.logger.debug(f"Sending emails to: ${admin_emails}")
                return admin_emails

            # continue but log error
            error_msg = f"No admin email record for org id {org_id}"
            current_app.logger.error(error_msg)
            return None

        if affiliation_invitation_type == AffiliationInvitationType.EMAIL:
            return entity.get_contact().email

        return None

    @staticmethod
    def _get_invitation_email(
        affiliation_invitation_info: dict, entity: OrgService = None, org_id: int | None = None
    ) -> str | None:
        if invitation_type := AffiliationInvitationType.from_value(
            affiliation_invitation_info.get("type", AffiliationInvitationType.EMAIL.value)
        ):
            return AffiliationInvitation.get_invitation_email(
                affiliation_invitation_type=invitation_type, entity=entity, org_id=org_id
            )

        return affiliation_invitation_info.get("recipientEmail", None)

    @staticmethod
    def _get_org_id_from_org_uuid(to_org_uuid):
        try:
            to_org: OrgModel = OrgModel.find_by_org_uuid(to_org_uuid)

            if not to_org:
                raise BusinessException(Error.DATA_NOT_FOUND, None)

            return to_org.id

        except DataError as err:
            raise BusinessException(Error.INVALID_INPUT, err) from err

    @staticmethod
    @user_context
    def create_affiliation_invitation(
        affiliation_invitation_info: dict,
        # pylint:disable=unused-argument,too-many-locals
        user,
        **kwargs,  # noqa: ARG004
    ):
        """Create a new affiliation invitation."""
        from_org_id = affiliation_invitation_info["fromOrgId"]
        if to_org_uuid := affiliation_invitation_info.get("toOrgUuid"):
            affiliation_invitation_info["toOrgId"] = AffiliationInvitation._get_org_id_from_org_uuid(to_org_uuid)
        to_org_id = affiliation_invitation_info.get("toOrgId")

        business_identifier = affiliation_invitation_info["businessIdentifier"]
        affiliation_invitation_type = AffiliationInvitationType.from_value(affiliation_invitation_info.get("type"))

        if from_org_id == to_org_id:
            raise BusinessException(Error.DATA_ALREADY_EXISTS, None)

        AffiliationInvitation.check_auth_for_invitation(
            invitation_type=affiliation_invitation_type,
            from_org_id=from_org_id,
            action=AffiliationInvitationAction.CREATE,
        )

        entity, from_org, business = AffiliationInvitation._validate_prerequisites(
            business_identifier=business_identifier,
            from_org_id=from_org_id,
            to_org_id=to_org_id,
            affiliation_invitation_type=affiliation_invitation_type,
        )

        affiliation_invitation_info["entityId"] = entity.identifier

        if from_org.access_type == AccessType.GOVM.value:
            mandatory_login_source = LoginSource.STAFF.value
        else:
            default_login_option_based_on_accesstype = (
                LoginSource.BCSC.value if from_org.access_type == AccessType.REGULAR.value else LoginSource.BCEID.value
            )
            account_login_options = AccountLoginOptionsModel.find_active_by_org_id(from_org.id)
            mandatory_login_source = getattr(
                account_login_options, "login_source", default_login_option_based_on_accesstype
            )

        affiliation_invitation_info["recipientEmail"] = AffiliationInvitation._get_invitation_email(
            affiliation_invitation_info=affiliation_invitation_info, entity=entity, org_id=to_org_id
        )

        affiliation_invitation = AffiliationInvitationModel.create_from_dict(
            affiliation_invitation_info, user.identifier
        )
        confirmation_token = AffiliationInvitation.generate_confirmation_token(
            affiliation_invitation.id, from_org_id, to_org_id, business_identifier
        )
        affiliation_invitation.token = confirmation_token
        affiliation_invitation.login_source = mandatory_login_source
        affiliation_invitation.save()
        business_name = business["business"]["legalName"]
        # Firms use alternative names rather than legalName.
        # reassign business_name if we find an alternative name.
        # Replicates the front end established method of using first alternate name in list with same identifier.
        if business["business"]["legalType"] in ["SP", "GP"]:
            business_name = AffiliationInvitation.get_business_name_from_alternative_name(
                business, business_name, business_identifier
            )
        AffiliationInvitation.send_affiliation_invitation(
            affiliation_invitation=affiliation_invitation,
            business_name=business_name,
            email_addresses=affiliation_invitation.recipient_email,
        )
        return AffiliationInvitation(affiliation_invitation)

    @staticmethod
    def _get_business_details(business_identifier: str, token: str):
        """Return business details by calling legal-api."""
        legal_api_url = current_app.config.get("LEGAL_API_URL") + current_app.config.get("LEGAL_API_VERSION_2")
        get_businesses_url = f"{legal_api_url}/businesses/{business_identifier}"
        try:
            get_business_response = RestService.get(get_businesses_url, token=token, skip_404_logging=True)
        except (HTTPError, ServiceUnavailableException) as e:
            current_app.logger.info(e)
            raise BusinessException(Error.AFFILIATION_INVITATION_BUSINESS_NOT_FOUND, None) from e

        return get_business_response.json()

    @staticmethod
    def _get_multiple_business_details(business_identifiers: list[str], token: str) -> list:
        """Return json of multiple business details by calling legal-api."""
        legal_api_url = current_app.config.get("LEGAL_API_URL") + current_app.config.get("LEGAL_API_VERSION_2")
        get_businesses_url = f"{legal_api_url}/businesses/search"

        data = {"identifiers": business_identifiers}
        try:
            get_business_response = RestService.post(get_businesses_url, token=token, data=data)
        except (HTTPError, ServiceUnavailableException) as e:
            current_app.logger.info(e)
            raise BusinessException(Error.AFFILIATION_INVITATION_BUSINESS_NOT_FOUND, None) from e

        return get_business_response.json()["businessEntities"]

    @staticmethod
    def get_business_name_from_alternative_name(business_data, default_name, business_identifier):
        """Get the business name from the alternative name list, if it exists."""
        business_info_dict = business_data.get("business") if "business" in business_data else business_data

        if alternative_names := business_info_dict.get("alternateNames"):
            for alt_name in alternative_names:
                if alt_name.get("identifier") == business_identifier:
                    return alt_name.get("name")
        return default_name

    def update_affiliation_invitation(self, user, affiliation_invitation_info: dict):
        """Update the specified affiliation invitation with new data."""
        invitation: AffiliationInvitationModel = self._model

        AffiliationInvitation.check_auth_for_invitation(
            invitation=self._model, action=AffiliationInvitationAction.UPDATE
        )

        # Don't do any updates if the invitation is not in PENDING state
        if invitation.invitation_status_code != InvitationStatus.PENDING.value:
            return AffiliationInvitation(invitation)

        # Check for status to patch
        new_status = affiliation_invitation_info.get("status")
        if not new_status or new_status == InvitationStatus.PENDING.value:
            # Resend invitation
            confirmation_token = AffiliationInvitation.generate_confirmation_token(
                self._model.id, self._model.from_org_id, self._model.to_org_id, self._model.entity.business_identifier
            )
            self._model.token = confirmation_token
            invitation = self._model.update_invitation_as_retried(user.identifier)
            entity: EntityModel = invitation.entity

            token = RestService.get_service_account_token(
                config_id="ENTITY_SVC_CLIENT_ID",
                config_secret="ENTITY_SVC_CLIENT_SECRET",  # noqa: S106
            )
            business = AffiliationInvitation._get_business_details(entity.business_identifier, token)
            business_name = business["business"]["legalName"]
            # Firms use alternative names rather than legalName.
            if business["business"]["legalType"] in ["SP", "GP"]:
                business_name = AffiliationInvitation.get_business_name_from_alternative_name(
                    business, business_name, self._model.entity.business_identifier
                )

            AffiliationInvitation.send_affiliation_invitation(
                affiliation_invitation=invitation,
                business_name=business_name,
                email_addresses=invitation.recipient_email,
            )
        # Expire invitation
        elif new_status == InvitationStatus.EXPIRED.value:
            invitation = self._model.set_status(InvitationStatus.EXPIRED.value)

        return AffiliationInvitation(invitation)

    @staticmethod
    def delete_affiliation_invitation(invitation_id):
        """Delete the specified affiliation invitation."""
        if not (invitation := AffiliationInvitationModel.find_invitation_by_id(invitation_id)):
            raise BusinessException(Error.DATA_NOT_FOUND, None)

        AffiliationInvitation.check_auth_for_invitation(
            invitation=invitation, action=AffiliationInvitationAction.DELETE
        )

        if invitation.status in [InvitationStatus.ACCEPTED.value, InvitationStatus.FAILED.value]:
            invitation.is_deleted = True
            invitation.save()
        else:
            invitation.delete()

    @staticmethod
    def _filter_request_invites_role_based(
        affiliation_invitation_models: list[AffiliationInvitationModel], org_id: int
    ) -> list[AffiliationInvitationModel]:
        """Filter out affiliation invitations of type REQUEST if current user is not staff or org admin/coordinator."""
        if UserService.is_context_user_staff():
            return affiliation_invitation_models

        if org_id is None:
            return []

        current_user: UserService = UserService.find_by_jwt_token()
        # Allow users to view affiliation invitations.
        if UserService.is_user_in_membership_roles(
            user=current_user, org_id=org_id, membership_roles=CLIENT_AUTH_ROLES
        ):
            return affiliation_invitation_models

        # filter out affiliation invitations of type request
        return list(
            filter(
                lambda affiliation_invitation: affiliation_invitation.type != AffiliationInvitationType.REQUEST.value,
                affiliation_invitation_models,
            )
        )

    @staticmethod
    def search_invitations(search_filter: AffiliationInvitationSearch, mask_email=True):
        """Search affiliation invitations."""
        try:
            org_id = int(search_filter.to_org_id or search_filter.from_org_id)
        except (TypeError, ValueError):
            org_id = None

        searched_invitations = AffiliationInvitationModel().filter_by(search_filter=search_filter)
        invitation_models = AffiliationInvitation._filter_request_invites_role_based(
            affiliation_invitation_models=searched_invitations, org_id=org_id
        )
        return [AffiliationInvitation(invitation).as_dict(mask_email=mask_email) for invitation in invitation_models]

    @staticmethod
    @user_context
    def get_invitations_for_to_org(org_id, status=None, **kwargs):
        """Get affiliation invitations for to org."""
        user_from_context: UserContext = kwargs["user_context"]

        if not OrgModel.find_by_org_id(org_id):
            return None

        if status:
            status = InvitationStatus[status]

        # If staff return full list
        if user_from_context.is_staff():
            return AffiliationInvitationModel.filter_by(
                AffiliationInvitationSearch(to_org_id=int(org_id), status_codes=["PENDING"])
            )

        current_user: UserService = UserService.find_by_jwt_token()
        current_user_membership: MembershipModel = MembershipModel.find_membership_by_user_and_org(
            user_id=current_user.identifier, org_id=org_id
        )

        # If no active membership return empty array
        if current_user_membership is None or current_user_membership.status != Status.ACTIVE.value:
            return []

        return AffiliationInvitationModel.find_invitations_to_org(org_id=org_id, status=status)

    @staticmethod
    def find_affiliation_invitation_by_id(invitation_id):
        """Find an existing affiliation invitation with the provided id."""
        if invitation_id is None:
            return None

        if not (invitation := AffiliationInvitationModel.find_invitation_by_id(invitation_id)):
            return None

        return AffiliationInvitation(invitation)

    @staticmethod
    def _get_token_confirm_path(org_name, token, query_params=None):
        """Get the config for different email types."""
        # New query parameter based URL structure
        params = {
            "token": token,
            "orgName": escape_wam_friendly_url(org_name),
        }

        # Add any additional query params
        if query_params:
            params.update(query_params)

        # Point to new business registry project
        app_url = current_app.config.get("BUSINESS_REGISTRY_URL") + "/"
        # Build the URL with query parameters
        token_confirm_url = f"{app_url}/affiliationInvitation/acceptToken?{urlencode(params)}"
        return token_confirm_url

    @staticmethod
    def _get_expiry_text():
        """Get the expiry text for the invitation."""
        token_expiry_period = int(current_app.config.get("AFFILIATION_TOKEN_EXPIRY_PERIOD_MINS"))
        if token_expiry_period < 60:
            expiry_text = f"{token_expiry_period} minute{'s' if token_expiry_period != 1 else ''}"
        else:
            hours = token_expiry_period // 60
            minutes = token_expiry_period % 60
            if minutes == 0:
                expiry_text = f"{hours} hour{'s' if hours != 1 else ''}"
            else:
                expiry_text = f"{hours} hour{'s' if hours != 1 else ''} {minutes} minute{'s' if minutes != 1 else ''}"
        return expiry_text

    @staticmethod
    def send_affiliation_invitation(
        affiliation_invitation: AffiliationInvitationModel,
        business_name,
        is_authorized=None,
        email_addresses=None,
    ):
        """Send the email notification."""
        current_app.logger.debug("<send_affiliation_invitation")
        affiliation_invitation_type = affiliation_invitation.type
        from_org_name = affiliation_invitation.from_org.name
        from_org_id = affiliation_invitation.from_org_id
        to_org_name = affiliation_invitation.to_org.name if affiliation_invitation.to_org else None
        business_identifier = affiliation_invitation.entity.business_identifier
        user: UserService = UserService.find_by_jwt_token()
        user_data = user.as_dict() if user else {}

        user_first_name = user_data.get("firstname", "")
        user_last_name = user_data.get("lastname", "Unknown Name")

        data = {
            "accountId": from_org_id,
            "businessName": business_name,
            "emailAddresses": email_addresses,
            "orgName": from_org_name,
            "businessIdentifier": business_identifier,
            "expiryText": AffiliationInvitation._get_expiry_text(),
            "userFirstName": user_first_name,
            "userLastName": user_last_name,
        }
        notification_type = QueueMessageTypes.AFFILIATION_INVITATION.value

        if affiliation_invitation_type == AffiliationInvitationType.EMAIL.value:
            # if MAGIC LINK type, add data for magic link
            data["contextUrl"] = AffiliationInvitation._get_token_confirm_path(
                org_name=from_org_name, token=affiliation_invitation.token
            )

        elif affiliation_invitation_type == AffiliationInvitationType.REQUEST.value:
            if not email_addresses:
                # in case that this is old org, and it did not have email, or email was not explicitly provided
                # skip email sending
                return

            # if ACCESS REQUEST type, add data for access request type
            data["fromOrgName"] = affiliation_invitation.from_org.name
            data["fromOrgBranchName"] = affiliation_invitation.from_org.branch_name
            data["toOrgName"] = to_org_name
            data["toOrgBranchName"] = affiliation_invitation.to_org.branch_name
            data["toOrgId"] = affiliation_invitation.to_org_id

            if is_authorized is not None:
                notification_type = QueueMessageTypes.AFFILIATION_INVITATION_REQUEST_AUTHORIZATION.value
                data["isAuthorized"] = is_authorized
            else:
                notification_type = QueueMessageTypes.AFFILIATION_INVITATION_REQUEST.value
                data["additionalMessage"] = affiliation_invitation.additional_message

        try:
            publish_to_mailer(notification_type=notification_type, data=data)
        except BusinessException as exception:
            affiliation_invitation.invitation_status_code = InvitationStatus.FAILED.value
            affiliation_invitation.save()
            current_app.logger.debug(">send_affiliation_invitation failed")
            current_app.logger.debug(exception)
            raise BusinessException(Error.FAILED_AFFILIATION_INVITATION, None) from exception

        current_app.logger.debug(">send_affiliation_invitation")

    @staticmethod
    def send_affiliation_invitation_authorization_email(
        affiliation_invitation: AffiliationInvitationModel, is_authorized: bool
    ):
        """Send authorization email, either for accepted or refused authorization."""
        token = RestService.get_service_account_token(
            config_id="ENTITY_SVC_CLIENT_ID",
            config_secret="ENTITY_SVC_CLIENT_SECRET",  # noqa: S106
        )
        business = AffiliationInvitation._get_business_details(
            business_identifier=affiliation_invitation.entity.business_identifier, token=token
        )
        business_name = business["business"]["legalName"]
        # Firms use alternative names rather than legalName.
        # reassign business_name if we find an alternative name.
        if business["business"]["legalType"] in ["SP", "GP"]:
            business_name = AffiliationInvitation.get_business_name_from_alternative_name(
                business, business_name, business["business"]["identifier"]
            )
        email_address = AffiliationInvitation.get_invitation_email(
            affiliation_invitation_type=AffiliationInvitationType.REQUEST, org_id=affiliation_invitation.from_org_id
        )

        AffiliationInvitation.send_affiliation_invitation(
            affiliation_invitation=affiliation_invitation,
            business_name=business_name,
            email_addresses=email_address,
            is_authorized=is_authorized,
        )

    @staticmethod
    def generate_confirmation_token(affiliation_invitation_id, from_org_id, to_org_id, business_identifier):
        """Generate the token to be sent in the email."""
        serializer = URLSafeTimedSerializer(CONFIG.EMAIL_TOKEN_SECRET_KEY)
        token = {
            "id": affiliation_invitation_id,
            "fromOrgId": from_org_id,
            "toOrgId": to_org_id,
            "businessIdentifier": business_identifier,
        }
        return serializer.dumps(token, salt=CONFIG.EMAIL_SECURITY_PASSWORD_SALT)

    @staticmethod
    def validate_token(token, affiliation_invitation_id: int):
        """Check whether the passed token is valid."""
        serializer = URLSafeTimedSerializer(CONFIG.EMAIL_TOKEN_SECRET_KEY)

        affiliation_invitation = AffiliationInvitationModel.find_invitation_by_id(affiliation_invitation_id)
        if affiliation_invitation is None:
            raise BusinessException(Error.DATA_NOT_FOUND, None)

        expiry_date = affiliation_invitation.expires_on
        sent_date = affiliation_invitation.sent_date

        if expiry_date:
            duration = expiry_date - sent_date
            token_valid_for = int(duration.total_seconds())
        else:
            token_valid_for = (
                int(CONFIG.AFFILIATION_TOKEN_EXPIRY_PERIOD_MINS) * 60
                if CONFIG.AFFILIATION_TOKEN_EXPIRY_PERIOD_MINS
                else 12 * 60 * 60  # 12 hours
            )

        # Batch (shared-token) magic links don't expire
        if AffiliationInvitation._is_batch_invitation(affiliation_invitation):
            token_valid_for = None

        try:
            token_payload = serializer.loads(token, salt=CONFIG.EMAIL_SECURITY_PASSWORD_SALT, max_age=token_valid_for)
            token_invitation_id = token_payload.get("id")

            # The specified affiliation_invitation_id does not match the token
            if affiliation_invitation_id != token_invitation_id:
                raise BusinessException(Error.INVALID_AFFILIATION_INVITATION_TOKEN, None)

        except Exception as e:  # noqa: E722
            current_app.logger.info(
                f"Affiliation invitation {affiliation_invitation_id} token rejected: {type(e).__name__}"
            )
            raise BusinessException(Error.EXPIRED_AFFILIATION_INVITATION, None) from e

        if affiliation_invitation.invitation_status_code == InvitationStatus.ACCEPTED.value:
            raise BusinessException(Error.ACTIONED_AFFILIATION_INVITATION, None)
        if affiliation_invitation.invitation_status_code == InvitationStatus.EXPIRED.value:
            raise BusinessException(Error.EXPIRED_AFFILIATION_INVITATION, None)
        if affiliation_invitation.type == AffiliationInvitationType.REQUEST.value:
            raise BusinessException(Error.INVALID_AFFILIATION_INVITATION_TYPE, None)

        return AffiliationInvitation(affiliation_invitation)

    @staticmethod
    def _set_accepted(
        invitation: AffiliationInvitationModel,
        affiliation_id: int,
        user: UserService,
        accepted_status: InvitationStatusModel,
        accepted_date: datetime,
    ):
        """Set the fields that mark an affiliation invitation as accepted."""
        invitation.affiliation_id = affiliation_id
        invitation.approver_id = user.identifier
        invitation.accepted_date = accepted_date
        invitation.invitation_status = accepted_status

    @staticmethod
    @user_context
    def accept_affiliation_invitation(
        affiliation_invitation_id,
        # pylint:disable=unused-argument
        user: UserService,
        origin,  # noqa: ARG004
        **kwargs,
    ):
        """Add an affiliation from the affiliation invitation."""
        current_app.logger.debug(">accept_affiliation_invitation")
        user_from_context: UserContext = kwargs["user_context"]
        affiliation_invitation = AffiliationInvitationModel.find_invitation_by_id(affiliation_invitation_id)

        org_id = AffiliationInvitation._validate_and_get_org_id(affiliation_invitation, user_from_context)
        # This was previously set to empty, because we didn't know their org id at the time.
        if affiliation_invitation.type == AffiliationInvitationType.UNAFFILIATED_EMAIL.value:
            return AffiliationInvitation._accept_unaffiliated_invitations(affiliation_invitation, org_id, user)
        entity_id = affiliation_invitation.entity_id

        if not (affiliation_model := AffiliationModel.find_affiliation_by_org_and_entity_ids(org_id, entity_id)):
            affiliation_model = AffiliationModel(org_id=org_id, entity_id=entity_id, certified_by_name=None)
            affiliation_model.save()
            entity_model = EntityModel.find_by_entity_id(entity_id)

            if flags.is_on("enable-entity-mapping", default=False) is True:
                EntityMappingService.populate_entity_mapping_for_identifier(entity_model.business_identifier)
            if recipient_email := AffiliationInvitation.get_affiliation_confirmation_recipients(
                affiliation_invitation, user
            ):
                AffiliationService.send_affiliation_confirmation_email(
                    entity_model, affiliation_invitation, recipient_email
                )

        AffiliationInvitation._set_accepted(
            affiliation_invitation,
            affiliation_model.id,
            user,
            InvitationStatusModel.get_status_by_code(InvitationStatus.ACCEPTED.value),
            datetime.now(),
        )
        affiliation_invitation.save()

        if affiliation_invitation.type == AffiliationInvitationType.REQUEST.value:
            AffiliationInvitation.send_affiliation_invitation_authorization_email(
                affiliation_invitation=affiliation_invitation, is_authorized=True
            )

        current_app.logger.debug("<accept_affiliation_invitation")
        return AffiliationInvitation(affiliation_invitation)

    @staticmethod
    def _accept_unaffiliated_invitations(
        affiliation_invitation: AffiliationInvitationModel, org_id: int, user: UserService
    ):
        """Accept every pending UNAFFILIATED_EMAIL invitation sharing this invitation's token in one transaction."""
        invitations = AffiliationInvitationModel.find_pending_invitations_by_token(
            affiliation_invitation.token, AffiliationInvitationType.UNAFFILIATED_EMAIL.value
        ) or [affiliation_invitation]
        entity_ids = list(dict.fromkeys(invitation.entity_id for invitation in invitations))

        if len(invitations) == 1 and AffiliationModel.find_affiliations_by_entity_id(entity_ids[0]):
            raise BusinessException(Error.AFFILIATION_ALREADY_EXISTS, None)

        affiliations = {
            affiliation.entity_id: affiliation
            for affiliation in AffiliationModel.query.filter(
                AffiliationModel.org_id == org_id, AffiliationModel.entity_id.in_(entity_ids)
            ).all()
        }
        new_entity_ids = [entity_id for entity_id in entity_ids if entity_id not in affiliations]
        for entity_id in new_entity_ids:
            affiliations[entity_id] = AffiliationModel(org_id=org_id, entity_id=entity_id, certified_by_name=None)
            db.session.add(affiliations[entity_id])
        db.session.flush()  # assigns ids to the new affiliations

        accepted_status = InvitationStatusModel.get_status_by_code(InvitationStatus.ACCEPTED.value)
        accepted_date = datetime.now()
        for invitation in invitations:
            # from_org_id was empty until now, because the accepting org wasn't known when the invitation was sent.
            invitation.from_org_id = org_id
            AffiliationInvitation._set_accepted(
                invitation, affiliations[invitation.entity_id].id, user, accepted_status, accepted_date
            )

        AffiliationInvitationModel.query.filter(
            AffiliationInvitationModel.entity_id.in_(entity_ids),
            AffiliationInvitationModel.type == AffiliationInvitationType.UNAFFILIATED_EMAIL.value,
            AffiliationInvitationModel.invitation_status_code == InvitationStatus.PENDING.value,
            AffiliationInvitationModel.id.notin_([invitation.id for invitation in invitations]),
        ).update(
            {AffiliationInvitationModel.invitation_status_code: InvitationStatus.EXPIRED.value},
            synchronize_session=False,
        )
        db.session.commit()

        # Mapping and email only for businesses newly affiliated to this org.
        newly_affiliated = [invitation for invitation in invitations if invitation.entity_id in new_entity_ids]
        if newly_affiliated and flags.is_on("enable-entity-mapping", default=False) is True:
            EntityMappingService.populate_entity_mappings_for_identifiers(
                [invitation.entity.business_identifier for invitation in newly_affiliated]
            )
        recipient_email = (
            AffiliationInvitation.get_affiliation_confirmation_recipients(affiliation_invitation, user)
            if newly_affiliated
            else None
        )
        if recipient_email and len(invitations) > 1:
            AffiliationInvitation._send_batch_confirmation_email(invitations, org_id, recipient_email, accepted_date)
        elif recipient_email:
            AffiliationService.send_affiliation_confirmation_email(
                newly_affiliated[0].entity, newly_affiliated[0], recipient_email
            )

        result = AffiliationInvitation(affiliation_invitation)
        result.accepted_count = len(invitations)
        return result

    @staticmethod
    def _is_batch_invitation(affiliation_invitation: AffiliationInvitationModel) -> bool:
        """Return True if the invitation shares its token with other invitations (sent by the batch endpoint)."""
        return (
            affiliation_invitation.type == AffiliationInvitationType.UNAFFILIATED_EMAIL.value
            and bool(affiliation_invitation.token)
            and AffiliationInvitationModel.query.filter_by(token=affiliation_invitation.token).count() > 1
        )

    @staticmethod
    def _send_batch_confirmation_email(
        invitations: list[AffiliationInvitationModel], org_id: int, recipient_email: str, completion_date: datetime
    ):
        """Send the confirmation email for a batch accept. The mailer decides the template used by business count."""
        mailer_data = BatchConfirmationEmailData(
            email_addresses=recipient_email,
            business_count=len(invitations),
            office_email=invitations[0].recipient_email,
            account_number=org_id,
            account_name=OrgModel.find_by_org_id(org_id).name,
            context_url=f"{current_app.config.get('BC_REGISTRY_HOME_URL')}login",
            completion_date=completion_date,
        )
        publish_to_mailer(
            notification_type=QueueMessageType.AFFILIATION_CONFIRMATION_EMAIL.value,
            data=mailer_data.to_dict(),
        )

    @staticmethod
    def get_affiliation_confirmation_recipients(
        affiliation_invitation: AffiliationInvitationModel, user: UserService = None
    ):
        """Get the recipients of the affiliation confirmation email."""
        current_app.logger.debug("<get_affiliation_confirmation_recipients")
        user_model = None
        # For email and request types, the sender will get the confirmation email when it has been accepted.
        if affiliation_invitation.type in (
            AffiliationInvitationType.EMAIL.value,
            AffiliationInvitationType.REQUEST.value,
        ):
            user_model = UserModel.find_by_id(affiliation_invitation.sender_id)
        # For unaffiliated email type, the current user is accepting the invitation..
        elif affiliation_invitation.type == AffiliationInvitationType.UNAFFILIATED_EMAIL.value:
            user_model = user._model

        if user_model and user_model.contacts:
            return user_model.contacts[0].contact.email

        current_app.logger.debug(">get_affiliation_confirmation_recipients - has no recipients")
        return None

    @classmethod
    def get_all_invitations_with_details_related_to_org(
        cls, org_id: int, search_filter: AffiliationInvitationSearch
    ) -> list[dict]:
        """Get affiliation invitations for from org and for to org."""
        affiliation_invitations = AffiliationInvitationModel.find_all_related_to_org(
            org_id=org_id, search_filter=search_filter
        )

        filtered_affiliation_invitations = AffiliationInvitation._filter_request_invites_role_based(
            affiliation_invitation_models=affiliation_invitations, org_id=org_id
        )

        return cls.affiliation_invitations_to_dict_list(filtered_affiliation_invitations)

    @staticmethod
    def refuse_affiliation_invitation(invitation_id: int, user: UserService):
        """Set affiliation invitation to FAILED state (refusing authorization for affiliation)."""
        invitation: AffiliationInvitationModel = AffiliationInvitationModel.find_invitation_by_id(invitation_id)
        if not invitation:
            raise BusinessException(Error.DATA_NOT_FOUND, None)

        if not invitation.status == InvitationStatus.PENDING.value:
            raise BusinessException(Error.INVALID_AFFILIATION_INVITATION_STATE, None)

        invitation.invitation_status_code = InvitationStatus.FAILED.value
        invitation.approver_id = user.identifier
        invitation.save()

        AffiliationInvitation.send_affiliation_invitation_authorization_email(
            affiliation_invitation=invitation, is_authorized=False
        )

        return AffiliationInvitation(invitation)

    @staticmethod
    def check_auth_for_invitation(
        invitation: AffiliationInvitationModel = None,
        invitation_type: AffiliationInvitationType = None,
        from_org_id: int = None,
        action: AffiliationInvitationAction = None,
    ):
        """Check if the user has the right to perform the action on the invitation."""
        invitation_type = invitation_type or AffiliationInvitationType.from_value(invitation.type)
        from_org_id = from_org_id or invitation.from_org_id
        match invitation_type:
            case AffiliationInvitationType.REQUEST | AffiliationInvitationType.EMAIL:
                check_auth(org_id=from_org_id, one_of_roles=(ADMIN, COORDINATOR, USER, STAFF))
            case AffiliationInvitationType.UNAFFILIATED_EMAIL:
                if action != AffiliationInvitationAction.DELETE:
                    raise BusinessException(Error.INVALID_AFFILIATION_INVITATION_TYPE, None)
                check_auth(org_id=from_org_id, one_of_roles=(ADMIN, COORDINATOR, USER, STAFF))
            case _:
                raise BusinessException(Error.INVALID_AFFILIATION_INVITATION_TYPE, None)

    @staticmethod
    @user_context
    def send_unaffiliated_email_invitation(
        entity: EntityService, is_reminder: bool = False, send_email: bool = True, **kwargs
    ):
        """Send an UNAFFILIATED_EMAIL affiliation invitation to entity contact. SYSTEM access only.

        If a pending invitation already exists for the same email, update it and resend.
        If the email has changed, create a new invitation row.
        send_email=False: create/refresh and tokenize only, the caller delivers the link.
        """
        user_from_context: UserContext = kwargs["user_context"]
        if AffiliationModel.find_affiliations_by_entity_id(entity.identifier):
            raise BusinessException(Error.AFFILIATION_ALREADY_EXISTS, None)

        contact = entity.get_contact()
        if not contact or not contact.email:
            raise BusinessException(Error.INVALID_BUSINESS_EMAIL, None)

        existing = AffiliationInvitationModel.query.filter_by(
            entity_id=entity.identifier,
            recipient_email=contact.email,
            type=AffiliationInvitationType.UNAFFILIATED_EMAIL.value,
            invitation_status_code=InvitationStatus.PENDING.value,
        ).first()

        additional_message = "This business was migrated and requires account affiliation."
        if is_reminder:
            additional_message = f"Reminder: {additional_message}"

        if existing:
            affiliation_invitation = existing
            affiliation_invitation.sent_date = datetime.now(tz=UTC)
            affiliation_invitation.additional_message = additional_message
        else:
            invitation_info = {
                "entityId": entity.identifier,
                "recipientEmail": contact.email,
                "type": AffiliationInvitationType.UNAFFILIATED_EMAIL.value,
                "additionalMessage": additional_message,
            }
            affiliation_invitation = AffiliationInvitationModel.create_from_dict(invitation_info, user_id=None)

        confirmation_token = AffiliationInvitation.generate_confirmation_token(
            affiliation_invitation_id=affiliation_invitation.id,
            from_org_id=None,
            to_org_id=None,
            business_identifier=entity.business_identifier,
        )
        affiliation_invitation.token = confirmation_token
        # Informational only; acceptance checks UNAFFILIATED_ACCEPT_LOGIN_SOURCES, not this value.
        affiliation_invitation.login_source = LoginSource.BCSC.value
        affiliation_invitation.save()

        if send_email:
            AffiliationInvitation._publish_unaffiliated_email(
                entity, affiliation_invitation, contact.email, is_reminder, user_from_context
            )

        # Note this has token response
        return AffiliationInvitation(affiliation_invitation)

    @staticmethod
    def send_unaffiliated_email_invitations(business_identifiers: list[str], is_reminder: bool = False):
        """Send UNAFFILIATED_EMAIL invitations for many businesses, one email per contact email.

        A contact with one business gets the existing single-business invitation. A contact with several gets one
        invitation row per business, all sharing a token and email.
        Returns one {identifier, status, recipientEmail} result per identifier.
        """
        results, entities_by_email = AffiliationInvitation._group_unaffiliated_by_contact_email(business_identifiers)

        for email, email_entities in entities_by_email.items():
            entity_list = list(email_entities.values())
            if len(entity_list) == 1:
                status = "SENT"
                try:
                    AffiliationInvitation.send_unaffiliated_email_invitation(
                        EntityService(entity_list[0]), is_reminder=is_reminder
                    )
                except BusinessException as exception:
                    current_app.logger.exception(
                        f"Unaffiliated invitation failed for {entity_list[0].business_identifier}: {exception.code}"
                    )
                    status = "FAILED"
            else:
                AffiliationInvitation._send_shared_unaffiliated_invitation(entity_list, email, is_reminder)
                status = "SENT"
            for entity in entity_list:
                results[entity.business_identifier] = {"status": status, "recipientEmail": email}

        return [{"identifier": identifier, **results[identifier]} for identifier in dict.fromkeys(business_identifiers)]

    @staticmethod
    def _group_unaffiliated_by_contact_email(business_identifiers: list[str]):
        """Look up the businesses in bulk and group the ones that can be invited by contact email.

        Returns (results, entities_by_email): results holds the identifiers that can't be invited, with their status.
        """
        entities = {
            entity.business_identifier: entity
            for entity in EntityModel.query.filter(EntityModel.business_identifier.in_(business_identifiers)).all()
        }
        entity_ids = [entity.id for entity in entities.values()]
        affiliated_entity_ids = {
            affiliation.entity_id
            for affiliation in AffiliationModel.query.filter(AffiliationModel.entity_id.in_(entity_ids)).all()
        }
        contacts = {}
        for contact_link in (
            ContactLinkModel.query.filter(ContactLinkModel.entity_id.in_(entity_ids))
            .order_by(ContactLinkModel.id)
            .all()
        ):
            contacts.setdefault(contact_link.entity_id, contact_link.contact)

        results, entities_by_email = {}, {}
        for business_identifier in business_identifiers:
            entity = entities.get(business_identifier)
            contact = contacts.get(entity.id) if entity else None
            if not entity:
                results[business_identifier] = {"status": "NOT_FOUND"}
            elif entity.id in affiliated_entity_ids:
                results[business_identifier] = {"status": "ALREADY_AFFILIATED"}
            elif not contact or not contact.email:
                results[business_identifier] = {"status": "NO_EMAIL"}
            else:
                entities_by_email.setdefault(contact.email, {})[entity.id] = entity

        return results, entities_by_email

    @staticmethod
    def _send_shared_unaffiliated_invitation(entities: list[EntityModel], email: str, is_reminder: bool):
        """Create or refresh a pending invitation per business for this email.

        Pending invitations for these businesses and this email are refreshed, as the single-business send does.
        The token is signed with the first invitation's id.
        """
        additional_message = "This business was migrated and requires account affiliation."
        if is_reminder:
            additional_message = f"Reminder: {additional_message}"

        existing = {}
        for invitation in (
            AffiliationInvitationModel.query.filter(
                AffiliationInvitationModel.entity_id.in_([entity.id for entity in entities]),
                AffiliationInvitationModel.recipient_email == email,
                AffiliationInvitationModel.type == AffiliationInvitationType.UNAFFILIATED_EMAIL.value,
                AffiliationInvitationModel.invitation_status_code == InvitationStatus.PENDING.value,
            )
            .order_by(AffiliationInvitationModel.id)
            .all()
        ):
            existing.setdefault(invitation.entity_id, invitation)

        sent_date = datetime.now(tz=UTC)
        default_status = InvitationStatusModel.get_default_status()
        invitations = []
        for entity in entities:
            if not (invitation := existing.get(entity.id)):
                invitation = AffiliationInvitationModel(
                    entity_id=entity.id,
                    recipient_email=email,
                    type=AffiliationInvitationType.UNAFFILIATED_EMAIL.value,
                    invitation_status=default_status,
                )
                db.session.add(invitation)
            invitation.sent_date = sent_date
            invitation.additional_message = additional_message
            invitation.login_source = LoginSource.BCSC.value
            invitations.append(invitation)
        db.session.flush()  # assigns ids to the new invitations

        token = AffiliationInvitation.generate_confirmation_token(
            affiliation_invitation_id=invitations[0].id,
            from_org_id=None,
            to_org_id=None,
            business_identifier=entities[0].business_identifier,
        )
        for invitation in invitations:
            invitation.token = token
        db.session.commit()

        mailer_data = UnaffiliatedBatchEmailInvitationData(
            email_addresses=email,
            business_count=len(invitations),
            token=token,
            context_url=AffiliationInvitation.build_unaffiliated_context_url(token),
            expiry_date=invitations[0].expires_on,
            is_reminder=is_reminder,
        )
        publish_to_mailer(
            notification_type=QueueMessageType.AFFILIATION_INVITATION_UNAFFILIATED_EMAIL.value,
            data=mailer_data.to_dict(),
        )

    @staticmethod
    def build_unaffiliated_context_url(token: str, preset: str | None = "bcscUser") -> str:
        """Return the registry-home SAF entry link carrying the invitation token.

        preset selects the registry-home login page variant (bcscUser = BC Services Card only).
        None/empty omits it so the default login page (all identity providers) is shown.
        """
        registry_home_url = current_app.config.get("REGISTRY_HOME_URL")
        preset_param = f"preset={preset}&" if preset else ""
        return f"{registry_home_url}?{preset_param}token={token}"

    @staticmethod
    def _publish_unaffiliated_email(
        entity: EntityService,
        affiliation_invitation: AffiliationInvitationModel,
        recipient_email: str,
        is_reminder: bool,
        user_from_context: UserContext,
    ):
        """Resolve the business name and publish the UNAFFILIATED_EMAIL mailer message."""
        business_name = entity.name
        if not user_from_context.has_role(Role.SKIP_UNAFFILIATED_BUSINESS_CHECK.value):
            token = RestService.get_service_account_token(
                config_id="ENTITY_SVC_CLIENT_ID",
                config_secret="ENTITY_SVC_CLIENT_SECRET",  # noqa: S106
            )
            business = AffiliationInvitation._get_business_details(entity.business_identifier, token)
            business_name = business["business"]["legalName"]
            if business["business"]["legalType"] in ["SP", "GP"]:
                business_name = AffiliationInvitation.get_business_name_from_alternative_name(
                    business, business_name, entity.business_identifier
                )

        mailer_data = UnaffiliatedEmailInvitationData(
            business_name=business_name,
            email_addresses=recipient_email,
            business_identifier=entity.business_identifier,
            token=affiliation_invitation.token,
            context_url=AffiliationInvitation.build_unaffiliated_context_url(affiliation_invitation.token),
            expiry_date=affiliation_invitation.expires_on,
            is_reminder=is_reminder,
        )
        publish_to_mailer(
            notification_type=QueueMessageType.AFFILIATION_INVITATION_UNAFFILIATED_EMAIL.value,
            data=mailer_data.to_dict(),
        )
