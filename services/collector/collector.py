"""Subscribe to lab telemetry, validate each message and log the result."""

from __future__ import annotations

import json
import math
import signal
import sys
from datetime import datetime

TOPIC_FILTER = "lab/sensors/+/telemetry"
MAX_PAYLOAD_BYTES = 1024

# Field name: (lowest accepted value, highest accepted value)
RANGES = {
    "temperature_c": (-40.0, 85.0),
    "humidity_pct": (0.0, 100.0),
    "battery_v": (0.0, 5.0),
}
FIELDS = {"sensor_id", "seq", "ts", *RANGES}


class InvalidMessage(ValueError):
    """The message does not match the telemetry format."""


def validate(topic: str, payload: bytes) -> dict:
    """Return the decoded reading, or raise InvalidMessage with the reason."""
    parts = topic.split("/")
    if len(parts) != 4 or parts[:2] != ["lab", "sensors"] or parts[3] != "telemetry":
        raise InvalidMessage("unexpected topic")
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise InvalidMessage(f"payload is larger than {MAX_PAYLOAD_BYTES} bytes")

    try:
        reading = json.loads(payload)
    except (ValueError, RecursionError):
        raise InvalidMessage("payload is not valid JSON") from None
    if not isinstance(reading, dict):
        raise InvalidMessage("payload is not a JSON object")

    missing = sorted(FIELDS - reading.keys())
    if missing:
        raise InvalidMessage(f"missing fields: {', '.join(missing)}")
    if reading.keys() - FIELDS:
        raise InvalidMessage("payload has unknown fields")

    if reading["sensor_id"] != parts[2]:
        raise InvalidMessage("sensor_id does not match the topic")

    seq = reading["seq"]
    if type(seq) is not int or seq < 1:
        raise InvalidMessage("seq is not a positive integer")

    try:
        timestamp = datetime.fromisoformat(reading["ts"])
    except (TypeError, ValueError):
        raise InvalidMessage("ts is not an ISO 8601 timestamp") from None
    if timestamp.tzinfo is None:
        raise InvalidMessage("ts has no UTC offset")

    for field, (low, high) in RANGES.items():
        value = reading[field]
        # bool is a subclass of int, and json.loads accepts NaN.
        if type(value) not in (int, float) or not math.isfinite(value):
            raise InvalidMessage(f"{field} is not a number")
        if not low <= value <= high:
            raise InvalidMessage(f"{field} is outside {low} to {high}")
    return reading


def handle(topic: str, payload: bytes) -> str:
    """Return the log line for one message."""
    try:
        reading = validate(topic, payload)
    except InvalidMessage as exc:
        # json.dumps escapes control characters, so a hostile topic cannot forge log lines.
        return f"REJECTED {json.dumps(topic)} reason={json.dumps(str(exc))}"
    return "ACCEPTED " + json.dumps(reading, sort_keys=True)


def log(message: str) -> None:
    print(message, flush=True)


def main() -> int:
    # Imported here so the functions above can be tested without paho installed.
    from mqtt_client import broker_address, build_client

    try:
        host, port = broker_address()
        client = build_client("collector")
    except (ValueError, OSError) as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2

    def on_connect(client, _userdata, _flags, reason_code, _properties):
        log(f"connect to {host}:{port}: {reason_code}")
        if not reason_code.is_failure:
            client.subscribe(TOPIC_FILTER, qos=1)

    def on_subscribe(_client, _userdata, _mid, reason_codes, _properties):
        log(f"subscribe to {TOPIC_FILTER}: {reason_codes[0]}")

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_connect_fail = lambda *_: log(f"cannot reach {host}:{port}, retrying")
    client.on_message = lambda _c, _u, msg: log(handle(msg.topic, msg.payload))

    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: client.disconnect())

    client.connect_async(host, port, keepalive=30)
    client.loop_forever(retry_first_connection=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
