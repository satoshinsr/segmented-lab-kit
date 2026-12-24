#!/bin/sh
# Runs inside the router container (lab 03). It forwards one TCP port from the
# untrusted subnet to the broker and drops everything else it is asked to route.
set -eu

BROKER=10.10.10.10
UNTRUSTED_NET=10.10.20.0/24
UNTRUSTED_IP=10.10.20.2
IOT_IP=10.10.10.2
PORT="${FORWARD_PORT:-1883}"

# Start clean, so a container restart does not add the rules twice.
iptables -F FORWARD
iptables -t nat -F PREROUTING
iptables -t nat -F POSTROUTING

iptables -P FORWARD DROP
iptables -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A FORWARD -s "$UNTRUSTED_NET" -d "$BROKER" -p tcp --dport "$PORT" -j ACCEPT
iptables -t nat -A PREROUTING -d "$UNTRUSTED_IP" -p tcp --dport "$PORT" -j DNAT --to-destination "$BROKER:$PORT"
# The broker has no route to the untrusted subnet, so replies must come back here.
iptables -t nat -A POSTROUTING -d "$BROKER" -p tcp --dport "$PORT" -j SNAT --to-source "$IOT_IP"

echo "forwarding $UNTRUSTED_IP:$PORT to $BROKER:$PORT"
exec sleep infinity
