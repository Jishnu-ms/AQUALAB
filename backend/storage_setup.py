"""Verify the private bucket before saving new settings, without echoing credentials."""

import asyncio, os, argparse, tempfile
from pathlib import Path
from getpass import getpass
from dotenv import set_key
from fastapi import HTTPException
from app.core.config import settings
from app.services.photos import check_bucket

parser = argparse.ArgumentParser()
parser.add_argument(
    "--check", action="store_true", help="Read-only check of existing settings"
)
args = parser.parse_args()
folder = Path.home() / ".config" / "aqualab"
if not args.check:
    old = settings.SUPABASE_URL
    new = input("Supabase project URL" + (f" [{old}]" if old else "") + ": ").strip()
    settings.SUPABASE_URL = (new or old).rstrip("/")
    key = getpass("New Supabase secret key (hidden): ").strip()
    if not key:
        raise SystemExit("No key entered. Settings unchanged.")
    settings.SUPABASE_SERVICE_KEY = key
    settings.SUPABASE_BUCKET = (
        input(f"Private bucket [{settings.SUPABASE_BUCKET}]: ").strip()
        or settings.SUPABASE_BUCKET
    )
try:
    asyncio.run(check_bucket(force=True))
except HTTPException as exc:
    raise SystemExit(exc.detail + " Settings unchanged.") from None
print("Private bucket verified:", settings.SUPABASE_BUCKET)
if not args.check:
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        name = tmp.name
    for k in ("SUPABASE_URL", "SUPABASE_BUCKET", "SUPABASE_SERVICE_KEY"):
        set_key(name, k, getattr(settings, k))
    os.chmod(name, 0o600)
    os.replace(name, folder / "storage.env")
    print(
        "Settings saved to ~/.config/aqualab/storage.env. Restart AquaLab in live mode."
    )
