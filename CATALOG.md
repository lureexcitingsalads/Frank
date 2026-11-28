# OffLM pack catalog

Sources for building an offline library, grouped by subject. Each entry has
where to get it, the license, a rough size, and the command to turn it into a
pack. Run commands from the `OffLM` folder. On Windows, use `py` where this
says `python3`.

**Sizes are rough guides.** Kiwix and Wikimedia files grow and get re-dated.
Check the actual size on the download page before you start.

**Licenses:** almost everything here is CC BY-SA or similar. That's fine for
personal offline use. If you share packs, keep the license note (each pack
records it, see `kb list`).

---

## Setup for ZIM files (one time)

Kiwix `.zim` files need the official reader package:

```powershell
py -m pip install libzim
```

**Where to find ZIMs:** browse <https://library.kiwix.org> (search by name, filter by language) or
the raw folders at <https://download.kiwix.org/zim/>. Files are named like
`mechanics.stackexchange.com_en_all_2026-10.zim`, ending in the date of the snapshot.
**Pictures:** search uses the text, but **🖼 Open page** shows the original page from the
ZIM, pictures included (repair photos, diagrams, whole illustrated books). So:
- want pictures → take the **`maxi`** (or plain `all`) version, and **keep the .zim** after building;
- want to save space → take **`nopic`** or `mini`; you can delete the .zim after building
  (search and **📄 Full text** keep working, just without pictures).

```powershell
py -m kb ingest-zim S:\OLLM\zims\mechanics.stackexchange.com_en_all_2026-10.zim
```

Stack Exchange ZIMs keep only question pages, each with its answers labelled by vote
score ("Answer (score 412, accepted)"). Downvoted answers, user pages and tag lists
are skipped automatically. Add `--limit 2000` to any import for a quick test run.

---

## General knowledge

| Pack | Source | Size (approx.) | Command |
|---|---|---|---|
| **English Wikipedia** | [dumps.wikimedia.org/enwiki/latest](https://dumps.wikimedia.org/enwiki/latest/) → `enwiki-latest-pages-articles.xml.bz2` (or a torrent, see [Data dump torrents](https://meta.wikimedia.org/wiki/Data_dump_torrents)) | ~24 GB download → ~30–50 GB pack | `ingest-wiki enwiki-latest-pages-articles.xml.bz2` |
| Simple English Wikipedia | [dumps.wikimedia.org/simplewiki/latest](https://dumps.wikimedia.org/simplewiki/latest/) | ~360 MB → ~0.6 GB | `ingest-wiki simplewiki-latest-pages-articles.xml.bz2` |
| **Wikibooks** (textbooks: programming, finance, auto repair, electronics, cooking) | [dumps.wikimedia.org/enwikibooks/latest](https://dumps.wikimedia.org/enwikibooks/latest/) | small (hundreds of MB) | `ingest-wiki enwikibooks-latest-pages-articles.xml.bz2 --weight 1.1` |
| Wiktionary (dictionary) | [dumps.wikimedia.org/enwiktionary/latest](https://dumps.wikimedia.org/enwiktionary/latest/) | ~1–2 GB | `ingest-wiki enwiktionary-latest-pages-articles.xml.bz2` |
| Wikivoyage (travel) | [dumps.wikimedia.org/enwikivoyage/latest](https://dumps.wikimedia.org/enwikivoyage/latest/) | small | `ingest-wiki enwikivoyage-latest-pages-articles.xml.bz2` |
| Wikiversity (course material) | [dumps.wikimedia.org/enwikiversity/latest](https://dumps.wikimedia.org/enwikiversity/latest/) | small | `ingest-wiki enwikiversity-latest-pages-articles.xml.bz2` |
| Project Gutenberg (classic books) | Kiwix, `gutenberg` folder | very large; there are subject-split versions | `ingest-zim gutenberg_en_….zim` |

The site for source links is detected from the file name (e.g. `enwikibooks` links to en.wikibooks.org).

**Wiktionary note:** definitions rely heavily on templates, which the cleaner strips. It's
usable for "what does X mean", but rougher than the other packs.

## Programming and computers

| Pack | Source | License | Command |
|---|---|---|---|
| **Stack Overflow** | Kiwix `stack_exchange` → `stackoverflow.com_en_all_….zim` | CC BY-SA | `ingest-zim stackoverflow.com_en_all_….zim` (very large: tens of GB, an overnight job) |
| Super User / Ask Ubuntu / Unix & Linux / Software Engineering | Kiwix `stack_exchange` | CC BY-SA | `ingest-zim superuser.com_en_all_….zim` etc. |
| **Python docs** | [docs.python.org/3/download.html](https://docs.python.org/3/download.html) → "HTML" zip; unzip into `packs-src\python-docs\` | PSF license | `build-pack packs-src\python-docs` |
| **MDN Web Docs** (HTML, CSS, JavaScript) | `git clone --depth 1 https://github.com/mdn/content` → use `content\files\en-us` | CC BY-SA 2.5 | copy `files\en-us` to `packs-src\mdn\`, add a `pack.json`, `build-pack packs-src\mdn` |
| **tldr pages** (short examples for 1000s of commands) | `git clone --depth 1 https://github.com/tldr-pages/tldr` → `pages\common`, `pages\windows`, `pages\linux` | CC BY 4.0 | copy those folders into `packs-src\tldr\`, `build-pack packs-src\tldr` |
| DevDocs / freeCodeCamp | Kiwix library (search "devdocs", "freecodecamp") | various | `ingest-zim …` |

## Money and investing

Offline packs are good for **concepts and rules**: account types, how funds work,
tax treatment, compounding. They have **no current prices or news**, and tax rules
change yearly. Rebuild finance packs each year, and treat answers as reference, not
advice.

| Pack | Source | License | Command |
|---|---|---|---|
| **Personal Finance & Money SE** | Kiwix `stack_exchange` → `money.stackexchange.com_en_all_….zim` | CC BY-SA | `ingest-zim money.stackexchange.com_en_all_….zim` |
| **OpenStax textbooks**: *Principles of Finance*, *Principles of Accounting*, *Principles of Economics* | [openstax.org](https://openstax.org/subjects/business) → book page → download PDF into `packs-src\openstax-finance\` | CC BY (check each book's page) | `py -m pip install pypdf`, then `build-pack packs-src\openstax-finance` |
| **Canada (CRA) guides**: RRSPs (T4040), TFSA (RC4466), capital gains (T4037) | [canada.ca](https://www.canada.ca/en/revenue-agency.html) → search the guide number → save the HTML page or PDF into `packs-src\cra-guides\` | Government of Canada; fine for personal use | `build-pack packs-src\cra-guides` |
| Wikibooks finance/accounting books | included in the Wikibooks pack above | CC BY-SA | — |

## Trades, repair and making things

| Pack | Source | License | Command |
|---|---|---|---|
| **Motor Vehicle Maintenance & Repair SE** | Kiwix `stack_exchange` → `mechanics.stackexchange.com_en_all_….zim` | CC BY-SA | `ingest-zim mechanics.stackexchange.com_en_all_….zim --weight 1.2` |
| Electrical Engineering SE | `electronics.stackexchange.com_en_all_….zim` | CC BY-SA | `ingest-zim …` |
| Home Improvement (DIY) SE | `diy.stackexchange.com_en_all_….zim` | CC BY-SA | `ingest-zim …` |
| Engineering SE | `engineering.stackexchange.com_en_all_….zim` | CC BY-SA | `ingest-zim …` |
| **iFixit** repair guides | Kiwix `ifixit` folder → English file | CC BY-NC-SA | `ingest-zim ifixit_en_all_….zim` |
| Your own notes, manuals, course material | folder of `.md` / `.pdf` / `.html` | yours | `build-pack packs-src\<name>` (see README) |

## Health and safety

| Pack | Source | License | Command |
|---|---|---|---|
| **WikiMed** (medical articles from Wikipedia) | Kiwix library, search "medicine" or "mdwiki" | CC BY-SA | `ingest-zim …` |

This is reference only. It's no substitute for medical advice, and in an emergency, call for help.

## Everyday

| Pack | Source | Command |
|---|---|---|
| The Great Outdoors SE (camping, fire lighting, navigation, survival) | `outdoors.stackexchange.com_en_all_….zim` | `ingest-zim …` |
| Seasoned Advice (cooking) SE | `cooking.stackexchange.com_en_all_….zim` | `ingest-zim …` |
| Wikivoyage | see General knowledge | — |

---

## Suggested starting library (~60–100 GB)

1. English Wikipedia (base)
2. Wikibooks
3. Stack Overflow, or just Super User + Unix & Linux if disk is tight
4. Python docs + MDN + tldr
5. Personal Finance & Money SE + OpenStax finance books + CRA guides
6. Motor Vehicle Maintenance SE + Electrical Engineering SE + iFixit
7. Your own packs

Keep downloads in `S:\OLLM\zims\` and `S:\OLLM\dumps\`, packs in `S:\OLLM\OffLM\packs\`.
Once a pack is built you can delete a Wikipedia `.bz2` dump. **Keep `.zim` files** if you
want **🖼 Open page** (full pages with pictures); delete them only to save space.

**Wikipedia with pictures:** the `.bz2` dump is text only. For pictures, use the Kiwix
`wikipedia_en_all_maxi_….zim` instead (much bigger, ~100+ GB) as your Wikipedia pack:
one file gives you both search and illustrated pages.
