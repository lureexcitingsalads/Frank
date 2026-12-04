# Frank pack catalog

Sources for building an offline library, grouped by subject. Each entry has
where to get it, the license, a rough size, and the command to turn it into a
pack. Run commands from the `Frank` folder. On Windows, use `py` where this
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

## Emergency preparedness and resilience

These sources are intended to fill the gaps identified in the Frank emergency benchmark.
Prefer Canadian material for local procedures and law; use international government and
technical sources for additional depth. Download individual documents or save clean HTML
pages into a dedicated `packs-src\emergency-core\` folder, with a `pack.json`, then run
`py -m kb build-pack packs-src\emergency-core`.

| Topic | Source | What to collect | Rights / cautions |
|---|---|---|---|
| Canadian preparedness baseline | [Government of Canada — Get Prepared](https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared.html), [Emergency kits](https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared/emergency-kits.html), [Power outages](https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared/hazards-emergencies/power-outages.html) | Household plans, 72-hour kits, outage actions, winter storms, evacuation, family/pet needs | Check Government of Canada reuse terms for each item; keep source and revision dates |
| BC-specific hazards | [PreparedBC](https://www2.gov.bc.ca/gov/content/safety/emergency-management/preparedness-response-recovery/preparedbc) | Wildfire, flood, earthquake, winter storm, evacuation, local emergency planning | Check BC Crown copyright/reuse terms; keep province-specific labels |
| Emergency water | [CDC — Water emergencies](https://www.cdc.gov/water-emergency/about/), [WHO/WEDC — WASH technical notes](https://www.who.int/teams/environment-climate-change-and-health/water-sanitation-and-health/environmental-health-in-emergencies/technical-notes-on-wash-in-emergencies), Health Canada drinking-water guidance | Boiling, disinfection, filtration limits, safe storage, wells/tanks, sanitation | Must clearly distinguish microbial contamination from chemicals, fuel, salt and radioactive contamination; boiling does not remove chemicals |
| First aid / CPR | [Canadian Red Cross — Digital books](https://myrc.redcross.ca/en/my-digital-books/) (includes *Comprehensive Guide for First Aid & CPR 2025*), [St. John Ambulance Canada](https://www.sja.ca/) | Severe bleeding, CPR/AED, burns, fractures, shock, hypothermia, heat illness, poisoning | Red Cross manuals may be copyrighted/licensed; verify permissions before importing or sharing. Do not treat free access as redistribution permission |
| Food safety during outages | [CDC — Keep Food Safe After a Disaster](https://www.cdc.gov/food-safety/foods/keep-food-safe-after-emergency.html), Health Canada food-safety guidance | Refrigerator/freezer timelines, floodwater exposure, safe thawing, medication refrigeration | Keep temperature units clear and retain publication/review dates |
| Long-term food preservation | [National Center for Home Food Preservation](https://nchfp.uga.edu/), [USDA Complete Guide to Home Canning](https://nchfp.uga.edu/resources/category/usda-guide) | Validated canning, pressure canning, drying, freezing, fermenting, curing, storage | Use tested recipes and exact processing instructions; botulism risk makes improvisation unacceptable. Check rights for each document |
| Communications without cellular service | [ISED — Emergency telecommunications](https://www.ised-isde.canada.ca/site/emergency-communications/en), [ISED RIC-3 — Amateur Radio Service](https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/licences-and-certificates/radiocom-information-circulars-ric/ric-3-information-amateur-radio-service), [ARRL emergency communications](https://www.arrl.org/amateur-radio-emergency-communication) | Household communication plans, radio options, amateur-radio basics, message handling, backup power, Canadian licensing | Canadian radio rules must come from ISED, not US frequency/licensing advice. Check ARRL reuse terms |
| Map and compass navigation | [Natural Resources Canada](https://natural-resources.canada.ca/) and provincial backcountry/orienteering education | Topographic maps, contour lines, scale, bearings, declination, route planning, lost-person procedures | Prefer Canadian map examples; preserve map datum/declination context and dates |
| Off-grid power | [Natural Resources Canada](https://natural-resources.canada.ca/), provincial electrical safety authorities, [US Department of Energy](https://www.energy.gov/) / NREL technical education | Battery Wh/Ah, solar sizing, charge controllers, inverters, generators, load prioritization, CO and electrical hazards | Separate educational theory from code-compliant installation instructions; local electrical code and licensed trades take precedence |
| Shelter, heat and CO | PreparedBC, Health Canada CO guidance, fire services, Red Cross/WHO shelter guidance | Cold-weather shelter, safe heating, ventilation, generator placement, fire prevention | Explicitly warn against indoor combustion and generator use; prioritize Canadian winter conditions |
| Sanitation | WHO/WEDC WASH emergency notes, Health Canada and provincial wastewater guidance | Human waste, latrines, handwashing, sewage/flood exposure, safe water storage | Avoid one-size-fits-all advice where groundwater, soil, flood or local regulations change the safe method |
| Weather and natural hazards | [Environment and Climate Change Canada](https://weather.gc.ca/), PreparedBC, BC Wildfire Service, Natural Resources Canada | Weather literacy, severe storms, wildfire, smoke, floods, landslides, cold/heat | Offline material cannot provide live alerts or forecasts; state this limitation clearly |

**Importing documents:** put source files in `packs-src\emergency-core\`, add a
`pack.json` identifying the publisher and licence, and build with
`py -m kb build-pack packs-src\emergency-core`. For a first pass, use a small
selection of authoritative PDFs/HTML pages rather than crawling entire sites. Test each
topic before adding more material.

**Rights note:** government, Red Cross, standards, and university publications do not all
share the same licence. Check the exact document's terms before distributing a built pack.
For personal offline use, preserve the original source and metadata and do not remove
copyright notices.

---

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

## Sources from Project N.O.M.A.D.'s curated list (2026-12-04)

[Project N.O.M.A.D.](https://github.com/Crosstalk-Solutions/project-nomad) (Apache-2.0) keeps a curated list of
Kiwix ZIMs by category. These text sources from it were missing here; they're in `kb/catalog.json` with their
exact Kiwix book names. ★ = a **starter**: autopilot downloads it by itself when there's room, after closing gaps.
Video collections (Canadian Prepper, TED, Learning Self-Reliance) are left out because Frank can't search video.

| Source | Kiwix book | Size |
|---|---|---|
| ★ MedlinePlus (US National Library of Medicine) | `medlineplus.gov_en_all` | 1.8 GB |
| ★ CDC health information | `wwwnc.cdc.gov_en_all` | 170 MB |
| ★ Ready.gov (FEMA disaster planning) | `www.ready.gov_en` | 2.4 GB |
| ★ Water Treatment Library | `zimgit-water_en` | 20 MB |
| ★ A Library of Knots | `zimgit-knots_en` | 27 MB |
| ★ NHS medicines A to Z | `nhs.uk_en_medicines` | 16 MB |
| ★ US military medicine manuals | `irp.fas.org_en_military-medicine` | 62 MB |
| Hundred Rabbits (low-tech living) | `100r.co_en_all` | 172 MB |
| CD3WD appropriate technology | `cd3wdproject.org_en_all` | 581 MB |
| Woodworking Stack Exchange | `woodworking.stackexchange.com_en_all` | 100 MB |
| LibreTexts Medicine | `libretexts.org_en_med` | 1.1 GB |
| FOSS Cooking / Based.Cooking | `foss.cooking_en_all`, `based.cooking_en_all` | 30 MB |

With MedlinePlus or Ready.gov offline, research stops searching those sites online.

## Suggested starting library (~60–100 GB)

1. English Wikipedia (base)
2. Wikibooks
3. Stack Overflow, or just Super User + Unix & Linux if disk is tight
4. Python docs + MDN + tldr
5. Personal Finance & Money SE + OpenStax finance books + CRA guides
6. Motor Vehicle Maintenance SE + Electrical Engineering SE + iFixit
7. Your own packs

Keep downloads in `S:\OLLM\zims\` and `S:\OLLM\dumps\`, packs in `S:\OLLM\Frank\packs\`.
Once a pack is built you can delete a Wikipedia `.bz2` dump. **Keep `.zim` files** if you
want **🖼 Open page** (full pages with pictures); delete them only to save space.

**Wikipedia with pictures:** the `.bz2` dump is text only. For pictures, use the Kiwix
`wikipedia_en_all_maxi_….zim` instead (much bigger, ~100+ GB) as your Wikipedia pack:
one file gives you both search and illustrated pages.


## Verified first emergency source batch (2026-11-29)

These specific documents/pages are strong candidates for the first focused `emergency-core` pack. Save the source date and URL in each document's front matter or adjacent metadata file.

| Topic | Specific source | Why it belongs |
|---|---|---|
| Water treatment | [CDC — Make Water Safe During an Emergency](https://www.cdc.gov/water-emergency/communication-resources/fact-sheet-making-water-safe-during-an-emergency.html) (reviewed 2024-08-28) | Concise boiling/disinfection/filtering guidance; pair with warnings about chemical contamination |
| Water storage | [CDC — Create and Store an Emergency Water Supply](https://www.cdc.gov/water-emergency/about/how-to-create-and-store-an-emergency-water-supply.html) (updated 2025-06-27) | Storage quantities, safe containers, sanitation and rotation |
| Food and water in Canada | [Health Canada — Food and drinking water safety in an emergency](https://www.canada.ca/en/health-canada/services/food-drinking-water-safe-emergency.html) | Canadian units, refrigerator/freezer outage guidance, floodwater and drinking-water precautions |
| Power outage | [Canada.ca — Power outages](https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared/hazards-emergencies/power-outages.html) | CO hazards, generator/cooking cautions, evacuation and outage procedures |
| Navigation | [NRCan — Topographic Maps: The Basics (PDF)](https://natural-resources.canada.ca/sites/www.nrcan.gc.ca/files/earthsciences/pdf/topo101/pdf/mapping_basics_e.pdf) | Practical map orientation, position-finding without GPS, bearings and declination |
| Communications | [ISED — Emergency telecommunications](https://www.ised-isde.canada.ca/site/emergency-communications/en) | Canadian communications planning, backup power, maps/contact lists and radio options |
| Sanitation | [WHO/WEDC — Technical Notes on WASH in Emergencies](https://www.who.int/teams/environment-climate-change-and-health/water-sanitation-and-health/environmental-health-in-emergencies/technical-notes-on-wash-in-emergencies) | Illustrated field notes for wells, water treatment/storage, waste and excreta disposal; dated 2013, so pair with current guidance |
| Food preservation | [USDA/NCHFP — Complete Guide to Home Canning](https://nchfp.uga.edu/resources/category/usda-guide) (2015 revision) | Validated tested procedures; never replace exact tested recipes/times with improvised model advice |

**Rights and maintenance:** CDC and US federal material is generally public-domain unless otherwise marked; check third-party content and image rights. Canadian Crown copyright, WHO licensing, and other publisher terms must be checked for each item. Personal offline storage is not permission to redistribute. Recheck revisions before rebuilding the pack.


## Verified second emergency source batch (2026-11-29)

The following sources are now downloaded or represented by source-linked Frank notes in `packs-src/emergency-core`:

### Communications

- [ISED RIC-18 — General Radio Service](https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/licences-and-certificates/radiocom-information-circulars-ric/ric-18-general-radio-service-grs): Canadian GRS/CB rules, including emergency priority and Channel 9.
- [ISED RIC-3 — Amateur Radio Service](https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/licences-and-certificates/radiocom-information-circulars-ric/ric-3-information-amateur-radio-service): amateur-service rules, emergency communications and operating privileges.
- [ISED — Amateur radio operator certification](https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/licences-and-certificates/radio-authorizations/amateur-radio-operator-certification): confirms certification requirement for amateur bands.
- [Radio Amateurs of Canada — Auxiliary Communications Service](https://www.rac.ca/acs/) and [Emergency Services](https://www.rac.ca/emergency-services/): Canadian volunteer auxiliary communications and trained support to emergency management organizations.

### Small-scale power and safety

- [NREL — Basics of Electricity, Energy Access, and Off-Grid Solar](https://www.nlr.gov/docs/fy24osti/89244.pdf) (2024): power versus energy, PV fundamentals, and basic off-grid system components.
- [NREL — Designing and Modeling Off-Grid Solar Systems](https://www.nlr.gov/docs/fy24osti/89248.pdf) (2024): practical design/modeling foundations.
- [NREL — Installation, Operations, and Maintenance of Off-Grid Solar Systems](https://www.nlr.gov/docs/fy24osti/89249.pdf) (2024): installation and maintenance training.
- [NREL — Technology Tips for Solar + Storage](https://www.osti.gov/servlets/purl/2417620) (2024): solar production, system losses, storage power/energy capacity and sizing considerations.
- [Health Canada — Carbon monoxide: Preventing exposure](https://www.canada.ca/en/health-canada/services/air-quality/pollutants/carbon-monoxide/preventing-exposure.html): CO alarm response and fuel-burning equipment safety.
- [Canada.ca — Power outages: How to prepare](https://www.canada.ca/en/services/policing/emergencies/preparedness/get-prepared/hazards-emergencies/power-outages/how-prepare.html): generator placement, transfer-switch safety, and outage preparation.

**Important:** The radio notes distinguish Canadian GRS/CB rules from amateur-radio certification requirements. A radio is not a substitute for emergency services and does not guarantee a connection. The solar references are technical training, not Canadian electrical code; permanent wiring and transfer equipment require qualified professionals. Source rights are item-specific and recorded in `SOURCES.json`.


## Emergency-core pack status — 2026-11-29

`emergency-core.kbpack` is built and verified with **26 documents and 322 searchable chunks**. It is part of the installed library and returned useful top-five results in live Smart searches for water treatment, emergency radio, off-grid power planning, and generator safety. The rebuilt `zimgit-post-disaster`, `zimgit-medicine`, and `zimgit-food-preparation` packs are also non-empty and readable. See `PROJECT_LOG.md` for exact counts, skipped-file notes, tests, and benchmark details.


## Rebuilt medicine and food collection coverage

Pack-only tests on 2026-11-29 confirmed that the medicine collection returns material from *Survival and Austere Medicine*, *First Aid*, *Emergency War Surgery*, *Wilderness Medicine Course*, and *Where There Is No Doctor* for bleeding, CPR/choking, hypothermia/frostbite, burns, and wound questions. The food collection returns *Canning Food*, *Preservation of Fish and Meat*, and *Preserving Food: Drying Fruits and Vegetables* for preservation questions.

These are useful offline references, not a guarantee of current clinical or food-safety guidance. Audit publication dates and verify procedures against current Canadian public-health sources before treating them as authoritative.


## Scope note — not emergency-only

Frank is intended to become a general-purpose offline knowledge and learning resource. Emergency preparedness is one use case among many. Mechanical and trades knowledge, computing, science, history, education, humanities, arts, agriculture, infrastructure, and general reference are all legitimate core domains. See the project ethos and domain framework in `PROJECT_LOG.md`.
