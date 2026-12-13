import os
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response, status
from sqlmodel import select

from synapsecore.auth import CurrentDep
from synapsecore.db import SessionDep
from synapsecore.schemas import (
    PushSubscribeBody,
    PushUnsubscribeBody,
    ReminderBody,
    ReminderView,
    VapidKey,
)
from synapsecore.tables import PushSubscription, ReminderState

router = APIRouter(prefix="/v1", tags=["push"])


@router.get("/push/vapid", response_model=VapidKey)
def vapid_public_key() -> VapidKey:
    key = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reminders are not configured",
        )
    return VapidKey(publicKey=key)


@router.post("/push/subscribe", status_code=status.HTTP_204_NO_CONTENT)
def subscribe(
    body: PushSubscribeBody, current: CurrentDep, session: SessionDep
) -> Response:
    now = datetime.now(timezone.utc)
    row = session.get(PushSubscription, body.endpoint)
    if row is None:
        session.add(
            PushSubscription(
                endpoint=body.endpoint,
                user_id=current.user.id,
                p256dh=body.p256dh,
                auth=body.auth,
                created_at=now,
            )
        )
    else:
        row.user_id = current.user.id
        row.p256dh = body.p256dh
        row.auth = body.auth
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/push/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe(
    body: PushUnsubscribeBody, current: CurrentDep, session: SessionDep
) -> Response:
    row = session.get(PushSubscription, body.endpoint)
    if row is not None and row.user_id == current.user.id:
        session.delete(row)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/reminders", response_model=ReminderView)
def put_reminders(
    body: ReminderBody, current: CurrentDep, session: SessionDep
) -> ReminderView:
    now = datetime.now(timezone.utc)
    row = session.get(ReminderState, current.user.id)
    if row is None:
        row = ReminderState(user_id=current.user.id, updated_at=now)
        session.add(row)
    row.next_practice_due = body.nextPracticeDue
    row.next_review_due = body.nextReviewDue
    row.practice_waiting = body.practiceWaiting
    row.review_waiting = body.reviewWaiting
    row.timezone = body.timezone
    row.study_hour_minutes = body.studyHourMinutes
    row.updated_at = now
    return _view(row)


@router.get("/reminders", response_model=ReminderView)
def get_reminders(current: CurrentDep, session: SessionDep) -> ReminderView:
    row = session.get(ReminderState, current.user.id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No reminder snapshot yet"
        )
    return _view(row)


def list_subscribed_states(session) -> list[tuple[ReminderState, list[PushSubscription]]]:
    states = list(session.exec(select(ReminderState)).all())
    subs = list(session.exec(select(PushSubscription)).all())
    by_user: dict[str, list[PushSubscription]] = {}
    for sub in subs:
        by_user.setdefault(sub.user_id, []).append(sub)
    return [(state, by_user.get(state.user_id, [])) for state in states]


def _view(row: ReminderState) -> ReminderView:
    return ReminderView(
        nextPracticeDue=row.next_practice_due,
        nextReviewDue=row.next_review_due,
        practiceWaiting=row.practice_waiting,
        reviewWaiting=row.review_waiting,
        timezone=row.timezone,
        studyHourMinutes=row.study_hour_minutes,
    )
