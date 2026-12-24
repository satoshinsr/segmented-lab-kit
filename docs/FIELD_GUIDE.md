# Field guide

This is for someone who has to run the lab in front of a class, fix it when it misbehaves, or change it. The [README](../README.md) has the quick start. [HOW_IT_WORKS.md](HOW_IT_WORKS.md) goes further into individual settings, and [BUILD_LOG.md](BUILD_LOG.md) records the original test run.

## What it does

Students are often told to put IoT devices on their own subnet and to encrypt their traffic. Both are hard to believe until you have seen the alternative, and building the alternative on real kit takes switches, spare devices and most of a lesson.

This repository builds it on one computer. A simulated sensor sends readings to an MQTT broker, and a collector checks them. An untrusted machine sits on a second subnet. You can sniff the readings while they are plaintext, turn on TLS and find you no longer can, and then try to reach the broker from the wrong side of the network. Last, you open a single port and see how much damage that one port allows.

The three guides in `labs/` follow that order. No sensor hardware is involved, and every reading is a random number.

## How it was built

### The pieces

| File | What it is responsible for |
| --- | --- |
| `docker-compose.yml` | Both subnets, every fixed address, all six services, the plaintext profile |
| `docker-compose.tls.yml` | Only what changes under TLS: broker config, certificates, passwords, port 8883 |
| `broker/mosquitto-plaintext.conf` | One anonymous listener on 1883 |
| `broker/mosquitto-tls.conf` | One listener on 8883 that requires a certificate, a password and an ACL match |
| `services/common/mqtt_client.py` | `broker_address()` reads the host and port, `build_client()` sets the login, TLS and retry delay |
| `services/sensor_sim/sensor_sim.py` | `make_reading()` invents a reading, `main()` publishes it on a timer |
| `services/collector/collector.py` | `validate()` decides, `handle()` turns the decision into a log line |
| `scripts/gen_certs.sh` | Throwaway CA and three certificates |
| `scripts/gen_users.sh` | Two random passwords, written to `.env` and hashed into `broker/passwords` |
| `scripts/router.sh` | Runs inside the optional `router` container and forwards one port |

Four services start by default. `router` and `lab-client` belong to Compose profiles, so they stay off until a lab asks for them.

### Choices, and what was turned down

**The TLS file is an override.** A second, complete compose file would have been easier to read on its own. It would also have repeated the network layout, and the two copies would eventually disagree. The cost is that you must name both files, which is why the labs set `COMPOSE_FILE`.

**The router translates addresses.** Plain routing would be closer to a textbook diagram. It needs extra routes inside the broker and the untrusted node, and Docker's own firewall rules can interfere on some hosts. `scripts/router.sh` uses DNAT and SNAT instead, so neither end needs changing. The side effect is that the broker sees every such client as `10.10.10.2`, and lab 03 makes a question out of that.

**The networks are not marked `internal`.** That Compose option would cut the containers off from the internet. It also removes the default gateway, and a ping would fail with an unreachable network error before the packet left the container. With a gateway in place the packet leaves and is dropped on the way, which is what a firewall looks like from the client's side.

**Nothing is published to the host.** Publishing 1883 would let students use a desktop MQTT client. It would also offer an anonymous broker to whatever network the laptop is on. `lab-client` fills that gap.

**The broker asks for a certificate and a password.** Either would count as authentication. Having both gives lab 02 two failures that happen at different layers and leave different log messages.

**The untrusted node reuses the Mosquitto image.** A bare Alpine image is smaller, but it lacks `mosquitto_pub`, and this image is already on disk for the broker.

**`validate()` and `make_reading()` know nothing about MQTT.** `main()` in each program imports `mqtt_client` itself, so the unit tests run without `paho-mqtt` or a broker.

## What happens at run time

### Start-up

1. `docker compose up` creates `lab_iot_net` and `lab_untrusted_net`, then starts the broker with its config mounted read-only.
2. `sensor-sim` and `collector` start next. `depends_on` only waits for the broker container to exist, so both programs handle the broker not being ready.
3. Each program's `main()` reads its environment. A bad value stops it there with `configuration error: ...` and exit code 2.
4. `build_client()` sets a username if `MQTT_USERNAME` is present and turns on TLS if `MQTT_CA_FILE` is present. Those variables are the only difference between the profiles as far as the Python code is concerned.

### One reading, end to end

1. The loop in `sensor_sim.main()` wakes every `PUBLISH_INTERVAL` seconds. If the client is connected, it adds one to the sequence number and calls `make_reading()` for each ID in `SENSOR_IDS`.
2. The reading goes out as JSON at QoS 1 on the topic from `topic_for()`, for example `lab/sensors/bench-01/telemetry`.
3. The broker checks the ACL (TLS profile only) and forwards the message to subscribers.
4. The collector receives it because `on_connect()` subscribed to `lab/sensors/+/telemetry`. Subscribing there, and not once at start-up, means the subscription returns after a reconnect.
5. `validate()` checks the topic, size, JSON, field names, sensor ID, sequence number, timestamp and ranges, in that order, and raises `InvalidMessage` at the first problem.
6. `handle()` returns an `ACCEPTED` or `REJECTED` line, which goes to standard output. `docker compose logs collector` is the only record, and `docker compose down` deletes it.

### When it goes wrong

Each of these was produced on purpose on Linux, apart from expired certificates.

| What you see | Cause | What to do |
| --- | --- | --- |
| `required variable SENSOR_PASSWORD is missing a value` | TLS profile without `.env` | Run `scripts/gen_users.sh` |
| Broker exits with `Unable to load CA certificates` | TLS profile started before `scripts/gen_certs.sh` | Run `scripts/gen_certs.sh` and follow the commands it prints. See the note below |
| `cannot reach mqtt-broker:8883, retrying` | Broker stopped, or the TLS handshake failed | Read the broker log. A handshake failure leaves an `OpenSSL Error` line there |
| The same message, with `alert unknown ca` in the broker log | Certificates regenerated while some containers still use the old set | `docker compose down`, then `up -d` |
| `connect to mqtt-broker:8883: Not authorized`, repeating | Password in `.env` does not match `broker/passwords` | `scripts/gen_users.sh --force`, then `down` and `up -d` |
| `failed to create network ... Address already in use` | Another network on this machine uses the subnet | Remove it, or change the lab's addresses |
| `Resource is still in use` when stopping | The router is still running | `docker compose --profile routed down` |

The missing-certificate case leaves something behind. When Docker is asked to mount a file that does not exist, it creates an empty directory with that name, so `certs/ca.crt` becomes a folder. `gen_certs.sh` checks for this before it writes anything. It exits with code 1 and prints the commands that stop the lab, remove those directories and generate the certificates. They use `rmdir`, which refuses to delete a directory with anything in it, and include `sudo` when your account cannot write to `certs/`.

Certificates last 30 days. After that, expect the `cannot reach` message. This is the one row that has not been reproduced, and `scripts/gen_certs.sh --force` is the remedy.

If the broker disappears for a while, the simulator skips readings until it is back and does not store them. Readings published while the collector is away are lost too, because it uses a clean session. Neither container has a restart policy, so a program that exits stays stopped.

## Running, testing and extending it

### Run

Use the README's commands. For a class, start both profiles once on the actual machines beforehand so that the images are already downloaded.

### Test

```bash
python -m pip install -r tests/requirements.txt
python -m pytest
```

`tests/test_collector.py` and `tests/test_sensor_sim.py` cover the message logic. `tests/test_compose.py` protects the lab's safety properties: only the router joins both networks, nothing is published to the host, and the TLS config has no plaintext listener. If one of those fails after an edit, check the edit before you touch the test.

The tests never start a container. After changing a compose file, a broker config or a script, run the affected lab as well.

### Extend

**More sensors.** Add IDs to `SENSOR_IDS` in `docker-compose.yml`. `parse_sensor_ids()` allows lower-case letters, digits and hyphens. The ACL already covers any ID.

**A new field in the reading.** Add it to `make_reading()` and to `RANGES` in `collector.py`, and to `GOOD` in `tests/test_collector.py`. The collector rejects unknown fields, so changing the simulator alone produces a stream of `REJECTED` lines. `test_collector_accepts_every_simulated_reading` catches a mismatch.

**A third account.** This touches several files:

1. Add an `issue <name> clientAuth` line to `scripts/gen_certs.sh`, and add its key to the `chmod 0644` line.
2. Add a password to `scripts/gen_users.sh`. Its check that exactly two hashes came back needs updating too.
3. Give the account topics in `broker/acl.conf.example`. An existing `broker/acl.conf` is not overwritten, so copy the example across again.
4. Mount the certificate and pass the password in `docker-compose.tls.yml`.

**Different subnets.** Change `docker-compose.yml`, `scripts/router.sh`, `BROKER_IP` in `scripts/gen_certs.sh` and `tests/test_compose.py`, then regenerate the certificates.

### Keep it safe

- Do not add a `ports:` entry to the plaintext broker.
- Do not reuse the CA, keys or passwords anywhere else. Delete them with `rm -rf certs .env broker/passwords broker/acl.conf`.
- Check `git status` before committing. `.gitignore` covers the generated files at their normal paths, but not a password pasted into a document.
- Run packet captures only on the lab's own networks.

## Limitations

What the lab does not model:

- Isolation comes from Docker's firewall rules on one host. There are no switches, VLAN tags or trunks, so it cannot teach the mistakes people make with those.
- The host has an address on both subnets. A container can reach services listening on all of the host's interfaces.
- The collector cannot tell a genuine reading from a well-formed forgery. Lab 03 demonstrates this.
- The certificate and the password are checked separately, so one account's certificate works with the other's password.
- There is no certificate revocation, and `ca.key` is stored unencrypted.

What has not been tested:

- Windows and macOS, including Docker Desktop, Git Bash, WSL and the PowerShell lines in the labs. All live testing was on x86_64 Linux with Docker 29.10.1.
- Raspberry Pi or any other ARM machine.
- Real sensors, or any MQTT device other than the two programs here and the Mosquitto command-line clients.
- Load. Two simulated sensors every five seconds is the most it has been asked to do.
- A room full of learners. Timings and wording in the lab guides have not been tried on a class.

Mosquitto 2.1.4 also warns that future versions will refuse the password and ACL files because of their ownership and permissions. The image is pinned to that version. Moving to a newer one means fixing `scripts/gen_users.sh` first.
