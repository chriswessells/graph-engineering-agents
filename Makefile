.PHONY: install install-dry-run install-force install-backup test clean

install:
	@bash scripts/install.sh

install-dry-run:
	@bash scripts/install.sh --dry-run

install-force:
	@bash scripts/install.sh --force

install-backup:
	@bash scripts/install.sh --backup

test:
	@python3 -m pytest tests/ -v

clean:
	@find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
