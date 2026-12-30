"""Command line:  python -m kb <command> ...

  ingest-wiki DUMP        build a pack from a Wikipedia/Wikibooks XML dump
  ingest-zim  FILE.zim    build a pack from a Kiwix ZIM (Stack Exchange, iFixit, ...)
  build-pack  SRC_DIR     build a pack from a folder of .md/.txt/.html/.pdf
  list                    show installed packs
  search      "query"     retrieval only, no model needed
  ask         "question"  answer with a local LLM, citing sources
  chat                    interactive ask loop
  serve                   open the browser UI (http://localhost:8765)
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

# Tidy the drive into its folders before anything reads a path (settings, packs, memory).
if "serve" in sys.argv[1:] and "--packs-dir" not in sys.argv:
    from . import layout as _layout
    try:
        _tidy = _layout.prepare()
    except Exception as _e:  # never stop Frank from starting over a tidy-up
        print(f"  Couldn't tidy the drive's folders ({_e}). Everything stays where it was.")
        _tidy = None
    if _tidy and _tidy["moved"]:
        print(f"  Tidied the drive: moved {len(_tidy['moved'])} item(s) into Library, Saved from the web "
              f"and Frank data" + (f"; {len(_tidy['failed'])} left in place" if _tidy["failed"] else "")
              + ". Details: Frank data\\Files moved ....txt")

from . import ask as ask_mod
from . import llm, retrieve


def _packs_dir(args) -> Path:
    return Path(args.packs_dir) if args.packs_dir else retrieve.default_packs_dir()


def _selected(args):
    names = [n.strip() for n in args.packs.split(",")] if getattr(args, "packs", None) else None
    packs = retrieve.load_packs(_packs_dir(args), names)
    if not packs:
        raise SystemExit(f"no packs in {_packs_dir(args)} — build one first (see README)")
    return packs


def cmd_ingest_wiki(args):
    from . import mediawiki

    name = args.name or Path(args.dump).name.split("-")[0]  # enwiki-latest-... -> enwiki
    args.site = args.site or mediawiki.guess_site(Path(args.dump).name)
    out = Path(args.out) if args.out else _packs_dir(args) / f"{name}.kbpack"
    manifest = {
        "name": name,
        "title": args.title or {"enwiki": "English Wikipedia", "simplewiki": "Simple English Wikipedia",
                                "enwikibooks": "Wikibooks", "enwiktionary": "Wiktionary",
                                "enwikivoyage": "Wikivoyage"}.get(name, f"{name} (MediaWiki dump)"),
        "version": Path(args.dump).name,
        "license": "CC BY-SA 4.0 — text from Wikimedia contributors",
        "source": args.site,
        "weight": str(args.weight),
    }
    print(f"Ingesting {args.dump} -> {out}", file=sys.stderr)
    path = mediawiki.ingest(
        args.dump, str(out), manifest, site_url=args.site, limit=args.limit,
        workers=args.workers, overwrite=args.overwrite,
    )
    print(f"done: {path} ({path.stat().st_size / 1e9:.2f} GB)")


def cmd_ingest_zim(args):
    from . import zim

    path = zim.ingest(
        args.zim, out=args.out, packs_dir=_packs_dir(args), name=args.name, title=args.title,
        weight=args.weight, include=args.include, exclude=args.exclude, min_words=args.min_words,
        limit=args.limit, workers=args.workers, overwrite=args.overwrite,
    )
    print(f"done: {path} ({path.stat().st_size / 1e9:.2f} GB)")


def cmd_build_pack(args):
    from . import packs

    src = Path(args.src)
    manifest = packs.read_manifest(src)
    out = Path(args.out) if args.out else _packs_dir(args) / f"{manifest['name']}.kbpack"
    print(f"Building {src} -> {out}", file=sys.stderr)
    path = packs.build(str(src), str(out), overwrite=args.overwrite)
    print(f"done: {path}")


def cmd_list(args):
    packs = retrieve.load_packs(_packs_dir(args))
    if not packs:
        print(f"no packs in {_packs_dir(args)}")
        return
    for p in packs:
        m = p.meta
        size = p.path.stat().st_size / 1e6
        print(
            f"{p.name:<24} {int(m.get('doc_count', 0)):>9,} docs {int(m.get('chunk_count', 0)):>10,} chunks"
            f" {size:>9,.1f} MB  w={p.weight:g}  {m.get('title', '')}"
        )


def _embedder(args):
    if getattr(args, "no_smart", False):
        return None
    from . import embed

    return embed.default()


def cmd_search(args):
    hits = retrieve.search(_selected(args), args.query, k=args.k, embedder=_embedder(args))
    print(f"(ranking: {retrieve.last_ranking})\n", file=sys.stderr)
    if not hits:
        print("no results")
    for i, h in enumerate(hits, 1):
        where = h.title + (f" > {h.section}" if h.section else "")
        print(f"[{i}] {where}   ({h.pack})")
        if h.source:
            print(f"    {h.source}")
        print(textwrap.indent(textwrap.shorten(h.body, 420), "    "), end="\n\n")


def _answer(question, packs, args, history=None):
    if not getattr(args, "packs", None) and not getattr(args, "no_auto", False):
        from . import router
        chosen = router.choose(question, packs, args.model, args.url, history)
        if chosen:
            print(f"(looking in: {', '.join(p.name for p in chosen)})", file=sys.stderr)
            hits = retrieve.search(chosen, question, k=args.k, embedder=_embedder(args))
            if hits:
                return _respond(question, hits, args, history)
    hits = retrieve.search(packs, question, k=args.k, embedder=_embedder(args))
    return _respond(question, hits, args, history)


def _respond(question, hits, args, history=None):
    messages = ask_mod.build_messages(question, hits, history)
    out = []
    try:
        for piece in ask_mod.strip_thinking(llm.chat_stream(messages, model=args.model, base_url=args.url)):
            print(piece, end="", flush=True)
            out.append(piece)
    except llm.LLMUnavailable as e:
        print(f"\n[model unavailable] {e}", file=sys.stderr)
        return None
    print()
    if hits:
        print("\nSources:")
        for i, h in enumerate(hits, 1):
            where = h.title + (f" > {h.section}" if h.section else "")
            print(f"  [{i}] {where} ({h.pack}){'  ' + h.source if h.source else ''}")
    return "".join(out)


def cmd_ask(args):
    if _answer(args.question, _selected(args), args) is None:
        sys.exit(2)


def cmd_chat(args):
    packs = _selected(args)
    print(f"packs: {', '.join(p.name for p in packs)} · model: {args.model} · Ctrl-D to quit")
    history: list[dict] = []
    while True:
        try:
            q = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not q:
            continue
        ans = _answer(q, packs, args, history[-4:])
        if ans is not None:
            # Keep only the bare Q/A in history; fresh sources are fetched each turn.
            history += [{"role": "user", "content": q}, {"role": "assistant", "content": ans}]


def cmd_selftest(args):
    """Quick check that this copy of Frank works (run by the updater before switching)."""
    import tempfile
    from . import ask, chunking, embed, library, mediawiki, packs, router, server, settings, store, updater, wikitext  # noqa: F401
    from . import doctor, htmltext, zimserve  # noqa: F401

    ui = Path(server.UI_FILE).read_text(encoding="utf-8")
    assert "<script>" in ui and "</html>" in ui, "ui.html looks broken"
    sample = Path(__file__).resolve().parent.parent / "packs-src" / "mechanical-starter"
    with tempfile.TemporaryDirectory() as d:
        out = packs.build(str(sample), str(Path(d) / "t.kbpack"))
        p = store.Pack(out)
        try:
            hits = retrieve.search([p], "pump cavitation aeration")
            assert hits and "Cavitation" in hits[0].section, "search returned the wrong result"
        finally:
            p.close()
    print("selftest OK")


def cmd_serve(args):
    from . import server

    host = "127.0.0.1" if args.local_only else args.host
    # In a terminal window Frank's window is the chat; run any other way (or with --page) it only serves the page.
    terminal = args.terminal or (not args.page and sys.stdin.isatty() and sys.stdout.isatty())
    server.serve(_packs_dir(args), host=host, port=args.port, password=args.password, model=args.model,
                 url=args.url, open_browser=not args.no_browser, terminal=terminal)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kb", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs-dir", help="where *.kbpack files live (default: ./packs or $KB_PACKS)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ingest-wiki", help="build a pack from a MediaWiki XML dump")
    p.add_argument("dump", help="e.g. enwiki-latest-pages-articles.xml.bz2")
    p.add_argument("--out")
    p.add_argument("--name", help="pack name (default: from dump filename, e.g. enwiki)")
    p.add_argument("--title")
    p.add_argument("--site", help="base URL for source links (default: guessed from the dump name)")
    p.add_argument("--weight", type=float, default=1.0)
    p.add_argument("--limit", type=int, help="stop after N pages (for a quick test)")
    p.add_argument("--workers", type=int, help="parser processes (default: CPUs - 1)")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=cmd_ingest_wiki)

    p = sub.add_parser("ingest-zim", help="build a pack from a Kiwix .zim file")
    p.add_argument("zim", help="e.g. mechanics.stackexchange.com_en_all_2025-11.zim")
    p.add_argument("--out")
    p.add_argument("--name", help="pack name (default: from the ZIM, e.g. mechanics.stackexchange)")
    p.add_argument("--title")
    p.add_argument("--weight", type=float, default=1.0)
    p.add_argument("--include", help="regex: only keep pages whose path matches "
                   "(Stack Exchange default: question pages only; '' keeps everything)")
    p.add_argument("--exclude", help="regex: skip pages whose path matches")
    p.add_argument("--min-words", type=int, default=40, help="skip pages shorter than this")
    p.add_argument("--limit", type=int, help="stop after N pages (for a quick test)")
    p.add_argument("--workers", type=int, help="parser processes (default: CPUs - 1)")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=cmd_ingest_zim)

    p = sub.add_parser("build-pack", help="build a pack from a folder of documents")
    p.add_argument("src")
    p.add_argument("--out")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=cmd_build_pack)

    p = sub.add_parser("list", help="list installed packs")
    p.set_defaults(func=cmd_list)

    for name, fn, arg, helptext in [
        ("search", cmd_search, "query", "retrieval only (no model needed)"),
        ("ask", cmd_ask, "question", "answer a question with the local model"),
        ("chat", cmd_chat, None, "interactive question loop"),
    ]:
        p = sub.add_parser(name, help=helptext)
        if arg:
            p.add_argument(arg)
        p.add_argument("--packs", help="comma-separated pack names (default: all)")
        p.add_argument("-k", type=int, default=6, help="number of source chunks")
        p.add_argument("--no-smart", action="store_true", help="keyword ranking only (skip the embedding model)")
        if name != "search":
            p.add_argument("--no-auto", action="store_true", help="search every pack instead of letting the model choose")
            p.add_argument("--model", default=llm.DEFAULT_MODEL)
            p.add_argument("--url", default=llm.DEFAULT_URL, help="OpenAI-compatible base URL")
        p.set_defaults(func=fn)

    p = sub.add_parser("selftest", help="check that this copy of Frank works")
    p.set_defaults(func=cmd_selftest)

    p = sub.add_parser("serve", help="open the browser UI")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--host", default=None,
                   help="default 0.0.0.0: other devices can connect once phone access is turned on in Setup")
    p.add_argument("--local-only", action="store_true", help="only this PC, even if a password is set")
    p.add_argument("--model", default=llm.DEFAULT_MODEL)
    p.add_argument("--url", default=llm.DEFAULT_URL, help="OpenAI-compatible base URL")
    p.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    p.add_argument("--page", action="store_true", help="just serve the page; the window shows Frank's messages")
    p.add_argument("--terminal", action="store_true", help="chat in this window (the default in a terminal)")
    p.add_argument("--password", help="phone-access password (normally set in the app under Setup)")
    p.set_defaults(func=cmd_serve)

    args = ap.parse_args(argv)
    try:
        args.func(args)
    except FileExistsError as e:
        raise SystemExit(f"error: {e}")
    except KeyboardInterrupt:
        raise SystemExit("\ninterrupted")


if __name__ == "__main__":
    main()
