FROM node:slim AS node
FROM python:3
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install --yes --no-install-recommends jq poppler-utils \
    && rm -rf /var/lib/apt/lists/*
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN node /usr/local/lib/node_modules/npm/bin/npm-cli.js install --global \
       @prantlf/jsonlint jscpd markdownlint-cli
RUN pip install --no-cache-dir --root-user-action=ignore \
       assert-every-dataclass-field-is-read \
       assert-no-inline-directives \
       assert-no-linter-config-files \
       assert-no-pytest-plugin-declarations \
       assert-one-assert-per-pytest \
       assert-pytest-class-holds-state \
       assert-pytest-fixture-is-requested \
       assert-pytest-fixture-name-is-needed \
       assert-pytest-test-can-fail \
       assert-python-definition-is-used \
       mypy pylint pytest pytest-cov pytest-xdist yamllint
ENV COVERAGE_FILE=/tmp/coverage \
    HOME=/tmp \
    MYPY_CACHE_DIR=/tmp/mypy \
    PYTEST_ADDOPTS="-p no:cacheprovider" \
    PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["sh", "-c", "cp -R /mnt/pysvsim /tmp/pysvsim && cd /tmp/pysvsim && exec \"$@\"", "sh"]
