# The page is plain JavaScript once built, so it is built once on the build
# machine's own architecture; running node under emulation for another
# architecture is slow and known to crash.
FROM --platform=$BUILDPLATFORM node:26-alpine AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# The sidebar panel carries the words it shows when it cannot reach the page.
COPY translations/ ../translations/
RUN npm run build

# One image for every architecture config.yaml lists: since Supervisor 2026.04
# no BUILD_FROM is passed in, so this line is what is built everywhere.
FROM ghcr.io/home-assistant/base-python:3.14-alpine3.22

# The layout mirrors the repository, so the web app finds the translations
# relative to its own file in both places.
WORKDIR /opt/firmware_updates
# The one list of what the add-on needs; the tests install the same file.
COPY requirements.txt ./
RUN pip3 install --no-cache-dir -r requirements.txt
COPY app/ ./app/
COPY translations/ ./translations/
COPY --from=frontend /build/app/firmware_updates/web/static/ ./app/firmware_updates/web/static/
COPY run.sh /run.sh
RUN chmod a+x /run.sh

ENV PYTHONPATH=/opt/firmware_updates/app \
    PYTHONUNBUFFERED=1

CMD [ "/run.sh" ]
