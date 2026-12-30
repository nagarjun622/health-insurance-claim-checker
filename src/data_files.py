"""Finds the data files: on your laptop in data/, or online in one locked file.

The policy text belongs to the insurers, so it is not public. pack_data.py locks it in
data_online.enc, and only the app has the key (DATA_KEY).
"""
import io
import os
import tempfile
import zipfile
from pathlib import Path

LOCKED_FILE = Path(__file__).parent.parent / "data_online.enc"
_unlocked = None  # the folder with the unlocked files, so we unlock only once


def data_file(name):
    global _unlocked

    local = Path("data") / name
    if local.exists():
        return local

    if _unlocked is None:
        key = os.getenv("DATA_KEY")
        if not key or not LOCKED_FILE.exists():
            raise RuntimeError(f"data/{name} was not found, and DATA_KEY or {LOCKED_FILE.name} is missing.")

        from cryptography.fernet import Fernet
        content = Fernet(key.strip().encode()).decrypt(LOCKED_FILE.read_bytes())
        folder = Path(tempfile.mkdtemp())
        with zipfile.ZipFile(io.BytesIO(content)) as files:
            files.extractall(folder)
        _unlocked = folder

    return _unlocked / name