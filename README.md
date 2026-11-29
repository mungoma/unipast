# UNIPAST — Uganda University Past Papers

A Streamlit app where students find past examination papers by university → college/faculty →
school/department → year → semester, pay per paper (UGX 200), read them in a protected online
reader (no downloads) and study them with a Gemini assistant.

- `QNBANKS1.py` — the app
- `lib/UNIVERSITIES QNBANK.py` — the university catalog (bump `CATALOG_VERSION` after editing)

## Run locally

```bash
python -m venv venv && venv/bin/pip install -r requirements.txt
cp .env.example .env        # optional: fill in what you need
venv/bin/streamlit run QNBANKS1.py
```

Without email/SMS settings, local runs show verification codes on screen; the default admin is
`admin@mak.com` / `admin457` (local only).

## Deploy (Render, Docker)

The image runs with `UNIPAST_ENV=production`: admin sign-in is disabled until `ADMIN_PASSWORD`
(12+ characters) is set, and verification codes are never shown on screen. Sign-up only checks the
email format by default; set `REQUIRE_EMAIL_VERIFICATION=true` (plus SMTP or Africa's Talking) to
require an emailed 6-digit code before an account works. Set secrets in the Render dashboard, never in git:
`ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
`SMTP_FROM`, `GEMINI_API_KEY`, `PAYMENT_MOMO_NUMBER`.

**Data:** the SQLite database and uploaded papers live on the container's disk. On Render's free
plan that disk is wiped on every restart, redeploy or sleep. For real use, move to a paid instance
with a persistent disk mounted at `/app/data` and `/app/uploaded_papers` (or point
`UNIPAST_DB_PATH` / `UNIPAST_UPLOAD_DIR` at it).

**Known gaps:** Mobile Money payments are recorded, not verified with MTN/Airtel; that needs a
payment-provider integration before charging real money.
