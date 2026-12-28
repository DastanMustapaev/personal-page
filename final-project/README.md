# MercyMed Integrated Staff CMS

Built with **only three core application source files**:
- `app.py` — Flask server that reads `index.html` into memory, injects approved/pending CMS data, serves original assets read-only, validates all 5 sections, manages Preview / Approve & Save / Cancel, persists to **Supabase** (`public.cms_state`, row `id = 'mercymed'`) in online mode with local `cms_data.json` backup/offline mode, and supports optional plain-English AI edits via the Antigravity SDK (`gemini-3.8-flash`).
- `cms.html` — Right-hand Staff CMS drawer template (native `<form method="post">`, zero JavaScript).
- `cms.css` — Scoped Flexbox and Box Model styles for the side-by-side layout and CMS drawer (no CSS Grid, `position`, `outline`, or CSS variables).

The original site HTML and styles remain the base; `script.js` also switches localized CMS-managed content with the static site translations.

## Sections Included
1. Opening Hours (card text, info strip note, and schedule rows)
2. Team Cards (edit, add, remove, validated `images/team/` photo paths)
3. Services (edit, add, remove, and Care in Your Language note)
4. FAQ (edit, add, remove Q&A items)
5. Contact & Address (synced across `#contact`, top info strip, and footer)

Editable website text supports English, Russian, and Kyrgyz. Staff can enter and preview each language independently for opening hours, team profiles, services, FAQs, and clinic name/address; phone numbers and external links remain shared.

## 1. Create a Local `.env` File
Copy `.env.example` to `.env`:
```sh
cp .env.example .env
```
Open `.env` and set your own values (never commit `.env` to Git):
- `SUPABASE_URL` — Your Supabase project URL (`https://<project-id>.supabase.co`).
- `SUPABASE_KEY` — Your Supabase **secret API key** (`sb_secret_...`, **not** a publishable key). Sent only in the `apikey` header by the Flask backend.
- `GEMINI_API_KEY` — Optional, only needed for the `Ask AI in Plain English` box (`gemini-3.8-flash`).
- `PORT` — Optional, defaults to `8000`.

## 2. Install Dependencies
```sh
.venv/bin/pip install -r requirements.txt
```

## 3. Start Online Mode (Supabase + local JSON backup)
Make sure `.env` has valid `SUPABASE_URL` and `SUPABASE_KEY`:
```sh
.venv/bin/python app.py
```
- Supabase is checked first and is authoritative when the `mercymed` row exists. If it does not exist, the app validates `cms_data.json` (or its built-in defaults if the file is absent) before creating it.
- The secret key is used only by Flask in the Supabase `apikey` request header; it is never sent to the browser. Approved changes update Supabase first and then the local JSON backup. A failed cloud save is shown as an error and does not replace the local backup.
- Visitor website (approved data only, no drawer): `http://127.0.0.1:8000/`
- Integrated website + Staff CMS drawer: `http://127.0.0.1:8000/cms.html`
- Drawer closed bar: `http://127.0.0.1:8000/cms.html?drawer=closed`

## 4. Start Offline Mode (Local `cms_data.json` only)
No cloud requests are made when `--offline` is passed (or when Supabase env vars are missing):
```sh
.venv/bin/python app.py --offline
```
Offline mode reads and writes only `cms_data.json`.

## 5. Render Deployment Environment Variables
When you deploy to Render later, add the same environment variables in **Render → Service → Environment**:
- `SUPABASE_URL`
- `SUPABASE_KEY` (your `sb_secret_...` key)
- `GEMINI_API_KEY` (optional, for AI requests)

Render automatically supplies `PORT`, and `app.py` binds to `0.0.0.0` using `PORT` (default `8000`).
