# Frank: offline LLM with Wikipedia and knowledge packs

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

## Quick start (any Windows PC, nothing to install)

1. **Put Frank in its own folder** inside a "library" folder, for example
   `S:\OLLM\Frank` or `E:\OLLM\Frank` on a USB drive. Download it from GitHub
   (**Code → Download ZIP**) or `git clone` it there. The outer folder (`S:\OLLM`)
   is where models, downloads, packs and settings live.
2. **Double-click `Frank.bat`.** The first time, it offers a one-time setup.
   Press **Y** and it downloads Python and Ollama (about 2 GB) onto the drive.
   It also creates **`Start Frank.bat`** in the outer folder; use that from then on.
   Frank opens in your browser.
3. **⚙ Setup**: click **Download** on `qwen3:8b` (the answer model) and
   `nomic-embed-text` (smart ranking).
4. **📚 Library**: put Kiwix `.zim` files or Wikipedia `.xml.bz2` dumps in
   `S:\OLLM\Library\Downloads`, then click **Build all new**.
5. **Optional, phone access**: ⚙ Setup → **Phone & tablet access** → choose a password.

Keep the black Frank window open while you use it; closing it stops Frank.

After big updates, [CHECKLIST.md](CHECKLIST.md) lists 16 quick checks that only a real PC
can confirm (graphics card, pictures, phone over mobile data, USB drive).

### Folder layout

```
S:\OLLM\                     <- copy this whole folder to move everything
   Start Frank.bat            <- double-click this
   Library\
      Downloads\              Kiwix .zim files and Wikipedia dumps
      My documents\           your own folders of PDFs/notes (one folder = one pack)
      Packs\                  built packs
   Saved from the web\        pages Frank saved, research you approved
   Frank data\                settings, memory, feedback, quality tests, reports
   models\                    answer models (downloaded in Setup)
   Program\
      Frank\                  Frank's code (updates replace it; nothing of yours lives here)
      runtime\                no-install Python and Ollama
```
Older drives (everything loose in `S:\OLLM`, packs inside `Frank\`) are tidied into this layout
automatically: your data when the new version first starts, the program folder the next time you
open Frank. Files are only renamed, never deleted; anything that can't move stays where it is and
still works. `Frank data\Files moved ….txt` lists what went where.

### Moving to a USB drive or another PC

Copy the whole outer folder (e.g. `S:\OLLM`) to the drive and double-click
`Start Frank.bat` on any Windows 10/11 PC. Nothing is installed on that PC.

- **Format the drive as exFAT or NTFS.** FAT32 can't hold files over 4 GB.
- **Use a USB SSD**, not a thumb drive. Models load very slowly from slow sticks.
- **Graphics card:** with an NVIDIA card (and its normal drivers) answers are fast;
  without one Frank runs on the CPU, which works but is slower. Pick `qwen3:4b` in Setup there.
- The drive's Ollama runs on its own port (11435), so it never clashes with an
  Ollama already installed on that PC.
- The first time on a new PC, Windows may ask about the firewall (allow it if you
  want phone access there) and SmartScreen may warn about Ollama from a USB drive
  (choose **More info → Run anyway**).

## Using it

- **Ask** mode defaults to **Smart**: it searches every enabled knowledge pack,
  applies cross-pack ranking and semantic reranking, then answers and cites the sources.
  Model pack hints may boost relevance but do not exclude packs from a Smart search.
  **Fast** is the speed-first option; **Automatic** is the compromise. Click a
  `[1]` to open that source. **Search only** returns matching passages without
  generating an answer. See [PROJECT_LOG.md](PROJECT_LOG.md) for the reasons behind
  these defaults and the ongoing emergency-coverage strategy.
- Every source has **📄 Full text** (the whole article or chapter, with links to the
  other chapters of a book) and, for packs built from Kiwix ZIMs, **🖼 Open page**:
  the original page with its **pictures**, layout and links, read straight from the
  `.zim` (whole illustrated books from Wikibooks, iFixit photos, ...). Keep the `.zim`
  file for this to work.
- **Model**: the sidebar menu picks the answer model. Get others in **⚙ Setup → Answer
  models** (type any Ollama model name under "Other model name"). Chosen on the PC, it's
  Frank's model for everything, overnight research and quality tests included; a phone's
  choice applies to that phone's questions. Run **Quality tests** after switching to compare.
- **🌐 Live web search (optional)**: on the **Research** page, enter the address of your own
  [SearXNG](https://docs.searxng.org/) search server and click **Save**. While online, Frank
  searches it alongside your library: library passages come first and stay the trusted source;
  up to 3 web passages are added after them, marked *web, not reviewed*. Every web page used in
  an answer is saved in the **Saved from the web** pack, so it's still there offline. Keep a page
  to make it trusted, or Remove it. Emergency questions skip the web. SearXNG must allow JSON
  results (`search: formats: [html, json]` in its `settings.yml`).
- **Frank's window is the chat** (the main Frank; the web page is parked): start Frank and type in
  its window. An owl (he blinks, looks around and walks along with the thinking), the model, and answers with colour, bullets and [1] citations. Every chat is
  saved as you go. **Esc** stops an answer. Paste several lines at once, or wrap a long message in
  `"""` lines. Type `/` for the commands:
  - **Chats**: `/new`, `/chats` (then a number to open one), `/resume`, `/rename`, `/delete`
  - **Private chat**: `/private`. Nothing is saved: no chat, memory, gaps, web pages or typed lines. `/quit` or
    `/new` wipes the window, its pictures and the model's memory of it. Web look-ups still leave this PC;
    `/private offline` stops them
  - **Answers**: `/library [auto|on|off]`, `/model`, `/deep`, `/think` (thinks first before every answer, on screen; `/think auto`: only with `/deep`, faster), `/strict`,
    `/sources [n]`, `/sources saved` (web pages kept offline), `/thoughts [on|off]` (the thinking on screen as it happens), `/remember <fact>`, `/memory`,
    `/gaps` (what your sources didn't cover, and pages found since; helpful ones are added by themselves, `/gaps drop <n>` removes one),
    `/bad [what was wrong]` after an answer you don't like, then `/improve`: Frank works out what went wrong, writes one
    instruction for itself, tests it (answers before and after, a similar question, and questions whose facts must stay
    right) and shows you. Nothing changes until you say yes, and `/improve undo` takes it back. An instruction only goes
    along with the kind of question you complained about. It takes 5 to 10 minutes; with `/autopilot on` Frank does it
    overnight. A wrong fact goes to `/gaps` instead. `/improve list` shows it all,
    `/picture <what>` (draws it on this PC in about half a minute, saves it in `Pictures` and opens it;
    `-wide`, `-tall` or `-small` first for another size, `/picture again` for a new version; "draw me a
    picture of…" works too). They look real but aren't accurate: no wiring or parts diagrams. Optional:
    `python -m kb.picture --install` downloads about 10 GB, for Windows with an NVIDIA card.
    **To change a picture you have**, drop it on the window and say what to change; `/picture edit <change>` goes on
    with the last one. It saves a changed copy of about 1 megapixel and leaves yours alone. Words in pictures
    often come out misspelled,
    `/part <what>` (a part to 3D print, from a description with measurements: a `.stl` for your slicer, the design
    and a picture of it in `Parts`, and what it really measures; `/part change <what>` alters it). About three in four simple parts come out right, in 1 to 7 minutes; holes through
    upright walls mostly don't yet. It says so when the part doesn't measure what you asked for. Optional:
    `python -m kb.parts --install` downloads OpenSCAD, 71 MB, for Windows
  - **Setup**: `/status` (with `/fix <n>` for anything wrong), `/packs [n]` (on/off), `/build`
    (downloads → packs), `/models` (`get`, `remove`, `deep`), `/update`, `/autopilot [on|off|run]`,
    `/find models` (new models without refusals that fit this PC), `/find tool <what for>` (GitHub), `/find get <n>`
    (size and source, then it asks before downloading; tools go in `Tools`, unopened), `/find test <model>` (the same
    questions to it and to yours), `/find updates`,
    `/phone` (prints a QR code to scan; `/phone wifi` for home use without Tailscale)
  - `/web` opens the old page; it opens by itself only when something needs setting up.

  When a build or download finishes, a ✓ line appears above your next question. Messages Frank used
  to print go to `Frank data\frank.log`.
- **Chats cross-reference**: each answer can draw on your other saved chats. Frank tells the model
  your recent chat titles, plus the past exchanges that share real words with your question, and
  says under the answer which chats it used. PC only; phones never get them.
- **Chats**: **＋ New chat** at the top of the sidebar; past chats are listed under it, named after
  their first question (✎ rename, 🗑 delete). They're saved on the drive in `Frank data\chats`, so
  they travel with it, and like Memory only the PC running Frank can see them (phones keep one
  conversation in their browser). The model sees the last 3 exchanges of the chat (5 with the
  library off).
- **When the library is used** (`/library` changes it for one chat):
  - *Online* (the default there): the model answers by itself, at once. Questions about things that
    change (news, prices, weather, "latest", who holds an office, 2024 and later) search the web
    first, if a search server is set; the library steps in when the web finds nothing.
    Safety questions (medicine, canning, food and water, wiring, gas, emergencies) always check it.
  - *No internet*: every answer is backed by your library.
  - `/library on` searches it for every answer; `/library off` is the model only, though an emergency
    without internet still uses the library.
- **The date**: Frank tells the model today's date and that things have changed since its training,
  so it doesn't think it is still the year it was made.
- **Chat with a model, without Frank**: double-click `Chat with a model.bat` at the top of the drive
  (Frank puts it there when it starts). It lists the models on the drive; type a number and chat
  with it in plain Ollama. `/bye` quits.
- **🧠 Model first, library as backup** (the default): the model answers like it does in plain
  Ollama: short instructions, its own settings, the whole conversation. When they're used, library
  and web results go *after* your question as reference; the model uses what helps and cites it [1],
  and ignores what doesn't fit. With no internet, the library is its backup for facts it doesn't
  know well. Emergencies still show the "call 911" banner. The sidebar option **🛡️ Sources only on
  safety topics** (off by default) makes medicine, doses, wiring, gas, canning and the like stick
  to your library, the way Frank used to answer everything.
- **One model for everything**: it's loaded when Frank starts and stays loaded. Frank never swaps in
  another one by itself; if it doesn't fit, Frank says what is using the memory.
- **Sources have to fit**: Frank leaves out passages that don't answer your question, looks online when none do, and saves the
  pages that helped for offline use. When the answer is there, it is compared with its sources: a contradiction or a risky
  figure without a source is shown under it. Esc skips that.
- **Name a pack and Frank stays on it**: "check iFixit", "look at the homelab manual". Follow-ups keep using it until you
  change the subject. With a `homelab` pack, Frank always has a short card of your setup.
- **Frank picks the sources**: your own packs (`homelab`, `your-documents`, `frank-research`) are
  looked at for every question and used when they match. Books and manuals you add go next to the
  library, never instead of it, and current official advice beats an old book on safety. Facts and how-to use the library, online or
  not; things that change also use the web. Chat, code and logic are just answered, and the model can
  search when it isn't sure. Arithmetic is done by Frank's own calculator (`kb/calc.py`). One dim
  line under each answer says what was used.
- **💭 Thinking**: off unless you ask for it (`/deep`, or `/think on`). On the test questions it got
  no more answers right and took about three times as long.
- **🧠 Meaning search**: finds articles by what they're about, not only by matching words ("get a
  tick off my kid" finds *Tick removal*). Each pack gets a one-time meaning index (`<pack>.meaning`
  beside it), made overnight by the small search model on your PC, no internet; small packs take
  minutes, Wikipedia several nights (it carries on where it stopped, and steps aside when you use
  Frank). Progress and **Build now** are on the Setup page. Needs numpy, which installs with the PDF
  and scan readers.
- **🔍 Go deeper**: `/deep`, or **Go deeper** under an answer, asks again with thinking first, more
  sources, steps with reasons, limits and alternatives. It uses the same model unless you choose
  another under *Go deeper with*; then that one has to load first.
- **Follow-up questions**: "What about for a baby?" after a burns question keeps searching for
  burns. Frank spots follow-ups by their wording ("it", "that", "what about", "you said", "step 3")
  or, failing that, by meaning. **↪ Follow up** under any answer (even an older one) forces it;
  **Ask as a new question** undoes a wrong guess.
- **Timings**: under each answer, how long the library search, the web and the model took.
- **📄 Add a document**: drop a PDF, Markdown, text or HTML file on Frank's window, press Enter and
  type `y`. (On the old page: drop it on the chat, or click 📎.) Several files at once are fine. Frank saves it in `Library\My documents\From the chat` and builds that pack by itself; it's part of
  your trusted library, cited by name. Scanned PDFs (pictures of pages) are read
  too, about 4 seconds a page; they need the readers (Setup / health check). `/status` shows the page
  it's at, a ✓ appears when it's done, and Frank says so if it found nothing to read in a file. Until
  the ✓, your documents aren't searched. Close Frank halfway and it carries on at the next start.
- **📚 Library**: lists every download it finds and your folders in `Library\My documents`.
  **Build**, **Build all new**, **Rebuild**, **Cancel**, and **Delete** packs or
  downloads. Builds run in the background one at a time with a live progress
  bar; new packs appear in the sidebar when done. Big builds (full Wikipedia,
  Stack Overflow) take hours, so keep the Frank window open and the PC awake.
- **📖 Browse**: every pack, with **🖼 Open** (a Kiwix pack's own home page, with
  pictures), **Titles** (A–Z list with a find box; on huge packs like Wikipedia, type
  to find), and a switch for whether the pack is used for answers at all.
- **⚙ Setup**: download or delete models (any name from ollama.com/library works),
  and turn phone access on or off.

### Health check, fixes and updates

**⚙ Setup → Health check** tests everything that can go wrong (model server,
models, graphics card use, disk space, packs, pictures, ZIM reader, half-finished
builds, failed builds) and explains each problem in plain words. Where it can,
it offers a **Fix it** button (start Ollama, download a missing model, install the
ZIM reader, clean up, try a failed build again). **Explain** asks your local model
what went wrong, using the build log and Frank's own manual.

Frank's manual (this README and CATALOG.md) is also built in as the **Frank help**
pack, so you can just ask things like "how do I use Frank from my phone?".

**⚙ Setup → Updates → Check for updates** shows what's new and installs it with one
click: Frank saves the current version, installs the new one, **tests it, and puts
the old one back by itself if the test fails**, then restarts. **Undo last update**
goes back a version. Packs, models, downloads and settings are never touched.
Updates use Git when it's installed; otherwise Frank downloads the new version from
GitHub directly (this needs the repository to be public).

Every change is tested automatically on **Windows and Linux** on GitHub
(`.github/workflows/tests.yml`), and the Update button only installs versions that
passed. A change that is still being tested (a few minutes) or failed is skipped,
and you get the newest version that passed.

### Quality tests: does it actually know what you'll need?

**⚙ Setup → Quality tests → Run tests** asks Frank about 30 everyday questions you'd
need answered with the internet down (safe water, food in a power outage, first aid,
heat without power, burst pipes, car trouble, radio, phones, money, general facts).
Each answer is checked for key facts and citations, then graded by your local model
(backed by the sources? helpful? sources on topic?). The **report** lists what failed
and why, and turns missing knowledge into **suggested sources to add** (with links).

- Mark any answer **👎** and that question joins your own tests; add more in the report.
- Tests pass or fail on plain checks only (the key facts, each backed by a named
  authority, and citations). The model's own grading is shown as advice. Test answers
  use a fixed seed, so repeated runs are comparable.
- **Compare search settings** runs the tests three ways (the model picks packs; picks
  packs and adds related search words; no model step) and shows which answers best on
  your PC, and which questions each setting gained or lost.
- Optional: tick "Also run them by themselves after each update". If answers then got
  clearly worse, the health check offers **Undo update**. (Off by default.)
- **Copy report** / **Copy details** (health check) give a text summary to paste when asking for help.
- The report also says whether **search found the expected facts** at all (if not, it's a
  search or content gap, not the model), checks every **citation** (a citation to a source
  that wasn't given fails the test; ones that share few words with their passage are listed
  to double-check), and scores **held-out questions** (`evals/heldout.json`) whose answers are
  hidden on purpose. If the held-out score lags the main one, Frank is being tuned to the
  main questions rather than getting better.

### Autopilot: Frank fills its own gaps overnight

**⚙ Setup → Autopilot → Let Frank fill its own gaps overnight.** Each night (1–6 a.m.):

- Anything new in your folders (ZIMs, dumps, document folders) is built.
- Frank downloads the Kiwix sources your latest quality report says would help, cheapest
  help per gigabyte first, plus newer versions of ZIMs you already have. Pictures if
  there's room, smaller versions if not. It never uses the last 20 GB or 10% of the drive
  (whichever is more), and takes at most four downloads a night.
- When there's room after that, it fetches a few small **starter references** worth having
  before anyone asks: MedlinePlus, CDC, Ready.gov, water treatment, knots, NHS medicines, US
  military medicine manuals (★ in [CATALOG.md](CATALOG.md); list adapted from Project N.O.M.A.D.).
- Each download is checked against Kiwix's published SHA-256 before it's used; a partial
  download resumes the next night.
- After building, Frank re-asks the questions that wanted that source and records whether
  they now pass ("What autopilot did").
- **It never deletes your files.** Old versions that a newer download replaced are listed
  with their size and a Delete button.
- Every run, including one with nothing to do, shows under **Last run** with its log
  (**Copy log**). If autopilot is on and no run happened last night, the card says so: Frank
  has to be open and the PC awake at some point between 1 and 6 a.m.
- Without a quality report Frank doesn't know what it's missing, so it only builds and
  updates. Run the quality tests once to give it a list of gaps.

### Research: filling gaps while you're online

**🔎 Research** lets Frank look up questions it couldn't answer on a short list of
reputable sites (MedlinePlus, the Canadian Red Cross, Ready.gov, the National Center for
Home Food Preservation, Wikipedia, Wikibooks). Sites whose robots.txt asks robots to stay
away (the American Red Cross, Government of Canada Get Prepared) aren't used. Sites you
already have in full offline (all of English Wikipedia, all of Wikibooks) aren't searched:
their pages are already in your library.

- Add a question, or tick **Research overnight**: then questions you mark 👎, or that found
  no sources, are queued and researched between 1 and 5 a.m. while the PC is online.
  **Research now** does it straight away.
- When a model is installed, it does two jobs on your PC: it turns the question into one or two
  short search phrases ("water purification"), and it reads the best passage of each page
  found and says whether it actually helps, with a short reason shown in the log. Without a
  model, keyword rules do both, less well (they can't tell "without a filter" from "filter").
- For questions about tools (self-hosting, Docker, Raspberry Pi, ESP32, radio, electronics, security), Frank also reads
  eleven hand-kept lists on GitHub and the pages of the projects that fit best. Nothing is stored beforehand. `/find tool` uses them too.
- **Overnight, your main model does this.** Unattended work has hard limits, enforced by Frank's code, not the model
  (`kb/night.py`, listed under **🔒 Overnight limits** on the Research page): the model only answers
  those two fixed questions and never picks a site, file, command or setting; only the listed sites;
  at most 60 model calls, 150 page fetches and 3 hours a night, ending at 6 a.m.; it stops as soon as
  you ask a question; numbers, names and places from your questions never leave the PC; and nothing
  it finds is used until you press Keep. Each run's log ends with what it used and which sites it
  contacted.
- Only those short topic phrases are sent to those sites. Frank follows robots.txt, reads
  only those sites over HTTPS, and keeps each page's text exactly as the site wrote it.
- **Nothing is used until you keep it.** Found pages wait on the Research page with the
  passage that matched; open the page, then **Keep** or **Discard**. Kept pages become the
  **Researched pages** pack and are cited with their web address. **Remove** takes one out.
- **Fetch page** keeps a specific page you trust from any https:// site (it waits for your
  review too).
- Research is managed only on the PC running Frank, not from a paired phone.

### Phone and tablet

1. On the PC: **⚙ Setup → Phone & tablet → 📱 Connect a phone**. A QR code appears.
2. On the phone: point the **camera** at the code and tap the link. Frank opens, already
   signed in (no address or password to type).
3. Tap **Add to Home screen** (Chrome menu ⋮, or Share on iPhone). From then on it's an app icon.

Each phone gets its own key; Setup lists connected phones with **Remove**. The PC itself
never needs signing in. **Away from home:** install the free **Tailscale** app on the PC and
the phone (same account). Frank finds it by itself and puts the PC's Tailscale name in the
QR code, so the phone works on Wi-Fi or mobile data. Don't forward a port on your router.

If a phone can't connect at all, Windows Firewall is blocking it: Windows Security →
Firewall → Allow an app → tick Private and Public for Python. A password (for any browser,
typed at the address shown) is under "Other options".

### Safety mode

Questions that look urgent (bleeding, CPR, chest pain, burns, poisoning, carbon
monoxide, gas leaks, drowning and similar) get a banner to call the local emergency
number first, an answer limited to the steps the sources give, and the top sources
opened. Frank is a reference, not a doctor: in an emergency, call for help.

### Smart ranking

Keyword search alone can be fooled: "how to start a fire" matches the song *We
Didn't Start the Fire*. With `nomic-embed-text` downloaded (⚙ Setup), Frank
re-orders results by meaning. The sidebar shows "Smart ranking on".

## Command line (optional)

Everything above can also be done from a terminal in the `Frank` folder
(`py` on Windows, `python3` elsewhere):

```bash
py -m kb list                                     # installed packs
py -m kb search "pump whining and foamy oil"      # retrieval only
py -m kb ask "why is my diesel blowing black smoke?"
py -m kb chat                                     # interactive
py -m kb serve                                    # the browser UI (what Frank.bat runs)
py -m kb serve --local-only                       # never accept other devices
```

`Build-Packs.bat` builds every download in one go without the UI. Any
OpenAI-compatible model server works with `--url`, e.g. llama.cpp's
`llama-server` at `http://localhost:8080/v1`.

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

**Document collections** (many prepper, emergency, medical and education ZIMs on Kiwix
are collections of PDFs, e-books and text files with a list as their home page) are
indexed document by document: PDFs page by page, with each document's title and
description. **🖼 Open page** opens the document itself from the ZIM. This needs the PDF
reader (Library or Setup offers to install it). Scanned PDFs inside a ZIM (pictures of
pages) are counted in the build log but not read: a collection can hold thousands, and
reading them all would turn a minutes-long build into days. Put scans you care about in a
document folder instead (below), where OCR reads them. Links to online videos and websites
are counted too, since they aren't in the file and won't work offline.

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
    cat-320-service-manual.pdf      # text PDFs and scans (OCR) both work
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

- **Tables and better scans (optional):** `python -m kb.mineru --install` puts MinerU on the drive (about
  1 GB). Frank then uses it for scanned pages and for pages full of numbers, and rebuilds their tables. It
  runs on this PC only, with its usage reports off. Without it, the reader below does the scans.
- **Scanned PDFs** (magazine archives, old manuals: pictures of pages with no text inside) are
  read with OCR. Library offers **Install readers** when a folder needs it, and autopilot
  installs them itself before a nightly build. OCR runs on the CPU at roughly 3–6 seconds a
  page (about 10 minutes for a 140-page magazine issue), so a large collection takes several
  nights. Every page is saved as
  it's read, so a build that's stopped carries on where it left off, and rebuilding never reads
  a page twice. Columns are read in order (left column, then right). Words the OCR ran together
  ("bladewithmanyteeth") are split again, words broken across lines are rejoined, and lines
  that are mostly not words (photo labels, ad fine print) are dropped. OCR still makes mistakes:
  ads, captions and odd layouts come out messy, and OCR pages are labelled "(scanned; read by
  OCR)" in citations, so you can tell where text came from.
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
- **`kb/library.py`** — finds downloads and runs background builds and model downloads.
- **`kb/evaluate.py`, `evals/questions.json`, `kb/catalog.json`** — quality tests, model-as-judge grading, and source suggestions for knowledge gaps.
- **`kb/doctor.py`, `kb/updater.py`** — health check with fixes; safe self-update with self-test, rollback and undo.
- **`kb/router.py`** — the model picks which packs to search for each question.
- **`kb/zimserve.py`** — serves original ZIM pages with pictures for "Open page".
- **`kb/parallel.py`** — keeps big imports from running out of memory.
- **`kb/tailscale.py`, `kb/static/`** — Tailscale name lookup; QR code library (MIT), app icon and manifest.
- **`kb/settings.py`, `kb/ollama_api.py`** — settings stored on the drive (hashed phone password); Ollama model management.
- **`kb/llm.py`, `kb/ask.py`** — call the local model over the OpenAI-compatible API with a "cite your sources" prompt. The hidden reasoning that thinking models emit is stripped.

Tests: `python3 -m unittest discover -s tests`

## Roadmap

1. **Full semantic search**: a stored vector index, so passages can be found by meaning even when they share no keywords with the question ("engine won't turn over" → "cranking"). Smart ranking already re-orders keyword results by meaning.
2. **Pack groups** in the UI ("Programming", "Money", "Shop") to switch sets of packs in one click.
3. **Infobox facts**: keep key/value data (engine specs, populations, dates) that the cleaner currently drops.
4. **Pack registry**: version numbers and a `kb install` command for sharing packs.
5. **Optional LoRA fine-tune** for shop vocabulary and answer style.


## Frank architecture and self-maintenance

- System architecture: FRANK_ARCHITECTURE.md
- Self-diagnostics runbook: FRANK_SELF_DIAGNOSTICS.md
- Autonomy roadmap: FRANK_AUTONOMY_ROADMAP.md
- Machine-readable component map: kb/system_map.json

These references are included in Frank's built-in help library so Frank can consult its own architecture when answering questions about its implementation.
