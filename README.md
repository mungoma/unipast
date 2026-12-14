# UNIPAST — Uganda University Past Papers

A Streamlit app where students find past examination papers by university → college/faculty →
school/department → year → semester, pay per paper (UGX 500; Mature Entry UGX 10,000; Law Pre-Entry UGX 20,000), read them in a protected online
reader (no downloads) and study them with a Gemini assistant.

- `QNBANKS1.py` — the app
- `lib/UNIVERSITIES QNBANK.py` — the university catalog (bump `CATALOG_VERSION` after editing)

## Run locally

```bash
python -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example .env        # optional: fill in what you need
venv/bin/streamlit run QNBANKS1.py
```

The built-in admin login is `admin@muk.com` (its password is stored only as a hash in
`QNBANKS1.py`). `ADMIN_EMAIL` / `ADMIN_PASSWORD` environment variables replace it.

## Deploy (Render, Docker)

The image runs with `UNIPAST_ENV=production`: verification codes are never shown on screen. Sign-up only checks the
email format by default; set `REQUIRE_EMAIL_VERIFICATION=true` (plus SMTP or Africa's Talking) to
require an emailed 6-digit code before an account works. Set secrets in the Render dashboard, never in git:
`ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
`SMTP_FROM`, `GEMINI_API_KEY`, and the Mobile Money keys listed in `.env.example`.

**Data:** the SQLite database and uploaded papers live on the container's disk. On Render's free
plan that disk is wiped on every restart, redeploy or sleep. For real use, move to a paid instance
with a persistent disk mounted at `/app/data` and `/app/uploaded_papers` (or point
`UNIPAST_DB_PATH` / `UNIPAST_UPLOAD_DIR` at it).

**Payments:** the buyer gets a prompt on their phone and enters their PIN there; the paper unlocks
only when MTN or Airtel reports success. This needs a merchant (collections) account with each network.
Without keys, nothing can be bought. Sandbox keys are refused in production. For local testing only,
`PAYMENT_SIMULATE=true` approves every request without charging. The integration has not yet been run
against the real MTN or Airtel services.
