"""Library management for the UI: find downloads, build them into packs in the
background, show progress, cancel, rebuild and delete.

Where it looks for downloads (the "library root" is the folder that holds the
Frank folder, e.g. S:\\OLLM):
    <root>\\Library\\Downloads\\ (older drives: <root>\\zims\\, <root>\\dumps\\, <root>\\)  -> *.zim and dumps
    Frank\\packs-src\\<folder>\\             -> your own documents
"""

from __future__ import annotations

import collections
import importlib.util
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import ollama_api, settings


# -- Windows: builds end when Frank ends ------------------------------------------------
# Builds run as separate processes. Without this, closing the Frank window left them
# running invisibly, still holding their files (seen as "PermissionError ... .partial").
# A Windows "job object" with KILL_ON_JOB_CLOSE ends every process in it, including the
# build's worker processes, as soon as Frank itself exits.
_job = None


def _windows_job():
    global _job
    if _job is None:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("Read", "Write", "Other", "ReadBytes", "WriteBytes", "OtherBytes")]

        class EXTENDED(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        job = k32.CreateJobObjectW(None, None)
        if not job:
            raise OSError(ctypes.get_last_error(), "CreateJobObject failed")
        info = EXTENDED()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):  # 9 = extended limits
            raise OSError(ctypes.get_last_error(), "SetInformationJobObject failed")
        _job = (k32, job)
    return _job


def contain(proc: subprocess.Popen) -> bool:
    """Tie a child process (and the workers it starts) to Frank's lifetime. Windows only."""
    if os.name != "nt":
        return False
    try:
        k32, job = _windows_job()
        return bool(k32.AssignProcessToJobObject(job, int(proc._handle)))
    except Exception:
        return False  # never stop a build over this


class Cancelled(Exception):
    """Raised inside an in-process task (quality tests) when Cancel is pressed."""
from . import zim as zim_mod

APP_DIR = Path(__file__).resolve().parent.parent
_DATE = re.compile(r"_\d{4}-\d{2}$")
_PROGRESS_SPLIT = re.compile(r"[\r\n]+")


def library_roots(packs_dir: Path) -> list[Path]:
    """Where downloads (.zim, Wikipedia dumps) are looked for. The first one is where new ones go."""
    env = os.environ.get("KB_DOWNLOADS")
    if env:
        return [Path(p) for p in env.split(os.pathsep) if p]
    root = settings.DATA_ROOT
    if settings.LIBRARY:
        # Tidied drive: Library\Downloads, plus the old places for anything that couldn't be moved.
        return [settings.LIBRARY / "Downloads", *(p for p in (root / "zims", root / "dumps", root) if p.is_dir())]
    return [root / "zims", root / "dumps", root]


def downloads_dir(packs_dir: Path) -> Path:
    return library_roots(packs_dir)[0]


def source_roots() -> list[Path]:
    """Folders whose subfolders become packs: your documents, then the starter packs shipped with Frank."""
    roots = [settings.LIBRARY / "My documents"] if settings.LIBRARY else []
    return roots + [APP_DIR / "packs-src"]


def upload_folder() -> Path:
    """Where documents dropped on the chat go (a folder of their own, built as one pack)."""
    if settings.LIBRARY:
        return settings.LIBRARY / "My documents" / "From the chat"
    return APP_DIR / "packs-src" / "Your documents"


def libzim_installed() -> bool:
    importlib.invalidate_caches()
    return importlib.util.find_spec("libzim") is not None


def pdf_reader_installed() -> bool:
    importlib.invalidate_caches()
    return importlib.util.find_spec("pypdf") is not None


def _human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def discover(packs_dir: Path, installed: list[dict]) -> list[dict]:
    """Everything that can be built, with the pack it becomes and whether that exists."""
    built_names = {p["name"] for p in installed} | {p["file"].removesuffix(".kbpack") for p in installed}
    built_sources = {p.get("source_file") for p in installed}
    pack_of_source = {p.get("source_file"): p["name"] for p in installed if p.get("source_file")}
    items: list[dict] = []
    seen: set[Path] = set()

    def add(kind: str, path: Path, pack: str, label: str):
        files = [path] if path.is_file() else [f for f in path.rglob("*") if f.is_file()]
        items.append({
            "id": f"{kind}:{path}", "kind": kind, "path": str(path), "label": label,
            "size": _human(sum(f.stat().st_size for f in files)), "pack": pack,
            "built": pack in built_names or path.name in built_sources,
            "pdfs": sum(f.suffix.lower() == ".pdf" for f in files) if kind == "folder" else 0,
        })

    for root in library_roots(packs_dir):
        if not root.is_dir():
            continue
        for f in sorted(root.glob("*.zim")):
            if f.resolve() in seen:
                continue
            seen.add(f.resolve())
            prof = zim_mod.profile(_DATE.sub("", f.stem))
            # a rebuild keeps the pack's existing name (names changed over versions)
            add("zim", f, pack_of_source.get(f.name, prof["pack"]), f.name)
        for f in sorted(root.glob("*.xml.bz2")):
            if "pages-articles" not in f.name or f.resolve() in seen:
                continue
            seen.add(f.resolve())
            add("wiki", f, f.name.split("-")[0], f.name)

    from .packs import read_manifest
    for src_root in source_roots():
        if not src_root.is_dir():
            continue
        label = "My documents" if src_root.name == "My documents" else "packs-src"
        for d in sorted(p for p in src_root.iterdir() if p.is_dir()):
            add("folder", d, read_manifest(d)["name"], f"{label}/{d.name}")
    return items


NOTHING_READ = re.compile(r"\+ (.+) \(0 chunks\)$")  # what a build prints for a file with nothing to search


class Builder:
    """Runs one build at a time in a child process; the rest wait in a queue."""

    def __init__(self, packs_dir: Path, on_before=None, on_done=None):
        self.packs_dir = Path(packs_dir)
        self.on_before = on_before or (lambda pack: None)
        self.on_done = on_done or (lambda pack: None)
        self.queue: collections.deque = collections.deque()
        self.current: dict | None = None
        self.recent: collections.deque = collections.deque(maxlen=8)
        self._proc: subprocess.Popen | None = None
        self._cancelled = False
        self._lock = threading.Lock()
        self._wake = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    # -- public ----------------------------------------------------------
    def enqueue(self, item: dict, overwrite: bool = False, preempt: bool = True) -> bool:
        """``preempt``: False when a running automatic task queues follow-up work itself, which
        must not count as the user starting something (that would stop the task)."""
        with self._lock:
            busy = {j["id"] for j in self.queue} | ({self.current["id"]} if self.current else set())
            if item["id"] in busy:
                return False
            self.queue.append({**item, "overwrite": overwrite})
            # Automatic tests (after an update) step aside for anything the user starts.
            yield_now = (preempt and self.current is not None and self.current.get("yields")
                         and not item.get("yields"))
            if yield_now:
                self._cancelled = True
                self.current["yielded"] = True
        self._wake.set()
        return True

    def enqueue_install_libzim(self, preempt: bool = True) -> bool:
        return self.enqueue({"id": "pip:libzim", "kind": "pip", "label": "Install readers for ZIM files, PDFs and scans",
                             "pack": None, "path": ""}, preempt=preempt)

    def enqueue_portable(self) -> bool:
        return self.enqueue({"id": "portable:setup", "kind": "portable", "pack": None, "path": "",
                             "label": "Prepare this folder for a USB drive (downloads Python + Ollama)"})

    def enqueue_task(self, job_id: str, label: str, fn, on_success=None, yields: bool = False,
                     cancellable: bool = True) -> bool:
        """Run fn(log) -> (ok, message) in the background like a build (updates, tests).
        ``yields``: stop it as soon as the user starts something else (automatic tests).
        ``cancellable``: False for updates, which must not stop half-way."""
        return self.enqueue({"id": job_id, "kind": "task", "label": label, "pack": None, "path": "",
                             "fn": fn, "on_success": on_success, "yields": yields, "cancellable": cancellable})

    def enqueue_pull(self, model: str, url: str | None = None) -> bool:
        return self.enqueue({"id": f"pull:{model}", "kind": "pull", "label": f"Download model {model}",
                             "pack": None, "path": "", "model": model, "url": url})

    def cancel(self, job_id: str | None = None) -> None:
        with self._lock:
            if job_id and self.current and self.current["id"] != job_id:
                self.queue = collections.deque(j for j in self.queue if j["id"] != job_id)
                return
            if self.current and self.current.get("cancellable") is False:
                return  # an update must finish (it undoes itself if it fails)
            self._cancelled = True
            proc = self._proc
        if proc and proc.poll() is None:
            _kill_tree(proc)

    def cancelled(self) -> bool:
        """For long tasks that can't call log() often (downloads): has Cancel been pressed?"""
        return self._cancelled

    def busy_packs(self) -> set[str]:
        with self._lock:
            packs = {j["pack"] for j in self.queue}
            if self.current:
                packs.add(self.current["pack"])
        return {p for p in packs if p}

    def status(self) -> dict:
        with self._lock:
            cur = None
            if self.current:
                cur = {k: self.current[k] for k in ("id", "label", "pack", "progress", "started")}
                cur["elapsed"] = int(time.time() - self.current["started"])
                cur["log"] = list(self.current["log"])[-12:]
            return {"current": cur, "queue": [{"id": j["id"], "label": j["label"]} for j in self.queue],
                    "recent": list(self.recent)}

    # -- worker ----------------------------------------------------------
    def _command(self, job: dict) -> list[str]:
        py = [sys.executable, "-m"]
        if job["kind"] == "pip":
            return py + ["pip", "install", "--disable-pip-version-check", "libzim", "pypdf",
                         "pypdfium2", "rapidocr_onnxruntime", "numpy"]  # OCR for scans (word list ships in kb/data); numpy: meaning index
        if job["kind"] == "portable":
            return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", str(APP_DIR / "Make-Portable.ps1")]
        base = py + ["kb", "--packs-dir", str(self.packs_dir)]
        cmd = {"zim": ["ingest-zim"], "wiki": ["ingest-wiki"], "folder": ["build-pack"]}[job["kind"]]
        args = base + cmd + [job["path"]]
        if job["kind"] == "zim":
            args += ["--name", job["pack"]]  # keep the name the UI showed
        return args + (["--overwrite"] if job["overwrite"] else [])

    def _loop(self):
        while True:
            self._wake.wait()
            with self._lock:
                if not self.queue:
                    self._wake.clear()
                    continue
                job = self.queue.popleft()
                job.update(progress="Starting…", started=time.time(), log=collections.deque(maxlen=200))
                self.current = job
                self._cancelled = False
            self._run(job)

    def _run_pull(self, job: dict):
        ok, message = False, ""
        try:
            for line in ollama_api.pull(job["model"], job.get("url"), should_stop=lambda: self._cancelled):
                with self._lock:
                    job["progress"] = line
                    if not job["log"] or job["log"][-1].split(":")[0] != line.split(":")[0]:
                        job["log"].append(line)
            ok = not self._cancelled
            message = "Cancelled" if self._cancelled else f"{job['model']} is ready"
            if self._cancelled:
                ok = False
        except RuntimeError as e:
            message = str(e)
        with self._lock:
            self.current = None
            self.recent.appendleft({"id": job["id"], "label": job["label"], "ok": ok,
                                    "message": message, "seconds": int(time.time() - job["started"])})
        self.on_done(None)

    def _run_task(self, job: dict):
        def log(line):
            if self._cancelled and job.get("cancellable", True):
                raise Cancelled()  # tasks log between steps, so this is where they stop
            with self._lock:
                job["log"].append(str(line))
                job["progress"] = str(line)
        try:
            ok, message = job["fn"](log)
        except Cancelled:
            ok = False
            message = ("Stopped so your build could start. Run the tests again when you like."
                       if job.get("yielded") else "Cancelled")
        except Exception as e:
            ok, message = False, f"Unexpected error: {e}"
        with self._lock:
            self.current = None
            self.recent.appendleft({"id": job["id"], "label": job["label"], "ok": ok, "message": message,
                                    "seconds": int(time.time() - job["started"]), "details": list(job["log"])[-30:]})
        self.on_done(None)
        if ok and job.get("on_success"):
            job["on_success"]()

    def _run(self, job: dict):
        if job["kind"] == "pull":
            return self._run_pull(job)
        if job["kind"] == "task":
            return self._run_task(job)
        if job.get("pack"):
            self.on_before(job["pack"])
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        kwargs = {}
        if os.name == "nt":
            # Below normal: reading a scan takes every CPU core, and answers come first.
            kwargs["creationflags"] = (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
                                       | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            kwargs["start_new_session"] = True
        ok, message, unread = False, "", []
        logdir = self.packs_dir / ".logs"
        logdir.mkdir(parents=True, exist_ok=True)
        logpath = logdir / f"{job.get('pack') or job['kind']}.log"
        job["logfile"] = str(logpath)
        logf = open(logpath, "w", encoding="utf-8", errors="replace")
        logf.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {job['label']}\n")
        try:
            proc = subprocess.Popen(self._command(job), cwd=APP_DIR, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kwargs)
            contain(proc)  # ends with Frank, so no invisible leftover builds
            with self._lock:
                self._proc = proc
            buf = ""
            while True:
                chunk = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(1)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", "replace")
                parts = _PROGRESS_SPLIT.split(buf)
                buf = parts.pop()  # incomplete tail
                for line in parts:
                    line = line.strip()
                    if line:
                        logf.write(line + "\n")
                        logf.flush()
                        empty = NOTHING_READ.match(line)
                        if empty:
                            unread.append(empty[1])
                        with self._lock:
                            job["log"].append(line)
                            job["progress"] = line
            if buf.strip():
                job["log"].append(buf.strip())
            code = proc.wait()
            lines = list(job["log"])
            if self._cancelled:
                message = "Cancelled"
            elif code == 0:
                ok = True
                message = next((l for l in reversed(lines) if l.startswith("done:")), "Finished")
            else:
                message = next((l for l in reversed(lines) if "rror" in l), lines[-1] if lines else f"exit {code}")
        except Exception as e:  # e.g. python not found
            message = f"Could not start: {e}"
        finally:
            logf.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  result: {'OK' if ok else 'FAILED'} - {message}\n")
            logf.close()
            if self._cancelled and job.get("pack"):
                partial = self.packs_dir / f"{job['pack']}.kbpack.partial"
                for _ in range(10):
                    try:
                        partial.unlink(missing_ok=True)
                        break
                    except OSError:  # Windows: file still closing
                        time.sleep(0.5)
            with self._lock:
                self._proc = None
                self.current = None
                self.recent.appendleft({"id": job["id"], "label": job["label"], "ok": ok,
                                        "message": message, "seconds": int(time.time() - job["started"]),
                                        "log": job.get("logfile"), "unread": unread[:5]})
            self.on_done(job.get("pack"))


def _kill_tree(proc: subprocess.Popen) -> None:
    """Stop the build and its worker processes."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        proc.kill()
