"""Create local Lab TLS fixtures. Existing PKI material is kept intact."""

import argparse
import ipaddress
import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / ".env.m55a-tls"
REQUIRED = (
    "ca.pem",
    "ca.key",
    "other-ca.pem",
    "listeners/server.pem",
    "listeners/expired.pem",
    "listeners/server.key",
)


def create(path, san="DNS:localhost"):
    def openssl(*args):
        subprocess.run(
            ["openssl", *args], cwd=path, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    for prefix, label in (("ca", "TCP Lock M5.5A Lab"), ("other-ca", "TCP Lock negative test CA")):
        openssl(
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            f"{prefix}.key",
            "-out",
            f"{prefix}.pem",
            "-subj",
            f"/CN={label}",
            "-days",
            "30",
            "-sha256",
            "-addext",
            "basicConstraints=critical,CA:TRUE",
            "-addext",
            "keyUsage=critical,keyCertSign,cRLSign",
        )
    (path / "listeners").mkdir()
    openssl(
        "req",
        "-new",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-keyout",
        "listeners/server.key",
        "-out",
        "server.csr",
        "-subj",
        "/CN=localhost",
        "-sha256",
    )
    (path / "index.txt").touch()
    (path / "serial").write_text("1000\n", encoding="ascii")
    (path / "lab.cnf").write_text(
        "[ca]\ndefault_ca=lab\n[lab]\ndatabase=index.txt\nserial=serial\nnew_certs_dir=.\n"
        "certificate=ca.pem\nprivate_key=ca.key\ndefault_md=sha256\npolicy=lab_policy\n"
        "unique_subject=no\nx509_extensions=server\n[lab_policy]\ncommonName=supplied\n"
        "[server]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
        f"extendedKeyUsage=serverAuth\nsubjectAltName={san}\n",
        encoding="ascii",
    )
    now = datetime.now(UTC)
    for name, start, end in (("server", -1, 7), ("expired", -3, -2)):
        dates = [(now + timedelta(days=days)).strftime("%Y%m%d%H%M%SZ") for days in (start, end)]
        openssl(
            "ca",
            "-batch",
            "-config",
            "lab.cnf",
            "-startdate",
            dates[0],
            "-enddate",
            dates[1],
            "-in",
            "server.csr",
            "-out",
            f"listeners/{name}.pem",
            "-notext",
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab-ip")
    parser.add_argument("--approved-lan", action="store_true")
    args = parser.parse_args()
    dest, san = DEST, "DNS:localhost"
    if args.lab_ip:
        try:
            ip = ipaddress.IPv4Address(args.lab_ip)
        except ValueError:
            parser.error("Use the approved Lab IPv4 address.")
        if not args.approved_lan or not any(
            ip in ipaddress.IPv4Network(block) for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        ):
            parser.error("Use the approved private Lab IPv4 address and --approved-lan.")
        dest = ROOT / f".env.lab-tls-{ip}"
        san += f",IP:{ip}"
    if dest.exists():
        if not all((dest / name).is_file() for name in REQUIRED):
            raise SystemExit("Existing Lab TLS directory is incomplete. Inspect it before reissuing.")
        print("Existing Lab TLS material preserved.")
        return
    os.umask(0o077)
    try:
        with TemporaryDirectory(prefix=".env.m55a-staging-", dir=ROOT) as staging:
            path = Path(staging) / "pki"
            path.mkdir()
            create(path, san)
            path.rename(dest)
    except (OSError, subprocess.CalledProcessError):
        raise SystemExit(
            "Lab TLS material could not be created. Check OpenSSL and local permissions."
        ) from None
    print("Lab TLS material created in ignored local directory.")


if __name__ == "__main__":
    main()
