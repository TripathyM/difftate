"""Reading the week's feedback: the reviewer's habits across the reviews of
the last 7 days in the review history (GLOSSARY.md, Feedback)."""
from __future__ import annotations

from ..model import _now
from ..ports import ForReadingReviewHistory
from ..week import WeekFeedback, week_feedback, week_start


def read_week_feedback(history: ForReadingReviewHistory) -> WeekFeedback:
    """The feedback on the last 7 days' reviews, read from <history>, never changed."""
    now = _now()
    return week_feedback(history.reviews_since(week_start(now)), now)
