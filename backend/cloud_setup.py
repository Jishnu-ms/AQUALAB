"""Store the optional Roboflow key privately, independently of Firebase setup."""

from getpass import getpass
from pathlib import Path
from tempfile import NamedTemporaryFile
from dotenv import set_key
import os

key = getpass("Roboflow private API key (hidden, Enter to disable Cloud): ").strip()
if key and (not key.isascii() or not key.isprintable() or " " in key):
    raise SystemExit("Invalid key format. Settings unchanged.")
folder = Path.home() / ".config" / "aqualab"
folder.mkdir(mode=0o700, parents=True, exist_ok=True)
with NamedTemporaryFile(dir=folder, delete=False) as f:
    name = f.name
set_key(name, "ROBOFLOW_API_KEY", key)
os.chmod(name, 0o600)
os.replace(name, folder / "roboflow.env")
print("Cloud key saved privately." if key else "Cloud disabled.")
print("Restart the station. Choose a model in Vision. Local is the default.")
