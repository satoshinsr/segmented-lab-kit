# Lab 02: Broker authentication and ACLs

## Objectives

- Tell apart a TLS failure, an authentication failure and an authorisation failure.
- Read the broker's ACL and predict what each account can do.
- Change the ACL and confirm the effect.

## Setup

You need the certificates and passwords from lab 01. If `certs/` or `.env` is missing, run `bash scripts/gen_certs.sh` and `bash scripts/gen_users.sh`.

```bash
export COMPOSE_FILE=docker-compose.yml:docker-compose.tls.yml
docker compose up -d --build
docker compose run --rm lab-client
```

The last command opens a shell in a container on the IoT subnet. It holds the certificates of both accounts, and their passwords are in `$SENSOR_PASSWORD` and `$COLLECTOR_PASSWORD`. Set some shorthand inside that shell:

```sh
T=lab/sensors/bench-01/telemetry
CA="-h mqtt-broker -p 8883 --cafile /certs/ca.crt"
S="$CA --cert /certs/sensor-sim.crt --key /certs/sensor-sim.key -u sensor-sim"
C="$CA --cert /certs/collector.crt --key /certs/collector.key -u collector"
```

Keep a second terminal open on the broker log. Set `COMPOSE_FILE` there too.

```bash
docker compose logs -f --no-log-prefix mqtt-broker
```

## Part A: getting connected

Work through these in the lab client. `echo $?` prints the exit code.

**No client certificate.** The password is right, but the TLS handshake fails before the broker looks at it.

```sh
mosquitto_pub $CA -u sensor-sim -P "$SENSOR_PASSWORD" -t $T -m hi
```

```text
Error: The connection was lost
```

The broker log says `peer did not return a certificate`.

**Client does not trust the CA.** Leave out `--cafile` and the client is the one that refuses.

```sh
mosquitto_pub -h mqtt-broker -p 8883 -t $T -m hi
```

```text
Error: Protocol error
```

The broker log says `alert unknown ca`, which is the client reporting why it hung up.

**Wrong password.** The handshake succeeds this time, so the refusal comes from MQTT.

```sh
mosquitto_pub $S -P wrong -t $T -m hi
```

```text
Connection error: Connection Refused: not authorised
Error: The connection was refused
```

**Everything correct.**

```sh
mosquitto_pub $S -P "$SENSOR_PASSWORD" -t $T -m hi
```

There is no output and the exit code is 0. The collector still turns the message down, because `hi` is not a valid reading. `docker compose logs --no-log-prefix collector` shows:

```text
REJECTED "lab/sensors/bench-01/telemetry" reason="payload is not valid JSON"
```

## Part B: what each account may do

Read the rules in `broker/acl.conf`:

```text
user sensor-sim
topic write lab/sensors/+/telemetry

user collector
topic read lab/sensors/#
```

**The sensor publishes somewhere it should not.** `-V 5` selects MQTT 5, which can report the reason.

```sh
mosquitto_pub $S -P "$SENSOR_PASSWORD" -V 5 -q 1 -t lab/commands -m hi
```

```text
Warning: Publish 1 failed: Not authorized.
```

Run it again without `-V 5`. MQTT 3.1.1 has no way to refuse a single publish, so the client prints nothing and appears to have worked. Only the broker log shows `Denied PUBLISH`.

**The collector tries to publish.**

```sh
mosquitto_pub $C -P "$COLLECTOR_PASSWORD" -V 5 -q 1 -t $T -m hi
```

```text
Warning: Publish 1 failed: Not authorized.
```

**The sensor tries to listen.** `-W 7` gives up after seven seconds, which is longer than the publish interval.

```sh
mosquitto_sub $S -P "$SENSOR_PASSWORD" -t 'lab/#' -C 1 -W 7
```

```text
Timed out
```

**The collector listens.**

```sh
mosquitto_sub $C -P "$COLLECTOR_PASSWORD" -t 'lab/#' -C 1 -W 7
```

```text
{"sensor_id": "bench-01", "seq": 5, "ts": "2026-01-05T09:30:20+00:00", "temperature_c": 22.8, "humidity_pct": 40.9, "battery_v": 4.07}
```

The collector asked for `lab/#`, which is wider than its rule. Mosquitto applies the read rule to each message as it is delivered, so the wide subscription still only yields `lab/sensors/` topics.

## Part C: change the ACL

Leave the lab client with `exit`. In `broker/acl.conf`, add a line under `user sensor-sim`:

```text
topic write lab/commands
```

Restart the broker and open the client again.

```bash
docker compose restart mqtt-broker
docker compose run --rm lab-client
```

```sh
mosquitto_pub -h mqtt-broker -p 8883 --cafile /certs/ca.crt --cert /certs/sensor-sim.crt --key /certs/sensor-sim.key -u sensor-sim -P "$SENSOR_PASSWORD" -V 5 -q 1 -t lab/commands -m hi
```

This time there is no warning. The sensor and collector reconnect to the restarted broker on their own.

## Questions

1. A device "publishes fine" but nothing arrives at the collector. Which log do you open first, and why not the device's?
2. The broker checks a certificate and a password but does not check that they belong to the same account. What could someone holding the collector's certificate and the sensor's password do?

<details>
<summary>Answers</summary>

1. The broker's. With MQTT 3.1.1 a denied publish looks successful to the device.
2. Log in as `sensor-sim` and publish telemetry. Mosquitto's `use_identity_as_username true` closes that gap by taking the account name from the certificate.

</details>

## Cleanup

Leave the lab client with `exit`, then restore the ACL and stop the lab.

```bash
cp broker/acl.conf.example broker/acl.conf
docker compose down
unset COMPOSE_FILE
```

PowerShell: `Remove-Item Env:COMPOSE_FILE`

To remove the generated credentials:

```bash
rm -rf certs .env broker/passwords broker/acl.conf
```
