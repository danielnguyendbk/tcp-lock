"""Fetch the approved Arduino Library Manager archives into ignored build/vendor."""

import gzip
import hashlib
import io
import json
import shutil
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

PINS = {
    "adafruit": ("Adafruit Fingerprint Sensor Library", "2.1.4"),
    "servo": ("ESP32Servo", "3.2.1"),
    "keypad": ("Keypad", "3.1.1"),
    "lcd": ("LiquidCrystal I2C", "1.1.2"),
}
INDEX = "https://downloads.arduino.cc/libraries/library_index.json.gz"


def download(url):
    endpoint = urllib.parse.urlsplit(url)
    if endpoint.scheme != "https" or endpoint.hostname != "downloads.arduino.cc":
        raise ValueError("Unexpected Arduino distribution endpoint")
    with urllib.request.urlopen(url, timeout=60) as response:
        if urllib.parse.urlsplit(response.geturl()).hostname != endpoint.hostname:
            raise ValueError("Unexpected Arduino distribution redirect")
        return response.read()


def main():
    destination = Path(__file__).resolve().parent / "build" / "vendor"
    destination.mkdir(parents=True, exist_ok=True)
    packages = json.loads(gzip.decompress(download(INDEX)))["libraries"]
    for key, (name, version) in PINS.items():
        package = next(item for item in packages if (item["name"], item["version"]) == (name, version))
        if key == "lcd" and "Frank de Brabander" not in package["author"]:
            raise ValueError("Unexpected LCD library author")
        archive = download(package["url"])
        digest = hashlib.sha256(archive).hexdigest()
        if package["checksum"].lower() != "sha-256:" + digest:
            raise ValueError(f"Invalid archive digest for {name}")
        target = destination / key
        if target.exists():
            if (target / ".archive-sha256").read_text().strip() != digest:
                raise ValueError(f"Existing build dependency differs: {name}")
        else:
            with tempfile.TemporaryDirectory(dir=destination) as staging:
                with zipfile.ZipFile(io.BytesIO(archive)) as source:
                    for entry in source.infolist():
                        path = Path(entry.filename)
                        if path.is_absolute() or ".." in path.parts or path.drive:
                            raise ValueError("Unsafe archive member")
                    source.extractall(staging)
                library, = Path(staging).iterdir()
                (library / ".archive-sha256").write_text(digest + "\n")
                shutil.move(str(library), target)
        print(f"{name} {version} {digest} {package['url']}")


if __name__ == "__main__":
    main()
