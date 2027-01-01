"""Terminal Frank's setup commands: status and fixes, packs, builds, models, updates, autopilot,
phone access and memory. They call the same server actions as the page did, so the page can stay
parked. Mixed into kb.terminal.Terminal."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import finder, improve, packs as packs_mod, qr, settings

ACCENT, DIM, BOLD, RED, GREEN, YELLOW = "38;5;173", "2", "1", "31", "32", "33"
MARK = {"ok": ("✓", GREEN), "warn": ("!", YELLOW), "fail": ("✗", RED)}


def dropped(line: str) -> list[Path]:
    """The files in a message that is nothing but file paths. Dropping a file on the window types its
    full path, in quotes when it has spaces; several files come one after another."""
    def path(text: str) -> Path | None:
        try:
            p = Path(text)
            return p if p.is_absolute() and (p.is_file() or (p.is_dir() and os.name == "nt")) else None
        except (OSError, ValueError):
            return None
    line = line.strip()
    whole = path(line.strip("\"'"))  # typed or pasted without quotes
    if whole:
        return [whole]
    found = [path(a or b or c) for a, b, c in re.findall(r"\"([^\"]+)\"|'([^']+)'|(\S+)", line)]
    return found if found and all(found) else []


class SetupCommands:
    # -- plumbing (Terminal provides out, say, dim, readline, confirm) --------------------------------
    def api(self, path: str, body: dict | None = None, timeout: float = 60) -> dict:
        """GET (no body) or POST to Frank's own server. Errors come back as {"error": ...}."""
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read() or b"{}") or {"error": f"HTTP {e.code}"}
            except ValueError:
                return {"error": f"HTTP {e.code}"}
        except (urllib.error.URLError, OSError, ValueError) as e:
            return {"error": f"Frank's server didn't answer ({e})"}

    def _done(self, r: dict, ok_text: str):
        if r.get("error"):
            self.say(r["error"], RED)
        elif r.get("queued") is False:
            self.dim("That's already queued or running. /status shows progress.")
        else:
            self.dim(r.get("message") or ok_text)

    def row(self, n, text: str, note: str = ""):
        num = self.out.c(DIM, f"{n:>3}") if n != "" else "   "
        self.out.line(f"{num} {text}" + (self.out.c(DIM, f"  {note}") if note else ""))

    # -- notices: finished jobs, shown above the next prompt -------------------------------------------
    def job_notices(self):
        st = self.api("/api/jobs", timeout=5)
        if st.get("error"):
            return
        recent = st.get("recent") or []
        if self._seen_jobs is None:  # first look: only what finishes from now on
            self._seen_jobs = {(j["id"], j.get("seconds")) for j in recent}
            return
        for j in reversed(recent):
            key = (j["id"], j.get("seconds"))
            if key in self._seen_jobs:
                continue
            self._seen_jobs.add(key)
            mark, colour = ("✓", GREEN) if j.get("ok") else ("✗", RED)
            mins = j.get("seconds", 0) // 60
            self.out.line("  " + self.out.c(colour, mark) + " " + j["label"]
                          + self.out.c(DIM, f"  {mins} min" if mins else "")
                          + ("" if j.get("ok") else self.out.c(DIM, f"  {str(j.get('message', ''))[:120]}")))
            if j["id"] == "eval:models" and j.get("ok"):
                for line in str(j.get("message", "")).splitlines():
                    self.say("  " + line)
            for name in j.get("unread") or []:
                self.say(f"! Frank found too little text in {name} to search it.", YELLOW)

    _seen_jobs = None

    def jobs_line(self, st: dict) -> str:
        cur = st.get("current")
        if not cur:
            return ""
        prog = cur.get("progress")
        pct = f"{int(prog * 100)}%, " if isinstance(prog, (int, float)) and 0 < prog <= 1 else ""
        pages = re.match(r"OCR .*: (\d+)/(\d+) pages$", prog) if isinstance(prog, str) else None
        if pages:
            pct = f"page {pages[1]} of {pages[2]}, "
        queued = len(st.get("queue") or [])
        return (f"Working on: {cur['label']} ({pct}{cur.get('elapsed', 0) // 60} min)"
                + (f" · {queued} more queued" if queued else ""))

    # -- /status and /fix ------------------------------------------------------------------------------
    def status(self):
        h = self.api("/api/health", timeout=120)
        if h.get("error"):
            return self.say(h["error"], RED)
        self._checks = h.get("checks") or []
        v = h.get("version") or {}
        self.out.line()
        self.say("Frank " + self.out.c(DIM, f"{v.get('sha', '?')} · {v.get('date', '')}"), BOLD)
        fixes = []
        for c in self._checks:
            mark, colour = MARK.get(c["status"], ("?", DIM))
            note = ""
            if c.get("fix") and c["status"] != "ok":
                fixes.append(c)
                note = f"/fix {len(fixes)}: {c['fix'].get('label', 'fix it')}"
            detail = " ".join(str(c.get("detail", "")).split())
            self.out.line(f"  {self.out.c(colour, mark)} {c['title']:<28}" + self.out.c(DIM, detail[:70]))
            if note:
                self.out.line("    " + self.out.c(ACCENT, note))
        self._fixes = fixes
        up = h.get("update") or {}
        if up.get("available"):
            self.say(f"Update available: {len(up.get('changes') or [])} change(s) · /update", ACCENT)
        ap = self.api("/api/autopilot")
        if not ap.get("error"):
            last = ap.get("last_run") or {}
            self.dim("Autopilot " + ("on" if ap.get("on") else "off (/autopilot on)")
                     + (f" · last run {last.get('time', '')}" if last.get("time") else ""))
        line = self.jobs_line(self.api("/api/jobs"))
        if line:
            self.say(line, ACCENT)
        if not fixes:
            self.dim("Nothing needs fixing.")

    def fix(self, arg: str):
        fixes = getattr(self, "_fixes", None)
        if fixes is None:
            self.status()
            fixes = self._fixes
        if not fixes:
            return
        if not (arg.isdigit() and 1 <= int(arg) <= len(fixes)):
            return self.dim(f"Which one? /fix 1 to /fix {len(fixes)} (see /status).")
        f = dict(fixes[int(arg) - 1]["fix"])
        label = f.pop("label", "Fix")
        self._done(self.api("/api/health", f, timeout=120), f"Started: {label}. /status shows progress.")
        self._fixes = None

    # -- /packs and /build -----------------------------------------------------------------------------
    def packs(self, arg: str):
        items = self.api("/api/packs")
        if isinstance(items, dict) and items.get("error"):
            return self.say(items["error"], RED)
        if arg.isdigit() and 1 <= int(arg) <= len(items):
            p = items[int(arg) - 1]
            r = self.api("/api/setup", {"action": "pack_on", "name": p["name"], "on": not p.get("on", True)})
            if r.get("error"):
                return self.say(r["error"], RED)
            self.dim(f"{p['title']}: {'off: answers leave it out' if p.get('on', True) else 'on'}.")
            items = self.api("/api/packs")
        self.out.line()
        self.say("Your library", BOLD)
        for n, p in enumerate(items, 1):
            on = p.get("on", True)
            mark = self.out.c(GREEN, "●") if on else self.out.c(DIM, "○")
            title = f"{p['title'][:40]:<40}"
            self.row(n, f"{mark} {title if on else self.out.c(DIM, title)}", f"{p.get('docs', 0):,} articles · {p.get('size', '')}")
        lib = self.api("/api/library", timeout=120)
        new = [s for s in lib.get("sources") or [] if not s.get("built")]
        if new:
            self.say(f"{len(new)} download(s) or folder(s) not built yet · /build", ACCENT)
        self.dim("/packs <n> turns a pack on or off · /build turns downloads into packs")

    def build(self, arg: str):
        lib = self.api("/api/library", timeout=120)
        if lib.get("error"):
            return self.say(lib["error"], RED)
        sources = lib.get("sources") or []
        if not arg:
            new = [s for s in sources if not s.get("built")]
            self.out.line()
            if not new:
                self.dim("Everything in your library folders is built.")
            else:
                self.say("Not built yet", BOLD)
                for s in new:
                    self.row("", "· " + s["label"], s.get("size", ""))
                if self.confirm(f"Build {'it' if len(new) == 1 else f'all {len(new)}'} now? Big Wikipedia files take hours. (y/n) "):
                    self._done(self.api("/api/library", {"action": "build_all"}),
                               "Building in the background. Keep chatting; a ✓ appears here when each is done.")
            built = [s for s in sources if s.get("built")]
            if built:
                self.dim("To rebuild one: /build list")
            return
        if arg == "list":
            self.out.line()
            for n, s in enumerate(sources, 1):
                self.row(n, s["label"], ("built" if s.get("built") else "new") + f" · {s.get('size', '')}")
            return self.dim("/build <n> builds or rebuilds that one")
        if arg.isdigit() and 1 <= int(arg) <= len(sources):
            s = sources[int(arg) - 1]
            r = self.api("/api/library", {"action": "rebuild" if s.get("built") else "build", "id": s["id"]})
            return self._done(r, f"Building {s['label']} in the background.")
        self.dim("/build, /build list, or /build <n>")

    # -- files dropped on the window -------------------------------------------------------------------
    MAX_FILE = 300 * 1024 * 1024  # the server's limit

    def add_files(self, files: list[Path]):
        if self.private:
            return self.dim("Private chat: files would be saved in your library, so nothing was added. /new first, then drop it.")
        good = []
        for f in files:
            if f.is_dir():
                self.say(f"{f.name} is a folder. Drop the files in it, or copy it into Library\\My documents and "
                         "type /build.")
            elif f.suffix.lower() not in packs_mod.TEXT_EXT:
                self.say(f"Frank can't read {f.name}. It takes PDF, text, Markdown and web page (.html) files; "
                         "save anything else as a PDF first.")
            elif not 0 < f.stat().st_size <= self.MAX_FILE:
                self.say(f"{f.name} is " + ("over 300 MB: copy it into a folder in Library\\My documents and type /build."
                                            if f.stat().st_size else "empty."))
            else:
                good.append(f)
        if not good:
            return
        what = good[0].name if len(good) == 1 else f"these {len(good)} files"
        if not self.confirm(f"Add {what} to your documents? (y/n) "):
            return self.dim("Not added.")
        added = 0
        for f in good:
            r = self.send_file(f)
            if r.get("error"):
                self.say(f"{f.name}: {r['error']}", RED)
                continue
            added += 1
            if r.get("already"):
                self.dim(f"{f.name} was already there, so Frank is reading it again.")
            if r.get("scanned"):
                self.dim(f"If {f.name} is a scan (pictures of pages), Frank needs its scan reader: see /status.")
        if added:
            self.dim("Reading and building now. A scanned PDF takes about 4 seconds a page; /status shows how far it is. "
                     "Keep chatting: a ✓ appears here when it's done.")

    def send_file(self, f: Path) -> dict:
        try:
            with open(f, "rb") as body:
                req = urllib.request.Request(
                    f"{self.base}/api/upload?name={urllib.parse.quote(f.name)}", data=body, method="POST",
                    headers={"X-Frank-Upload": "1", "Content-Length": str(f.stat().st_size),
                             "Content-Type": "application/octet-stream"})
                with urllib.request.urlopen(req, timeout=300) as r:
                    return json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read())
            except ValueError:
                return {"error": f"HTTP {e.code}"}
        except (urllib.error.URLError, OSError, ValueError) as e:
            return {"error": f"couldn't add it ({e})"}

    # -- /models ---------------------------------------------------------------------------------------
    def models(self, arg: str):
        words = arg.split()
        su = self.api("/api/setup")
        md = self.api("/api/models")
        if su.get("error") or md.get("error"):
            return self.say(su.get("error") or md.get("error"), RED)
        installed = [m for m in su.get("models") or [] if "embed" not in m["name"]]
        recommended = [m for m in su.get("recommended") or [] if not m.get("installed")]
        everything = installed + recommended
        if words and words[0] in ("get", "remove", "deep") and len(words) > 1:
            target = " ".join(words[1:])
            pick = (everything[int(target) - 1]["name"] if target.isdigit() and 1 <= int(target) <= len(everything)
                    else target)
            if words[0] == "get":
                return self._done(self.api("/api/setup", {"action": "pull_model", "model": pick}),
                                  f"Downloading {pick} in the background. A ✓ appears here when it's done.")
            if words[0] == "remove":
                if not any(m["name"] == pick for m in su.get("models") or []):
                    return self.say(f"{pick} isn't installed.", RED)
                if self.confirm(f"Delete {pick} from the drive? (y/n) "):
                    self._done(self.api("/api/setup", {"action": "delete_model", "model": pick}), f"Deleted {pick}.")
                return
            return self._done(self.api("/api/setup", {"action": "set_deep_model", "model": pick}),
                              f"/deep now uses {pick}.")
        self.out.line()
        self.say("Installed", BOLD)
        main, deep = self.model or md.get("default"), md.get("deep")
        for n, m in enumerate(installed, 1):
            tag = " (main)" if m["name"] == main else " (/deep)" if m["name"] == deep else ""
            self.row(n, f"{m['name'][:44]:<44}" + self.out.c(ACCENT, f"{tag:<9}"), m.get("size", ""))
        if recommended:
            self.say("Recommended, not installed", BOLD)
            for n, m in enumerate(recommended, len(installed) + 1):
                self.row(n, f"{m['name'][:44]:<44}         ", f"{m.get('size', '')} · {str(m.get('about', ''))[:60]}")
        if su.get("downloading"):
            self.say("Downloading: " + ", ".join(str(d.get("model", d)) if isinstance(d, dict) else str(d)
                                                  for d in su["downloading"]), ACCENT)
        self.dim("/model picks the main one · /models get <n> · /models deep <n> · /models remove <n>")

    # -- /find: tools and models from the internet ---------------------------------------------------
    _found: list[dict] = []

    def find(self, arg: str):
        word, _, rest = arg.partition(" ")
        word, rest = word.lower(), rest.strip()
        if self.private and word == "get":
            return self.dim("Private chat: a download would stay on the drive, so nothing was done. /new first.")
        try:
            if word in ("model", "models"):
                return self._find_models(rest)
            if word == "updates":
                return self._find_updates()
            if word == "test" and rest:
                return self._find_test(rest)
            if word == "get" and rest:
                return self._find_get(self._pick_found(rest))
            if word in ("tool", "tools") and rest:
                return self._find_tools(rest)
            if word and word not in ("tool", "tools", "get", "test"):
                return self._find_tools(arg)
        except finder.Problem as e:
            return self.say(f"Nothing done: {e}.", RED)
        self.out.line()
        self.say("/find models              new models without refusals that fit this PC (/find models qwen for one kind)")
        self.say("/find tool <what for>     programs on GitHub, like: /find tool 3d printing slicer")
        self.say("/find get <n>             size and source, then it asks before downloading")
        self.say("/find test <model>        the same questions to it and to your current model")
        self.say("/find updates             newer versions of the tools you got here")

    def _pick_found(self, n: str) -> dict:
        if n.isdigit() and 1 <= int(n) <= len(self._found):
            return self._found[int(n) - 1]
        raise finder.Problem("look first, with /find models or /find tool, then use a number from that list")

    def _find_models(self, words: str):
        self.dim("Looking on Hugging Face…")
        md = self.api("/api/models")
        main = self.model or md.get("default") or ""
        d = finder.models(words)
        self._found = d["models"]
        self.out.line()
        if not self._found:
            return self.dim("Nothing new that fits this PC.")
        self.say(f"Models that fit this PC (up to {d['limit'] / 1e9:.0f} GB), newest first", BOLD)
        installed = set(md.get("models") or [])
        for n, m in enumerate(self._found, 1):
            notes = [m["date"], f"{m['size'] / 1e9:.0f} GB", f"{m['downloads']:,} downloads"]
            notes += ["installed"] if m["name"] in installed else []
            notes += ["needs a newer Ollama"] if m["runs"] is False else []
            notes += ["slow here"] if m["slow"] else []
            self.out.line(f"  {self.out.c(DIM, f'{n:>2}')}  {m['repo']}")
            self.out.line("      " + self.out.c(DIM, " · ".join(notes)))
        self.dim(f"Yours: {main.split('/')[-1]}. Downloads show what's popular, not what's better: /find get <n>, then /find test <n>.")

    def _find_tools(self, words: str):
        self.dim("Looking on GitHub…")
        self._found = finder.tools(words)
        self.out.line()
        if not self._found:
            return self.dim("Nothing found. Fewer or other words may help.")
        for n, t in enumerate(self._found, 1):
            self.out.line(f"  {self.out.c(DIM, f'{n:>2}')}  {t['repo']}" + self.out.c(DIM, f"  {t['stars']:,} stars · "
                          f"changed {t['updated']} · licence: {t['licence']}" +
                          (f" · on the {t['list']} list" if t.get("list") else "")))
            if t["about"]:
                self.out.line("      " + t["about"][:110])
        self.dim("/find get <n> shows its files and asks first. Frank hasn't checked any of these for safety.")

    def _find_get(self, what: dict):
        free = shutil.disk_usage(settings.DATA_ROOT).free
        if what.get("name", "").startswith("hf.co/"):
            self.out.line()
            self.say(what["name"], BOLD)
            self.say(f"From https://huggingface.co/{what['repo']}")
            self.say(f"{what['size'] / 1e9:.1f} GB ({free / 1e9:.0f} GB free) · licence: {what['licence']}")
            if what["runs"] is False:
                self.say(f"This drive's Ollama doesn't know this kind yet ({what['kind']}): it won't run until Ollama is updated.", YELLOW)
            if what["size"] + 5e9 > free:
                raise finder.Problem("there isn't enough free space for it")
            if not self.confirm("Download it? Your current model stays the main one. (y/n) "):
                return self.dim("Not downloaded.")
            return self._done(self.api("/api/setup", {"action": "pull_model", "model": what["name"]}),
                              "Downloading in the background; a ✓ appears here when it's done. Then: /find test " + what["name"])
        rel = finder.release(what["repo"])
        self.out.line()
        if not rel["files"]:
            return self.say(f"{what['repo']} has no ready-made Windows download. Its page: {what['page']}")
        self.say(f"{rel['repo']} {rel['version']}, {rel['date']}", BOLD)
        for n, f in enumerate(rel["files"], 1):
            self.row(n, f["name"], f"{f['size'] / 1e6:,.0f} MB" + ("" if f["sha256"] else " · no checksum to check it with"))
        self.out.write("  Which file? A number, or Enter for none: ")
        pick = self.readline().strip()
        if not (pick.isdigit() and 1 <= int(pick) <= len(rel["files"])):
            return self.dim("Not downloaded.")
        f = rel["files"][int(pick) - 1]
        if f["size"] + 1e9 > free:
            raise finder.Problem("there isn't enough free space for it")
        if not self.confirm(f"Download {f['name']} ({f['size'] / 1e6:,.0f} MB) from {f['url'].split('/releases/')[0]}? (y/n) "):
            return self.dim("Not downloaded.")
        path = self.with_progress("Downloading…", lambda tell, stopped: finder.download(
            rel, f, lambda got: tell(f"Downloading, {got / 1e6:,.0f} of {f['size'] / 1e6:,.0f} MB…"), stopped))
        self.say(f"Saved, not opened: {path}")

    def _find_updates(self):
        self.out.line()
        got = finder.updates()
        if not got:
            return self.dim("No tools from /find yet. Frank itself updates with /update.")
        self._found = [{"repo": t["repo"], "page": f"https://github.com/{t['repo']}"} for t in got]
        for n, t in enumerate(got, 1):
            self.row(n, t["repo"], t.get("problem") or (f"{t.get('version')} → {t['newest']} ({t['date']})" if t["new"]
                                                        else f"{t.get('version')}, up to date"))
        if any(t["new"] for t in got):
            self.dim("/find get <n> downloads the new one next to the old one.")

    def _find_test(self, which: str):
        md = self.api("/api/models")
        main = self.model or md.get("default") or ""
        name = self._pick_found(which).get("name", "") if which.isdigit() else which
        if name == main:
            raise finder.Problem("that's already your main model")
        self._done(self.api("/api/setup", {"action": "test_models", "models": [main, name]}),
                   "Asking both the same questions. It takes a while (often half an hour) and answers are slow meanwhile; "
                   "the result appears here.")

    # -- /update ---------------------------------------------------------------------------------------
    def update(self, arg: str):
        self.dim("Checking for a new version…")
        r = self.api("/api/health", {"action": "check_updates"}, timeout=60)
        if r.get("error"):
            return self.say(r["error"], RED)
        if not r.get("available"):
            return self.dim(r.get("note") or "Frank is up to date.")
        self.out.line()
        self.say("What's new", BOLD)
        for c in (r.get("changes") or [])[:12]:
            self.out.line("  " + self.out.c(ACCENT, "•") + " " + str(c.get("subject", c) if isinstance(c, dict) else c)[:90])
        if self.confirm("Install it now? Frank restarts by itself when it's done; your chats are saved. (y/n) "):
            self._done(self.api("/api/health", {"action": "update"}),
                       "Updating. Frank will close and start again on its own in a minute.")

    # -- /autopilot ------------------------------------------------------------------------------------
    def autopilot(self, arg: str):
        if arg in ("on", "off"):
            r = self.api("/api/autopilot", {"action": "set", "on": arg == "on"})
            if r.get("error"):
                return self.say(r["error"], RED)
        elif arg == "run":
            return self._done(self.api("/api/autopilot", {"action": "run"}), "Autopilot started. /status shows progress.")
        ap = self.api("/api/autopilot")
        if ap.get("error"):
            return self.say(ap["error"], RED)
        self.out.line()
        self.say("Autopilot " + ("on" if ap.get("on") else "off"), BOLD)
        self.dim("Overnight, within hard limits: downloads updated references, builds them, runs the quality "
                 "tests. Never deletes your files.")
        sp = ap.get("space") or {}
        if sp.get("free"):
            self.dim(f"Free space {sp['free'] / 1e9:.0f} GB · it may use up to {max(0, sp.get('budget', 0)) / 1e9:.0f} GB")
        for h in (ap.get("history") or [])[:5]:
            self.out.line("  " + self.out.c(DIM, str(h.get("time", ""))[:16]) + "  "
                          + str(h.get("action", "")) + " " + str(h.get("file", h.get("detail", "")))[:70])
        self.dim("/autopilot on · /autopilot off · /autopilot run (now)")

    # -- /phone ----------------------------------------------------------------------------------------
    def phone(self, arg: str):
        su = self.api("/api/setup")
        if su.get("error"):
            return self.say(su["error"], RED)
        if arg == "off":
            if self.confirm("Turn phone access off and forget every connected phone? (y/n) "):
                self._done(self.api("/api/setup", {"action": "disable_phone"}), "Phone access is off.")
            return
        devices = su.get("devices") or []
        self.out.line()
        self.say("Phone access " + ("on" if su.get("phone") else "off"), BOLD)
        for d in devices:
            self.row("", "· " + str(d.get("name", d.get("id", "phone"))), str(d.get("added", "")))
        if su.get("local_only"):
            return self.say("Frank was started with --local-only, so phones can't reach it.", RED)
        r = self.api("/api/setup", {"action": "pair"})
        urls = r.get("urls") or []
        home = [u for u in urls if "Wi-Fi" in u["how"]]
        if r.get("error") or not urls:
            return self.say(r.get("error") or "No network address found for this PC.", RED)
        if arg == "wifi" and not home:
            return self.say("No home network address found for this PC.", RED)
        best = home[0] if arg == "wifi" else urls[0]
        self.out.line()
        self.say(f"Scan with your phone's camera, within {r.get('minutes', 10)} minutes:")
        for line in qr_lines(best["url"]):
            self.out.line("  " + self.out.c("97;40", line))  # white on black, whatever the window's colours
        self.out.line("  " + best["url"])
        if best in home:
            self.dim("The phone must be on this home network.")
            if network_is_public():
                self.say("Windows has this network set to Public and blocks phones on it. If it's your own network: "
                         "Windows Settings → Network & internet → your network → Private network.", RED)
        else:
            self.dim("Works anywhere, with the Tailscale app on the phone signed in to the same account."
                     + (" At home without it: /phone wifi" if home else ""))
        self.dim("It opens a small terminal on the phone." + (" /phone off disconnects every phone." if devices else ""))

    # -- /memory ---------------------------------------------------------------------------------------
    def gaps(self, arg: str):
        """What Frank's sources didn't cover, and the pages it found since. Pages the model found helpful are already in the
        library, marked as not reviewed; the others wait for a yes."""
        word, _, rest = arg.partition(" ")
        word, rest = word.lower(), rest.strip()
        d = self.api("/api/research")
        if d.get("error"):
            return self.say(d["error"], RED)
        found, waiting = d.get("pending") or [], d.get("queue") or []
        added = [p for p in d.get("web_saved") or [] if p.get("by") == "research"][:15]
        if word == "now":
            return self._done(self.api("/api/research", {"action": "run"}),
                              "Looking them up now. /gaps shows what turns up, usually within a few minutes.")
        if word == "add" and rest:
            r = self.api("/api/research", {"action": "add", "q": rest})
            return self.dim("On the list." if r.get("ok") else "Already on the list, or too short to look up.")
        if word in ("keep", "drop"):
            picks = range(1, len(found) + 1) if rest.lower() == "all" else [int(n) for n in re.findall(r"\d+", rest)]
            if word == "drop" and rest.lower() != "all":  # the added ones are numbered after the waiting ones
                for n in {int(n) for n in re.findall(r"\d+", rest)}:
                    if len(found) < n <= len(found) + len(added):
                        p = added[n - len(found) - 1]
                        self._done(self.api("/api/research", {"action": "web_remove", "id": p["id"]}), f"Removed: {p['title'][:80]}")
                        picks = [*picks, 0]
            dropped = 0 in picks
            picks = [n for n in picks if 1 <= n <= len(found)]
            for n in picks:
                r = self.api("/api/research", {"action": "keep" if word == "keep" else "discard", "id": found[n - 1]["id"]})
                self._done(r, f"{'Added to your library' if word == 'keep' else 'Dropped'}: {found[n - 1]['title'][:80]}")
            return None if picks or dropped else self.dim(f"Which one? Like: /gaps {word} 1")
        self.out.line()
        if not found and not waiting and not added:
            return self.dim("No gaps noted. When Frank's sources don't cover a question, it goes on this list.")
        if found:
            self.say("Found for you, waiting for your yes", BOLD)
            for n, p in enumerate(found, 1):
                self.row(n, p["title"][:70], f"{p['site']} · for: {p['q'][:60]}")
                self.dim(f"     {p['url']}")
        if added:
            self.say("Found and added to your offline library (not reviewed)", BOLD)
            for n, p in enumerate(added, len(found) + 1):
                self.row(n, p["title"][:70], f"{p['site']} · for: {p['q'][:60]}")
                self.dim(f"     {p['url']}")
        if waiting:
            self.say("Still to look up", BOLD)
            for x in waiting[-15:]:
                self.say(f"  {x['q'][:100]}")
        self.dim(("/gaps keep <n> or all · " if found else "") + ("/gaps drop <n> · " if found or added else "") + "/gaps now looks them up · /gaps add <question>")

    # -- getting better (kb/improve.py) ---------------------------------------------------------------
    def weak_spot(self, why: str, by: str = "you") -> bool:
        """Note the last answer in this chat as a weak spot."""
        msgs = self.chat["messages"]
        at = next((i for i in range(len(msgs) - 1, 0, -1) if msgs[i]["role"] == "assistant" and msgs[i - 1]["role"] == "user"), 0)
        if not at:
            return False
        improve.note(msgs[at - 1]["content"], msgs[at]["content"], why, msgs[:at - 1], self.chat.get("id"), by)
        return True

    def bad(self, arg: str):
        if not self.weak_spot(arg):
            return self.dim("There's no answer in this chat yet. After one you don't like: /bad and, if you want, what was wrong.")
        self.dim("Noted. /improve works on it now (several minutes); with /autopilot on, Frank does it overnight."
                 + ("" if arg else " Saying what was wrong helps a lot, like: /bad too long, I only wanted the steps"))

    def improve(self, arg: str):
        """Find what went wrong, test an instruction against it, and ask. Nothing changes without a yes."""
        word, _, rest = arg.partition(" ")
        word = word.lower()
        d = improve.load()
        if word == "list":
            return self._improve_list(d)
        if word == "undo":
            gone = improve.undo(int(rest) if rest.strip().isdigit() else None)
            return self.dim(f"Taken back: {gone}" if gone else "There's no such instruction. /improve list shows them.")
        if word == "drop":
            n = int(rest) if rest.strip().isdigit() else 0
            if not 1 <= n <= len(d["spots"]):
                return self.dim("Which one? /improve list shows the numbers, then: /improve drop 1")
            improve.drop(d["spots"][n - 1]["id"])
            return self.dim("Dropped.")
        if word:
            return self.dim("/improve · /improve list · /improve undo <n> · /improve drop <n>")
        if not d["spots"] and not d["proposal"]:
            return self.dim("No weak spots noted. After an answer you don't like, type /bad and what was wrong with it.")
        got = {"state": "proposal", **d["proposal"]} if d["proposal"] else self._improve_run()
        if not got:
            return
        if got["state"] == "proposal":
            return self._improve_ask(got)
        self.out.line()
        if got.get("cause"):
            self.say(f"What went wrong: {got['cause']}")
        if got["state"] == "knowledge":
            self.say("An instruction can't fix that: Frank was missing a fact, or had it wrong.")
            for q in got["questions"]:
                self.api("/api/research", {"action": "add", "q": q})
            for spot in got["spots"]:
                improve.drop(spot)
            return self.dim("It's on the /gaps list instead, so Frank looks for a source.")
        if got["state"] == "full":
            return self.say(f"Frank already has {improve.MAX_LESSONS} instructions, and more would get in each other's way. "
                            "/improve list shows them; take one back with /improve undo <n>.")
        if got["state"] == "failed":
            return self.say("Nothing Frank tried clearly helped, so nothing is changed. It stays on the list.")
        self.say("Frank found nothing an instruction would fix, so nothing is changed.")
        self.dim("It stays on the list. /bad with what was wrong may help; /improve drop <n> removes it.")

    def _improve_run(self) -> dict | None:
        self.out.line()
        self.dim("Looking for what went wrong, then testing a fix. This takes several minutes.")
        try:
            def work(tell, stopped):
                thinking = self.live_thoughts()
                frank = improve.Frank(self.base, self.model, stopped, tell, thinking.feed if self.show_thoughts else None,
                                      lambda: thinking.end("Working on it…"),
                                      {"think": self.think, "strict": self.strict})

                def say(text):
                    self.spin.stop()
                    self.say(text)
                    self.spin.start("Testing it…")
                return improve.run(frank, tell, say)
            return self.with_progress("Working out what went wrong…", work)
        except (improve.Stopped, KeyboardInterrupt):
            self.dim("Stopped. Nothing is changed, and the list is as it was.")
        except (OSError, ValueError) as e:
            self.say(f"That didn't work: {str(e).rstrip('.')}.", RED)
        return None

    def _improve_ask(self, p: dict):
        r = p["result"]
        self.out.line()
        self.say("What went wrong", BOLD)
        self.say(f"  {p['cause'] or 'Frank could not say.'}")
        self.say("New instruction for Frank", BOLD)
        self.say(f"  {p['instruction']}")
        self.dim(f"Only for {improve.KINDS[p['kind']]}. Everything else stays exactly as it is.")
        s = max(r["samples"], key=lambda x: x["vote"])
        self.say("For example", BOLD)
        self.say(f"  {s['question'][:300]}")
        for name, text in (("Before", s["before"]), ("After", s["after"])):
            self.out.line()
            self.say(f"{name} · {len(text.split())} words", BOLD)
            self.answer_text(text if len(text) <= 1800 else text[:1800].rstrip() + " …")
        self.out.line()
        self.say("Tests", BOLD)
        tries = r["better"] + r["worse"] + r["same"]
        self.say(f"  Answers you didn't like: better in {r['better']} of {tries} tries"
                 + (f", worse in {r['worse']}" if r["worse"] else "") + (f", no real difference in {r['same']}" if r["same"] else "")
                 + ". Frank judged that itself, so go by what you see above.")
        if alike := r.get("similar"):
            self.say(f"  A similar question ({alike['question'][:90]}): better in {alike['better']} of {alike['tries']}.")
        change = "" if not r["length"] or 0.85 <= r["length"] <= 1.15 else \
            f", and about {abs(round(100 * (r['length'] - 1)))}% {'shorter' if r['length'] < 1 else 'longer'}"
        if r["checked"]:
            self.say(f"  Other questions of this kind: {r['checked']} of {r['checked']} still right{change}.")
        if self.confirm("Use this from now on? (y/n) "):
            improve.accept()
            self.dim("Done. It counts from the next answer. /improve undo takes it back.")
        else:
            improve.decline()
            self.dim("Not used. Frank will try something else next time; /improve drop <n> takes the answer off the list.")

    def _improve_list(self, d: dict):
        self.out.line()
        if d["proposal"]:
            self.say("An improvement is waiting for your yes: /improve", BOLD)
        if d["lessons"]:
            self.say("Instructions you said yes to", BOLD)
            for n, x in enumerate(d["lessons"], 1):
                self.row(n, x["text"], f"for {improve.KINDS.get(x.get('kind'), '')}, {x['time'][:10]}")
        if d["spots"]:
            self.say("Weak spots still to work on", BOLD)
            for n, s in enumerate(d["spots"], 1):
                self.row(n, s["question"][:80], (s["why"] or "marked as bad")[:80] + (" · tried, no fix yet" if s.get("tried") else ""))
        if not d["lessons"] and not d["spots"]:
            return self.dim("Nothing yet. After an answer you don't like, type /bad and what was wrong with it.")
        self.dim("/improve works on the next one · /improve undo <n> takes an instruction back · /improve drop <n> forgets a weak spot")

    def memory(self, arg: str):
        words = arg.split()
        d = self.api("/api/memory")
        if d.get("error"):
            return self.say(d["error"], RED)
        items = d.get("items") or d.get("memories") or []
        if words[:1] == ["forget"] and len(words) == 2 and words[1].isdigit() and 1 <= int(words[1]) <= len(items):
            it = items[int(words[1]) - 1]
            r = self.api("/api/memory", {"action": "delete", "id": it["id"]})
            self._done(r, f"Forgot: {it['content'][:80]}")
            return
        self.out.line()
        if not items:
            return self.dim("Frank doesn't remember anything about you yet. /remember <fact> adds something.")
        self.say("What Frank remembers", BOLD)
        for n, it in enumerate(items, 1):
            self.row(n, it["content"][:90], it.get("category", ""))
        self.dim("/memory forget <n> · /remember <fact>")


def network_is_public() -> bool:
    """Windows only lets phones in on networks marked Private (the rule made when Frank first started)."""
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-NetConnectionProfile | Where-Object InterfaceAlias -notlike '*Tailscale*').NetworkCategory"],
                           capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        return "Public" in r.stdout and "Private" not in r.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def qr_lines(text: str) -> list[str]:
    """The text as a QR code in block characters (two rows per line), or [] if it's too long for one."""
    try:
        m = qr.matrix(text)
    except ValueError:
        return []
    side = [False] * 4  # the light border scanners need
    m = [side + row + side for row in m]
    m = [[False] * len(m[0])] * 4 + m + [[False] * len(m[0])] * 4
    # Dark modules print as spaces on a light block background, which phones read on dark terminals too.
    out = []
    for y in range(0, len(m), 2):
        top, bottom = m[y], m[y + 1] if y + 1 < len(m) else [False] * len(m[y])
        out.append("".join({(False, False): "█", (True, False): "▄", (False, True): "▀", (True, True): " "}[(a, b)]
                           for a, b in zip(top, bottom)))
    return out
