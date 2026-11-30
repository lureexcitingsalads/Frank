import sqlite3,json,hashlib,re
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[1]; PACKS=ROOT/"packs"; SRC=ROOT/"packs-src"
OUT=ROOT/"diagnostics"/"source-audit-20261130"; OUT.mkdir(parents=True,exist_ok=True)
def norm(s): return re.sub(r"[^a-z0-9]+"," ",(s or "").lower()).strip()
def cross_pack(m):
 out=[]
 for k,v in m.items():
  packs=sorted(set(x["pack"] for x in v))
  if len(packs)>1: out.append({"normalized":k,"packs":packs,"items":v})
 return out
rows=[]; title_map=defaultdict(list); url_map=defaultdict(list); deferred=[]
for p in sorted(PACKS.glob("*.kbpack")):
 try:
  c=sqlite3.connect(f"file:{p.as_posix()}?mode=ro",uri=True); meta=dict(c.execute("select key,value from meta"))
  docs=int(meta.get("doc_count") or 0); chunks=int(meta.get("chunk_count") or 0)
  rows.append({"file":p.name,"bytes":p.stat().st_size,"name":meta.get("name",p.stem),"title":meta.get("title"),"version":meta.get("version"),"built_at":meta.get("built_at"),"license":meta.get("license"),"description":meta.get("description"),"weight":meta.get("weight"),"docs":docs,"chunks":chunks})
  if docs and docs<=100000:
   for title,source in c.execute("select title,source from docs"):
    nt=norm(title)
    if nt: title_map[nt].append({"pack":p.stem,"title":title,"source":source})
    ns=(source or "").strip().lower().rstrip("/")
    if ns: url_map[ns].append({"pack":p.stem,"title":title,"source":source})
  else: deferred.append({"pack":p.stem,"docs":docs,"reason":"document metadata scan deferred above 100,000 documents or count unavailable"})
  c.close()
 except Exception as e: rows.append({"file":p.name,"bytes":p.stat().st_size,"error":repr(e)})
sources=[]
for d in sorted(SRC.iterdir()):
 if d.is_dir():
  for f in sorted(d.rglob("*")):
   if f.is_file():
    h=hashlib.sha256()
    with f.open("rb") as z:
     for b in iter(lambda:z.read(1024*1024),b""): h.update(b)
    sources.append({"pack_source_dir":d.name,"path":str(f.relative_to(SRC)),"bytes":f.stat().st_size,"sha256":h.hexdigest(),"extension":f.suffix.lower()})
byhash=defaultdict(list)
for x in sources: byhash[x["sha256"]].append(x)
titles=cross_pack(title_map); urls=cross_pack(url_map)
report={"generated":"2026-11-30","read_only":True,"pack_count":len(rows),"packs":rows,"source_file_count":len(sources),"source_files":sources,"cross_pack_title_candidates":titles,"cross_pack_exact_source_urls":urls,"duplicate_source_files":[v for v in byhash.values() if len(v)>1],"deferred_scans":deferred}
(OUT/"inventory.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
L=["# Frank Knowledge Source Audit â€” Initial Inventory","","> Generated 2026-11-30. Read-only inventory; no pack, source, index, or settings changes were made.","",f"- Installed packs: {len(rows)}",f"- Source files in packs-src: {len(sources)}",f"- Cross-pack repeated title candidates in scanned packs: {len(titles)}",f"- Exact source URLs shared across scanned packs: {len(urls)}",f"- Byte-identical editable source files: {len(report['duplicate_source_files'])}","","## Installed packs","","| Pack | Size (GiB) | Documents | Chunks | Version | License metadata |","|---|---:|---:|---:|---|---|"]
for x in rows:
 if "error" in x: L.append(f"| {x['file']} | ERROR | â€” | â€” | â€” | {x['error']} |")
 else: L.append(f"| {x['name']} | {x['bytes']/1024**3:.2f} | {x['docs']:,} | {x['chunks']:,} | {x.get('version') or 'â€”'} | {(x.get('license') or 'not recorded').replace('|','/')} |")
L += ["","## Cross-pack repeated title candidates","","These are title collisions only, not confirmed duplicate content. Similar titles may describe different cases."]
for g in titles[:250]: L.append(f"- **{g['normalized']}** [{', '.join(g['packs'])}]: "+", ".join(f"{x['pack']} ({x['source']})" for x in g["items"]))
L += ["","## Exact source URLs shared across packs",""]
for g in urls: L.append(f"- {g['normalized']}: "+", ".join(x["pack"] for x in g["items"]))
L += ["","## Byte-identical editable source files",""]
for g in report["duplicate_source_files"]: L.append("- "+", ".join(x["path"] for x in g))
L += ["","## Deferred scans",""]
for x in deferred: L.append(f"- {x['pack']}: {x['docs']:,} documents â€” {x['reason']}.")
L += ["","## Limitations and safety","", "- This pass uses stored pack metadata counts, scans document titles/source URLs only in packs with at most 100,000 documents, and hashes editable source files under packs-src.", "- Repeated titles are leads for human/content inspection, not proof of duplicate documents. Source URL equality is a stronger duplicate signal.", "- Indexed passage bodies have not yet been compared for exact or semantic duplication.", "- Large packs are deferred to avoid costly whole-corpus scans; they need bounded sampling or targeted checks.", "- License fields may be missing or broad; item-level rights review remains necessary.", "- No pack or source content was modified."]
(OUT/"inventory.md").write_text("\n".join(L)+"\n",encoding="utf-8")
print(f"Audit complete: {len(rows)} packs, {len(sources)} editable source files")
print(f"Cross-pack title candidates: {len(titles)}; exact source URL overlaps: {len(urls)}; byte-identical source files: {len(report['duplicate_source_files'])}")
print(f"Reports: {OUT/'inventory.md'} and inventory.json")
for x in rows:
 if "error" not in x: print(f"{x['name']}: {x['bytes']/1024**3:.2f} GiB; {x['docs']:,} docs; {x['chunks']:,} chunks; license={x.get('license') or 'not recorded'}")
for g in titles[:20]: print("TITLE OVERLAP:",g["normalized"],g["packs"])
