# One image for every architecture config.yaml lists: since Supervisor 2026.04
# no BUILD_FROM is passed in, so this line is what is built everywhere.
FROM ghcr.io/home-assistant/base-python:3.14-alpine3.22

WORKDIR /opt/firmware_updates
# The one list of what the add-on needs; the tests install the same file.
COPY requirements.txt ./
RUN pip3 install --no-cache-dir -r requirements.txt
COPY app/ ./app/

ENV PYTHONPATH=/opt/firmware_updates/app \
    PYTHONUNBUFFERED=1

CMD [ "python3", "-m", "firmware_updates" ]
