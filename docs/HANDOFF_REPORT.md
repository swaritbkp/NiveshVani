# Handoff report · Final 18-slide prototype deck + demo video stamp (Dec 6, 2026)

- **Team / Solo Builder:** `BilotaAI` · `Swarit Sharma` · `PS03 Customer & Frontline Voice Agents`
- **Live revision (unchanged, no redeploy):** `nivesh-vaani-00009-7g2` · https://nivesh-vaani-plf2vjqcfa-uc.a.run.app
- **Demo video:** https://www.youtube.com/watch?v=Zg141Ye9JWU · **LinkedIn:** https://lnkd.in/p/g6sSNu2k
- **Repo:** https://github.com/swaritbkp/NiveshVani (kept **private**, visibility untouched)
- **Zero runtime changes:** no edits to `backend/`, `frontend/`, `data/`, `.env`, `build/walkthrough*/`, `build/hyperframes_demo/`; no `gcloud run deploy`.

## A. Deck: `docs/NiveshVaani_Prototype_Deck.pdf`

- **18 slides, 16:9, 1,022 KB**, built with python-pptx (`anthropic-skills:pptx` workflow) and exported to PDF by
  PowerPoint (Windows COM; LibreOffice fallback), QA'd with pypdf (`anthropic-skills:pdf` workflow).
- **Template match:** the reference `NiveshVaani_BuildWithGemini_Final (1).pdf` was copied to gitignored
  `build/reference_idea_deck.pdf`, rendered to `build/ref_slides/`, and its three full-bleed backgrounds (title,
  content, closing) were extracted into `docs/deck_assets/` along with the four `build/final_screens/` captures.
  Palette kept: navy titles, amber/teal card edges, copper stat callouts, cream cards.
- **Font:** Segoe UI throughout (has U+20B9), embedded by PowerPoint: `6/6` fonts embedded, `20` `₹` glyphs, `0`
  replacement glyphs. Figures are kept on one line with their units (non-breaking spaces).
- **Slides:** 1 Cover · 2 Links + gates · 3 Problem · 4 Idea (ear vs screen) · 5 Process flow · 6 C006 screen ·
  7 Client View screen · 8 Tab 2 + Tab 3 screens · 9 Architecture · 10 Gemini Live engineering · 11 Parallel Tab 2 ·
  12 IC engine + C002–C006 · 13 Privacy by design (BigQuery intentionally dropped; Memory Bank / Model Armor as
  Enterprise Pilot Roadmap) · 14 Cost & FinOps · 15 Quality gates · 16 MFD / wealth-desk onboarding value ·
  17 Roadmap · 18 Thank you.
- **Not in the deck:** Pankaj David, Cloud TTS as runtime architecture, any bank or employer name.
- **QA (`python scripts/build_deck.py`):** `pages_is_18`, `under_5_mb`, `text_on_every_page`, `fonts_embedded`,
  `no_replacement_glyphs`, `no_placeholders`, `no_bank_or_employer_names`, `solo_builder_only`, `team_name`,
  `rupee_present`: all `true`, `"ok": true`.
- **Visual audit:** every page rendered to gitignored `build/deck_final_audit/slide_01..18.png` and inspected.
  Fixed during audit: bullet wrap indents, numbers splitting from units (`30 / ms`), a hyphen-broken revision
  label, the closing line crowding "Thank you", an overflowing env-flag line, and under-filled panels.

## B. Code (dev-only tooling)

| File | Lines | Role |
|---|---|---|
| `scripts/build_deck.py` | 200 | args, pptx build, PDF export, pptx + PDF QA |
| `scripts/deck_layout.py` | 206 | python-pptx frame, palette and shape helpers |
| `scripts/deck_content.py` | 174 | every word and figure on the slides |
| `scripts/deck_slides.py` | 186 | slides 1–9 |
| `scripts/deck_slides_more.py` | 176 | slides 10–18 |
| `tests/test_deck.py` | 68 | 18 slides, facts, final links, placeholder/leak guards, committed-PDF QA |

`requirements-dev.txt` gains `python-pptx==1.0.2`. All modules ≤ 280 lines, ruff C901 ≤ 10.

## C. Docs

- `[PENDING_VIDEO_URL]` replaced with the YouTube URL in `README.md`, `docs/SUBMISSION_FORM.md` and
  `docs/LINKEDIN_POSTS.md`; `docs/USER_GUIDE.md` had none. `0` `[PENDING_…]` placeholders remain in docs.
- README and SUBMISSION_FORM now say 18 slides; checklist items for the video, deck and stamp are ticked.
- Form fields: Prototype Brief `942` chars, Share your build journey `956` chars (limit `980`); `0` leaks.

## D. Gates

| Gate | Result |
|---|---|
| `ruff check .` | All checks passed |
| `ruff format --check .` | 180 files already formatted |
| `PYTHONUTF8=1 MOCK_LIVE=1 USE_LOCAL_STORE=1 pytest -o addopts="" -q` | `373 passed` |
| `python scripts/build_deck.py` | `"ok": true` (pptx + PDF QA) |

## E. Notes for the reviewer

- `docs/SUBMISSION_FORM.md` text fields still quote the Tab 2 draft as `2.87-6.61s`, while the deck uses the
  requested `2.3–6.6 s` range. Both are inside the measured window; the form text was left as is.
- Still manual: flip repo visibility right before final portal submission, and upload the PDF to the portal.
