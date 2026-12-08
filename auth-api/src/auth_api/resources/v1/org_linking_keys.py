# Copyright © 2026 Province of British Columbia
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
"""API endpoints for managing linking keys for an org."""

from http import HTTPStatus

from flask import Blueprint, request
from flask_cors import cross_origin

from auth_api.exceptions import BusinessException
from auth_api.exceptions.errors import Error
from auth_api.schemas import AccountLinkingKeySchema
from auth_api.schemas import utils as schema_utils
from auth_api.services import Org as OrgService
from auth_api.services.account_linking_key import AccountLinkingKey as AccountLinkingKeyService
from auth_api.services.flags import flags
from auth_api.utils.auth import jwt as _jwt
from auth_api.utils.endpoints_enums import EndpointEnum
from auth_api.utils.enums import LinkingKeyPatchActions
from auth_api.utils.roles import ADMIN, COORDINATOR, USER, Role
from auth_api.utils.user_context import UserContext, user_context

bp = Blueprint("LINKING_KEYS", __name__, url_prefix=EndpointEnum.API_V1.value)

_OWNER_ROLES = (COORDINATOR, ADMIN)


@bp.before_request
def _check_feature_enabled():
    if flags.is_on("disable-account-linking", default=False):
        return {"message": "Account linking is not available."}, HTTPStatus.NOT_IMPLEMENTED


@bp.route("/orgs/<int:org_id>/linking-keys", methods=["GET", "OPTIONS"])
@cross_origin(origins="*", methods=["GET", "POST"])
@_jwt.has_one_of_roles([Role.ACCOUNT_HOLDER.value, Role.STAFF_MANAGE_ACCOUNTS.value])
def get_linking_keys(org_id):
    """List all active linking keys for the org (key values are never returned)."""
    org = OrgService.find_by_org_id(org_id, allowed_roles=(*_OWNER_ROLES, USER))
    if org is None:
        return {"message": "The requested organization could not be found."}, HTTPStatus.NOT_FOUND
    records = AccountLinkingKeyService.get_all(org_id)
    return {"linkingKeys": AccountLinkingKeySchema(exclude=["linking_key"], many=True).dump(records)}, HTTPStatus.OK


@bp.route("/orgs/<int:org_id>/linking-keys", methods=["POST"])
@cross_origin(origins="*")
@_jwt.has_one_of_roles([Role.ACCOUNT_HOLDER.value, Role.STAFF_MANAGE_ACCOUNTS.value])
def post_linking_key(org_id):
    """Generate a new linking key for the org. Returns the key value once on creation."""
    request_json = request.get_json()
    valid_format, errors = schema_utils.validate(request_json, "linking_key")
    if not valid_format:
        return {"message": schema_utils.serialize(errors)}, HTTPStatus.BAD_REQUEST
    org = OrgService.find_by_org_id(org_id, allowed_roles=_OWNER_ROLES)
    if org is None:
        return {"message": "The requested organization could not be found."}, HTTPStatus.NOT_FOUND
    try:
        record = AccountLinkingKeyService.generate(
            org_id, request_json.get("vendorAccountId"), request_json.get("redirectUrl")
        )
    except BusinessException as exception:
        return {"code": exception.code, "message": exception.message}, exception.status_code
    return AccountLinkingKeySchema().dump(record), HTTPStatus.CREATED


@bp.route("/orgs/<int:org_id>/linking-keys/<int:key_id>", methods=["DELETE"])
@cross_origin(origins="*")
@_jwt.has_one_of_roles([Role.ACCOUNT_HOLDER.value])
def delete_linking_key(org_id, key_id):
    """Revoke a specific linking key by ID (soft delete). Admin/Coordinator only."""
    org = OrgService.find_by_org_id(org_id, allowed_roles=_OWNER_ROLES)
    if org is None:
        return {"message": "The requested organization could not be found."}, HTTPStatus.NOT_FOUND
    found = AccountLinkingKeyService.revoke(key_id, org_id)
    if not found:
        return {}, HTTPStatus.NOT_FOUND
    return {}, HTTPStatus.OK


@bp.route("/orgs/<int:org_id>/linking-keys/<int:key_id>", methods=["PATCH"])
@cross_origin(origins="*")
@_jwt.has_one_of_roles([Role.ACCOUNT_HOLDER.value, Role.STAFF_MANAGE_ACCOUNTS.value])
def patch_linking_key(org_id, key_id):
    """Perform an action on a linking key."""
    org = OrgService.find_by_org_id(org_id, allowed_roles=_OWNER_ROLES)
    if org is None:
        return {"message": "The requested organization could not be found."}, HTTPStatus.NOT_FOUND
    request_json = request.get_json()
    if request_json.get("action") != LinkingKeyPatchActions.EXTEND.value:
        return {
            "code": Error.PATCH_INVALID_ACTION.name,
            "message": Error.PATCH_INVALID_ACTION.message,
        }, HTTPStatus.BAD_REQUEST
    try:
        # Only supporting extend right now.
        record = AccountLinkingKeyService.extend(key_id, org_id)
    except BusinessException as exception:
        return {"code": exception.code, "message": exception.message}, exception.status_code
    if not record:
        return {}, HTTPStatus.NOT_FOUND
    return AccountLinkingKeySchema(exclude=["linking_key"]).dump(record), HTTPStatus.OK


@bp.route("/linking-keys/bind", methods=["POST"])
@cross_origin(origins="*")
@_jwt.has_one_of_roles([Role.ACCOUNT_HOLDER.value])
@user_context
def bind_linking_key(**kwargs):
    """Bind a PENDING linking key to the calling vendor's account.

    The vendor supplies the key value and the source account ID (lawfirm).
    The vendor account ID is taken from the JWT Account-Id claim.
    On success the key transitions from PENDING to ACTIVE.
    """
    user: UserContext = kwargs["user_context"]
    vendor_account_id = user.account_id_claim
    if not vendor_account_id:
        return {"message": "Account-Id is required in the token."}, HTTPStatus.BAD_REQUEST

    request_json = request.get_json()
    valid_format, errors = schema_utils.validate(request_json, "linking_key_bind")
    if not valid_format:
        return {"message": schema_utils.serialize(errors)}, HTTPStatus.BAD_REQUEST

    record = AccountLinkingKeyService.bind(
        key=request_json["linkingKey"],
        vendor_account_id=int(vendor_account_id),
    )
    if not record:
        return {"message": "Linking key not found or is not in a bindable state."}, HTTPStatus.NOT_FOUND

    return AccountLinkingKeySchema(exclude=["linking_key"]).dump(record), HTTPStatus.OK


@bp.route("/linking-keys/validate", methods=["GET", "OPTIONS"])
@cross_origin(origins="*", methods=["GET"])
@_jwt.has_one_of_roles([Role.ACCOUNT_HOLDER.value])
@user_context
def validate_linking_key(**kwargs):
    """Return the ACTIVE linking key details if it is bound to the calling vendor account."""
    user: UserContext = kwargs["user_context"]
    if not user.linking_key or not user.account_id_claim:
        return {"message": "Account-Linking-Key header and Account-Id claim are required."}, HTTPStatus.BAD_REQUEST

    record = AccountLinkingKeyService.validate(user.linking_key, int(user.account_id_claim))
    if not record:
        return {"message": "Invalid or unauthorized linking key."}, HTTPStatus.FORBIDDEN

    return AccountLinkingKeySchema(exclude=["linking_key"]).dump(record), HTTPStatus.OK
