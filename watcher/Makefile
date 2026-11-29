# The watcher: type these in Terminal from the watcher folder.

.PHONY: install uninstall status run-health

install:
	.venv/bin/python scripts/install.py

uninstall:
	.venv/bin/python scripts/install.py --uninstall

status:
	@.venv/bin/python scripts/status.py

run-health:
	.venv/bin/python scripts/job.py health
