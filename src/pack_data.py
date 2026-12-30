"""Lock the chunks and vectors in one file for the online app. Run it after build_index.py."""
import io
import os
import zipfile
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import load_dotenv

ENV_FILE = Path(".env")
LOCKED_FILE = Path("data_online.enc")

load_dotenv(ENV_FILE)
key = os.getenv("DATA_KEY")
if not key:
    key = Fernet.generate_key().decode()
    old = ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.exists() else ""
    if old and not old.endswith("\n"):
        old += "\n"
    ENV_FILE.write_text(f"{old}DATA_KEY={key}\n", encoding="utf-8")
    print("Made a new DATA_KEY and saved it in .env. Never share it.")

packed = io.BytesIO()
with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as files:
    for name in ("chunks.json", "vectors.npy"):
        files.write(Path("data") / name, name)

LOCKED_FILE.write_bytes(Fernet(key.encode()).encrypt(packed.getvalue()))
print(f"Saved {LOCKED_FILE} ({LOCKED_FILE.stat().st_size / 1_000_000:.1f} MB)")