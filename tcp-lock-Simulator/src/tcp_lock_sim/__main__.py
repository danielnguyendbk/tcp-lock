import argparse
import json
import logging
from getpass import getpass
from pathlib import Path

from .device import Simulator


def repl(device):
    print(
        "Python simulator. Commands: setup, admin, logout, user <name>, enable|disable <user-id>, add|delete <user-id> <slot>, pin, change-pin <ADMIN|UNLOCK>, mode <mode> <single|dual>, settings <JSON>, exit, status, scan <slot|unknown>, open, close, offline, pair, unpair, online, enroll <ok|fail>, ack <ok|drop>, quit"
    )
    while True:
        try:
            command, *args = input("tcp-lock> ").strip().split()
        except (EOFError, KeyboardInterrupt):
            return
        except ValueError:
            continue
        try:
            if command == "quit":
                return
            if command == "status":
                print(json.dumps(device.status(), ensure_ascii=False))
            elif command == "setup":
                admin, unlock = getpass("New admin PIN: "), getpass("New unlock PIN: ")
                if admin != getpass("Confirm admin PIN: ") or unlock != getpass("Confirm unlock PIN: "):
                    raise ValueError("PIN confirmation differs")
                device.setup(admin, unlock)
            elif command == "admin":
                device.admin(getpass("Admin PIN: "))
            elif command == "logout":
                with device.lock:
                    device.local.session = 0
            elif command == "user" and args:
                print(device.manage("SAVE_USER", {"name": " ".join(args), "active": True}))
            elif command in ("enable", "disable") and len(args) == 1:
                person = next((p for p in device.status()["people"] if p["id"] == args[0]), None)
                if not person:
                    raise ValueError("UNKNOWN_USER")
                device.manage(
                    "SAVE_USER", {"user": args[0], "name": person["name"], "active": command == "enable"}
                )
            elif command in ("add", "delete") and len(args) == 2:
                device.manage(
                    "ENROLL" if command == "add" else "DELETE_PRINT", {"user": args[0], "slot": int(args[1])}
                )
            elif command == "mode" and len(args) == 2 and args[1] in ("single", "dual"):
                device.manage("SECURITY", {"mode": args[0].upper(), "dual": args[1] == "dual"})
            elif command == "settings":
                device.manage("OPERATING", {"settings": json.loads(" ".join(args))})
            elif command == "change-pin" and len(args) == 1:
                kind = args[0].upper()
                current = getpass("Current admin PIN: ") if kind == "ADMIN" else ""
                pin = getpass("New PIN: ")
                if pin != getpass("Confirm new PIN: "):
                    raise ValueError("PIN confirmation differs")
                device.manage("PIN", dict(pin_type=kind, pin=pin, current=current))
            elif command in ("pin", "exit"):
                print(
                    device.authenticate("PIN", pin=getpass("Unlock PIN: "))
                    if command == "pin"
                    else device.authenticate("EXIT")
                )
            elif command == "scan" and len(args) == 1:
                print(device.scan(None if args[0] == "unknown" else int(args[0])))
            elif command in {"open", "close"}:
                device.sensor({"open": "OPEN", "close": "CLOSED"}[command])
            elif command == "offline":
                device.disconnect()
            elif command in ("pair", "unpair"):
                device.manage("PAIR", {"enable": command == "pair"})
                if command == "pair":
                    device.connect()
            elif command == "online":
                device.connect()
            elif command == "enroll" and args in [["ok"], ["fail"]]:
                with device.lock:
                    device.fail_enroll = args == ["fail"]
            elif command == "ack" and args in [["ok"], ["drop"]]:
                with device.lock:
                    device.ignore_commands = args == ["drop"]
            else:
                print(
                    "Invalid command. Use status, scan, open, close, offline, pair, unpair, online, enroll, ack or quit."
                )
        except ValueError as error:
            print(error)


def main():
    parser = argparse.ArgumentParser(description="TCP Lock MQTT device simulator")
    parser.add_argument("--db", type=Path, default=Path("data/simulator.sqlite3"))
    parser.add_argument("--heartbeat", type=float, default=10)
    parser.add_argument("--daemon", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    device = Simulator(args.db, heartbeat=args.heartbeat)
    try:
        device.start()
        if args.daemon:
            while not device.stop.wait(1):
                pass
        else:
            repl(device)
    except KeyboardInterrupt:
        pass
    finally:
        device.close()


if __name__ == "__main__":
    main()
