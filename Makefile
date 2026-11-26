# SPDX-FileCopyrightText: 2024 Thomas Breitner <t.breitner@csl.mpg.de>
#
# SPDX-License-Identifier: EUPL-1.2


.PHONY: help requirements assets docs screenshots image

help:
	@echo "requirements - Updates requirements.txt and requirements-dev.txt"
	@echo "assets - Build frontend assets"
	@echo "docs - generate Sphinx HTML documentation"
	@echo "screenshots - Regenerate the screenshots in docs/_static/ from fictional data"
	@echo "image - Build the container image locally (depp deploy builds it, too)"

# requirements.txt is what the container image installs (Containerfile): gunicorn included.
requirements:
	python3 -m pip install --upgrade pip-tools pip wheel setuptools
	python3 -m piptools compile --generate-hashes --allow-unsafe --upgrade --strip-extras --extra container -o requirements.txt pyproject.toml
	python3 -m piptools compile --generate-hashes --allow-unsafe --upgrade --strip-extras --extra dev --extra test -o requirements-dev.txt  pyproject.toml

assets:
	npm run build

docs:
	make --directory=docs clean
	make --directory=docs html

# docs/_static/*.png for the docs and README.md: fictional data in a throwaway test
# database, pytest-django's live server, Chromium via Playwright (docs/screenshots.py).
screenshots: assets
	.venv/bin/playwright install --only-shell chromium
	.venv/bin/pytest docs/screenshots.py

# The same build args as `depp deploy`: [build.args] from deploy/depp.toml, shell-quoted.
BUILD_ARGS = $(shell python3 -c 'import shlex, tomllib; args = tomllib.load(open("deploy/depp.toml", "rb")).get("build", {}).get("args", {}); print(shlex.join(w for k, v in args.items() for w in ("--build-arg", f"{k}={v}")))')

image:
	podman build --build-arg VERSION=$$(git rev-parse HEAD) --build-arg COMMIT=$$(git rev-parse HEAD) $(BUILD_ARGS) -t localhost/rdml:latest .
