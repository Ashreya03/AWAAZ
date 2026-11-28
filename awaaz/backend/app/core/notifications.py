from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.entities import Notification, NotificationPreference


class ChannelProvider(Protocol):
    def send(self, destination: str, message: str) -> str:
        """Return a provider-confirmed delivery id/status; raise on failure."""


class UnconfiguredProvider:
    def send(self, destination: str, message: str) -> str:
        raise RuntimeError("External notification delivery is not configured.")


def create_in_app_notification(
    db: Session,
    user_id: UUID,
    complaint_id: UUID | None,
    event_type: str,
    content: str,
) -> None:
    preference = db.query(NotificationPreference).filter_by(user_id=user_id).one_or_none()
    if preference and not preference.in_app_enabled:
        return
    if preference and preference.event_types and event_type not in preference.event_types:
        return
    db.add(
        Notification(
            user_id=user_id,
            complaint_id=complaint_id,
            event_type=event_type,
            content=content[:240],
            provider_status="in_app_only",
        )
    )
