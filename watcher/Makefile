# The watcher: type these in Terminal from the watcher folder.

.PHONY: install uninstall status run-health refresh-watch-terms

install:
	.venv/bin/python scripts/install.py

uninstall:
	.venv/bin/python scripts/install.py --uninstall

status:
	@.venv/bin/python scripts/status.py

run-health:
	.venv/bin/python scripts/job.py health

refresh-watch-terms:
	.venv/bin/python scripts/refresh_watch_terms.py $(ARGS)
