"""Which programs are using this PC's memory, for when the model doesn't fit."""

from __future__ import annotations

import json
import subprocess
import sys

_ASK = ("$o=Get-CimInstance Win32_OperatingSystem;"
        "$p=Get-Process|Group-Object ProcessName|ForEach-Object{[pscustomobject]@{n=$_.Name;"
        "gb=[math]::Round(($_.Group|Measure-Object PrivateMemorySize64 -Sum).Sum/1GB,1)}}|"
        "Sort-Object gb -Descending|Select-Object -First 5;"
        "@{free=[math]::Round($o.FreePhysicalMemory/1MB,1);total=[math]::Round($o.TotalVisibleMemorySize/1MB);"
        "room=[math]::Round($o.FreeVirtualMemory/1MB,1);top=@($p)}|ConvertTo-Json -Depth 3 -Compress")
_NAMES = {"llama-server": "another AI model (llama-server)", "ollama_llama_server": "another AI model (Ollama)",
          "vmmem": "a virtual machine or WSL", "vmmemWSL": "WSL (Linux on Windows)", "MsMpEng": "Windows Defender",
          "claude": "Claude", "chrome": "Chrome", "brave": "Brave", "msedge": "Edge", "firefox": "Firefox",
          "steamwebhelper": "Steam", "qbittorrent": "qBittorrent"}


def look() -> dict | None:
    """{"free", "total", "room", "top": [{"n", "gb"}]} in GB, or None if Windows won't say."""
    if sys.platform != "win32":
        return None
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _ASK], capture_output=True,
                           text=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def describe(seen: dict | None = None) -> str:
    """One or two plain sentences, or "" when unknown."""
    seen = seen or look()
    if not seen:
        return ""
    top = [f"{_NAMES.get(p['n'], p['n'])} {p['gb']:.1f} GB" for p in seen.get("top") or [] if p.get("gb", 0) >= 0.3]
    return (f"{seen['free']:.1f} of {seen['total']:.0f} GB of memory is free."
            + (f" Using the most now: {', '.join(top)}." if top else ""))
