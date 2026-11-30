"""Capture a redacted, reproducible Phase 1 baseline for Frank.

Does not modify application state. Deliberately excludes credentials, device IDs,
network addresses, conversation data, feedback, and personal memory contents.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("KB_DATA_ROOT") or ROOT.parent)
BASE_URL = os.environ.get("FRANK_BASE_URL", "http://127.0.0.1:8765")
OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11435")


def git(*args: str) -> str | None:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return None


def get_json(url: str):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=4) as response:
            return json.load(response)
    except Exception as exc:
        return {"unavailable": type(exc).__name__}


def main() -> None:
    packs = get_json(BASE_URL + "/api/packs")
    models = get_json(BASE_URL + "/api/models")
    health = get_json(BASE_URL + "/api/health")
    settings_path = DATA / "frank-settings.json"
    try:
        raw_settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except Exception:
        raw_settings = {}

    pack_files = []
    pack_dir = ROOT / "packs"
    for path in sorted(pack_dir.glob("*.kbpack")):
        stat = path.stat()
        pack_files.append({
            "file": path.name,
            "bytes": stat.st_size,
            "modified_local": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(),
        })

    try:
        disk = shutil.disk_usage(ROOT)
        disk_state = {"total_bytes": disk.total, "free_bytes": disk.free}
    except OSError:
        disk_state = None

    ollama_exe = DATA / "runtime" / "ollama" / ("ollama.exe" if os.name == "nt" else "ollama")
    try:
        ollama_version = subprocess.check_output([str(ollama_exe), "--version"], text=True, stderr=subprocess.STDOUT, timeout=5).strip()
    except Exception:
        ollama_version = "unavailable"

    checks = []
    if isinstance(health, dict):
        checks = [
            {key: item.get(key) for key in ("id", "status", "detail")}
            for item in health.get("checks", [])
        ]

    manifest = {
        "schema_version": 1,
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": "Phase 1 frozen baseline; observational snapshot, not a quality certification",
        "project": {
            "root": str(ROOT),
            "branch": git("branch", "--show-current"),
            "commit": git("rev-parse", "HEAD"),
            "commit_subject": git("log", "-1", "--pretty=%s"),
            "working_tree_porcelain": git("status", "--porcelain"),
            "origin": git("remote", "get-url", "origin"),
        },
        "runtime": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "ollama_executable_version": ollama_version,
            "frank_base_url": BASE_URL,
            "ollama_base_url": OLLAMA_URL,
            "disk": disk_state,
        },
        "models": models,
        "operational_health": {
            "version": health.get("version") if isinstance(health, dict) else None,
            "checks": checks,
        },
        "settings_redacted": {
            "memory_auto_capture": bool(raw_settings.get("memory_auto_capture", False)),
            "phone_access_enabled": bool(
                raw_settings.get("phone_password") or raw_settings.get("devices")
            ),
            "paired_device_count": len(raw_settings.get("devices") or []),
            "credential_values_recorded": False,
        },
        "enabled_packs_api": packs if isinstance(packs, list) else packs,
        "pack_files": pack_files,
        "limitations": [
            "Knowledge-pack files are identified by name, byte size and modification time; full-file hashes were not computed because the installed corpus is approximately 59 GiB.",
            "The source-code baseline is anchored by the Git commit; this manifest does not include personal memory, conversations, feedback, credentials or network addresses.",
            "The operational health check's built-in quality-test result may be stale and is recorded as a status observation only.",
            "No claim is made that the answer model, retrieval or source library has passed independent quality evaluation.",
        ],
    }
    out = ROOT / "evals" / "phase1" / "baseline-20261130.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out}")
    print(f"Git: {manifest['project']['commit']} ({manifest['project']['working_tree_porcelain'] or 'clean'})")
    print(f"Models: {models}")
    print(f"Pack files: {len(pack_files)}; enabled packs: {len(packs) if isinstance(packs, list) else 'unknown'}")
    print(f"Health checks: {len(checks)}")
    if manifest["project"]["working_tree_porcelain"]:
        print("WARNING: working tree was not clean at capture time")


if __name__ == "__main__":
    main()
