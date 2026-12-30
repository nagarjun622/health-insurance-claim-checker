"""Finds the data files: on your laptop in data/, or online in a private Hugging Face dataset."""
import os
from pathlib import Path


def data_file(name):
    local = Path("data") / name
    if local.exists():
        return local

    repo, token = os.getenv("DATA_REPO"), os.getenv("HF_TOKEN")
    if not repo or not token:
        raise RuntimeError(f"data/{name} was not found, and DATA_REPO or HF_TOKEN is not set.")

    from huggingface_hub import hf_hub_download
    return Path(hf_hub_download(repo_id=repo, filename=name, repo_type="dataset", token=token))