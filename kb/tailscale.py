"""Find this computer's Tailscale name and address, so phones can reach OffLM
from anywhere (Wi-Fi or mobile data) without typing an IP address.

Uses the Tailscale command-line tool that comes with the Tailscale app.
Returns nothing if Tailscale isn't installed or isn't connected.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time

_cache: tuple[float, dict | None] = (0.0, None)


def _cli() -> str | None:
    exe = shutil.which("tailscale")
    if exe:
        return exe
    for p in (r"C:\Program Files\Tailscale\tailscale.exe", r"C:\Program Files (x86)\Tailscale\tailscale.exe",
              "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        if os.path.exists(p):
            return p
    return None


def status() -> dict | None:
    """{"name": "megadon", "dns": "megadon.tail1234.ts.net", "ip": "100.x.y.z"} or None (cached 60 s)."""
    global _cache
    t, value = _cache
    if time.time() - t < 60:
        return value
    value = None
    exe = _cli()
    if exe:
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        try:
            r = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=8, **kw)
            data = json.loads(r.stdout) if r.returncode == 0 else {}
            me = data.get("Self") or {}
            if data.get("BackendState") == "Running" and me:
                ips = [ip for ip in me.get("TailscaleIPs", []) if "." in ip]
                dns = (me.get("DNSName") or "").rstrip(".")
                value = {"name": me.get("HostName") or dns.split(".")[0], "dns": dns,
                         "ip": ips[0] if ips else None, "magicdns": bool(data.get("MagicDNSSuffix"))}
        except (OSError, ValueError, subprocess.SubprocessError):
            value = None
    _cache = (time.time(), value)
    return value
