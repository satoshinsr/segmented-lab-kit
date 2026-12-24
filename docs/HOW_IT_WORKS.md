# How it works

## Networks

`docker-compose.yml` defines two bridge networks with fixed subnets.

| Host | iot_net | untrusted_net | Started |
| --- | --- | --- | --- |
| `mqtt-broker` | 10.10.10.10 | | always |
| `sensor-sim` | 10.10.10.20 | | always |
| `collector` | 10.10.10.30 | | always |
| `untrusted-node` | | 10.10.20.50 | always |
| `router` | 10.10.10.2 | 10.10.20.2 | profile `routed` |
| `lab-client` | from 10.10.10.128/25 | | `docker compose run` |

The addresses are fixed so that lab instructions and captures match. `ip_range` keeps Docker's automatic addresses in the upper half of each subnet, clear of the fixed ones.

The isolation itself comes from Docker. It adds host firewall rules that drop traffic forwarded between separate bridge networks, and this project adds none of its own. The container's default gateway is the Docker host, so packets for the other subnet get that far and are dropped.

A few differences from a switched network with VLANs:

- The Docker host has an address in both subnets. A container can reach services that listen on all of the host's interfaces, so isolation here is between containers and does not protect the host.
- Neither network is marked `internal`, so containers have outbound internet access. A real IoT segment would normally restrict that.
- There is no VLAN tagging, trunk or switch configuration to get wrong.

## The router

`router` runs `scripts/router.sh`, which sets the `FORWARD` policy to drop and then accepts one destination port. A DNAT rule lets untrusted clients address the router, and an SNAT rule makes the broker's replies return through it.

Address translation was chosen over plain routing for a practical reason. Plain routing needs extra routes in the broker and in the untrusted node, and on hosts where `net.bridge.bridge-nf-call-iptables` is 1, Docker's own rules may drop the foreign addresses it puts on each bridge. With translation, every packet on a bridge carries addresses from that bridge's subnet.

It is the only container with `NET_ADMIN`.

## Broker profiles

`mosquitto-plaintext.conf` opens 1883 with `allow_anonymous true`. Current Mosquitto versions refuse remote anonymous clients by default, so the insecurity has to be asked for.

`mosquitto-tls.conf` has only an 8883 listener, so there is no plaintext port to fall back to. A client passes three checks in turn: a certificate signed by the lab CA, a username and password, then the ACL for each message. The first two are independent, which lab 02 asks about.

`docker-compose.tls.yml` is an override and does not work alone. It mounts the TLS config at the same container path as the plaintext one, and Compose resolves that in favour of the later file. If `.env` is missing, Compose stops with a message naming the script to run.

## Services

`services/common/mqtt_client.py` builds the MQTT client for both programs. TLS turns on when `MQTT_CA_FILE` is set, and host name verification stays on. Both programs keep retrying if the broker is not up yet, so start order does not matter.

`sensor_sim.py` publishes to `lab/sensors/<id>/telemetry` at QoS 1. The values are random numbers in a plausible range. `SENSOR_IDS` and `PUBLISH_INTERVAL` in `docker-compose.yml` control how many sensors there are and how often they report.

`collector.py` does its checking in `validate()`: topic shape, payload size, JSON, the exact set of fields, types, ranges, and whether `sensor_id` matches the topic. It writes to standard output only. Topics in `REJECTED` lines are JSON-escaped, so a crafted topic cannot insert a fake log line.

Both containers run as `nobody` with a read-only filesystem and no Linux capabilities.

## Generated credentials

`gen_certs.sh` creates an RSA 2048 CA and three leaf certificates valid for 30 days. The broker certificate covers `mqtt-broker`, `localhost`, `10.10.10.10` and `127.0.0.1`.

The containers read their keys as different users from the one that made them, so the leaf keys are mode 0644. The `certs/` directory is 0700, which stops other accounts on the host reaching them, and Compose mounts individual files, so no container receives `ca.key`. That is acceptable for a throwaway lab CA and not for anything else.

`gen_users.sh` generates two random passwords. Mosquitto's own `mosquitto_passwd` hashes them inside a container. Mosquitto 2.1.4 warns at startup that `passwords` and `acl.conf` are world-readable and not owned by its user. The lab works regardless with the pinned image, but the warning says future versions will refuse such files.

`.gitignore` covers `certs/`, `*.key`, `*.pem`, `*.crt`, `.env`, `broker/passwords` and `broker/acl.conf`.
