"""Publish simulated bench-sensor telemetry over MQTT."""

from __future__ import annotations

import json
import os
import random
import re
import signal
import sys
import threading
from datetime import datetime, timezone

SENSOR_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")


def parse_sensor_ids(raw: str) -> list[str]:
    """Split a comma-separated list. IDs go into topics, so '/', '+' and '#' are refused."""
    ids = [part.strip() for part in raw.split(",") if part.strip()]
    if not ids:
        raise ValueError("SENSOR_IDS is empty")
    for sensor_id in ids:
        if not SENSOR_ID.fullmatch(sensor_id):
            raise ValueError(f"invalid sensor ID: {sensor_id!r}")
    if len(set(ids)) != len(ids):
        raise ValueError("SENSOR_IDS contains a duplicate")
    return ids


def parse_interval(raw: str) -> float:
    try:
        interval = float(raw)
    except ValueError:
        raise ValueError(f"PUBLISH_INTERVAL is not a number: {raw!r}") from None
    if not 0.1 <= interval <= 3600:
        raise ValueError("PUBLISH_INTERVAL must be between 0.1 and 3600 seconds")
    return interval


def topic_for(sensor_id: str) -> str:
    return f"lab/sensors/{sensor_id}/telemetry"


def make_reading(sensor_id: str, seq: int, rng: random.Random, now: datetime) -> dict:
    """Return one reading. All values are random; nothing is measured."""
    return {
        "sensor_id": sensor_id,
        "seq": seq,
        "ts": now.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "temperature_c": round(rng.uniform(18.0, 26.0), 1),
        "humidity_pct": round(rng.uniform(35.0, 60.0), 1),
        "battery_v": round(rng.uniform(3.5, 4.1), 2),
    }


def log(message: str) -> None:
    print(message, flush=True)


def main() -> int:
    # Imported here so the functions above can be tested without paho installed.
    from mqtt_client import broker_address, build_client

    try:
        sensor_ids = parse_sensor_ids(os.environ.get("SENSOR_IDS", "bench-01"))
        interval = parse_interval(os.environ.get("PUBLISH_INTERVAL", "5"))
        host, port = broker_address()
        client = build_client("sensor-sim")
    except (ValueError, OSError) as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2

    stop = threading.Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())

    def on_connect(_client, _userdata, _flags, reason_code, _properties):
        log(f"connect to {host}:{port}: {reason_code}")

    client.on_connect = on_connect
    client.on_connect_fail = lambda *_: log(f"cannot reach {host}:{port}, retrying")
    client.connect_async(host, port, keepalive=30)
    client.loop_start()

    rng = random.Random()
    seq = 0
    while not stop.wait(interval):
        if not client.is_connected():
            continue
        seq += 1
        for sensor_id in sensor_ids:
            payload = json.dumps(make_reading(sensor_id, seq, rng, datetime.now(timezone.utc)))
            client.publish(topic_for(sensor_id), payload, qos=1)
            log(f"published {topic_for(sensor_id)} {payload}")

    client.disconnect()
    client.loop_stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
