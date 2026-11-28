# OffLM — offline LLM: base + knowledge packs

A fully offline question-answering assistant: a free open-weight model runs on
your own machine and answers from a local library of **knowledge packs**,
citing its sources. Wikipedia (text only) is the base pack. Mechanical,
programming or anything else you care about are extra packs you can add or
remove at any time.

```
            ┌──────────────────────── packs/ ────────────────────────┐
question ─▶ │ enwiki.kbpack   mechanical.kbpack   programming.kbpack │ ─▶ top passages
            └────────────────────────────────────────────────────────┘        │
                                                                              ▼
                          local model (Ollama / llama.cpp) ◀── "answer from these, cite [n]"
                                                                              │
                                                                              ▼
                                                                answer + numbered sources
```

## Why not train our own model from scratch?

We could, but it wouldn't be useful. All of English Wikipedia is ~4–5 billion
tokens. A model trained only on that, on hardware we can afford, produces
fluent nonsense and can't follow instructions or reason. Today's free models
(Qwen, Llama, Gemma, Mistral…) were trained on trillions of tokens, and they
already handle language and reasoning. What they lack is reliable *facts*,
which is exactly what Wikipedia and our packs provide.

This approach (retrieval-augmented generation) also means:

- **Packs are plug-in.** Drop a `.kbpack` into `packs/` and it's live. No retraining.
- **Answers cite sources**, so you can check them. That matters for torque specs and safety procedures.
- **The model is swappable.** When a better small model comes out, `ollama pull` it and you're done.

A fine-tuned model can come later, to teach a house style or shop terminology,
on top of the same packs.

## Quick start

Needs Python 3.10+ and nothing else for the core.

```bash
git clone https://github.com/lureexcitingsalads/OffLM.git
cd OffLM

# 1. Build the sample packs
python3 -m kb build-pack packs-src/mechanical-starter
python3 -m kb build-pack packs-src/programming-starter
python3 -m kb list

# 2. Search works immediately, no model needed
python3 -m kb search "pump whining and foamy oil"

# 3. Install a local model (one-time, needs internet), then go offline
#    https://ollama.com  ->  install, then:
ollama pull qwen3:8b            # ~5 GB; or qwen3:4b / llama3.1:8b / gemma3:4b
python3 -m kb ask "why is my diesel blowing black smoke?"
python3 -m kb chat               # interactive
```

Use `--packs mechanical-starter,enwiki` to limit a question to certain packs,
and `--model` / `--url` to pick another model or server. Any OpenAI-compatible
server works, e.g. `llama-server -m model.gguf --port 8080` with
`--url http://localhost:8080/v1`. You can also set `KB_MODEL`, `KB_LLM_URL` and
`KB_PACKS` as environment variables.

## Use it from your phone or tablet

Your PC does all the work. The phone just opens the page in its browser.

1. **Set a password once** (PowerShell), then close and reopen PowerShell:
   ```powershell
   [Environment]::SetEnvironmentVariable("KB_PASSWORD", "pick-a-password", "User")
   ```
2. Double-click **`OffLM-Phone.bat`**. It prints addresses like `http://192.168.1.50:8765/`.
   Windows will ask to allow Python through the firewall. Tick **Private networks** and allow.
3. On the phone, open that address in Chrome. Enter the password (any username works).
   Tip: in Chrome's menu, choose **Add to Home screen** for an app-like icon.

**Away from home:** install **Tailscale** (free) on the PC and the phone, signed in to the
same account. It creates a private, encrypted link between your own devices, and
`OffLM-Phone.bat` then also prints a `100.x.x.x` address that works from anywhere.
**Don't** forward the port on your router to the internet.

OffLM refuses to open to the network without a password.

## Smart ranking (recommended)

Keyword search alone can be fooled: "how to start a fire" matches the song
*We Didn't Start the Fire*, because the title has both words. Smart ranking
fixes that by re-ordering the keyword results by *meaning*, using a small
embedding model in Ollama:

```bash
ollama pull nomic-embed-text      # ~300 MB, one time
```

That's all; OffLM uses it automatically when it's there. The UI sidebar shows
"Smart ranking on". Without it, everything still works with keyword ranking.
Add `--no-smart` to `search`/`ask` to compare.

## Browser UI (no terminal needed)

On Windows, **double-click `OffLM.bat`**. A page opens in your browser at
<http://localhost:8765>. Keep the black window open while you use it; close it
to stop. On Mac/Linux, run `python3 -m kb serve`.

- **Ask** mode: the model answers from your ticked packs. Click a `[1]` citation to open that source.
- **Search only** mode: shows matching passages instantly, with no model needed.
- Tick or untick packs and pick any installed Ollama model from the sidebar.
- Built a new pack while it's open? Refresh the page and it appears. (On Windows,
  close OffLM before *rebuilding* an existing pack with `--overwrite`, since open files are locked.)

## Building packs from the UI

Click **📚 Library** in the sidebar. It lists every download it finds in
`S:\OLLM`, `S:\OLLM\zims` and `S:\OLLM\dumps` (the folder that holds OffLM,
plus those two), and your `packs-src` folders. From there:

- **Build** one, or **Build all new**. Builds run in the background with a live
  progress bar, one at a time; the rest wait in a queue. Keep chatting meanwhile.
- **Cancel** a build. The old pack, if any, is untouched.
- **Rebuild** after updating your notes or downloading a newer snapshot.
- **Delete** a pack, or delete a download you no longer need (the pack stays).
- **Install ZIM reader** in one click if it's missing.

New packs appear in the sidebar automatically when a build finishes. The
build runs inside the OffLM window, so keep that window open until it's done.

### Or without the UI

Put downloads in the folders above, then double-click **`Build-Packs.bat`**:

- `S:\OLLM\zims\` for Kiwix `.zim` files
- `S:\OLLM\dumps\` for Wikipedia/Wikibooks `*-pages-articles.xml.bz2` dumps

It builds a pack from each one, skips packs that already exist, and shows the
list at the end. Refresh the OffLM page to see the new packs. Big files take a
while (full Wikipedia: an hour or more). Leave the window open until it says Finished.

## Run it from a portable drive

Everything can live in one folder that you copy to a USB SSD and run on any
Windows PC, with nothing to install:

```
S:\OLLM\                  <- copy this whole folder
   OffLM\                 code, packs, OffLM-Portable.bat
   models\                Ollama models
   runtime\python\        portable Python (no install)
   runtime\ollama\        portable Ollama, incl. NVIDIA GPU support
```

1. **Once, on a PC with internet:** right-click `Make-Portable.ps1` and choose
   **Run with PowerShell**. If Windows blocks it, run
   `powershell -ExecutionPolicy Bypass -File .\Make-Portable.ps1` instead.
   It downloads the no-install Python (~10 MB) and Ollama (~1-2 GB) into `runtime\`.
2. Make sure your models are in `models\`. If you set `OLLAMA_MODELS` to that folder, they already are.
3. **On any PC:** double-click `OffLM\OffLM-Portable.bat`. It starts Ollama and the
   UI from the drive and uses the drive's models and packs.

Things to know:
- **Drive format must be exFAT or NTFS.** FAT32 can't hold files over 4 GB, and models and packs are bigger than that.
- **Use a USB SSD**, not a thumb drive. A 5 GB model loads from a slow stick very slowly.
- **GPU:** fast on PCs with an NVIDIA card and drivers. Otherwise it runs on the CPU, which works but is slower.
- **Building packs:** the portable Python handles everything except ZIM and PDF imports
  (those need `libzim`/`pypdf`). Build those on your main PC and copy the `.kbpack` across.
- Windows may show a SmartScreen warning the first time Ollama starts from a USB drive. Choose "More info, then Run anyway".

## Adding Wikipedia (the base pack)

Download a dump from <https://dumps.wikimedia.org/>. The `pages-articles` file
is text only, with no images.

| Dump | Download | Use |
|---|---|---|
| `simplewiki-latest-pages-articles.xml.bz2` | ~350 MB | **Start here.** Builds in minutes; good for testing |
| `enwiki-latest-pages-articles.xml.bz2` | ~24 GB | All of English Wikipedia, ~6.9M articles |

```bash
mkdir -p dumps && cd dumps
wget https://dumps.wikimedia.org/simplewiki/latest/simplewiki-latest-pages-articles.xml.bz2
cd ..
python3 -m kb ingest-wiki dumps/simplewiki-latest-pages-articles.xml.bz2

# Quick look at the first 5,000 articles of the full dump:
python3 -m kb ingest-wiki dumps/enwiki-latest-pages-articles.xml.bz2 --limit 5000 --name enwiki-test
```

The ingester reads the `.bz2` directly, with no need to unpack 100 GB of XML.
It uses all but one CPU core and keeps memory use flat. It also skips
redirects, talk pages and disambiguation pages, and strips infoboxes,
reference lists, tables and markup. If a build is interrupted, it leaves no
half-built pack behind.

**Full English Wikipedia is untested at full scale so far.** Expect it to run
for several hours (leave it overnight) and to produce a pack of very roughly
30–50 GB. Budget ~80 GB of free disk while it builds.

The same command works on **any MediaWiki dump**. Wikibooks, for example, has
whole books on automotive repair, electronics and programming:

```bash
python3 -m kb ingest-wiki enwikibooks-latest-pages-articles.xml.bz2 \
    --site https://en.wikibooks.org/wiki/ --weight 1.3
```

## Adding Kiwix ZIM files (Stack Exchange, iFixit, WikiMed, ...)

Kiwix packages whole websites as single `.zim` files: every Stack Exchange
site, iFixit repair guides, WikiMed, Project Gutenberg, developer docs and
more. Browse them at <https://library.kiwix.org>.

```bash
py -m pip install libzim            # one time
py -m kb ingest-zim S:\OLLM\zims\mechanics.stackexchange.com_en_all_2026-10.zim
```

Stack Exchange imports keep only question pages. Each answer is labelled with
its vote score and whether it was accepted, and downvoted answers are dropped.
Links point back to the live site. `--include`/`--exclude` (regex on page
paths), `--min-words` and `--limit` let you tune any import.

**See [CATALOG.md](CATALOG.md)** for a list of recommended sources across
general knowledge, programming, money, trades and health, with licenses, sizes
and exact commands.

## Making a knowledge pack

A pack is just a folder of documents plus a `pack.json`:

```
packs-src/hdm-hydraulics/
    pack.json
    pumps.md
    valves/relief-valves.md
    cat-320-service-manual.pdf      # pip install pypdf
    notes.txt
    saved-page.html
```

```json
{
  "name": "hdm-hydraulics",
  "title": "HDM hydraulics notes",
  "version": "0.1.0",
  "license": "Own content",
  "weight": "1.2"
}
```

```bash
python3 -m kb build-pack packs-src/hdm-hydraulics
```

- **Markdown is split on headings**, so search results read like `Hydraulics Basics > Cavitation versus aeration`. Well-structured notes give the best results.
- **`weight`** gives a pack a modest edge. Results are ranked by how well they match the question across all packs, and the weight multiplies that score. With 1.2, your pack wins when it matches about as well as Wikipedia, but a weak match in your pack won't bury a strong Wikipedia article. Wikipedia defaults to 1.0; keep weights between about 1.0 and 1.5.
- The output `packs/<name>.kbpack` is one self-contained SQLite file. Copy it to a USB stick and share it, and it works on any other install.

Good sources for packs: your own course notes, service manuals (PDF), the
Python docs (downloadable as HTML), DevDocs exports, Wikibooks dumps, and Stack
Exchange data dumps (planned, see the roadmap).

## Hardware

| | Minimum | Comfortable |
|---|---|---|
| RAM | 8 GB (4B model) | 16 GB+ (8B model) |
| GPU | none, CPU works but is slow (~3–10 words/s) | any recent GPU with 8 GB+ VRAM |
| Disk | 10 GB without full Wikipedia | 100 GB with full Wikipedia |

Search itself is instant on any machine. The model's writing is the slow part.

## How it works

- **`kb/store.py`** — the `.kbpack` format: SQLite with an FTS5 full-text index using BM25 ranking, plus the pack's manifest.
- **`kb/mediawiki.py`, `kb/wikitext.py`** — stream and clean MediaWiki dumps.
- **`kb/zim.py`** — import Kiwix ZIM files (needs `libzim`), with per-site profiles.
- **`kb/htmltext.py`** — HTML to sectioned text: drops menus, infoboxes, comments and vote widgets; keeps code blocks.
- **`kb/packs.py`** — build packs from `.md` (incl. `---` front matter), `.txt`, `.html` and `.pdf` files.
- **`kb/chunking.py`** — split text into ~200–350-word passages that never cross a section boundary.
- **`kb/retrieve.py`** — turn the question into keywords, search every pack, and merge the results by rank, with pack weights.
- **`kb/server.py`, `kb/ui.html`** — the browser UI: a stdlib web server and one self-contained page.
- **`kb/library.py`** — finds downloads and runs background builds for the Library screen.
- **`kb/llm.py`, `kb/ask.py`** — call the local model over the OpenAI-compatible API with a "cite your sources" prompt. The hidden reasoning that thinking models emit is stripped.

Tests: `python3 -m unittest discover -s tests`

## Roadmap

1. **Full semantic search**: a stored vector index, so passages can be found by meaning even when they share no keywords with the question ("engine won't turn over" → "cranking"). Smart ranking already re-orders keyword results by meaning.
2. **Pack groups** in the UI ("Programming", "Money", "Shop") to switch sets of packs in one click.
3. **Infobox facts**: keep key/value data (engine specs, populations, dates) that the cleaner currently drops.
4. **Pack registry**: version numbers and a `kb install` command for sharing packs.
5. **Optional LoRA fine-tune** for shop vocabulary and answer style.
