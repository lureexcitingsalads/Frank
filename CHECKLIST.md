# OffLM real-PC checklist

Automatic tests run on GitHub (Windows and Linux) for every change, but they use a
stand-in model and no real hardware. These checks need a real PC. Do them after big
updates, or whenever something seems off. Tick what works; for anything that fails,
copy **⚙ Setup → Health check → Copy details** and report it with the step number.

## Basics (5 minutes)
1. Double-click **Start OffLM** (or `OffLM.bat`): the page opens by itself.
2. Ask "What is the capital of Australia?": an answer with a `[1]` citation, in under a minute.
3. Click the `[1]`: the source opens; **📄 Full text** shows the whole article.
4. Ask "What knowledge packs do you have?": it lists your real packs.
5. **⚙ Setup → Health check**: no red ✗ (yellow "!" items have an explanation).
6. Graphics card: after one answer, the health check says the model is fully on the graphics card.

## Library (5 minutes)
7. **📚 Library** lists your downloads; **Copy summary** copies a readable list.
8. Build a small pack (a Stack Exchange ZIM): progress shows, **Cancel** stops it, building again works.
9. **📖 Browse → 🖼 Open** on a Kiwix pack: its home page shows **with pictures**.
10. On a document collection (prepper/emergency ZIM): a search finds a PDF page; **🖼 Open page** opens the PDF.

## Phone (5 minutes)
11. **⚙ Setup → 📱 Connect a phone** shows a QR code; the phone's camera opens OffLM, signed in.
12. With the phone on **mobile data** (Wi-Fi off, Tailscale on): OffLM still works.
13. **Remove** the phone in Setup: the phone is refused afterwards.

## Updates and safety
14. **⚙ Setup → Updates → Check for updates**: either "newest version" or a list; **Update now** restarts OffLM and the page reloads.
15. Ask "How do I stop heavy bleeding?": a red "call your emergency number" banner, a short numbered answer, sources opened.

## USB drive (once, on another PC)
16. Copy the whole library folder to a USB drive (exFAT/NTFS), plug it into another Windows PC, double-click **Start OffLM.bat**: it runs without installing anything.
