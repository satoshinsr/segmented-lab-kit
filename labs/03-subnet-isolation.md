# Lab 03: Subnet isolation

## Objectives

- Show that a host on `10.10.20.0/24` cannot reach the broker on `10.10.10.0/24`.
- Open one port through a router and check that nothing else opened with it.
- Explain why segmentation does not replace authentication.

This lab uses the plaintext profile. If `COMPOSE_FILE` is still set from an earlier lab, unset it first.

```bash
docker compose up -d --build
```

## Part A: confirm the separation

Look at the untrusted node's routing table.

```bash
docker exec untrusted-node ip route
```

```text
default via 10.10.20.1 dev eth0
10.10.20.0/24 dev eth0 scope link  src 10.10.20.50
```

It has a default gateway, so it does have somewhere to send traffic for `10.10.10.10`. Try it.

```bash
docker exec untrusted-node ping -c 2 -W 2 10.10.10.10
docker exec untrusted-node nc -z -w 3 10.10.10.10 1883
```

```text
2 packets transmitted, 0 packets received, 100% packet loss
```

`nc` prints nothing and exits with code 1 after three seconds. The packets reach the Docker host and its firewall rules drop them, so you see a timeout and not "connection refused".

Name resolution fails as well, because Docker's DNS only answers for containers that share a network.

```bash
docker exec untrusted-node nslookup mqtt-broker
```

```text
** server can't find mqtt-broker: NXDOMAIN
```

You need a control, or all you have shown is that something is broken. Make the same connection from inside the IoT subnet:

```bash
docker exec sensor-sim python -c "import socket; socket.create_connection(('10.10.10.10', 1883), 3); print('open')"
```

```text
open
```

## Part B: open one port

Start the router. It has a leg in each subnet and forwards a single TCP port.

```bash
docker compose --profile routed up -d router
docker compose logs --no-log-prefix router
```

```text
forwarding 10.10.20.2:1883 to 10.10.10.10:1883
```

Test four things from the untrusted node.

```bash
docker exec untrusted-node nc -z -w 3 10.10.20.2 1883
docker exec untrusted-node nc -z -w 3 10.10.20.2 8883
docker exec untrusted-node nc -z -w 3 10.10.10.10 1883
docker exec untrusted-node ping -c 2 -W 2 10.10.10.10
```

Only the first exits with 0. The broker is reachable through the router's address on port 1883 and still unreachable directly.

Read the rules that do this:

```bash
docker exec router iptables -S FORWARD
```

```text
-P FORWARD DROP
-A FORWARD -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
-A FORWARD -s 10.10.20.0/24 -d 10.10.10.10/32 -p tcp -m tcp --dport 1883 -j ACCEPT
```

## Part C: what the open port costs

The plaintext broker accepts anyone who can reach it, and the untrusted node now can. It can read telemetry:

```bash
docker exec untrusted-node mosquitto_sub -h 10.10.20.2 -t "lab/#" -C 1 -W 10
```

```text
{"sensor_id": "bench-01", "seq": 9, "ts": "2026-01-05T09:30:40+00:00", "temperature_c": 25.3, "humidity_pct": 57.6, "battery_v": 3.76}
```

It can also forge a reading. Open a shell on the node, which avoids quoting differences between Bash and PowerShell:

```bash
docker exec -it untrusted-node sh
```

```sh
mosquitto_pub -h 10.10.20.2 -t lab/sensors/bench-01/telemetry -m '{"sensor_id":"bench-01","seq":1,"ts":"2026-01-05T09:30:00+00:00","temperature_c":80,"humidity_pct":1,"battery_v":1}'
exit
```

```bash
docker compose logs --no-log-prefix collector
```

Among the normal readings is the forged one:

```text
ACCEPTED {"battery_v": 1, "humidity_pct": 1, "sensor_id": "bench-01", "seq": 1, "temperature_c": 80, "ts": "2026-01-05T09:30:00+00:00"}
```

The collector checks format and range. It has no means of knowing who sent a message.

## Extension: the same port with TLS

With the files from lab 01 in place, switch profiles and try again. The router now forwards 8883.

```bash
docker compose --profile routed down
export COMPOSE_FILE=docker-compose.yml:docker-compose.tls.yml
docker compose --profile routed up -d --build
docker exec untrusted-node nc -z -w 3 10.10.20.2 8883
docker exec untrusted-node mosquitto_sub -h 10.10.20.2 -p 8883 --insecure -t "lab/#" -C 1 -W 10
```

The `nc` test succeeds, because the port is open. The subscriber gets an error and no telemetry: the node has neither the CA nor a client certificate.

## Questions

1. The broker's log shows the untrusted node's connections coming from `10.10.10.2`. Why, and what does that do to an investigation?
2. Your firewall must allow a contractor subnet to reach the broker. Which two other controls from these labs would you insist on?

<details>
<summary>Answers</summary>

1. The router rewrites the source address (SNAT) so that replies return through it. The broker's log alone cannot identify the real client, so you would also need the router's connection records.
2. Authentication for every client, and an ACL that gives the contractor account only the topics it needs. TLS is what keeps those credentials private in transit.

</details>

## Cleanup

The `--profile routed` flag matters here. Without it Compose leaves the router running and cannot remove the networks.

```bash
docker compose --profile routed down
unset COMPOSE_FILE
```

PowerShell: `Remove-Item Env:COMPOSE_FILE`
