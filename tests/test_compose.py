"""Static checks on the compose and broker files. No Docker needed."""

import ipaddress
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
TLS = yaml.safe_load((ROOT / "docker-compose.tls.yml").read_text(encoding="utf-8"))
SUBNETS = {
    name: ipaddress.ip_network(net["ipam"]["config"][0]["subnet"])
    for name, net in BASE["networks"].items()
}

DYNAMIC = {
    name: ipaddress.ip_network(net["ipam"]["config"][0]["ip_range"])
    for name, net in BASE["networks"].items()
}


def directives(name):
    lines = (ROOT / "broker" / name).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def test_subnets():
    assert {name: str(net) for name, net in SUBNETS.items()} == {
        "iot_net": "10.10.10.0/24",
        "untrusted_net": "10.10.20.0/24",
    }


def test_static_addresses_are_unique_and_in_their_subnet():
    seen = set()
    for service in BASE["services"].values():
        for network, settings in service["networks"].items():
            if settings is None:  # address assigned by Docker
                continue
            address = ipaddress.ip_address(settings["ipv4_address"])
            assert address in SUBNETS[network]
            assert address not in DYNAMIC[network]
            assert address not in seen
            seen.add(address)


def test_only_the_optional_router_joins_both_networks():
    joined = {name: set(s["networks"]) for name, s in BASE["services"].items()}
    assert joined["untrusted-node"] == {"untrusted_net"}
    assert [name for name, nets in joined.items() if len(nets) > 1] == ["router"]
    assert BASE["services"]["router"]["profiles"] == ["routed"]


def test_nothing_is_published_to_the_host():
    for compose in (BASE, TLS):
        for service in compose["services"].values():
            assert "ports" not in service
            assert "network_mode" not in service


def test_tls_file_only_overrides_known_services():
    assert set(TLS["services"]) <= set(BASE["services"])


def test_tls_config_replaces_the_plaintext_config():
    target = ":/mosquitto/config/mosquitto.conf:ro"
    for compose in (BASE, TLS):
        volumes = compose["services"]["mqtt-broker"]["volumes"]
        assert sum(v.endswith(target) for v in volumes) == 1


def test_broker_profiles():
    plaintext = directives("mosquitto-plaintext.conf")
    assert "listener 1883 0.0.0.0" in plaintext
    assert "allow_anonymous true" in plaintext

    tls = directives("mosquitto-tls.conf")
    assert [d for d in tls if d.startswith("listener")] == ["listener 8883 0.0.0.0"]
    assert "allow_anonymous false" in tls
    assert "require_certificate true" in tls
