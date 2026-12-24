"""Build a paho-mqtt client from MQTT_* environment variables."""

from __future__ import annotations

import os
from typing import Mapping

import paho.mqtt.client as mqtt


def build_client(client_id: str, env: Mapping[str, str] = os.environ) -> mqtt.Client:
    """Return a configured client that has not connected yet.

    TLS is on when MQTT_CA_FILE is set. The broker's certificate and host name
    are then always verified; there is no switch to turn that off.
    """
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)

    username = env.get("MQTT_USERNAME")
    if username:
        client.username_pw_set(username, env.get("MQTT_PASSWORD"))

    ca_file = env.get("MQTT_CA_FILE")
    if ca_file:
        client.tls_set(
            ca_certs=ca_file,
            certfile=env.get("MQTT_CERT_FILE") or None,
            keyfile=env.get("MQTT_KEY_FILE") or None,
        )

    client.reconnect_delay_set(min_delay=1, max_delay=15)
    return client


def broker_address(env: Mapping[str, str] = os.environ) -> tuple[str, int]:
    """Return (host, port), raising ValueError if the port is unusable."""
    host = env.get("MQTT_HOST", "mqtt-broker")
    raw_port = env.get("MQTT_PORT", "1883")
    try:
        port = int(raw_port)
    except ValueError:
        raise ValueError(f"MQTT_PORT is not a number: {raw_port!r}") from None
    if not 1 <= port <= 65535:
        raise ValueError(f"MQTT_PORT is out of range: {port}")
    return host, port
