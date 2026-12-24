# segmented-lab-kit

A Docker Compose lab for teaching network segmentation with a small MQTT system. A simulated sensor publishes telemetry to a Mosquitto broker, a collector validates it, and a third machine sits on another subnet where it cannot reach either of them.

The broker has two profiles. The plaintext one accepts anybody and sends readable packets. The TLS one needs a client certificate and a password, and limits each account with an ACL. Learners capture traffic from both and compare.

## Topology

```mermaid
flowchart LR
  subgraph iot["iot_net 10.10.10.0/24"]
    S["sensor-sim<br/>10.10.10.20"]
    B["mqtt-broker<br/>10.10.10.10<br/>1883 or 8883"]
    C["collector<br/>10.10.10.30"]
    S -- publish --> B
    B -- deliver --> C
  end
  subgraph unt["untrusted_net 10.10.20.0/24"]
    U["untrusted-node<br/>10.10.20.50"]
  end
  R["router (lab 03 only)<br/>10.10.10.2 / 10.10.20.2"]
  U -. "one TCP port" .-> R
  R -.-> B
```

Both subnets are private RFC 1918 ranges that exist only inside Docker. If a VPN or your own LAN already uses `10.10.10.0/24` or `10.10.20.0/24`, change the addresses before starting. They appear in `docker-compose.yml`, `scripts/router.sh`, `scripts/gen_certs.sh` and `tests/test_compose.py`.

No container publishes a port to the host, so the anonymous broker is not offered to your real network.

## Requirements

- Docker Engine with Compose v2, and internet access for the first image pull and build
- Bash and OpenSSL for the TLS profile (on Windows, use WSL or Git Bash)
- Python 3.10+ only if you want to run the unit tests

## Start the plaintext profile

```bash
docker compose up -d --build
docker compose logs -f collector
```

You should see `ACCEPTED` lines every five seconds. Press Ctrl+C to leave the log, then stop the lab:

```bash
docker compose down
```

## Start the TLS profile

```bash
bash scripts/gen_certs.sh
bash scripts/gen_users.sh
export COMPOSE_FILE=docker-compose.yml:docker-compose.tls.yml
docker compose up -d --build
```

In PowerShell, run the two scripts from Git Bash or WSL and set the variable like this. The separator is a semicolon on Windows.

```powershell
$env:COMPOSE_FILE = "docker-compose.yml;docker-compose.tls.yml"
```

`COMPOSE_FILE` lasts for that terminal session. Run `unset COMPOSE_FILE` to go back to plaintext. The certificates expire after 30 days; `gen_certs.sh --force` replaces them.

## Labs

1. [Plaintext vs TLS](labs/01-plaintext-vs-tls.md): capture the same telemetry under both profiles.
2. [Broker authentication and ACLs](labs/02-broker-auth-acl.md): get refused in several different ways and find each one in the broker log.
3. [Subnet isolation](labs/03-subnet-isolation.md): prove the subnets are separate, then open one port and see what that exposes.

Do them in order the first time. Lab 02 depends on the files generated in lab 01.

## Files

| Path | Purpose |
| --- | --- |
| `docker-compose.yml` | Networks, services and the plaintext profile |
| `docker-compose.tls.yml` | TLS override, used on top of the base file |
| `broker/` | Mosquitto configs and the example ACL |
| `services/sensor_sim/` | Publisher that generates random readings |
| `services/collector/` | Subscriber that accepts or rejects each message |
| `services/common/` | MQTT connection code shared by both |
| `scripts/gen_certs.sh` | Throwaway CA, broker and client certificates |
| `scripts/gen_users.sh` | Random passwords, hashed for the broker |
| `scripts/router.sh` | Forwarding rules for the optional router |
| `tests/` | Unit tests and static checks on the compose files |

[docs/FIELD_GUIDE.md](docs/FIELD_GUIDE.md) covers running, fixing and extending the lab. [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md) explains the design. [docs/BUILD_LOG.md](docs/BUILD_LOG.md) lists what was tested and what was not.

## Tests

```bash
python -m pip install -r tests/requirements.txt
python -m pytest
```

These do not need Docker or a broker.

## Limits

This is teaching material, not a deployment template. The CA key sits unencrypted beside the certificates it signs, passwords reach the containers as environment variables, and nothing checks for revoked certificates. Docker's bridge isolation also differs from a VLAN on a physical switch, which [HOW_IT_WORKS](docs/HOW_IT_WORKS.md) covers.

Only capture traffic on networks you own or have permission to test.

## Licence

MIT. See [LICENSE](LICENSE).
