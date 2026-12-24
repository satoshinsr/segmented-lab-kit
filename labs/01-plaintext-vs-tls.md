# Lab 01: Plaintext vs TLS

## Objectives

- Read MQTT telemetry straight out of a packet capture.
- Switch the broker to TLS and repeat the capture.
- State what an observer can still learn once the traffic is encrypted.

Run every command from the repository root. Sensor values, sequence numbers and timestamps are random or live, so yours will differ from the output shown.

## Part A: plaintext

Start the lab.

```bash
docker compose up -d --build
docker compose logs --no-log-prefix collector
```

Expected output after about ten seconds:

```text
connect to mqtt-broker:1883: Success
subscribe to lab/sensors/+/telemetry: Granted QoS 1
ACCEPTED {"battery_v": 4.02, "humidity_pct": 49.0, "sensor_id": "bench-01", "seq": 1, "temperature_c": 19.9, "ts": "2026-01-05T09:30:00+00:00"}
```

Now capture two packets. The capture container shares the broker's network interface, which puts it where a compromised broker host would be.

```bash
docker run --rm --network container:mqtt-broker nicolaka/netshoot:v0.14 tcpdump -i eth0 -nn -A -c 2 "tcp port 1883 and greater 150"
```

Expected output, with unprintable header bytes removed:

```text
IP 10.10.10.20.50099 > 10.10.10.10.1883: Flags [P.], ... length 171
....lab/sensors/bench-01/telemetry..{"sensor_id": "bench-01", "seq": 3, "ts": "2026-01-05T09:30:10+00:00", "temperature_c": 19.5, "humidity_pct": 56.3, "battery_v": 4.05}
IP 10.10.10.10.1883 > 10.10.10.30.42451: Flags [P.], ... length 171
....lab/sensors/bench-01/telemetry..{"sensor_id": "bench-01", "seq": 3, "ts": "2026-01-05T09:30:10+00:00", "temperature_c": 19.5, "humidity_pct": 56.3, "battery_v": 4.05}
```

The topic and the whole payload are readable. The first packet is the sensor publishing, and the second is the broker passing the same message to the collector.

Stop the plaintext profile.

```bash
docker compose down
```

## Part B: TLS

Generate certificates and passwords. In Windows, run these two in Git Bash or WSL.

```bash
bash scripts/gen_certs.sh
bash scripts/gen_users.sh
```

Expected output ends each script with one of these lines:

```text
wrote CA, broker, sensor-sim and collector certificates to <repository>/certs (valid 30 days)
wrote .env, broker/passwords and broker/acl.conf
```

Select both compose files and start again.

```bash
export COMPOSE_FILE=docker-compose.yml:docker-compose.tls.yml
docker compose up -d --build
docker compose logs --no-log-prefix collector
```

PowerShell equivalent of the first line: `$env:COMPOSE_FILE = "docker-compose.yml;docker-compose.tls.yml"`

The collector now reports port 8883:

```text
connect to mqtt-broker:8883: Success
```

Check what was negotiated:

```bash
docker compose logs --no-log-prefix mqtt-broker | grep negotiated
```

```text
1798080673: Client collector negotiated TLSv1.3 cipher TLS_AES_256_GCM_SHA384
1798080673: Client sensor-sim negotiated TLSv1.3 cipher TLS_AES_256_GCM_SHA384
```

Repeat the capture on the new port.

```bash
docker run --rm --network container:mqtt-broker nicolaka/netshoot:v0.14 tcpdump -i eth0 -nn -A -c 2 "tcp port 8883 and greater 150"
```

You get the same kind of address line, followed by bytes with no readable topic or payload:

```text
IP 10.10.10.20.51871 > 10.10.10.10.8883: Flags [P.], ... length 192
.P.1.8.8.W..K..i].N..j.+...k!7...}.../.+"<-V..`.&{.~e...R.&..8
```

## Questions

1. Which facts about the system are still visible in the second capture?
2. The plaintext packet carried 171 bytes and the encrypted one 192. Where might the extra bytes come from?
3. TLS protects the link. Who can still read every message?

<details>
<summary>Answers</summary>

1. Both IP addresses, both ports, packet sizes and timing. An observer can tell that `10.10.10.20` sends something of a constant size every five seconds, and which host receives it.
2. TLS 1.3 record overhead: a 5-byte header, one content-type byte and a 16-byte authentication tag come to 22 bytes. The figures above are from two separate captures, and one reading's JSON was a byte shorter than the other's.
3. The broker. It decrypts each message before passing it on, so anyone who controls the broker sees everything.

</details>

## Cleanup

Keep the generated files if you are going on to lab 02.

```bash
docker compose down
unset COMPOSE_FILE
```

PowerShell: `Remove-Item Env:COMPOSE_FILE`

To remove the generated credentials as well:

```bash
rm -rf certs .env broker/passwords broker/acl.conf
```
