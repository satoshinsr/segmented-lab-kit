import json
import random
from datetime import datetime, timedelta, timezone

import pytest

import collector
import sensor_sim

NOW = datetime(2026, 1, 5, 9, 30, tzinfo=timezone.utc)


def test_parse_sensor_ids_strips_spaces():
    assert sensor_sim.parse_sensor_ids(" bench-01, bench-02 ,") == ["bench-01", "bench-02"]


@pytest.mark.parametrize("raw", ["", " , ", "a/b", "a+", "#", "Bench", "a,a", "x" * 33, "a\nb"])
def test_parse_sensor_ids_rejects(raw):
    with pytest.raises(ValueError):
        sensor_sim.parse_sensor_ids(raw)


@pytest.mark.parametrize("raw", ["0", "-1", "nan", "inf", "soon", "3601"])
def test_parse_interval_rejects(raw):
    with pytest.raises(ValueError):
        sensor_sim.parse_interval(raw)


def test_same_seed_gives_same_reading():
    first = sensor_sim.make_reading("bench-01", 1, random.Random(7), NOW)
    assert first == sensor_sim.make_reading("bench-01", 1, random.Random(7), NOW)


def test_timestamp_is_converted_to_utc():
    local = NOW.astimezone(timezone(timedelta(hours=1)))
    assert sensor_sim.make_reading("bench-01", 1, random.Random(), local)["ts"] == "2026-01-05T09:30:00+00:00"


def test_collector_accepts_every_simulated_reading():
    rng = random.Random(1)
    for seq in range(1, 501):
        reading = sensor_sim.make_reading("bench-01", seq, rng, NOW)
        payload = json.dumps(reading).encode()
        assert collector.validate(sensor_sim.topic_for("bench-01"), payload) == reading
