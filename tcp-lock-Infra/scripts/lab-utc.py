"""Opt-in Lab UTC responder. Run --help for the approved LAN configuration."""
import argparse
import hmac
import ipaddress
import os
import socket
import time
from uuid import UUID

DOMAIN = b"tcp-lock-utc-v1|"
DEVICE = b"ESP32-001"
PORT = 18901


def answer(request: bytes, key: bytes, utc_us: int) -> bytes | None:
    if len(request) != len(DEVICE) + 37 or not request.startswith(DEVICE + b"|"):
        return None
    try:
        nonce = request.split(b"|", 1)[1].decode("ascii")
        if str(UUID(nonce, version=4)) != nonce:
            return None
    except (UnicodeError, ValueError):
        return None
    body = DOMAIN + request + b"|" + str(utc_us).encode("ascii")
    return body + b"|" + hmac.digest(key, body, "sha256").hex().encode("ascii")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--allow", default="127.0.0.1")
    parser.add_argument("--approved-lan", action="store_true")
    args = parser.parse_args()
    bind = ipaddress.IPv4Address(args.bind)
    peer = ipaddress.IPv4Address(args.allow)
    private = [ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    if not (bind.is_loopback and peer.is_loopback) and (
        not args.approved_lan or not any(bind in n and peer in n for n in private) or bind == peer
    ):
        parser.error("LAN requires explicit approval and two specific private IPv4 addresses.")
    key = os.environ.get("TCP_LOCK_HARDWARE_MQTT_POLICY_KEY", "").encode()
    if len(key) < 24:
        parser.error("Set the hardware policy key in the process environment.")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind((str(bind), PORT))
        next_reply = 0.0
        while True:
            data, remote = listener.recvfrom(193)
            tick = time.monotonic()
            if remote[0] != str(peer) or tick < next_reply:
                continue
            response = answer(data, key, time.time_ns() // 1000)
            if response:
                next_reply = tick + 0.5
                listener.sendto(response, remote)


if __name__ == "__main__":
    main()
