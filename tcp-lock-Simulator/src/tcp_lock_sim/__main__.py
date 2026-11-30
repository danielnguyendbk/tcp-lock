import argparse
import json
import logging
from pathlib import Path

from .device import Simulator


def repl(device):
    print(
        "Python simulator. Commands: status, scan <slot|unknown>, open, close, offline, online, enroll <ok|fail>, ack <ok|drop>, quit"
    )
    while True:
        try:
            command, *args = input("tcp-lock> ").strip().lower().split()
        except (EOFError, KeyboardInterrupt):
            return
        except ValueError:
            continue
        try:
            if command == "quit":
                return
            if command == "status":
                print(json.dumps(device.status(), ensure_ascii=False))
            elif command == "scan" and len(args) == 1:
                print(device.scan(None if args[0] == "unknown" else int(args[0])))
            elif command in {"open", "close"}:
                device.sensor({"open": "OPEN", "close": "CLOSED"}[command])
            elif command == "offline":
                device.disconnect()
            elif command == "online":
                device.connect()
            elif command == "enroll" and args in [["ok"], ["fail"]]:
                with device.lock:
                    device.fail_enroll = args == ["fail"]
            elif command == "ack" and args in [["ok"], ["drop"]]:
                with device.lock:
                    device.ignore_commands = args == ["drop"]
            else:
                print("Invalid command. Use status, scan, open, close, offline, online, enroll, ack or quit.")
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
