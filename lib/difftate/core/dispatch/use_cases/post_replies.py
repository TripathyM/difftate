"""Posting the coding agent's replies."""
from __future__ import annotations

from ...review.model import CODING_AGENT, RUN, Conflict, ReviewError
from ..model import Dispatch
from ..ports import ForReporting


def post_replies(dispatch: Dispatch, report: ForReporting, last_try: bool = False) -> None:
    """Post the replies the run in progress gave as the coding agent's, named
    after the agent the run started with and marked as a run's.

    Only a thread that was open and not held when the run started gets one:
    the coding agent can write anything into its reply channel. One that
    became held since gets none either: its reply is reported and dropped, not
    tried again, or it would land on the thread once submitted, written before
    the coding agent saw the new comment. Any other reply that can't be posted
    stays for the next try; after the last one it is reported, so it isn't
    lost."""
    run = dispatch.run
    if run is None:
        return
    left = []
    for reply in run.replies:
        if reply.thread_id not in run.reply_to:
            report.warning(f"dropped a reply to thread {reply.thread_id[:8]}: it isn't open in this run")
            continue
        try:
            dispatch.review.add_comment(CODING_AGENT, reply.thread_id, "reply", reply.body,
                                        by=run.agent, via=RUN)
        except Conflict as e:  # the thread is held now
            report.warning(f"dropped a reply to thread {reply.thread_id[:8]} ({e}). The reply:")
            report.output(reply.body)
        except ReviewError as e:
            if last_try:
                report.warning(f"could not post the reply to thread {reply.thread_id[:8]} ({e}). The reply:")
                report.output(reply.body)
            else:
                left.append(reply)
    run.replies = left
