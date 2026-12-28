"""The Dispatch context: waiting threads, queued notes, one run on them at a time,
steps, progress notes and the prompt (GLOSSARY.md, Dispatch).

model.py holds the news a run gives, the notes' texts and what Dispatch keeps
between polls. Its driven ports (ports.py) are for asking the coding agent
(start a run, read its news, stop it) and for reporting (the lines the
watcher prints). Its use cases are for running the loop: poll (what the
timer calls) runs dispatch_waiting, move_with_code (between runs only), clear_done, read_news, post_replies,
edit_progress_note and end_run; recover_runs ends a run whose watcher was
killed. Beside them, review_path_run.py is the run that writes the review path:
write_review_path starts it, poll_review_path_run reads it to its end,
stop_review_path_run stops it and read_review_path_run tells the viewers where
it stands. Dispatch changes the review only through the Review's use cases.
"""
