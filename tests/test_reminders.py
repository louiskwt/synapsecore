from datetime import datetime
from zoneinfo import ZoneInfo

from synapsecore.jobs.due_reminders import decide, reminder_copy

TZ = "Asia/Hong_Kong"


def at(hour: int, minute: int = 0, day: int = 13) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=ZoneInfo(TZ))


def test_copy_matches_the_client() -> None:
    assert reminder_copy(True, False) == ("practice", "Practice is ready")
    assert reminder_copy(False, True) == ("review", "Review is ready")
    assert reminder_copy(True, True) == ("both", "Practice and review are waiting")
    assert reminder_copy(False, False) is None


def test_silent_before_study_hour() -> None:
    decision = decide(
        timezone_name=TZ,
        study_hour_minutes=8 * 60,
        next_practice_due=int(at(7).timestamp() * 1000),
        next_review_due=None,
        practice_waiting=2,
        review_waiting=0,
        last_daily_date=None,
        last_review_ping_date=None,
        now=at(7, 30),
    )
    assert decision.send is False
    assert decision.mark_daily is False


def test_daily_practice_at_study_hour() -> None:
    decision = decide(
        timezone_name=TZ,
        study_hour_minutes=8 * 60,
        next_practice_due=int(at(7).timestamp() * 1000),
        next_review_due=None,
        practice_waiting=1,
        review_waiting=0,
        last_daily_date=None,
        last_review_ping_date=None,
        now=at(8, 5),
    )
    assert decision.send is True
    assert decision.kind == "practice"
    assert decision.body == "Practice is ready"
    assert decision.mark_daily is True
    assert decision.mark_review is False
    assert decision.local_date == "2026-12-13"


def test_daily_caught_up_marks_the_day_without_sending() -> None:
    later = int(at(18).timestamp() * 1000)
    decision = decide(
        timezone_name=TZ,
        study_hour_minutes=8 * 60,
        next_practice_due=later,
        next_review_due=later,
        practice_waiting=0,
        review_waiting=0,
        last_daily_date=None,
        last_review_ping_date=None,
        now=at(8, 1),
    )
    assert decision.send is False
    assert decision.mark_daily is True
    assert decision.mark_review is False


def test_daily_does_not_repeat_the_same_local_day() -> None:
    decision = decide(
        timezone_name=TZ,
        study_hour_minutes=8 * 60,
        next_practice_due=int(at(7).timestamp() * 1000),
        next_review_due=None,
        practice_waiting=4,
        review_waiting=0,
        last_daily_date="2026-12-13",
        last_review_ping_date=None,
        now=at(10),
    )
    assert decision.send is False
    assert decision.mark_daily is False


def test_extra_review_after_practice_daily() -> None:
    decision = decide(
        timezone_name=TZ,
        study_hour_minutes=8 * 60,
        next_practice_due=None,
        next_review_due=int(at(15).timestamp() * 1000),
        practice_waiting=0,
        review_waiting=1,
        last_daily_date="2026-12-13",
        last_review_ping_date=None,
        now=at(15, 10),
    )
    assert decision.send is True
    assert decision.kind == "review"
    assert decision.mark_daily is False
    assert decision.mark_review is True


def test_daily_that_already_covered_review_skips_the_extra_ping() -> None:
    decision = decide(
        timezone_name=TZ,
        study_hour_minutes=8 * 60,
        next_practice_due=int(at(7).timestamp() * 1000),
        next_review_due=int(at(7).timestamp() * 1000),
        practice_waiting=1,
        review_waiting=1,
        last_daily_date="2026-12-13",
        last_review_ping_date="2026-12-13",
        now=at(16),
    )
    assert decision.send is False


def test_no_extra_ping_for_learning_minutes() -> None:
    decision = decide(
        timezone_name=TZ,
        study_hour_minutes=8 * 60,
        next_practice_due=int(at(9).timestamp() * 1000),
        next_review_due=None,
        practice_waiting=3,
        review_waiting=0,
        last_daily_date="2026-12-13",
        last_review_ping_date=None,
        now=at(9, 5),
    )
    assert decision.send is False


def test_extra_review_stops_at_nine() -> None:
    decision = decide(
        timezone_name=TZ,
        study_hour_minutes=8 * 60,
        next_practice_due=None,
        next_review_due=int(at(20, 30).timestamp() * 1000),
        practice_waiting=0,
        review_waiting=1,
        last_daily_date="2026-12-13",
        last_review_ping_date=None,
        now=at(21, 5),
    )
    assert decision.send is False
    assert decision.mark_review is False
