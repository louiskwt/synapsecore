# One cron pass: daily study-hour push, plus at most one extra Review ping before 21:00 local.

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlmodel import Session

from synapsecore.db import open_engine
from synapsecore.push import list_subscribed_states
from synapsecore.tables import PushSubscription

REVIEW_CUTOFF_MINUTES = 21 * 60


@dataclass(frozen=True)
class Decision:
    send: bool
    kind: str | None
    body: str | None
    mark_daily: bool
    mark_review: bool
    local_date: str


def reminder_copy(practice_due: bool, review_due: bool) -> tuple[str, str] | None:
    if practice_due and review_due:
        return ("both", "Practice and review are waiting")
    if practice_due:
        return ("practice", "Practice is ready")
    if review_due:
        return ("review", "Review is ready")
    return None


def is_due(waiting: int, next_due: int | None, now_ms: int) -> bool:
    if waiting > 0:
        return True
    return next_due is not None and next_due <= now_ms


def decide(
    *,
    timezone_name: str,
    study_hour_minutes: int,
    next_practice_due: int | None,
    next_review_due: int | None,
    practice_waiting: int,
    review_waiting: int,
    last_daily_date: str | None,
    last_review_ping_date: str | None,
    now: datetime,
) -> Decision:
    try:
        tz = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("UTC")
    local = now.astimezone(tz)
    local_date = local.date().isoformat()
    local_minutes = local.hour * 60 + local.minute
    now_ms = int(now.timestamp() * 1000)
    practice = is_due(practice_waiting, next_practice_due, now_ms)
    review = is_due(review_waiting, next_review_due, now_ms)
    past_hour = local_minutes >= study_hour_minutes
    daily_done = last_daily_date == local_date
    review_pinged = last_review_ping_date == local_date

    if past_hour and not daily_done:
        copy = reminder_copy(practice, review)
        if copy is None:
            return Decision(False, None, None, True, False, local_date)
        kind, body = copy
        return Decision(True, kind, body, True, kind in ("review", "both"), local_date)

    if (
        daily_done
        and not review_pinged
        and review
        and local_minutes < REVIEW_CUTOFF_MINUTES
    ):
        return Decision(True, "review", "Review is ready", False, True, local_date)

    return Decision(False, None, None, False, False, local_date)


def _send(subscription: PushSubscription, kind: str, body: str) -> bool:
    from pywebpush import WebPushException, webpush

    private_key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    if not private_key:
        raise RuntimeError("VAPID_PRIVATE_KEY is not set")
    claims = {"sub": os.environ.get("VAPID_SUBJECT", "mailto:folio@localhost")}
    try:
        webpush(
            subscription_info={
                "endpoint": subscription.endpoint,
                "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
            },
            data=json.dumps({"title": "Folio", "body": body, "kind": kind}),
            vapid_private_key=private_key,
            vapid_claims=claims,
        )
        return True
    except WebPushException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (404, 410):
            return False
        raise


def run(now: datetime | None = None, send=_send) -> int:
    engine = open_engine()
    sent = 0
    moment = now or datetime.now(timezone.utc)
    with Session(engine) as session:
        rows = list_subscribed_states(session)
        for state, subscriptions in rows:
            if not subscriptions:
                continue
            decision = decide(
                timezone_name=state.timezone,
                study_hour_minutes=state.study_hour_minutes,
                next_practice_due=state.next_practice_due,
                next_review_due=state.next_review_due,
                practice_waiting=state.practice_waiting,
                review_waiting=state.review_waiting,
                last_daily_date=state.last_daily_date,
                last_review_ping_date=state.last_review_ping_date,
                now=moment,
            )
            if decision.send and decision.kind and decision.body:
                kept: list[PushSubscription] = []
                for sub in subscriptions:
                    alive = send(sub, decision.kind, decision.body)
                    if alive:
                        kept.append(sub)
                        sent += 1
                    else:
                        session.delete(sub)
                if not kept:
                    decision = Decision(
                        False,
                        None,
                        None,
                        decision.mark_daily,
                        decision.mark_review,
                        decision.local_date,
                    )
            if decision.mark_daily:
                state.last_daily_date = decision.local_date
            if decision.mark_review:
                state.last_review_ping_date = decision.local_date
        session.commit()
    return sent


def main() -> None:
    count = run()
    print(f"sent {count}")


if __name__ == "__main__":
    main()
