import argparse
from getpass import getpass
from os import environ

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import normalize_username, passwords
from app.core.database import engine
from app.models.schema import Admin


def create_admin(username: str) -> None:
    username = normalize_username(username)
    if not 1 <= len(username) <= 64:
        raise SystemExit("Username must have 1–64 characters.")
    password = environ.get("TCP_LOCK_ADMIN_PASSWORD")
    if password is None:
        password = getpass("New password: ")
        if password != getpass("Repeat password: "):
            raise SystemExit("The two passwords differ.")
    if not 12 <= len(password) <= 256:
        raise SystemExit("Password must have 12–256 characters.")
    with Session(engine()) as db:
        if db.scalar(select(Admin.id).where(Admin.username == username)):
            print("Admin already exists. Existing credentials were preserved.")
            return
        db.add(Admin(username=username, password_hash=passwords.hash(password)))
        db.commit()
    print("Admin created.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["create-admin"])
    parser.add_argument("username")
    args = parser.parse_args()
    create_admin(args.username)
