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
"""This model manages an Affiliation Invitation item in the Auth Service."""

from datetime import datetime, timedelta

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String, or_
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import joinedload, relationship

from auth_api.config import get_named_config
from auth_api.utils.enums import AffiliationInvitationType as AffiliationInvitationTypeEnum
from auth_api.utils.enums import InvitationStatus as InvitationStatuses

from .affiliation_invitation_type import AffiliationInvitationType
from .base_model import BaseModel
from .dataclass import AffiliationInvitationSearch
from .db import db
from .invite_status import InvitationStatus


class AffiliationInvitation(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Model for an Affiliation Invitation record."""

    __tablename__ = "affiliation_invitations"
    __table_args__ = (
        # Speeds up finding PENDING invitations for a recipient email, used when batch-sending
        # unaffiliated invitations to reuse an existing token per contact.
        Index("ix_affiliation_invitations_recipient_email_status", "recipient_email", "invitation_status_code"),
    )

    id = Column(Integer, primary_key=True)
    from_org_id = Column(ForeignKey("orgs.id"), nullable=True, index=True)
    to_org_id = Column(ForeignKey("orgs.id"), nullable=True, index=True)
    entity_id = Column(ForeignKey("entities.id"), nullable=False, index=True)
    affiliation_id = Column(ForeignKey("affiliations.id"), nullable=True, index=True)
    sender_id = Column(ForeignKey("users.id"), nullable=True)
    approver_id = Column(ForeignKey("users.id"), nullable=True)
    recipient_email = Column(String(8000), nullable=True)
    sent_date = Column(DateTime, nullable=False)
    accepted_date = Column(DateTime, nullable=True)
    # stores the affiliation invitation token; one token can be shared by a batch of invitations
    token = Column(String(100), nullable=True, index=True)
    login_source = Column(String(20), nullable=True)
    invitation_status_code = Column(ForeignKey("invitation_statuses.code"), nullable=False, default="PENDING")
    type = Column(ForeignKey("affiliation_invitation_types.code"), nullable=False, default="EMAIL")
    additional_message = Column(String(4000), nullable=True)
    is_deleted = Column(Boolean(), default=False)

    invitation_status = relationship("InvitationStatus", foreign_keys=[invitation_status_code])
    sender = relationship("User", foreign_keys=[sender_id])
    entity = relationship("Entity", foreign_keys=[entity_id], lazy="select")
    from_org = relationship("Org", foreign_keys=[from_org_id], lazy="select")
    to_org = relationship("Org", foreign_keys=[to_org_id], lazy="select")
    affiliation = relationship("Affiliation", foreign_keys=[affiliation_id], lazy="select")

    def _get_expiry_minutes(self):
        """Get expiry minutes based on invitation type."""
        config = get_named_config()
        if self.type == AffiliationInvitationTypeEnum.UNAFFILIATED_EMAIL.value:
            return int(config.UNAFFILIATED_EMAIL_TOKEN_EXPIRY_PERIOD_MINS)
        return int(config.AFFILIATION_TOKEN_EXPIRY_PERIOD_MINS)

    @hybrid_property
    def expires_on(self):
        """Calculate the expiry date based on the config value."""
        if self.invitation_status_code == InvitationStatuses.PENDING.value:
            expiry_minutes = self._get_expiry_minutes()
            expiry_datetime = self.sent_date + timedelta(minutes=expiry_minutes)

            # set expiry to end of day if type is UNAFFILIATED_EMAIL
            if self.type == AffiliationInvitationTypeEnum.UNAFFILIATED_EMAIL.value:
                return expiry_datetime.replace(hour=23, minute=59, second=59)

            return expiry_datetime
        return None

    @hybrid_property
    def status(self):
        """Calculate the status based on the config value."""
        # if type is REQUEST do not expire (only cancel through todo)
        if self.type == AffiliationInvitationTypeEnum.REQUEST.value:
            return self.invitation_status_code

        if self.invitation_status_code == InvitationStatuses.PENDING.value:
            if self.expires_on and datetime.now() >= self.expires_on:
                return InvitationStatuses.EXPIRED.value
        return self.invitation_status_code

    @classmethod
    def create_from_dict(cls, invitation_info: dict, user_id, affiliation_id=None):
        """Create a new Invitation from the provided dictionary."""
        if not invitation_info:
            return None

        affiliation_invitation = AffiliationInvitation()
        affiliation_invitation.sender_id = user_id
        affiliation_invitation.affiliation_id = affiliation_id
        affiliation_invitation.from_org_id = invitation_info.get("fromOrgId")
        affiliation_invitation.to_org_id = invitation_info.get("toOrgId")
        affiliation_invitation.entity_id = invitation_info["entityId"]
        affiliation_invitation.recipient_email = invitation_info.get("recipientEmail")
        affiliation_invitation.sent_date = datetime.now()
        affiliation_invitation.type = invitation_info.get("type")
        affiliation_invitation.invitation_status = InvitationStatus.get_default_status()
        affiliation_invitation.additional_message = invitation_info.get("additionalMessage", None)

        if affiliation_invitation.type is None:
            affiliation_invitation.type = AffiliationInvitationType.get_default_type().code

        affiliation_invitation.save()
        return affiliation_invitation

    @classmethod
    def filter_by(cls, search_filter: AffiliationInvitationSearch, query=None) -> list:
        """Filter list of Affiliation Invitations by provided filters. At least one filter needs to be provided."""
        filter_set = False

        if query:
            results = query
            filter_set = True
        else:
            results = db.session.query(AffiliationInvitation)

        if search_filter.from_org_id:
            results = results.filter(AffiliationInvitation.from_org_id == int(search_filter.from_org_id))
            filter_set = True

        if search_filter.to_org_id:
            to_org_id = int(search_filter.to_org_id) if search_filter.to_org_id not in ["NaN", ""] else -1
            results = results.filter(AffiliationInvitation.to_org_id == to_org_id)
            filter_set = True

        if search_filter.sender_id:
            results = results.filter(AffiliationInvitation.sender_id == int(search_filter.sender_id))
            filter_set = True

        if search_filter.approver_id:
            results = results.filter(AffiliationInvitation.approver_id == int(search_filter.approver_id))
            filter_set = True

        if search_filter.entity_id:
            results = results.filter(AffiliationInvitation.entity_id == int(search_filter.entity_id))
            filter_set = True

        if search_filter.affiliation_id:
            results = results.filter(AffiliationInvitation.affiliation_id == int(search_filter.affiliation_id))
            filter_set = True

        if search_filter.status_codes:
            results = results.filter(AffiliationInvitation.invitation_status_code.in_(search_filter.status_codes))  # pylint: disable=no-member
            filter_set = True

        if search_filter.invitation_types:
            results = results.filter(AffiliationInvitation.type.in_(search_filter.invitation_types))
            filter_set = True

        results = results.filter(AffiliationInvitation.is_deleted == search_filter.is_deleted)

        if not filter_set:
            raise ValueError("At least one filter has to be set!")

        # entity, from_org, and to_org are lazy="select" by default. Without eager loading,
        # serializing N invitations fires 3N extra SELECTs — one per relationship per row.
        return results.options(
            joinedload(AffiliationInvitation.entity),
            joinedload(AffiliationInvitation.from_org),
            joinedload(AffiliationInvitation.to_org),
        ).all()

    @classmethod
    def find_invitation_by_id(cls, invitation_id: int):
        """Find an affiliation invitation record that matches the id."""
        # Eagerly load entity, from_org, and to_org so the PATCH handler and
        # send_affiliation_invitation (which accesses entity.business_identifier and org fields)
        # don't each trigger a separate lazy SELECT after the initial fetch.
        return (
            db.session.query(AffiliationInvitation)
            .filter(AffiliationInvitation.id == int(invitation_id or -1))
            .options(
                joinedload(AffiliationInvitation.entity),
                joinedload(AffiliationInvitation.from_org),
                joinedload(AffiliationInvitation.to_org),
            )
            .first()
        )

    @classmethod
    def find_pending_invitations_by_token(cls, token: str, invitation_type: str) -> list:
        """Find all pending, non-deleted affiliation invitations of a type that share a token."""
        if not token:
            return []
        return (
            db.session.query(AffiliationInvitation)
            .filter(
                AffiliationInvitation.token == token,
                AffiliationInvitation.type == invitation_type,
                AffiliationInvitation.invitation_status_code == InvitationStatuses.PENDING.value,
                AffiliationInvitation.is_deleted.isnot(True),
            )
            .options(joinedload(AffiliationInvitation.entity))
            .order_by(AffiliationInvitation.id)
            .all()
        )

    @classmethod
    def find_invitations_from_org(cls, org_id: int, status=None):
        """Find all affiliation invitations sent from a specific org filtered by status."""
        results = db.session.query(AffiliationInvitation).filter(AffiliationInvitation.from_org_id == int(org_id or -1))
        return results.filter(AffiliationInvitation.status == status.value).all() if status else results.all()

    @classmethod
    def find_invitations_to_org(cls, org_id: int, status=None):
        """Find all affiliation invitations sent to a specific org filtered by status."""
        results = db.session.query(AffiliationInvitation).filter(AffiliationInvitation.to_org_id == int(org_id or -1))
        return results.filter(AffiliationInvitation.status == status.value).all() if status else results.all()

    @classmethod
    def find_invitations_by_entity(cls, entity_id: int, status=None):
        """Find all affiliation invitations sent for specific entity filtered by status."""
        results = db.session.query(AffiliationInvitation).filter(
            AffiliationInvitation.entity_id == int(entity_id or -1)
        )
        return results.filter(AffiliationInvitation.status == status.value).all() if status else results.all()

    @classmethod
    def find_invitations_by_affiliation(cls, affiliation_id: int):
        """Find all affiliation invitations associated to an affiliation."""
        return cls.query.filter_by(affiliation_id=int(affiliation_id or -1)).all()

    @staticmethod
    def find_invitations_by_org_entity_ids(from_org_id: int, entity_id: int):
        """Find all affiliation invitation for org and entity ids."""
        return (
            db.session.query(AffiliationInvitation)
            .filter(AffiliationInvitation.from_org_id == int(from_org_id or -1))
            .filter(AffiliationInvitation.entity_id == int(entity_id or -1))
            .filter(
                or_(
                    AffiliationInvitation.invitation_status_code == InvitationStatuses.PENDING.value,
                    AffiliationInvitation.invitation_status_code == InvitationStatuses.ACCEPTED.value,
                )
            )
            .all()
        )

    def update_invitation_as_retried(self, sender_id: int):
        """Update this affiliation invitation with the new data."""
        self.sender_id = sender_id
        self.sent_date = datetime.now()
        self.invitation_status = InvitationStatus.get_default_status()
        self.save()
        return self

    def set_status(self, new_status_code: str):
        """Set status of the Affiliation Invitation to provided status code."""
        self.invitation_status = InvitationStatus.get_status_by_code(new_status_code)
        self.save()
        return self

    @classmethod
    def find_all_related_to_org(cls, org_id: int, search_filter=None):
        """Return all affiliation invitations that are related to the org (from org or to org) filtered by statuses."""
        if search_filter is None:
            search_filter = AffiliationInvitationSearch()
        query = db.session.query(AffiliationInvitation).filter(
            or_(
                AffiliationInvitation.to_org_id == int(org_id or -1),
                AffiliationInvitation.from_org_id == int(org_id or -1),
            )
        )

        return cls.filter_by(search_filter=search_filter, query=query)
