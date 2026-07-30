# Replica Bench task image.
#
# One container holds everything: the reference app the agent has to reproduce,
# the behavioural spec that grades the attempt, and a browser to run it with.
# No compose, so the same task runs on every Harbor environment.
FROM mcr.microsoft.com/playwright/python:v1.61.0-noble

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends sudo curl ca-certificates procps \
    && rm -rf /var/lib/apt/lists/*

# The base image ships the browsers under /ms-playwright but not the Python
# package; the version has to match the bundled build (chromium-1228).
RUN pip install --no-cache-dir \
        "playwright==1.61.0" "numpy==2.2.6" "pillow==11.3.0"

# The reference implementation and the spec are root-only. The agent has to
# work from the running app, not from the answer.
COPY reference /opt/reference
COPY spec /opt/spec
RUN chown -R root:root /opt/reference /opt/spec \
    && chmod -R go-rwx /opt/reference /opt/spec

# Neither Harbor's Docker environment nor Fystash runs the image entrypoint, so
# the app is brought up from the shell hooks below. The agent may trigger that
# but may not read what it starts: one sudoers rule, one command, no arguments.
COPY bin/start-reference /usr/local/sbin/start-reference
COPY bin/replica-boot.sh /etc/replica-boot.sh
RUN chmod 0755 /usr/local/sbin/start-reference /etc/replica-boot.sh \
    && printf 'agent ALL=(root) NOPASSWD: /usr/local/sbin/start-reference\n' \
        > /etc/sudoers.d/replica \
    && chmod 0440 /etc/sudoers.d/replica \
    && ln -sf /etc/replica-boot.sh /etc/profile.d/00-replica.sh

RUN useradd --create-home --shell /bin/bash agent \
    && mkdir -p /workspace/clone \
    && chown -R agent:agent /workspace \
    && mkdir -p /logs/agent /logs/verifier \
    && chmod -R 0777 /logs

# BASH_ENV covers `bash -c` (Harbor Docker); profile.d covers `bash -lc` (Fystash).
ENV BASH_ENV=/etc/replica-boot.sh \
    PYTHONPATH=/opt/spec \
    REPLICA_REFERENCE_PORT=3000

WORKDIR /workspace/clone
USER agent
