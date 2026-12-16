# Build toolchain for the H910P firmware image. Contains no Dell firmware and no credentials.
FROM python:3.12-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ nodejs npm curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*
COPY requirements-build.txt /opt/tools/requirements-build.txt
COPY package.json package-lock.json /opt/tools/
RUN pip install --no-cache-dir -r /opt/tools/requirements-build.txt \
 && cd /opt/tools && npm ci --ignore-scripts \
 && ln -s /opt/tools/node_modules/.bin/terser /usr/local/bin/terser \
 && terser --version
WORKDIR /work
