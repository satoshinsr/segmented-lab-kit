# Build log

Covers the initial release and one later fix, December 2026.

## Test environment

A Linux x86_64 cloud container running Docker 29.10.1, Docker Compose 5.8.1, Mosquitto 2.1.4 and OpenSSL 3.0.13. The Docker daemon was real, and every service in both compose files was started.

The two Python images were built from the Dockerfiles in this repository, with one change outside it: a temporary compose override added the test environment's proxy certificate so that `pip` could reach PyPI.

## What was run

Static and unit checks:

- `python -m pytest`: 51 tests passed. They cover the simulator, the collector's validation, and the network layout in the compose files.
- `docker compose config` accepted the base file alone and the base plus TLS files. Without `.env`, the TLS pair stops with "run scripts/gen_users.sh first", as intended.
- ShellCheck reported nothing for the three shell scripts.

`scripts/gen_certs.sh`, in a temporary directory with a space in its path:

- All three leaf certificates verified against the CA, and the broker certificate verified for the host name `mqtt-broker`.
- A second run refused to overwrite the CA, and `--force` replaced it.
- The directory was mode 0700 and `ca.key` 0600. The temporary directory was deleted afterwards.

Later fix: starting the TLS profile before generating certificates used to leave directories that made `gen_certs.sh` fail with an unhelpful OpenSSL error. The script now detects them and prints recovery commands. This was checked by causing the fault in Docker, once with every certificate missing and once with only `broker.key` missing. Running the printed commands brought telemetry back both times. The `sudo` form was printed for an ordinary user but not executed.

Live lab checks:

- Lab 01: telemetry reached the collector under both profiles. Topic and payload were readable in the 1883 capture and not in the 8883 capture. Both clients negotiated TLS 1.3.
- Lab 02: each refusal gave the output shown in the guide. The ACL edit took effect after a broker restart.
- Lab 03: direct ping and TCP from the untrusted node failed. Through the router, 1883 opened and 8883 stayed closed. The forged reading was accepted. In the TLS extension the port opened and the subscriber was refused.
- The router checks were repeated with `net.bridge.bridge-nf-call-iptables` set to 1 and to 0, with the same results.

The expected output in the lab guides comes from these runs. Timestamps were changed, and long lines and unprintable bytes were trimmed.

## What was not run

- Docker Desktop on Windows or macOS. The PowerShell lines and the Git Bash and WSL advice are untested.
- Podman, rootless Docker, and ARM hardware such as a Raspberry Pi.
- A class working through the guides.

## Decisions

- No ports are published to the host, because one profile is an anonymous broker.
- The TLS file is an override, so the network layout is defined once.
- Client certificates are required in addition to passwords. That gives lab 02 a TLS failure and an authentication failure to compare.
- `untrusted-node` reuses the Mosquitto image, which already includes `mosquitto_pub`, `nc` and `ping`.
- The router uses address translation. [HOW_IT_WORKS.md](HOW_IT_WORKS.md) gives the reason.
- Broker and capture images are pinned to exact versions, and so is `paho-mqtt`. The Python base image follows `3.12-alpine` to pick up patch releases.
