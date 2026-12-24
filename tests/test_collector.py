import json

import pytest

import collector

TOPIC = "lab/sensors/bench-01/telemetry"
GOOD = {
    "sensor_id": "bench-01",
    "seq": 1,
    "ts": "2026-01-05T09:30:00+00:00",
    "temperature_c": 21.5,
    "humidity_pct": 45,
    "battery_v": 3.9,
}


def encode(**changes):
    return json.dumps({**GOOD, **changes}).encode()


def test_accepts_good_message():
    assert collector.validate(TOPIC, encode()) == GOOD


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"sensor_id": "bench-02"}, "does not match the topic"),
        ({"seq": 0}, "seq"),
        ({"seq": True}, "seq"),
        ({"seq": 1.5}, "seq"),
        ({"ts": "yesterday"}, "ISO 8601"),
        ({"ts": 5}, "ISO 8601"),
        ({"ts": "2026-01-05T09:30:00"}, "UTC offset"),
        ({"temperature_c": 999}, "temperature_c is outside"),
        ({"temperature_c": "21"}, "temperature_c is not a number"),
        ({"humidity_pct": True}, "humidity_pct is not a number"),
        ({"battery_v": float("nan")}, "battery_v is not a number"),
        ({"extra": 1}, "unknown fields"),
    ],
)
def test_rejects_bad_field(changes, reason):
    with pytest.raises(collector.InvalidMessage, match=reason):
        collector.validate(TOPIC, encode(**changes))


@pytest.mark.parametrize("payload", [b"", b"hello", b"\xff\xfe\xfa", b"[]", b"null", b"{}", b"[" * 1000])
def test_rejects_malformed_payload(payload):
    with pytest.raises(collector.InvalidMessage):
        collector.validate(TOPIC, payload)


def test_rejects_oversized_payload():
    with pytest.raises(collector.InvalidMessage, match="larger than"):
        collector.validate(TOPIC, b" " * (collector.MAX_PAYLOAD_BYTES + 1))


@pytest.mark.parametrize("topic", ["lab/sensors/telemetry", "other/sensors/bench-01/telemetry", TOPIC + "/x"])
def test_rejects_unexpected_topic(topic):
    with pytest.raises(collector.InvalidMessage, match="unexpected topic"):
        collector.validate(topic, encode())


def test_log_line_cannot_be_forged_through_the_topic():
    line = collector.handle("lab/x\nACCEPTED {}", b"")
    assert line.startswith("REJECTED ")
    assert "\n" not in line
