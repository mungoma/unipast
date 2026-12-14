
import subprocess
import sys

# --- AUTOMATIC MODULE INSTALLATION CHECKER ---
try:
    import streamlit as st
except ModuleNotFoundError:
    print("Streamlit package not found. Initiating automatic setup installer...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "streamlit"])
    print("Installation complete! Relaunching web engine...")
    import streamlit as st

import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import uuid
import smtplib
import sqlite3
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta
from email.message import EmailMessage
from html import escape

import pymupdf
from PIL import Image, ImageDraw, ImageFont
from urllib.parse import urlencode

import importlib.util


def load_catalog_source():
    """The university catalog lives in lib/UNIVERSITIES QNBANK.py (its file name has a space, so import it by path)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib", "UNIVERSITIES QNBANK.py")
    spec = importlib.util.spec_from_file_location("universities_qnbank", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CATALOG_SOURCE = load_catalog_source()
CATALOG_VERSION = CATALOG_SOURCE.CATALOG_VERSION
ENTRANCE_COLLEGE = CATALOG_SOURCE.ENTRANCE_COLLEGE
MASTERS_COLLEGE = CATALOG_SOURCE.MASTERS_COLLEGE

st.set_page_config(page_title="UNIPAST Past Papers Portal", page_icon="🎓", layout="wide")

# Makerere colours (the base theme lives in .streamlit/config.toml): a red/green/black band
# across the top, a hero banner and card styling.
st.markdown(
    """
<style>
  /* ── CSS custom properties – overridden per-university by inject_brand_css() ── */
  :root {
    --up-primary:   #C00000;
    --up-secondary: #2a0000;
    --up-accent:    #009900;
    --up-gold:      #FFC200;
    --up-text:      #ffffff;
    --up-dark:      #111111;
  }

  /* ── Streamlit chrome ── */
  [data-testid="stHeader"] {
    border-top: 6px solid;
    border-image: linear-gradient(90deg,
      var(--up-dark)      0 33.3%,
      var(--up-primary)   33.3% 66.6%,
      var(--up-accent)    66.6% 100%) 1;
  }
  [data-testid="stMainBlockContainer"] { padding-top: 2.2rem; max-width: 1200px; }
  [data-testid="stMain"] h1 { color: var(--up-primary); }
  [data-testid="stSidebar"] { border-right: 4px solid var(--up-primary); }

  /* ── Hero banner ── */
  .up-hero {
    background: linear-gradient(120deg, var(--up-dark) 0%, var(--up-secondary) 55%, var(--up-primary) 100%);
    color: var(--up-text);
    border-radius: 16px;
    padding: 26px 30px;
    margin-bottom: 18px;
  }
  .up-hero h1 { color: var(--up-text) !important; margin: 0 0 6px; font-size: 2rem; padding: 0; }
  .up-hero p { margin: 0; opacity: .9; font-size: 1.02rem; }
  .up-hero.compact { padding: 16px 22px; }
  .up-hero.compact h1 { font-size: 1.45rem; }

  /* ── University brand header bar ── */
  .up-brand-bar {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 14px 22px;
    border-radius: 16px;
    margin-bottom: 16px;
    background: linear-gradient(120deg, var(--up-dark) 0%, var(--up-secondary) 60%, var(--up-primary) 100%);
    box-shadow: 0 4px 18px rgba(0,0,0,0.25);
    animation: upFadeIn .4s ease;
  }
  .up-brand-logo {
    font-size: 2.4rem;
    line-height: 1;
    filter: drop-shadow(0 2px 4px rgba(0,0,0,.4));
  }
  .up-brand-title { flex: 1; }
  .up-brand-title .uni-name {
    font-size: 1.25rem;
    font-weight: 700;
    color: var(--up-gold);
    letter-spacing: .02em;
    line-height: 1.2;
  }
  .up-brand-title .portal-name {
    font-size: .82rem;
    color: rgba(255,255,255,.75);
    letter-spacing: .08em;
    text-transform: uppercase;
  }
  .up-brand-badge {
    background: rgba(255,255,255,.12);
    border: 1px solid rgba(255,255,255,.25);
    border-radius: 8px;
    padding: 4px 10px;
    font-size: .78rem;
    font-weight: 700;
    color: var(--up-gold);
    letter-spacing: .06em;
  }

  /* ── Modern cards ── */
  [data-testid="stVerticalBlockBorderWrapper"] > div {
    border-radius: 14px !important;
    transition: transform .18s ease, box-shadow .18s ease;
  }
  [data-testid="stVerticalBlockBorderWrapper"] > div:hover {
    transform: translateY(-3px);
    box-shadow: 0 8px 24px rgba(0,0,0,.18) !important;
  }

  /* ── Typography helpers ── */
  .up-crumbs { color: #555; font-size: .9rem; margin: 2px 0 10px; }
  .up-crumbs b { color: var(--up-primary); }
  .up-step { font-size: 1.9rem; font-weight: 700; color: var(--up-primary); line-height: 1; }
  .up-muted { color: #666; font-size: .88rem; }
  .up-code { font-family: ui-monospace, monospace; font-weight: 700; color: #007A00; }
  .up-user { background: #262626; border-radius: 10px; padding: 10px 12px; margin-bottom: 6px; font-size: .88rem; word-break: break-all; }

  /* ── Fade-in animation ── */
  @keyframes upFadeIn { from { opacity: 0; transform: translateY(-8px); } to { opacity: 1; transform: none; } }

  /* ── Dark mode ── */
  @media (prefers-color-scheme: dark) {
    .up-crumbs { color: #aaa; }
    .up-muted { color: #999; }
    .up-user { background: #1a1a1a; }
    [data-testid="stMain"] h1 { color: var(--up-gold, var(--up-primary)); }
    [data-testid="stSidebar"] { border-right-color: var(--up-primary); }
  }
</style>
""",
    unsafe_allow_html=True,
)

# ── University brand definitions ─────────────────────────────────────────────
UNIVERSITY_BRANDS = {
    "makerere-university": {
        "primary": "#800000", "secondary": "#4a0000", "accent": "#1a7a1a",
        "gold": "#FFC200", "text": "#ffffff", "dark": "#1a0000",
        "logo": "🎓", "display_name": "Makerere University", "acronym": "MAK",
    },
    "makerere-university-business-school": {
        "primary": "#003580", "secondary": "#001f4d", "accent": "#c8a800",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#001030",
        "logo": "🏛️", "display_name": "Makerere University Business School", "acronym": "MUBS",
    },
    "kyambogo-university": {
        "primary": "#0057A8", "secondary": "#003070", "accent": "#FF6600",
        "gold": "#FFB300", "text": "#ffffff", "dark": "#001a40",
        "logo": "🏫", "display_name": "Kyambogo University", "acronym": "KYU",
    },
    "mbarara-university-of-science-and-technology": {
        "primary": "#006633", "secondary": "#003d1f", "accent": "#cc9900",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#001a0d",
        "logo": "🔬", "display_name": "Mbarara University of Science and Technology", "acronym": "MUST",
    },
    "gulu-university": {
        "primary": "#004F9F", "secondary": "#002d5c", "accent": "#FF9900",
        "gold": "#FFB300", "text": "#ffffff", "dark": "#001530",
        "logo": "🌍", "display_name": "Gulu University", "acronym": "GU",
    },
    "busitema-university": {
        "primary": "#006B3C", "secondary": "#003d22", "accent": "#FFC107",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#001a0f",
        "logo": "⚙️", "display_name": "Busitema University", "acronym": "BU",
    },
    "islamic-university-in-uganda": {
        "primary": "#006400", "secondary": "#003800", "accent": "#DAA520",
        "gold": "#DAA520", "text": "#ffffff", "dark": "#001500",
        "logo": "☪️", "display_name": "Islamic University in Uganda", "acronym": "IUIU",
    },
    "kampala-international-university": {
        "primary": "#003399", "secondary": "#001a66", "accent": "#FF6600",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#00103d",
        "logo": "🌐", "display_name": "Kampala International University", "acronym": "KIU",
    },
    "uganda-christian-university": {
        "primary": "#660000", "secondary": "#3d0000", "accent": "#336699",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#1a0000",
        "logo": "✝️", "display_name": "Uganda Christian University", "acronym": "UCU",
    },
    "uganda-martyrs-university": {
        "primary": "#990000", "secondary": "#5c0000", "accent": "#336699",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#1a0000",
        "logo": "⛪", "display_name": "Uganda Martyrs University", "acronym": "UMU",
    },
    "uganda-technology-and-management-university": {
        "primary": "#003366", "secondary": "#001a33", "accent": "#FF6600",
        "gold": "#FFB300", "text": "#ffffff", "dark": "#00101f",
        "logo": "💡", "display_name": "Uganda Technology and Management University", "acronym": "UTAMU",
    },
    "nkumba-university": {
        "primary": "#004080", "secondary": "#002040", "accent": "#CC0000",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#001020",
        "logo": "📚", "display_name": "Nkumba University", "acronym": "NU",
    },
    "victoria-university": {
        "primary": "#003399", "secondary": "#001a66", "accent": "#CC0000",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#00103d",
        "logo": "👑", "display_name": "Victoria University", "acronym": "VU",
    },
    "st-lawrence-university": {
        "primary": "#990033", "secondary": "#5c001f", "accent": "#006633",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#1a0010",
        "logo": "⚜️", "display_name": "St. Lawrence University", "acronym": "SLU",
    },
    "uganda-pentecostal-university": {
        "primary": "#CC0000", "secondary": "#7a0000", "accent": "#003399",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#1a0000",
        "logo": "🕊️", "display_name": "Uganda Pentecostal University", "acronym": "UPU",
    },
    "bishop-stuart-university": {
        "primary": "#004080", "secondary": "#001f40", "accent": "#FF9900",
        "gold": "#FFB300", "text": "#ffffff", "dark": "#001020",
        "logo": "⚓", "display_name": "Bishop Stuart University", "acronym": "BSU",
    },
    "kabale-university": {
        "primary": "#006633", "secondary": "#003d1f", "accent": "#CC3300",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#001a0d",
        "logo": "🏔️", "display_name": "Kabale University", "acronym": "KAB",
    },
    "muteesa-i-royal-university": {
        "primary": "#660066", "secondary": "#3d003d", "accent": "#CC9900",
        "gold": "#DAA520", "text": "#ffffff", "dark": "#1a001a",
        "logo": "👑", "display_name": "Muteesa I Royal University", "acronym": "MRU",
    },
    "kampala-university": {
        "primary": "#003399", "secondary": "#001f66", "accent": "#FF6600",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#00103d",
        "logo": "🏢", "display_name": "Kampala University", "acronym": "KU",
    },
    "bugema-university": {
        "primary": "#006633", "secondary": "#003d1f", "accent": "#0033CC",
        "gold": "#FFD700", "text": "#ffffff", "dark": "#001a0d",
        "logo": "🌿", "display_name": "Bugema University", "acronym": "BUGEMA",
    },
    "lira-university": {
        "primary": "#003399", "secondary": "#001a66", "accent": "#FF9900",
        "gold": "#FFB300", "text": "#ffffff", "dark": "#00103d",
        "logo": "🌾", "display_name": "Lira University", "acronym": "LU",
    },
    "uganda-management-institute": {
        "primary": "#003366", "secondary": "#001a33", "accent": "#996600",
        "gold": "#DAA520", "text": "#ffffff", "dark": "#00101f",
        "logo": "📊", "display_name": "Uganda Management Institute", "acronym": "UMI",
    },
}
_DEFAULT_BRAND = {
    "primary": "#C00000", "secondary": "#2a0000", "accent": "#009900",
    "gold": "#FFC200", "text": "#ffffff", "dark": "#111111",
    "logo": "🎓", "display_name": "UNIPAST", "acronym": "UP",
}

def get_brand(university_slug: str | None) -> dict:
    """Return the brand dict for a university slug, or the UNIPAST default."""
    if university_slug:
        return UNIVERSITY_BRANDS.get(university_slug, _DEFAULT_BRAND)
    return _DEFAULT_BRAND


def inject_brand_css(brand: dict):
    """Push per-university CSS custom-property overrides into the page."""
    st.markdown(
        f"""<style>:root {{
  --up-primary:   {brand['primary']};
  --up-secondary: {brand['secondary']};
  --up-accent:    {brand['accent']};
  --up-gold:      {brand['gold']};
  --up-text:      {brand['text']};
  --up-dark:      {brand['dark']};
}}</style>""",
        unsafe_allow_html=True,
    )


def render_brand_header(uni_slug: str, uni_name: str | None = None, acronym: str | None = None):
    """Render the branded university header bar with logo, name, and 'Past Papers Portal'."""
    brand = get_brand(uni_slug)
    name = uni_name or brand["display_name"]
    acr  = acronym or brand["acronym"]
    inject_brand_css(brand)
    st.markdown(
        f"""<div class="up-brand-bar">
  <div class="up-brand-logo">{brand['logo']}</div>
  <div class="up-brand-title">
    <div class="uni-name">{escape(name)}</div>
    <div class="portal-name">Past Papers Portal</div>
  </div>
  <div class="up-brand-badge">{escape(acr)}</div>
</div>""",
        unsafe_allow_html=True,
    )

def load_env_file(path=".env"):
    """Read KEY=VALUE lines from .env so SMTP / SMS credentials stay out of the code."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as env_file:
        for line in env_file:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file()


DB_PATH = os.environ.get("UNIPAST_DB_PATH", "portal.db")
UPLOAD_DIR = os.environ.get("UNIPAST_UPLOAD_DIR", "uploaded_papers")
if not os.path.exists(UPLOAD_DIR):
    os.makedirs(UPLOAD_DIR)

PRICE_PER_PAPER = 500   # UGX per paper, whatever its length
ENTRANCE_PRICES = {"Mature Age Entry": 10_000, "Law Pre-Entry": 20_000}   # UGX per PDF
# UNIPAST_ENV=production (set in the Dockerfile) turns off everything meant only for local testing:
# verification codes are never shown on screen and the built-in admin password is refused.
PRODUCTION = os.environ.get("UNIPAST_ENV", "").strip().lower() == "production"
# Built-in admin login: admin@muk.com. Only a hash of its password is kept here. An ADMIN_EMAIL /
# ADMIN_PASSWORD environment variable on the server replaces it.
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@muk.com").strip().lower()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
ADMIN_PASSWORD_HASH = "pbkdf2_sha256$200000$61590ddc90fa458964d012d9726c5a5c$3812058d4d8a56ad8d1587ec1ac8d0d179069d060bd5955e65796199fdec3428"
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 15 * 60
# Off by default: new accounts work straight away after an email-format check.
# Set REQUIRE_EMAIL_VERIFICATION=true (with SMTP or SMS configured) to require a 6-digit code first.
REQUIRE_EMAIL_VERIFICATION = os.environ.get("REQUIRE_EMAIL_VERIFICATION", "").strip().lower() in ("1", "true", "yes")
EMAIL_PATTERN = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")
PBKDF2_ITERATIONS = 200_000
CODE_TTL_SECONDS = 600
CODE_MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
READER_PAGE_WIDTH = 1400  # pixels per rendered page: sharp on screen, PDF never sent to the browser
READER_MAX_PAGES = 80
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash"
GEMINI_MAX_PDF_BYTES = 15 * 1024 * 1024  # the API rejects inline requests over 20 MB
GEMINI_SYSTEM_PROMPT = (
    "You are UNIPAST's study assistant for university students in Uganda. The student has opened the attached "
    "past examination paper and is revising with it. Help them read and understand it: summarise the paper, "
    "explain what each question is asking, define terms, outline how to approach an answer and, when asked, work "
    "through model answers step by step. Refer to questions by their numbers in the paper. Use clear, simple "
    "English. If part of the paper is unreadable or you are unsure of an answer, say so instead of guessing."
)




def get_db_connection():
    return sqlite3.connect(DB_PATH)


# ---------------------------------------------------------------------------
# Database setup and catalog seeding
# ---------------------------------------------------------------------------

def slugify(value):
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


def unique_slug(cursor, base_slug):
    candidate = base_slug
    suffix = 1
    while cursor.execute("SELECT 1 FROM universities WHERE slug = ?", (candidate,)).fetchone():
        candidate = f"{base_slug}-{suffix}"
        suffix += 1
    return candidate


def table_exists(cursor, table):
    return cursor.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


def add_column_if_missing(cursor, table, column, definition):
    columns = {row[1] for row in cursor.execute(f"PRAGMA table_info({table})")}
    if column in columns:
        return False
    cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    return True


def _ensure_catalog_schema(cursor):
    """Create catalog tables if they don't already exist. Never drops or truncates."""
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS universities (id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL, acronym TEXT, location TEXT, description TEXT)"
    )
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS colleges (id INTEGER PRIMARY KEY AUTOINCREMENT, university_id INTEGER NOT NULL, name TEXT NOT NULL, FOREIGN KEY(university_id) REFERENCES universities(id))"
    )
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS schools (id INTEGER PRIMARY KEY AUTOINCREMENT, college_id INTEGER NOT NULL, name TEXT NOT NULL, FOREIGN KEY(college_id) REFERENCES colleges(id))"
    )
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS programmes (id INTEGER PRIMARY KEY AUTOINCREMENT, school_id INTEGER NOT NULL, name TEXT NOT NULL, duration_years INTEGER NOT NULL, FOREIGN KEY(school_id) REFERENCES schools(id))"
    )
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS course_units (id INTEGER PRIMARY KEY AUTOINCREMENT, programme_id INTEGER NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL, credits INTEGER, year_of_study INTEGER NOT NULL, semester INTEGER NOT NULL, FOREIGN KEY(programme_id) REFERENCES programmes(id))"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_course_units_programme ON course_units(programme_id)")
    # Composite indexes to speed up the merge SELECT-then-INSERT/UPDATE lookups.
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_colleges_uni_name   ON colleges(university_id, name)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_schools_col_name    ON schools(college_id, name)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_programmes_sch_name ON programmes(school_id, name)")


def _relink_papers(cursor):
    """Re-link papers to course units after a schema rebuild, by (university slug, course code)."""
    paper_links = cursor.execute(
        """SELECT papers.id, universities.slug, course_units.code
           FROM papers
           JOIN course_units  ON course_units.id  = papers.course_unit_id
           JOIN programmes    ON programmes.id     = course_units.programme_id
           JOIN schools       ON schools.id        = programmes.school_id
           JOIN colleges      ON colleges.id       = schools.college_id
           JOIN universities  ON universities.id   = colleges.university_id"""
    ).fetchall() if table_exists(cursor, "programmes") else []

    cursor.execute("UPDATE papers SET course_unit_id = NULL")
    for paper_id, slug, code in paper_links:
        row = cursor.execute(
            """SELECT course_units.id FROM course_units
               JOIN programmes ON programmes.id = course_units.programme_id
               JOIN schools    ON schools.id    = programmes.school_id
               JOIN colleges   ON colleges.id   = schools.college_id
               JOIN universities ON universities.id = colleges.university_id
               WHERE universities.slug = ?
                 AND REPLACE(UPPER(course_units.code),' ','') = REPLACE(UPPER(?), ' ', '')""",
            (slug, code),
        ).fetchone()
        if row:
            cursor.execute("UPDATE papers SET course_unit_id = ? WHERE id = ?", (row[0], paper_id))


def reseed_catalog(cursor):
    """Full DROP + rebuild from source. Only called on empty DB (first run)."""
    for table in ("course_units", "programmes", "schools", "colleges", "universities"):
        cursor.execute(f"DROP TABLE IF EXISTS {table}")
    _ensure_catalog_schema(cursor)
    merge_catalog_from_source(cursor, source=CATALOG_SOURCE.build_catalog())


def merge_catalog_from_source(cursor, source=None):
    """Merge source catalog into the DB without deleting admin-added entries.

    Uses SELECT-then-INSERT/UPDATE so it works on any SQLite version and
    does not require pre-existing unique indexes.

    Returns a dict of counts of newly inserted rows at each level.
    """
    _ensure_catalog_schema(cursor)
    if source is None:
        source = CATALOG_SOURCE.build_catalog()

    new_unis = new_cols = new_schs = new_progs = new_units = 0

    for university in source:
        row = cursor.execute("SELECT id FROM universities WHERE slug=?", (university["slug"],)).fetchone()
        if row:
            cursor.execute(
                "UPDATE universities SET name=?,acronym=?,location=?,description=? WHERE id=?",
                (university["name"], university["acronym"], university["location"],
                 university["description"], row[0]),
            )
            uni_id = row[0]
        else:
            cursor.execute(
                "INSERT INTO universities (slug,name,acronym,location,description) VALUES (?,?,?,?,?)",
                (university["slug"], university["name"], university["acronym"],
                 university["location"], university["description"]),
            )
            uni_id = cursor.lastrowid
            new_unis += 1

        for college in university["colleges"]:
            row = cursor.execute(
                "SELECT id FROM colleges WHERE university_id=? AND name=?", (uni_id, college["name"])
            ).fetchone()
            if row:
                col_id = row[0]
            else:
                cursor.execute("INSERT INTO colleges (university_id,name) VALUES (?,?)",
                               (uni_id, college["name"]))
                col_id = cursor.lastrowid
                new_cols += 1

            for school in college["schools"]:
                row = cursor.execute(
                    "SELECT id FROM schools WHERE college_id=? AND name=?", (col_id, school["name"])
                ).fetchone()
                if row:
                    sch_id = row[0]
                else:
                    cursor.execute("INSERT INTO schools (college_id,name) VALUES (?,?)",
                                   (col_id, school["name"]))
                    sch_id = cursor.lastrowid
                    new_schs += 1

                programmes = list(school.get("programmes", []))
                if school["units"] or not programmes:
                    programmes.insert(0, {"name": school["name"], "units": school["units"]})

                for programme in programmes:
                    units = programme["units"]
                    dur   = max([u["year"] for u in units], default=1)
                    row = cursor.execute(
                        "SELECT id FROM programmes WHERE school_id=? AND name=?",
                        (sch_id, programme["name"]),
                    ).fetchone()
                    if row:
                        cursor.execute(
                            "UPDATE programmes SET duration_years=? WHERE id=?", (dur, row[0])
                        )
                        prog_id = row[0]
                    else:
                        cursor.execute(
                            "INSERT INTO programmes (school_id,name,duration_years) VALUES (?,?,?)",
                            (sch_id, programme["name"], dur),
                        )
                        prog_id = cursor.lastrowid
                        new_progs += 1

                    for u in units:
                        norm = u["code"].replace(" ", "").upper()
                        row = cursor.execute(
                            "SELECT id FROM course_units WHERE programme_id=?"
                            " AND REPLACE(UPPER(code),' ','')=?",
                            (prog_id, norm),
                        ).fetchone()
                        if row:
                            cursor.execute(
                                "UPDATE course_units SET name=?,credits=?,year_of_study=?,semester=? WHERE id=?",
                                (u["title"], u["credits"], u["year"], u["semester"], row[0]),
                            )
                        else:
                            cursor.execute(
                                "INSERT INTO course_units (programme_id,code,name,credits,year_of_study,semester)"
                                " VALUES (?,?,?,?,?,?)",
                                (prog_id, u["code"], u["title"], u["credits"], u["year"], u["semester"]),
                            )
                            new_units += 1

    _relink_papers(cursor)
    return {"universities": new_unis, "colleges": new_cols, "schools": new_schs,
            "programmes": new_progs, "course_units": new_units}


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS users (email TEXT PRIMARY KEY, password TEXT NOT NULL)")
    add_column_if_missing(cursor, "users", "phone", "TEXT")
    add_column_if_missing(cursor, "users", "student_number", "TEXT")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_student_number ON users(student_number) WHERE student_number IS NOT NULL")
    add_column_if_missing(cursor, "users", "university_slug", "TEXT")
    add_column_if_missing(cursor, "users", "college_id", "INTEGER")
    add_column_if_missing(cursor, "users", "full_name", "TEXT")
    add_column_if_missing(cursor, "users", "programme", "TEXT")
    add_column_if_missing(cursor, "users", "year_of_study", "INTEGER")
    add_column_if_missing(cursor, "users", "registered_at", "TEXT")
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS bookmarks (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL, paper_id INTEGER NOT NULL, bookmarked_at TEXT NOT NULL, UNIQUE(email, paper_id))"
    )
    try:
        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_phone ON users(phone) WHERE phone IS NOT NULL")
    except sqlite3.IntegrityError:
        pass  # an older database already has a shared phone number; new sign-ups are still checked in code
    if add_column_if_missing(cursor, "users", "verified", "INTEGER NOT NULL DEFAULT 0"):
        # Accounts created before verification existed stay usable.
        cursor.execute("UPDATE users SET verified = 1")
    for email, stored in cursor.execute("SELECT email, password FROM users").fetchall():
        if not stored.startswith("pbkdf2_sha256$"):
            # Rows from before hashing was added held the plain password: hash them all now.
            cursor.execute("UPDATE users SET password = ? WHERE email = ?", (hash_password(stored), email))
    cursor.execute("CREATE TABLE IF NOT EXISTS login_failures (email TEXT PRIMARY KEY, failures INTEGER NOT NULL, locked_until REAL NOT NULL)")
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS verification_codes (email TEXT PRIMARY KEY, code_hash TEXT NOT NULL, channel TEXT NOT NULL, destination TEXT NOT NULL, expires_at REAL NOT NULL, sent_at REAL NOT NULL, attempts INTEGER NOT NULL DEFAULT 0)"
    )
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS papers (id INTEGER PRIMARY KEY AUTOINCREMENT, course_code TEXT NOT NULL, year TEXT NOT NULL, file_name TEXT NOT NULL)"
    )
    add_column_if_missing(cursor, "papers", "course_unit_id", "INTEGER")
    add_column_if_missing(cursor, "papers", "uploaded_at", "TEXT")
    add_column_if_missing(cursor, "papers", "page_count", "INTEGER")
    add_column_if_missing(cursor, "papers", "file_size_kb", "REAL")
    add_column_if_missing(cursor, "papers", "pdf_title", "TEXT")
    add_column_if_missing(cursor, "papers", "pdf_date", "TEXT")
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS paper_views (id INTEGER PRIMARY KEY AUTOINCREMENT, paper_id INTEGER NOT NULL, email TEXT NOT NULL, university TEXT NOT NULL, college TEXT NOT NULL, viewed_at TEXT NOT NULL)"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_paper_views_college ON paper_views(university, college)")
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS downloads (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL, university TEXT NOT NULL, college TEXT NOT NULL, school TEXT NOT NULL, course_code TEXT NOT NULL, course_name TEXT NOT NULL, amount INTEGER NOT NULL, payment_reference TEXT, phone TEXT, downloaded_at TEXT NOT NULL)"
    )
    add_column_if_missing(cursor, "downloads", "paper_id", "INTEGER")
    # Mobile Money requests sent to a phone. A paper is unlocked only once the network reports success.
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS payment_requests (reference TEXT PRIMARY KEY, email TEXT NOT NULL, paper_id INTEGER NOT NULL,"
        " network TEXT NOT NULL, phone TEXT NOT NULL, amount INTEGER NOT NULL, details TEXT NOT NULL,"
        " status TEXT NOT NULL DEFAULT 'pending', created_at REAL NOT NULL)"
    )
    # Role-based access
    add_column_if_missing(cursor, "users", "role", "TEXT NOT NULL DEFAULT 'student'")
    # Recently viewed (upsert-friendly: one row per student per paper)
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS recently_viewed"
        " (email TEXT NOT NULL, paper_id INTEGER NOT NULL, viewed_at TEXT NOT NULL,"
        "  PRIMARY KEY (email, paper_id))"
    )
    # Notifications (to_email NULL = broadcast to all students)
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS notifications"
        " (id INTEGER PRIMARY KEY AUTOINCREMENT, to_email TEXT,"
        "  title TEXT NOT NULL, body TEXT NOT NULL,"
        "  is_read INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)"
    )
    # Audit / activity log
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS audit_logs"
        " (id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL,"
        "  action TEXT NOT NULL, detail TEXT, created_at TEXT NOT NULL)"
    )
    cursor.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    # Ensure catalog schema exists (non-destructive); then seed only on empty DB (first run).
    _ensure_catalog_schema(cursor)
    uni_count = cursor.execute("SELECT COUNT(*) FROM universities").fetchone()[0]
    if uni_count == 0:
        # First run: load initial data from source file, record the version.
        merge_catalog_from_source(cursor)
        cursor.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('catalog_version', ?)",
            (str(CATALOG_VERSION),),
        )
    # If DB already has data, never auto-wipe it — admin uses "Sync from source" in the Catalog tab.
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Accounts, passwords and registration verification
# ---------------------------------------------------------------------------

class DeliveryNotConfigured(Exception):
    pass


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def password_matches(stored, password):
    if stored.startswith("pbkdf2_sha256$"):
        _, iterations, salt, digest = stored.split("$")
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
        return hmac.compare_digest(candidate, digest)
    # Rows created before hashing was added hold the plain password.
    return hmac.compare_digest(stored, password)


def normalize_phone(raw):
    """Return an E.164 number (+256...) or None. Accepts 07XXXXXXXX for Uganda."""
    digits = re.sub(r"[^\d]", "", raw or "")
    if digits.startswith("0") and len(digits) == 10:
        digits = "256" + digits[1:]
    if re.fullmatch(r"\d{10,15}", digits):
        return "+" + digits
    return None


def mask_destination(destination):
    if "@" in destination:
        local, domain = destination.split("@", 1)
        return f"{local[:2]}***@{domain}"
    return f"{destination[:5]}****{destination[-3:]}"


def email_delivery_configured():
    """Email counts as set up only when the server and, if a login user is given, its password are both present."""
    if not os.environ.get("SMTP_HOST"):
        return False
    return not os.environ.get("SMTP_USER") or bool(os.environ.get("SMTP_PASSWORD"))


def sms_delivery_configured():
    return bool(os.environ.get("AT_USERNAME") and os.environ.get("AT_API_KEY"))


def dev_mode():
    """Locally, with no email or SMS provider set up, codes are shown on screen so the app can be tested. Never in production."""
    return not PRODUCTION and not (email_delivery_configured() or sms_delivery_configured())


def send_email(to_address, subject, body):
    host = os.environ.get("SMTP_HOST")
    if not host:
        raise DeliveryNotConfigured()
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.environ.get("SMTP_FROM") or user
    message["To"] = to_address
    message.set_content(body)
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=20)
    else:
        server = smtplib.SMTP(host, port, timeout=20)
        server.starttls()
    with server:
        if user:
            server.login(user, password)
        server.send_message(message)


def send_sms(phone, body):
    """Send through Africa's Talking. Use AT_USERNAME=sandbox for the free test environment."""
    username = os.environ.get("AT_USERNAME")
    api_key = os.environ.get("AT_API_KEY")
    if not (username and api_key):
        raise DeliveryNotConfigured()
    host = "api.sandbox.africastalking.com" if username == "sandbox" else "api.africastalking.com"
    fields = {"username": username, "to": phone, "message": body}
    if os.environ.get("AT_SENDER_ID"):
        fields["from"] = os.environ["AT_SENDER_ID"]
    request = urllib.request.Request(
        f"https://{host}/version1/messaging",
        data=urlencode(fields).encode(),
        headers={"apiKey": api_key, "Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode())
    data = payload.get("SMSMessageData", {})
    recipients = data.get("Recipients", [])
    if not recipients or recipients[0].get("status") != "Success":
        raise RuntimeError(data.get("Message", "the SMS gateway rejected the message"))


def verification_code_hash(email, code):
    return hashlib.sha256(f"{email}:{code}".encode()).hexdigest()


def issue_verification_code(email, channel, purpose="verify"):
    """Create and send a code (purpose 'verify' or 'reset'). Returns (ok, message, code_to_show_in_dev_mode)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    user = cursor.execute("SELECT phone FROM users WHERE email = ?", (email,)).fetchone()
    if not user:
        conn.close()
        if purpose == "reset":
            return False, "No account was found with that email address.", None
        return False, "Account not found. Please register again.", None
    destination = email if channel == "email" else user[0]
    if not destination:
        conn.close()
        return False, "No phone number is saved for this account. Use email verification instead.", None
    previous = cursor.execute("SELECT sent_at FROM verification_codes WHERE email = ?", (email,)).fetchone()
    wait = RESEND_COOLDOWN_SECONDS - (time.time() - previous[0]) if previous else 0
    if wait > 0:
        conn.close()
        return False, f"Please wait {int(wait) + 1} seconds before requesting another code.", None

    code = f"{secrets.randbelow(10 ** 6):06d}"
    if purpose == "reset":
        subject = "Reset your UNIPAST password"
        body = f"Your UNIPAST password reset code is {code}. It expires in {CODE_TTL_SECONDS // 60} minutes. If you did not ask to reset your password, ignore this message."
    else:
        subject = "Verify your UNIPAST account"
        body = f"Your UNIPAST verification code is {code}. It expires in {CODE_TTL_SECONDS // 60} minutes."
    shown_code = None
    try:
        if channel == "sms":
            send_sms(destination, body)
        else:
            send_email(destination, subject, body)
    except DeliveryNotConfigured:
        if not dev_mode():
            conn.close()
            unavailable, other = ("SMS", "email") if channel == "sms" else ("Email", "SMS")
            return False, f"{unavailable} delivery is not set up on this server. Please verify by {other}.", None
        shown_code = code
    except Exception as exc:
        conn.close()
        return False, f"Could not send the verification code: {exc}", None

    now = time.time()
    cursor.execute(
        "INSERT OR REPLACE INTO verification_codes (email, code_hash, channel, destination, expires_at, sent_at, attempts) VALUES (?, ?, ?, ?, ?, ?, 0)",
        (email, verification_code_hash(email, code), channel, destination, now + CODE_TTL_SECONDS, now),
    )
    conn.commit()
    conn.close()
    kind = "password reset" if purpose == "reset" else "verification"
    return True, f"A {kind} code was sent to {mask_destination(destination)}.", shown_code


def confirm_verification_code(email, code, new_password=None):
    """Check a code. With new_password, also set the account's password (forgot-password flow)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    row = cursor.execute("SELECT code_hash, expires_at, attempts FROM verification_codes WHERE email = ?", (email,)).fetchone()
    if not row:
        conn.close()
        return False, "No active code. Request a new one."
    stored_hash, expires_at, attempts = row
    if time.time() > expires_at:
        conn.close()
        return False, "This code has expired. Request a new one."
    if attempts >= CODE_MAX_ATTEMPTS:
        conn.close()
        return False, "Too many incorrect attempts. Request a new code."
    if not hmac.compare_digest(stored_hash, verification_code_hash(email, code.strip())):
        cursor.execute("UPDATE verification_codes SET attempts = attempts + 1 WHERE email = ?", (email,))
        conn.commit()
        conn.close()
        return False, f"Incorrect code. {CODE_MAX_ATTEMPTS - attempts - 1} attempt(s) left."
    if new_password is not None:
        # Receiving the code proves ownership of the account, so it also counts as verification.
        cursor.execute("UPDATE users SET password = ?, verified = 1 WHERE email = ?", (hash_password(new_password), email))
    else:
        cursor.execute("UPDATE users SET verified = 1 WHERE email = ?", (email,))
    cursor.execute("DELETE FROM verification_codes WHERE email = ?", (email,))
    conn.commit()
    conn.close()
    return True, "Password updated. You can now sign in with your new password." if new_password is not None else "Account verified."


STUDENT_NUMBER_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9/\-]{3,24}$")


def normalize_student_number(raw):
    """Upper-case, no spaces: '21/u/1234' -> '21/U/1234', '2100 700 123' -> '2100700123'. None if not plausible."""
    value = re.sub(r"\s+", "", raw or "").upper()
    return value if STUDENT_NUMBER_PATTERN.fullmatch(value) and any(ch.isdigit() for ch in value) else None


def student_number_taken(student_number, except_email=None):
    conn = get_db_connection()
    row = conn.execute("SELECT email FROM users WHERE student_number = ?", (student_number,)).fetchone()
    conn.close()
    return bool(row) and row[0] != except_email


def phone_taken(phone, except_email=None):
    conn = get_db_connection()
    row = conn.execute("SELECT email FROM users WHERE phone = ?", (phone,)).fetchone()
    conn.close()
    return bool(row) and row[0] != except_email


def email_for_login(identifier):
    """Sign-in accepts an email, a student number or a phone number; return the account's email (or the input if no match)."""
    identifier = (identifier or "").strip()
    if "@" in identifier:
        return identifier.lower()
    conn = get_db_connection()
    row = None
    student_number = normalize_student_number(identifier)
    if student_number:
        row = conn.execute("SELECT email FROM users WHERE student_number = ?", (student_number,)).fetchone()
    phone = normalize_phone(identifier)
    if not row and phone:
        row = conn.execute("SELECT email FROM users WHERE phone = ?", (phone,)).fetchone()
    conn.close()
    return row[0] if row else identifier.lower()


def check_student_details(student_raw, phone_raw, except_email=None, need_student_number=True):
    """Validate the required student number and phone. Returns (error or None, student_number, phone)."""
    student_number = normalize_student_number(student_raw)
    phone = normalize_phone(phone_raw)
    if need_student_number and not student_raw.strip():
        return "Enter your student number.", None, None
    if student_raw.strip() and not student_number:
        return "Enter your student number as printed on your student ID, e.g. 2100712345 or 21/U/12345.", None, None
    if student_number and student_number_taken(student_number, except_email):
        return "This student number is already linked to another account.", None, None
    if not phone_raw.strip():
        return "Enter your phone number.", None, None
    if not phone:
        return "Enter a valid phone number, e.g. 0772123456 or +256772123456.", None, None
    if phone_taken(phone, except_email):
        return "This phone number is already linked to another account.", None, None
    return None, student_number, phone


def set_student_details(email, student_number, phone):
    conn = get_db_connection()
    conn.execute("UPDATE users SET student_number = ?, phone = ? WHERE email = ?", (student_number, phone, email))
    conn.commit()
    conn.close()


def student_details_missing(email):
    conn = get_db_connection()
    row = conn.execute("SELECT student_number, phone FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return bool(row) and not (row[0] and row[1])


def get_student_number(email):
    conn = get_db_connection()
    row = conn.execute("SELECT student_number FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return row[0] if row else None

def get_user_college(email):
    """Return (university_slug, college_id) for this student, or (None, None) if not set."""
    conn = get_db_connection()
    row = conn.execute("SELECT university_slug, college_id FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return (row[0], row[1]) if row else (None, None)


def register_user(email, password, phone, verified=False, student_number=None, university_slug=None, college_id=None):
    """Create an account (unverified unless verified=True). An unverified account can be registered again (e.g. typo in phone)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    row = cursor.execute("SELECT verified FROM users WHERE email = ?", (email,)).fetchone()
    if row and row[0]:
        conn.close()
        return False
    if row:
        cursor.execute(
            "UPDATE users SET password = ?, phone = ?, verified = ?, student_number = ?, university_slug = ?, college_id = ? WHERE email = ?",
            (hash_password(password), phone, int(verified), student_number, university_slug, college_id, email),
        )
    else:
        cursor.execute(
            "INSERT INTO users (email, password, phone, verified, student_number, university_slug, college_id, registered_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
            (email, hash_password(password), phone, int(verified), student_number, university_slug, college_id),
        )
    conn.commit()
    conn.close()
    return True


def login_locked_for(email):
    """Seconds this email must still wait after too many failed sign-ins (0 if none)."""
    conn = get_db_connection()
    row = conn.execute("SELECT locked_until FROM login_failures WHERE email = ?", (email,)).fetchone()
    conn.close()
    return max(0, int(row[0] - time.time())) if row else 0


def record_login_result(email, success):
    conn = get_db_connection()
    if success:
        conn.execute("DELETE FROM login_failures WHERE email = ?", (email,))
    else:
        row = conn.execute("SELECT failures FROM login_failures WHERE email = ?", (email,)).fetchone()
        failures = (row[0] if row else 0) + 1
        locked_until = time.time() + LOGIN_LOCK_SECONDS if failures >= LOGIN_MAX_FAILURES else 0
        conn.execute(
            "INSERT OR REPLACE INTO login_failures (email, failures, locked_until) VALUES (?, ?, ?)",
            (email, 0 if locked_until else failures, locked_until),
        )
    conn.commit()
    conn.close()


def authenticate(email, password):
    """Return 'ok', 'unverified', 'locked' or 'invalid'."""
    admin_ok = hmac.compare_digest(password, ADMIN_PASSWORD) if ADMIN_PASSWORD else password_matches(ADMIN_PASSWORD_HASH, password)
    if email == ADMIN_EMAIL and admin_ok:
        record_login_result(email, True)
        return "ok"
    if login_locked_for(email):
        return "locked"
    conn = get_db_connection()
    cursor = conn.cursor()
    row = cursor.execute("SELECT password, verified FROM users WHERE email = ?", (email,)).fetchone()
    if not row or not password_matches(row[0], password):
        conn.close()
        record_login_result(email, False)
        return "invalid"
    record_login_result(email, True)
    if not row[0].startswith("pbkdf2_sha256$"):
        cursor.execute("UPDATE users SET password = ? WHERE email = ?", (hash_password(password), email))
        conn.commit()
    conn.close()
    return "ok" if row[1] or not REQUIRE_EMAIL_VERIFICATION else "unverified"


def get_user_phone(email):
    conn = get_db_connection()
    row = conn.execute("SELECT phone FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    return row[0] if row else None


# ---------------------------------------------------------------------------
# Catalog queries
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def load_catalog():
    """University -> colleges -> schools -> programmes (courses) -> course units with year and semester."""
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT u.id, u.slug, u.name, u.acronym, u.location, u.description,
               c.id, c.name, s.id, s.name, p.id, p.name, p.duration_years,
               cu.id, cu.code, cu.name, cu.credits, cu.year_of_study, cu.semester
        FROM universities u
        LEFT JOIN colleges c ON c.university_id = u.id
        LEFT JOIN schools s ON s.college_id = c.id
        LEFT JOIN programmes p ON p.school_id = s.id
        LEFT JOIN course_units cu ON cu.programme_id = p.id
        ORDER BY u.name, c.id, s.id, p.id, cu.year_of_study, cu.semester, cu.code
        """
    ).fetchall()
    conn.close()
    universities, colleges, schools, programmes = {}, {}, {}, {}
    for (uni_id, slug, name, acronym, location, description, college_id, college_name, school_id, school_name,
         programme_id, programme_name, duration, unit_id, code, title, credits, year, semester) in rows:
        if uni_id not in universities:
            universities[uni_id] = {
                "id": uni_id, "slug": slug, "name": name, "acronym": acronym or "", "location": location or "",
                "description": description or "", "colleges": [],
            }
        if college_id is None:
            continue
        if college_id not in colleges:
            colleges[college_id] = {"id": college_id, "name": college_name, "schools": []}
            universities[uni_id]["colleges"].append(colleges[college_id])
        if school_id is None:
            continue
        if school_id not in schools:
            schools[school_id] = {"id": school_id, "name": school_name, "programmes": []}
            colleges[college_id]["schools"].append(schools[school_id])
        if programme_id is None:
            continue
        if programme_id not in programmes:
            programmes[programme_id] = {"id": programme_id, "name": programme_name, "duration_years": duration, "course_units": []}
            schools[school_id]["programmes"].append(programmes[programme_id])
        if unit_id is not None:
            programmes[programme_id]["course_units"].append(
                {"id": unit_id, "code": code, "name": title, "credits": credits, "year": year, "semester": semester}
            )
    return list(universities.values())


def get_universities_for_select():
    conn = get_db_connection()
    rows = conn.execute("SELECT id, name FROM universities ORDER BY name").fetchall()
    conn.close()
    return rows


def get_colleges_for_select(university_id):
    conn = get_db_connection()
    rows = conn.execute("SELECT id, name FROM colleges WHERE university_id = ? ORDER BY name", (university_id,)).fetchall()
    conn.close()
    return rows


def get_schools_for_select(college_id):
    conn = get_db_connection()
    rows = conn.execute("SELECT id, name FROM schools WHERE college_id = ? ORDER BY name", (college_id,)).fetchall()
    conn.close()
    return rows


def get_programmes_for_select(school_id):
    conn = get_db_connection()
    rows = conn.execute("SELECT id, name, duration_years FROM programmes WHERE school_id = ? ORDER BY name", (school_id,)).fetchall()
    conn.close()
    return rows


def run_catalog_insert(sql, params):
    conn = get_db_connection()
    conn.execute(sql, params)
    conn.commit()
    conn.close()
    load_catalog.clear()


def add_university(name, acronym, location, description):
    conn = get_db_connection()
    cursor = conn.cursor()
    slug = unique_slug(cursor, slugify(name))
    cursor.execute(
        "INSERT INTO universities (slug, name, acronym, location, description) VALUES (?, ?, ?, ?, ?)",
        (slug, name, acronym, location, description),
    )
    conn.commit()
    conn.close()
    load_catalog.clear()


def add_college(university_id, name):
    run_catalog_insert("INSERT INTO colleges (university_id, name) VALUES (?, ?)", (university_id, name))


def add_school(college_id, name):
    run_catalog_insert("INSERT INTO schools (college_id, name) VALUES (?, ?)", (college_id, name))


def add_programme(school_id, name, duration_years):
    run_catalog_insert("INSERT INTO programmes (school_id, name, duration_years) VALUES (?, ?, ?)", (school_id, name, duration_years))


def add_course_unit(programme_id, code, name, credits, year_of_study, semester):
    run_catalog_insert(
        "INSERT INTO course_units (programme_id, code, name, credits, year_of_study, semester) VALUES (?, ?, ?, ?, ?, ?)",
        (programme_id, code, name, credits, year_of_study, semester),
    )



# ---------------------------------------------------------------------------
# Catalog edit / delete helpers
# ---------------------------------------------------------------------------

def edit_university(uni_id, name, acronym, location, description):
    conn = get_db_connection()
    conn.execute("UPDATE universities SET name=?, acronym=?, location=?, description=? WHERE id=?",
                 (name, acronym, location, description, uni_id))
    conn.commit(); conn.close(); load_catalog.clear()

def delete_university(uni_id):
    """Cascade-delete a university and all its colleges/schools/programmes/units (papers kept)."""
    conn = get_db_connection()
    with conn:
        unit_ids = [r[0] for r in conn.execute(
            "SELECT cu.id FROM course_units cu JOIN programmes p ON p.id=cu.programme_id JOIN schools s ON s.id=p.school_id JOIN colleges c ON c.id=s.college_id WHERE c.university_id=?", (uni_id,)).fetchall()]
        if unit_ids:
            conn.executemany("UPDATE papers SET course_unit_id=NULL WHERE course_unit_id=?", [(i,) for i in unit_ids])
        conn.execute("DELETE FROM course_units WHERE id IN (SELECT cu.id FROM course_units cu JOIN programmes p ON p.id=cu.programme_id JOIN schools s ON s.id=p.school_id JOIN colleges c ON c.id=s.college_id WHERE c.university_id=?)", (uni_id,))
        conn.execute("DELETE FROM programmes WHERE school_id IN (SELECT s.id FROM schools s JOIN colleges c ON c.id=s.college_id WHERE c.university_id=?)", (uni_id,))
        conn.execute("DELETE FROM schools WHERE college_id IN (SELECT id FROM colleges WHERE university_id=?)", (uni_id,))
        conn.execute("DELETE FROM colleges WHERE university_id=?", (uni_id,))
        conn.execute("DELETE FROM universities WHERE id=?", (uni_id,))
    conn.close(); load_catalog.clear()

def edit_college(college_id, name):
    conn = get_db_connection()
    conn.execute("UPDATE colleges SET name=? WHERE id=?", (name, college_id))
    conn.commit(); conn.close(); load_catalog.clear()

def delete_college(college_id):
    conn = get_db_connection()
    with conn:
        unit_ids = [r[0] for r in conn.execute(
            "SELECT cu.id FROM course_units cu JOIN programmes p ON p.id=cu.programme_id JOIN schools s ON s.id=p.school_id WHERE s.college_id=?", (college_id,)).fetchall()]
        if unit_ids:
            conn.executemany("UPDATE papers SET course_unit_id=NULL WHERE course_unit_id=?", [(i,) for i in unit_ids])
        conn.execute("DELETE FROM course_units WHERE id IN (SELECT cu.id FROM course_units cu JOIN programmes p ON p.id=cu.programme_id JOIN schools s ON s.id=p.school_id WHERE s.college_id=?)", (college_id,))
        conn.execute("DELETE FROM programmes WHERE school_id IN (SELECT id FROM schools WHERE college_id=?)", (college_id,))
        conn.execute("DELETE FROM schools WHERE college_id=?", (college_id,))
        conn.execute("DELETE FROM colleges WHERE id=?", (college_id,))
    conn.close(); load_catalog.clear()

def edit_school(school_id, name):
    conn = get_db_connection()
    conn.execute("UPDATE schools SET name=? WHERE id=?", (name, school_id))
    conn.commit(); conn.close(); load_catalog.clear()

def delete_school(school_id):
    conn = get_db_connection()
    with conn:
        unit_ids = [r[0] for r in conn.execute(
            "SELECT cu.id FROM course_units cu JOIN programmes p ON p.id=cu.programme_id WHERE p.school_id=?", (school_id,)).fetchall()]
        if unit_ids:
            conn.executemany("UPDATE papers SET course_unit_id=NULL WHERE course_unit_id=?", [(i,) for i in unit_ids])
        conn.execute("DELETE FROM course_units WHERE id IN (SELECT cu.id FROM course_units cu JOIN programmes p ON p.id=cu.programme_id WHERE p.school_id=?)", (school_id,))
        conn.execute("DELETE FROM programmes WHERE school_id=?", (school_id,))
        conn.execute("DELETE FROM schools WHERE id=?", (school_id,))
    conn.close(); load_catalog.clear()

def edit_programme(programme_id, name, duration_years):
    conn = get_db_connection()
    conn.execute("UPDATE programmes SET name=?, duration_years=? WHERE id=?", (name, duration_years, programme_id))
    conn.commit(); conn.close(); load_catalog.clear()

def delete_programme(programme_id):
    conn = get_db_connection()
    with conn:
        unit_ids = [r[0] for r in conn.execute("SELECT id FROM course_units WHERE programme_id=?", (programme_id,)).fetchall()]
        if unit_ids:
            conn.executemany("UPDATE papers SET course_unit_id=NULL WHERE course_unit_id=?", [(i,) for i in unit_ids])
        conn.execute("DELETE FROM course_units WHERE programme_id=?", (programme_id,))
        conn.execute("DELETE FROM programmes WHERE id=?", (programme_id,))
    conn.close(); load_catalog.clear()

def edit_course_unit(unit_id, code, name, credits, year_of_study, semester):
    conn = get_db_connection()
    conn.execute("UPDATE course_units SET code=?, name=?, credits=?, year_of_study=?, semester=? WHERE id=?",
                 (code, name, credits, year_of_study, semester, unit_id))
    conn.commit(); conn.close(); load_catalog.clear()

def delete_course_unit(unit_id):
    conn = get_db_connection()
    with conn:
        conn.execute("UPDATE papers SET course_unit_id=NULL WHERE course_unit_id=?", (unit_id,))
        conn.execute("DELETE FROM course_units WHERE id=?", (unit_id,))
    conn.close(); load_catalog.clear()

# ---------------------------------------------------------------------------
# Papers and downloads
# ---------------------------------------------------------------------------

def extract_pdf_metadata(pdf_bytes):
    """Extract page count, file size, title and creation date from PDF bytes using pymupdf.
    Returns a dict with keys: pages, size_kb, title, date."""
    result = {"pages": None, "size_kb": round(len(pdf_bytes) / 1024, 1), "title": None, "date": None}
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            result["pages"] = doc.page_count
            meta = doc.metadata or {}
            raw_title = (meta.get("title") or "").strip()
            if raw_title:
                result["title"] = raw_title
            for date_key in ("creationDate", "modDate"):
                raw = (meta.get(date_key) or "").strip()
                if raw:
                    # PDF date format: D:YYYYMMDDHHmmSS or similar
                    import re as _re
                    m = _re.search(r"(\d{4})(\d{2})(\d{2})", raw)
                    if m:
                        result["date"] = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
                        break
    except Exception:
        pass
    return result


def save_paper_metadata(course_code, year, file_name, course_unit_id,
                        page_count=None, file_size_kb=None, pdf_title=None, pdf_date=None):
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO papers (course_code, year, file_name, course_unit_id, uploaded_at, page_count, file_size_kb, pdf_title, pdf_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (course_code, year, file_name, course_unit_id, datetime.now().isoformat(), page_count, file_size_kb, pdf_title, pdf_date),
    )
    conn.commit()
    conn.close()
    audit_log(
        st.session_state.get("current_user", "system"),
        "upload_paper",
        f"{course_code} {year} → {file_name}",
    )


def get_papers_for_unit(unit_id, course_code):
    """Papers linked to this unit, plus older uploads that only recorded a course code."""
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT id, year, file_name FROM papers
        WHERE course_unit_id = ?
           OR (course_unit_id IS NULL AND REPLACE(UPPER(course_code), ' ', '') = ?)
        ORDER BY year DESC
        """,
        (unit_id, course_code.replace(" ", "").upper()),
    ).fetchall()
    conn.close()
    return [
        {"id": paper_id, "year": year, "file_name": file_name}
        for paper_id, year, file_name in rows
        if os.path.exists(os.path.join(UPLOAD_DIR, file_name))
    ]


def get_paper(paper_id):
    conn = get_db_connection()
    row = conn.execute("SELECT id, course_code, year, file_name, page_count FROM papers WHERE id = ?", (paper_id,)).fetchone()
    conn.close()
    if not row:
        return None
    return {"id": row[0], "course_code": row[1], "year": row[2], "file_name": row[3],
            "path": os.path.join(UPLOAD_DIR, row[3]), "page_count": row[4]}


def get_paper_page_count(paper_id):
    """Return the page count for a paper (from DB if stored, else open the PDF)."""
    conn = get_db_connection()
    row = conn.execute("SELECT page_count, file_name FROM papers WHERE id = ?", (paper_id,)).fetchone()
    conn.close()
    if not row:
        return None
    page_count, file_name = row
    if page_count:
        return int(page_count)
    path = os.path.join(UPLOAD_DIR, file_name)
    if not os.path.exists(path):
        return None
    try:
        with pymupdf.open(path) as doc:
            return doc.page_count
    except Exception:
        return None


def has_paid_for_paper(email, paper_id):
    if email == ADMIN_EMAIL:
        return True
    conn = get_db_connection()
    row = conn.execute("SELECT 1 FROM downloads WHERE email = ? AND paper_id = ?", (email, paper_id)).fetchone()
    conn.close()
    return row is not None


def record_download(email, university, college, school, course_code, course_name, amount, payment_reference, phone, paper_id):
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO downloads (email, university, college, school, course_code, course_name, amount, payment_reference, phone, downloaded_at, paper_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (email, university, college, school, course_code, course_name, amount, payment_reference, phone, datetime.now().isoformat(), paper_id),
    )
    conn.commit()
    conn.close()


def get_download_history(email):
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT university, college, school, course_code, course_name, amount, payment_reference, phone, downloaded_at, paper_id FROM downloads WHERE email = ? ORDER BY downloaded_at DESC",
        (email,),
    ).fetchall()
    conn.close()
    return rows


def semester_label(semester):
    return "Recess term" if semester == 3 else f"Semester {semester}"


def format_price(amount):
    return f"UGX {amount:,}"


# ---------------------------------------------------------------------------
# Protected online reader
# ---------------------------------------------------------------------------

VIEWER_TEMPLATE = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  html, body { margin: 0; height: 100%; background: #1f2937; font-family: Arial, sans-serif;
    -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; }
  #bar { height: 48px; box-sizing: border-box; background: #111827; color: #f9fafb; padding: 0 12px;
    font-size: 13px; display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  #bar button { background: #374151; color: #f9fafb; border: none; border-radius: 4px;
    padding: 5px 14px; font-size: 13px; cursor: pointer; }
  #bar button:hover { background: #4b5563; }
  #bar button:disabled { opacity: 0.35; cursor: default; }
  #bar .pager { display: flex; align-items: center; gap: 6px; }
  #bar .pager span { min-width: 90px; text-align: center; font-size: 13px; }
  #page-area { height: calc(100% - 48px); overflow-y: auto; padding: 12px; box-sizing: border-box; }
  #page-area canvas { display: block; margin: 0 auto; max-width: 100%; background: #fff;
    box-shadow: 0 2px 8px rgba(0,0,0,.4); pointer-events: none; }
  #shield { position: fixed; inset: 48px 0 0 0; display: none; align-items: center; justify-content: center;
    background: #111827; color: #f9fafb; text-align: center; padding: 24px; font-size: 15px; line-height: 1.6; }
  body.concealed #shield { display: flex; }
  body.concealed #page-area { visibility: hidden; }
  @media print { body { display: none !important; } }
</style></head>
<body class="concealed">
<div id="bar">
  <span>Protected reader &mdash; UNIPAST</span>
  <div class="pager">
    <button id="btnPrev" disabled>&#8592; Prev</button>
    <span id="pageLabel">Loading&hellip;</span>
    <button id="btnNext" disabled>Next &#8594;</button>
  </div>
  <span id="status"></span>
</div>
<div id="page-area"><canvas id="canvas"></canvas></div>
<div id="shield"><div><strong>Paper hidden</strong><br>Keep your mouse over this reader to continue reading.<br>
  <small>Screenshots and screen recording are not allowed.</small></div></div>
<script>
(function () {
  const PAGES = __PAGES__;
  const canvas  = document.getElementById('canvas');
  const ctx     = canvas.getContext('2d');
  const pageLabel = document.getElementById('pageLabel');
  const status  = document.getElementById('status');
  const btnPrev = document.getElementById('btnPrev');
  const btnNext = document.getElementById('btnNext');
  const pageArea = document.getElementById('page-area');
  let topDoc = document;
  try { topDoc = window.parent.document; } catch (e) {}
  let hovering = false, lockedUntil = 0, currentPage = 0;

  const conceal = () => document.body.classList.add('concealed');
  const reveal  = () => {
    const ok = hovering && Date.now() >= lockedUntil && topDoc.hasFocus() && !topDoc.hidden;
    document.body.classList.toggle('concealed', !ok);
  };
  const lock = (ms) => { lockedUntil = Date.now() + ms; conceal(); setTimeout(reveal, ms + 50); };
  const scrubClip = () => { try { navigator.clipboard.writeText('Screenshots of UNIPAST papers are not allowed.'); } catch(e){} };
  const onKey = (e) => {
    const k = (e.key || '').toLowerCase(), combo = e.ctrlKey || e.metaKey;
    if (k === 'printscreen' || e.keyCode === 44) { e.preventDefault(); scrubClip(); lock(3000); }
    else if (k === 'meta' || k === 'os' || (e.metaKey && e.shiftKey)) { lock(2000); }
    else if (combo && ['p','s','c','u'].includes(k)) { e.preventDefault(); lock(1000); }
    else if (k === 'arrowleft' || k === 'arrowup')   { showPage(currentPage - 1); }
    else if (k === 'arrowright'|| k === 'arrowdown')  { showPage(currentPage + 1); }
  };
  document.documentElement.addEventListener('mouseenter', () => { hovering = true; reveal(); });
  document.documentElement.addEventListener('mouseleave', () => { hovering = false; conceal(); });
  document.addEventListener('touchstart', () => { hovering = true; reveal(); }, { passive: true });
  [window, window.parent].forEach((t) => {
    try {
      t.addEventListener('blur', conceal);
      t.addEventListener('focus', reveal);
      t.addEventListener('beforeprint', conceal);
      t.addEventListener('keydown', onKey, true);
      t.addEventListener('keyup', onKey, true);
    } catch(e) {}
  });
  [document, topDoc].forEach((d) => d.addEventListener('visibilitychange', () => d.hidden ? conceal() : reveal()));
  ['contextmenu','copy','cut','dragstart','selectstart'].forEach((n) => document.addEventListener(n, (e) => e.preventDefault()));

  if (!PAGES.length) { pageLabel.textContent = 'No pages to show.'; return; }

  // Pre-load all images into Image objects so navigation is instant.
  const images = PAGES.map((data) => {
    const img = new Image();
    img.src = 'data:image/jpeg;base64,' + data;
    return img;
  });

  function showPage(n) {
    n = Math.max(0, Math.min(PAGES.length - 1, n));
    currentPage = n;
    pageArea.scrollTop = 0;
    const img = images[n];
    const cssWidth = Math.min(pageArea.clientWidth - 24, 1000);
    canvas.style.width = cssWidth + 'px';
    const draw = () => {
      canvas.width  = img.naturalWidth;
      canvas.height = img.naturalHeight;
      ctx.drawImage(img, 0, 0);
    };
    if (img.complete && img.naturalWidth) { draw(); }
    else { img.onload = draw; }
    pageLabel.textContent = 'Page ' + (n + 1) + ' of ' + PAGES.length;
    btnPrev.disabled = (n === 0);
    btnNext.disabled = (n === PAGES.length - 1);
    status.textContent = '';
  }

  btnPrev.addEventListener('click', () => showPage(currentPage - 1));
  btnNext.addEventListener('click', () => showPage(currentPage + 1));
  showPage(0);
  // Preload remaining pages in background after a short delay.
  setTimeout(() => { images.forEach((img) => { if (!img.complete) img.src = img.src; }); }, 500);
})();
</script>
</body></html>
"""


def stamp_watermark(image, text):
    """Tile semi-transparent diagonal text over a page image."""
    size = max(18, image.width // 45)
    font = ImageFont.load_default(size=size)
    diagonal = int((image.width ** 2 + image.height ** 2) ** 0.5)
    layer = Image.new("RGBA", (diagonal, diagonal), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    step_x = int(draw.textlength(text, font=font)) + size * 4
    step_y = size * 6
    for row, y in enumerate(range(0, diagonal, step_y)):
        offset = (step_x // 2) if row % 2 else 0
        for x in range(-step_x + offset, diagonal, step_x):
            draw.text((x, y), text, font=font, fill=(200, 30, 30, 55))
    layer = layer.rotate(30, resample=Image.Resampling.BICUBIC)
    left, top = (diagonal - image.width) // 2, (diagonal - image.height) // 2
    layer = layer.crop((left, top, left + image.width, top + image.height))
    stamped = image.convert("RGBA")
    stamped.alpha_composite(layer)
    return stamped.convert("RGB")


@st.cache_data(show_spinner=False, max_entries=48)
def render_paper_pages(path, modified_at, watermark):
    """Render each PDF page to a watermarked JPEG (base64). Cached per paper, file version and watermark."""
    pages = []
    with pymupdf.open(path) as document:
        for number, page in enumerate(document):
            if number >= READER_MAX_PAGES:
                break
            zoom = READER_PAGE_WIDTH / page.rect.width
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            buffer = io.BytesIO()
            stamp_watermark(image, watermark).save(buffer, "JPEG", quality=80)
            pages.append(base64.b64encode(buffer.getvalue()).decode("ascii"))
    return pages


def render_protected_reader(paper):
    # The date (not the minute) keeps the cache useful while still tying every copy to the student and day.
    watermark = f"{st.session_state.current_user} · UNIPAST · {datetime.now():%Y-%m-%d}"
    try:
        with st.spinner("Preparing the paper…"):
            pages = render_paper_pages(paper["path"], os.path.getmtime(paper["path"]), watermark)
    except Exception as exc:
        st.error(f"Could not open this paper: {exc}")
        return
    html = VIEWER_TEMPLATE.replace("__PAGES__", json.dumps(pages))
    st.iframe(html, height=820)


def render_open_paper():
    """Full-page reader for the paper in st.session_state.open_paper_id, with a way back to where the student was."""
    paper_id = st.session_state.get("open_paper_id")
    paper = get_paper(paper_id)
    if not paper or not os.path.exists(paper["path"]):
        st.session_state.open_paper_id = None
        st.session_state.flash_error = "This paper file is no longer available. Please contact the administrator."
        st.rerun()
    if not has_paid_for_paper(st.session_state.current_user, paper_id):
        st.session_state.open_paper_id = None
        st.session_state.flash_error = "Please pay for this paper before opening it."
        st.rerun()
    # Papers are read only inside the app: there is deliberately no download button.
    cols = st.columns([1.3, 5.6], vertical_alignment="center")
    cols[0].button("← Back", key="close_paper", on_click=close_paper, width="stretch")
    with cols[1]:
        st.markdown(f"#### 📄 {paper['course_code']} · {paper['year']} paper")
    st.caption(
        "Papers can only be read here in UNIPAST; they cannot be downloaded, printed or copied. "
        "The reader hides the paper when you move away from it or try to take a screenshot. Keep your mouse over the page to read."
    )
    mode = st.segmented_control(
        "View", ["📖 Read paper", "🤖 Study with Gemini"], default="📖 Read paper", key="reader_mode",
        label_visibility="collapsed", required=True,
    )
    if mode == "🤖 Study with Gemini":
        with open(paper["path"], "rb") as paper_file:
            render_gemini_assistant(paper, paper_file.read())
    else:
        render_protected_reader(paper)


def record_paper_view(paper_id, university, college):
    """Log one student opening a paper (feeds 'Most accessed by college'). Admin reads are not counted."""
    if is_admin() or not (university and college):
        return
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO paper_views (paper_id, email, university, college, viewed_at) VALUES (?, ?, ?, ?, ?)",
        (paper_id, st.session_state.current_user, university, college, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


def open_paper(paper_id, university="", college=""):
    record_paper_view(paper_id, university, college)
    track_view(st.session_state.current_user, paper_id)
    st.session_state.open_paper_id = paper_id


def close_paper():
    st.session_state.open_paper_id = None


# ---------------------------------------------------------------------------
# Gemini study assistant
# ---------------------------------------------------------------------------

def gemini_configured():
    return bool(os.environ.get("GEMINI_API_KEY"))


def ask_gemini(pdf_bytes, history):
    """Send the paper and the chat so far (list of {"role": "user"|"model", "text": ...}) to Gemini; return its reply."""
    contents = []
    for index, message in enumerate(history):
        parts = [{"text": message["text"]}]
        if index == 0:
            parts.insert(0, {"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(pdf_bytes).decode()}})
        contents.append({"role": message["role"], "parts": parts})
    payload = {"system_instruction": {"parts": [{"text": GEMINI_SYSTEM_PROMPT}]}, "contents": contents}
    model = os.environ.get("GEMINI_MODEL") or GEMINI_DEFAULT_MODEL
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        try:
            detail = json.loads(detail)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            pass
        raise RuntimeError(f"Gemini returned an error ({exc.code}): {detail}") from exc
    candidates = result.get("candidates") or []
    text = "".join(part.get("text", "") for part in (candidates[0].get("content", {}).get("parts", []) if candidates else []))
    if not text.strip():
        reason = (candidates[0].get("finishReason") if candidates else None) or result.get("promptFeedback", {}).get("blockReason")
        raise RuntimeError(f"Gemini did not return an answer ({reason or 'empty response'}). Try rephrasing your question.")
    return text


def render_gemini_assistant(paper, pdf_bytes):
    st.markdown("### 🤖 Study with Gemini")
    if not gemini_configured():
        st.info("The Gemini study assistant is not set up on this server yet. Add GEMINI_API_KEY to the .env file to turn it on.")
        return
    if len(pdf_bytes) > GEMINI_MAX_PDF_BYTES:
        st.info("This paper is too large for the Gemini study assistant.")
        return
    history_key = f"gemini_chat_{paper['id']}"
    history = st.session_state.setdefault(history_key, [])
    st.caption("Ask Gemini to summarise the paper, explain a question or walk you through an answer. AI answers can be wrong, so check them against your notes.")

    for message in history:
        with st.chat_message("user" if message["role"] == "user" else "assistant"):
            st.markdown(message["text"])

    question = None
    if not history:
        suggestions = ["Summarise this paper", "Which topics does this paper cover?", "Explain question 1"]
        cols = st.columns(len(suggestions))
        for col, suggestion in zip(cols, suggestions):
            if col.button(suggestion, key=f"gemini_suggest_{paper['id']}_{suggestion}"):
                question = suggestion
    with st.form(f"gemini_form_{paper['id']}", clear_on_submit=True):
        typed = st.text_area("Your question", placeholder="e.g. How do I answer question 2(b)?", height=80)
        submit_cols = st.columns([1, 1, 4])
        if submit_cols[0].form_submit_button("Ask Gemini") and typed.strip():
            question = typed.strip()
        if history and submit_cols[1].form_submit_button("New chat"):
            st.session_state[history_key] = []
            st.rerun()

    if question:
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Gemini is reading the paper..."):
                try:
                    answer = ask_gemini(pdf_bytes, history + [{"role": "user", "text": question}])
                except Exception as exc:
                    st.error(f"Could not reach Gemini: {exc}")
                    return
        history.extend([{"role": "user", "text": question}, {"role": "model", "text": answer}])
        st.rerun()


# ---------------------------------------------------------------------------
# Shared UI helpers
# ---------------------------------------------------------------------------

NAV_HOME, NAV_BROWSE, NAV_MINE, NAV_DASHBOARD, NAV_ADMIN = "🏠 Home", "🏛️ Universities", "📚 My Papers", "👤 My Profile", "🛠️ Admin"
ADMIN_EXAM_PAGES = {"🧑‍💼 Mature Entry": "mature", "⚖️ Law Pre-Entry": "law"}
# Streamlit forgets a widget's value when the widget is not drawn (e.g. while the reader is open);
# these keys are re-assigned on every run so the student comes back to the same course and year.
PERSISTED_WIDGET_PREFIXES = ("college_", "school_", "programme_", "year_", "paper_choice_")
PERSISTED_WIDGETS = ("search_query", "only_with_papers")
SEARCH_UNIT_LIMIT = 40
SEARCH_COURSE_LIMIT = 15


def keep_widget_state():
    for key in list(st.session_state.keys()):
        if key in PERSISTED_WIDGETS or str(key).startswith(PERSISTED_WIDGET_PREFIXES):
            st.session_state[key] = st.session_state[key]


def hero(title, subtitle, compact=False):
    st.markdown(
        f'<div class="up-hero{" compact" if compact else ""}"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>',
        unsafe_allow_html=True,
    )


def is_admin():
    return st.session_state.current_user == ADMIN_EMAIL


def go_to(nav):
    st.session_state.nav = nav
    st.session_state.open_paper_id = None
    st.session_state.pending_payment = None


def select_university(slug):
    st.session_state.selected_university = slug
    st.session_state.search_query = ""
    go_to(NAV_BROWSE)


def back_to_university_list():
    st.session_state.selected_university = None


def jump_to_course(uni, college, school, programme, year=None):
    """Open a university page with the college, school, course (and year) already chosen."""
    st.session_state[f"college_{uni['id']}"] = college["id"]
    st.session_state[f"school_{college['id']}"] = school["id"]
    st.session_state[f"programme_{school['id']}"] = programme["id"]
    if year is not None:
        st.session_state[f"year_{programme['id']}"] = year
    select_university(uni["slug"])


def available_papers():
    """Every uploaded paper whose file is still on disk, newest exam year first."""
    conn = get_db_connection()
    rows = conn.execute("SELECT id, course_code, year, file_name, course_unit_id FROM papers ORDER BY year DESC, id DESC").fetchall()
    conn.close()
    return [
        {"id": paper_id, "code": code.replace(" ", "").upper(), "year": year, "file_name": file_name, "unit_id": unit_id}
        for paper_id, code, year, file_name, unit_id in rows
        if os.path.exists(os.path.join(UPLOAD_DIR, file_name))
    ]


def papers_for(unit, papers):
    """Papers linked to this unit, plus older uploads that only recorded a course code."""
    code = unit["code"].replace(" ", "").upper()
    return [p for p in papers if p["unit_id"] == unit["id"] or (p["unit_id"] is None and p["code"] == code)]


def purchased_paper_ids(email):
    conn = get_db_connection()
    rows = conn.execute("SELECT DISTINCT paper_id FROM downloads WHERE email = ? AND paper_id IS NOT NULL", (email,)).fetchall()
    conn.close()
    return {row[0] for row in rows}


def all_programmes(uni):
    return [(c, s, p) for c in uni["colleges"] for s in c["schools"] for p in s["programmes"]]


# ---------------------------------------------------------------------------
# Payment dialog
# ---------------------------------------------------------------------------

def price_for(college, school):
    """UGX for one PDF: entrance exams have their own prices."""
    if college == ENTRANCE_COLLEGE:
        return ENTRANCE_PRICES.get(school, PRICE_PER_PAPER)
    return PRICE_PER_PAPER


# ---- Mobile Money: the network sends a prompt to the phone and the owner types the PIN there.
# The PIN never passes through this app.

NETWORKS = {"mtn": "MTN MoMo", "airtel": "Airtel Money"}
MTN_SANDBOX_URL = "https://sandbox.momodeveloper.mtn.com"
AIRTEL_SANDBOX_URL = "https://openapiuat.airtel.africa"


def payments_simulated():
    """PAYMENT_SIMULATE=true approves every request without charging, for local testing. Never in production."""
    return not PRODUCTION and os.environ.get("PAYMENT_SIMULATE", "").strip().lower() == "true"


def network_configured(network):
    if payments_simulated():
        return True
    if network == "mtn":
        keys = ("MTN_MOMO_SUBSCRIPTION_KEY", "MTN_MOMO_API_USER", "MTN_MOMO_API_KEY")
        test_mode = os.environ.get("MTN_MOMO_ENVIRONMENT", "sandbox") == "sandbox"
    else:
        keys = ("AIRTEL_CLIENT_ID", "AIRTEL_CLIENT_SECRET")
        test_mode = os.environ.get("AIRTEL_BASE_URL", AIRTEL_SANDBOX_URL) == AIRTEL_SANDBOX_URL
    # A sandbox "payment" moves no money, so it must never unlock papers on the live site.
    return all(os.environ.get(key) for key in keys) and not (PRODUCTION and test_mode)


def network_for_phone(phone):
    """Best guess from a +256 number; the payer can change it."""
    return "airtel" if (phone or "")[4:6] in ("70", "74", "75", "20") else "mtn"


def _call_api(url, headers, body=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers = {**headers, "Content-Type": "application/json"}
    request = urllib.request.Request(url, data=data, headers=headers, method=method or ("GET" if data is None else "POST"))
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode()
    return json.loads(text) if text else {}


def _mtn(path, body=None, reference=None):
    base = os.environ.get("MTN_MOMO_BASE_URL", MTN_SANDBOX_URL).rstrip("/")
    key = os.environ["MTN_MOMO_SUBSCRIPTION_KEY"]
    login = base64.b64encode(f"{os.environ['MTN_MOMO_API_USER']}:{os.environ['MTN_MOMO_API_KEY']}".encode()).decode()
    token = _call_api(f"{base}/collection/token/", {"Authorization": f"Basic {login}", "Ocp-Apim-Subscription-Key": key},
                      method="POST")["access_token"]
    headers = {
        "Authorization": f"Bearer {token}", "Ocp-Apim-Subscription-Key": key,
        "X-Target-Environment": os.environ.get("MTN_MOMO_ENVIRONMENT", "sandbox"),
    }
    if reference:
        headers["X-Reference-Id"] = reference
    return _call_api(base + path, headers, body)


def _airtel(path, body=None):
    base = os.environ.get("AIRTEL_BASE_URL", AIRTEL_SANDBOX_URL).rstrip("/")
    token = _call_api(f"{base}/auth/oauth2/token", {}, {
        "client_id": os.environ["AIRTEL_CLIENT_ID"], "client_secret": os.environ["AIRTEL_CLIENT_SECRET"],
        "grant_type": "client_credentials",
    })["access_token"]
    return _call_api(base + path, {"Authorization": f"Bearer {token}", "X-Country": "UG", "X-Currency": "UGX", "Accept": "*/*"}, body)


def send_payment_prompt(network, reference, phone, amount):
    """Ask the network to prompt this +256 phone for its PIN."""
    if payments_simulated():
        return
    if network == "mtn":
        sandbox = os.environ.get("MTN_MOMO_ENVIRONMENT", "sandbox") == "sandbox"
        _mtn("/collection/v1_0/requesttopay", {
            "amount": str(amount), "currency": "EUR" if sandbox else "UGX",   # MTN's sandbox only accepts EUR
            "externalId": reference, "payer": {"partyIdType": "MSISDN", "partyId": phone.lstrip("+")},
            "payerMessage": "UNIPAST past paper", "payeeNote": "UNIPAST past paper",
        }, reference=reference)
    else:
        reply = _airtel("/merchant/v1/payments/", {
            "reference": "UNIPAST past paper",
            "subscriber": {"country": "UG", "currency": "UGX", "msisdn": phone[4:]},
            "transaction": {"amount": amount, "country": "UG", "currency": "UGX", "id": reference},
        })
        if not reply.get("status", {}).get("success"):
            raise ValueError("Airtel rejected the payment request")


def fetch_payment_status(network, reference):
    """'successful', 'failed' or 'pending', as the network reports it."""
    if payments_simulated():
        return "successful"
    if network == "mtn":
        status = _mtn(f"/collection/v1_0/requesttopay/{reference}").get("status")
        return {"SUCCESSFUL": "successful", "FAILED": "failed"}.get(status, "pending")
    reply = _airtel(f"/standard/v1/payments/{reference}")
    status = ((reply.get("data") or {}).get("transaction") or {}).get("status")
    return {"TS": "successful", "TF": "failed"}.get(status, "pending")


def create_payment_request(email, pending, network, phone, amount):
    """Save the request, then prompt the phone. Returns (reference, error message or None)."""
    reference = str(uuid.uuid4())
    db_write([(
        "INSERT INTO payment_requests (reference, email, paper_id, network, phone, amount, details, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, email, pending["paper_id"], network, phone, amount, json.dumps(pending), time.time()),
    )])
    try:
        send_payment_prompt(network, reference, phone, amount)
    except (urllib.error.HTTPError, ValueError, KeyError):
        db_write([("UPDATE payment_requests SET status = 'failed' WHERE reference = ?", (reference,))])
        return None, f"{NETWORKS[network]} did not accept the request. Check the number and try again."
    except OSError:
        pass   # no reply: the prompt may still have gone out, so keep the request open and check it
    return reference, None


def settle_payment(reference):
    """Check one request with the network and unlock the paper if it was paid. Returns its status."""
    conn = get_db_connection()
    row = conn.execute("SELECT email, paper_id, network, phone, amount, details, status FROM payment_requests WHERE reference = ?",
                       (reference,)).fetchone()
    conn.close()
    if not row:
        return "failed"
    email, paper_id, network, phone, amount, details, status = row
    if status != "pending":
        return status
    try:
        status = fetch_payment_status(network, reference)
    except (OSError, ValueError, KeyError):
        return "pending"
    if status == "pending":
        return status
    conn = get_db_connection()
    changed = conn.execute("UPDATE payment_requests SET status = ? WHERE reference = ? AND status = 'pending'",
                           (status, reference)).rowcount
    if changed and status == "successful":   # once only, in the same transaction as the status change
        item = json.loads(details)
        conn.execute(
            "INSERT INTO downloads (email, university, college, school, course_code, course_name, amount, payment_reference, phone, downloaded_at, paper_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (email, item["university"], item["college"], item["school"], item["course_code"], item["course_name"],
             amount, reference, phone, datetime.now().isoformat(), paper_id),
        )
    conn.commit()
    conn.close()
    return status


def open_payment_request(email, paper_id):
    """A request for this paper sent in the last 10 minutes and not yet answered, so nobody is prompted twice."""
    conn = get_db_connection()
    row = conn.execute(
        "SELECT reference FROM payment_requests WHERE email = ? AND paper_id = ? AND status = 'pending' AND created_at > ?"
        " ORDER BY created_at DESC", (email, paper_id, time.time() - 600),
    ).fetchone()
    conn.close()
    return row[0] if row else None


def settle_open_payments(email):
    """Catch payments approved after the payer closed the dialog or lost the page."""
    conn = get_db_connection()
    rows = conn.execute("SELECT reference FROM payment_requests WHERE email = ? AND status = 'pending' AND created_at > ?",
                        (email, time.time() - 86400)).fetchall()
    conn.close()
    for (reference,) in rows:
        settle_payment(reference)


def start_payment(pending):
    st.session_state.pending_payment = pending


def cancel_payment():
    st.session_state.pending_payment = None


def wait_for_payment(reference, pending, seconds=60):
    with st.spinner("Check your phone and enter your Mobile Money PIN…"):
        deadline = time.time() + seconds
        status = settle_payment(reference)
        while status == "pending" and time.time() < deadline:
            time.sleep(3)
            status = settle_payment(reference)
    if status == "successful":
        st.session_state.pending_payment = None
        record_paper_view(pending["paper_id"], pending["university"], pending["college"])
        st.session_state.open_paper_id = pending["paper_id"]
        st.session_state.flash = "Payment received. Your paper is open, and stays in My Papers."
        st.rerun()
    elif status == "failed":
        st.error("The payment was not completed (declined, wrong PIN, timed out or not enough money). You can try again.")
    else:
        st.info("Still waiting for your approval. After entering your PIN, press the button below again.")


@st.dialog("Unlock this paper", width="medium", on_dismiss=cancel_payment)
def payment_dialog(pending):
    st.markdown(f"**{pending['course_code']} — {pending['course_name']}**")
    st.caption(f"{pending['paper_year']} paper · {pending['university']}")
    total = price_for(pending["college"], pending["school"])
    st.markdown(f"## {format_price(total)}")
    st.caption("One-time payment for this PDF")
    available = [network for network in NETWORKS if network_configured(network)]
    if not available:
        st.warning("Mobile Money payments are not set up yet. Please check back later.")
        return
    if payments_simulated():
        st.caption("🧪 Test mode: no prompt is sent and no money is taken.")
    email = st.session_state.current_user
    reference = open_payment_request(email, pending["paper_id"])
    if reference:
        st.markdown("A payment request is waiting on your phone. Enter your PIN there.")
        if st.button("I have entered my PIN", type="primary", width="stretch"):
            wait_for_payment(reference, pending, seconds=15)
        return

    st.markdown("Enter your number. A message will appear on your phone: type your **Mobile Money PIN there** to pay. "
                "Never type your PIN into this website.")
    saved_phone = get_user_phone(email) or ""
    with st.form("payment_form", border=False):
        phone = st.text_input("Mobile Money number", value=local_phone(saved_phone), placeholder="07XXXXXXXX")
        guess = network_for_phone(saved_phone)
        network = st.radio("Network", available, index=available.index(guess) if guess in available else 0,
                           format_func=NETWORKS.get, horizontal=True)
        submitted = st.form_submit_button(f"Send payment request for {format_price(total)}", type="primary", width="stretch")
    if submitted:
        normalized = normalize_phone(phone)
        if not normalized or not normalized.startswith("+256"):
            st.error("Enter a Ugandan phone number, e.g. 0772123456.")
        elif not get_paper(pending["paper_id"]):
            st.error("This paper is no longer available. Please contact the administrator.")
        else:
            reference, problem = create_payment_request(email, pending, network, normalized, total)
            if problem:
                st.error(problem)
            else:
                wait_for_payment(reference, pending)


# ---------------------------------------------------------------------------
# Student pages
# ---------------------------------------------------------------------------

def render_university_grid(universities, key_prefix):
    for start in range(0, len(universities), 3):
        cols = st.columns(3)
        for col, uni in zip(cols, universities[start:start + 3]):
            programmes = all_programmes(uni)
            with col.container(border=True, height="stretch"):
                st.markdown(f"**{uni['name']}**")
                st.badge(uni["acronym"] or "—", color="red")
                st.caption(f"📍 {uni['location']}")
                description = uni["description"]
                st.write(description if len(description) <= 120 else description[:117].rsplit(" ", 1)[0] + "…")
                schools = sum(len(c["schools"]) for c in uni["colleges"])
                units = sum(len(p["course_units"]) for _, _, p in programmes)
                st.caption(f"{len(uni['colleges'])} colleges/faculties · {schools} schools · {units} course units")
                st.button(
                    "Open →", key=f"{key_prefix}_{uni['slug']}", on_click=select_university, args=(uni["slug"],),
                    width="stretch",
                )


def render_course_unit_row(uni, college, school, programme, unit, papers, purchased, show_context=False,
                           key_prefix="", only_paper_id=None, note=None):
    unit_papers = papers_for(unit, papers)
    if only_paper_id is not None:
        unit_papers = [paper for paper in unit_papers if paper["id"] == only_paper_id]
    with st.container(border=True):
        cols = st.columns([5, 2.3, 2], vertical_alignment="center")
        with cols[0]:
            st.markdown(
                f'<span class="up-code">{escape(unit["code"])}</span>&nbsp; <b>{escape(unit["name"])}</b><br>'
                + ('<span class="up-muted">Entrance examination</span>' if college["name"] == ENTRANCE_COLLEGE else
                   f'<span class="up-muted">{unit["credits"]} credit units · Year {unit["year"]}, {semester_label(unit["semester"])}</span>'),
                unsafe_allow_html=True,
            )
            if show_context:
                st.button(
                    f"{uni['acronym']} · {programme['name']} →", key=f"ctx_{key_prefix}{unit['id']}", type="tertiary",
                    help="Open this course at this year of study", on_click=jump_to_course,
                    args=(uni, college, school, programme, unit["year"]),
                )
            if note:
                st.caption(note)
        if not unit_papers:
            cols[1].caption("No papers yet")
            return
        years_by_id = {paper["id"]: paper["year"] for paper in unit_papers}
        with cols[1]:
            if len(unit_papers) == 1:
                paper_id = unit_papers[0]["id"]
                st.markdown(f"📄 {unit_papers[0]['year']} paper")
            else:
                paper_id = st.selectbox(
                    "Exam year", list(years_by_id), format_func=lambda pid: f"📄 {years_by_id[pid]} paper",
                    key=f"paper_choice_{key_prefix}{unit['id']}", label_visibility="collapsed",
                )
        with cols[2]:
            if is_admin() or paper_id in purchased:
                st.button(
                    "📖 Read", key=f"open_{key_prefix}{unit['id']}", type="primary", on_click=open_paper,
                    args=(paper_id, uni["name"], college["name"]), width="stretch",
                )
            else:
                st.button(
                    f"Pay {format_price(price_for(college['name'], school['name']))}", key=f"pay_{key_prefix}{unit['id']}", width="stretch",
                    on_click=start_payment, args=({
                        "paper_id": paper_id,
                        "paper_year": years_by_id[paper_id],
                        "university": uni["name"],
                        "college": college["name"],
                        "school": school["name"],
                        "course_code": unit["code"],
                        "course_name": unit["name"],
                    },),
                )


def search_catalog(catalog, query):
    text = query.lower()
    code = text.replace(" ", "")
    universities, courses, units = [], [], []
    for uni in catalog:
        if text in uni["name"].lower() or text in uni["acronym"].lower() or text in uni["location"].lower():
            universities.append(uni)
        for college, school, programme in all_programmes(uni):
            if text in programme["name"].lower():
                courses.append((uni, college, school, programme))
            for unit in programme["course_units"]:
                if code in unit["code"].lower() or text in unit["name"].lower():
                    units.append((uni, college, school, programme, unit))
    return universities, courses, units


def render_search_results(query, papers, purchased):
    universities, courses, units = search_catalog(load_catalog(), query)
    if not (universities or courses or units):
        st.warning("Nothing matched your search. Try a course code like **CSC1101**, a course unit name, a course or a university.")
        return
    # Course units that already have papers come first: that is usually what a student is looking for.
    units.sort(key=lambda item: not papers_for(item[4], papers))
    with_papers = sum(1 for item in units if papers_for(item[4], papers))
    st.caption(
        f"{len(units)} course unit(s) ({with_papers} with papers) · {len(courses)} school(s)/course(s) · {len(universities)} universit{'y' if len(universities) == 1 else 'ies'}"
    )
    if units:
        st.markdown("#### Course units")
        for uni, college, school, programme, unit in units[:SEARCH_UNIT_LIMIT]:
            render_course_unit_row(uni, college, school, programme, unit, papers, purchased, show_context=True)
        if len(units) > SEARCH_UNIT_LIMIT:
            st.caption(f"Showing the first {SEARCH_UNIT_LIMIT}. Add the university or course code to narrow the search.")
    if courses:
        st.markdown("#### Schools & courses")
        for uni, college, school, programme in courses[:SEARCH_COURSE_LIMIT]:
            cols = st.columns([6, 2], vertical_alignment="center")
            cols[0].markdown(f"**{programme['name']}** · {uni['name']}  \n<span class='up-muted'>{school['name']}</span>", unsafe_allow_html=True)
            cols[1].button(
                "Open course", key=f"course_{programme['id']}", on_click=jump_to_course,
                args=(uni, college, school, programme), width="stretch",
            )
        if len(courses) > SEARCH_COURSE_LIMIT:
            st.caption(f"Showing the first {SEARCH_COURSE_LIMIT} of {len(courses)}.")
    if universities:
        st.markdown("#### Universities")
        render_university_grid(universities, "search_uni")


def render_browse(papers, purchased):
    if st.session_state.selected_university:
        render_university_details(st.session_state.selected_university, papers, purchased)
        return

    if not is_admin():
        uni_slug, college_id = get_user_college(st.session_state.current_user)
        if uni_slug and college_id:
            # Student is locked to their own university; go straight to its details page.
            if not st.session_state.selected_university:
                st.session_state.selected_university = uni_slug
                st.rerun()

    hero("Universities", "Choose your university, or search for a course unit code, course unit, course or university.", compact=True)
    st.text_input(
        "Search", key="search_query", label_visibility="collapsed",
        placeholder="🔍  Search e.g. BIT1101, Database Systems, Bachelor of Commerce, Gulu…",
    )

    # ── Advanced search filters ───────────────────────────────────────────────
    with st.expander("🔽 Advanced filters", expanded=False):
        catalog = load_catalog()
        fc1, fc2, fc3, fc4 = st.columns(4)
        all_unis   = [u["name"] for u in catalog]
        flt_uni    = fc1.selectbox("University",  ["All"] + all_unis, key="flt_uni")
        # Build college list based on selected university
        uni_obj    = next((u for u in catalog if u["name"] == flt_uni), None) if flt_uni != "All" else None
        all_cols   = ([c["name"] for c in uni_obj["colleges"]] if uni_obj else
                      [c["name"] for u in catalog for c in u["colleges"]])
        flt_col    = fc2.selectbox("College / Faculty", ["All"] + sorted(set(all_cols)), key="flt_col")
        flt_year   = fc3.selectbox("Year of study",  ["All"] + [str(y) for y in range(1, 6)], key="flt_year")
        flt_sem    = fc4.selectbox("Semester", ["All", "Semester 1", "Semester 2"], key="flt_sem")

        adv_active = any(v != "All" for v in [flt_uni, flt_col, flt_year, flt_sem])
        if adv_active:
            filtered_units = []
            for u in catalog:
                if flt_uni != "All" and u["name"] != flt_uni:
                    continue
                for college, school, prog in all_programmes(u):
                    if flt_col != "All" and college["name"] != flt_col:
                        continue
                    for unit in prog["course_units"]:
                        if flt_year != "All" and str(unit.get("year", "")) != flt_year:
                            continue
                        if flt_sem != "All":
                            sem_map = {"Semester 1": 1, "Semester 2": 2}
                            if unit.get("semester") != sem_map.get(flt_sem):
                                continue
                        filtered_units.append((u, college, school, prog, unit))
            st.caption(f"{len(filtered_units)} course units match your filters")
            with_papers = sum(1 for item in filtered_units if papers_for(item[4], papers))
            st.caption(f"{with_papers} with uploaded papers")
            if filtered_units:
                st.markdown("#### Filtered course units")
                for u, college, school, prog, unit in filtered_units[:60]:
                    render_course_unit_row(u, college, school, prog, unit, papers, purchased,
                                          show_context=True, key_prefix="flt_")

    query = st.session_state.search_query.strip()
    if query:
        render_search_results(query, papers, purchased)
    else:
        render_university_grid(load_catalog(), "uni")


def render_university_details(university_slug, papers, purchased):
    uni = next((u for u in load_catalog() if u["slug"] == university_slug), None)
    if not uni:
        st.session_state.selected_university = None
        st.error("University not found.")
        return
    render_brand_header(university_slug, uni["name"], uni["acronym"])
    st.markdown(
        f'<p class="up-crumbs">📍 {escape(uni["location"])} — {escape(uni["description"])}</p>',
        unsafe_allow_html=True,
    )
    if not is_admin():
        pass  # back button only for admins / non-locked students
    st.button("← All universities", key="back_to_list", on_click=back_to_university_list, type="tertiary")
    if not uni["colleges"]:
        st.info("No colleges or faculties have been added for this university yet.")
        return

    cols = st.columns(3)
    all_colleges = {c["id"]: c for c in uni["colleges"]
                    if is_admin() or (c["name"] == MASTERS_COLLEGE) == is_masters()}
    if not all_colleges:
        st.info("Nothing is listed for your level at this university yet.")
        return
    if not is_admin():
        _, user_college_id = get_user_college(st.session_state.current_user)
        if user_college_id and user_college_id in all_colleges:
            # Student sees only their own college, plus the entrance exams.
            allowed = [user_college_id] + [cid for cid, c in all_colleges.items()
                                           if c["name"] == ENTRANCE_COLLEGE and cid != user_college_id]
            if len(allowed) == 1:
                college = all_colleges[user_college_id]
                cols[0].markdown(f"**{college['name']}**")
            else:
                college = all_colleges[cols[0].selectbox("College / Faculty", allowed, format_func=lambda cid: all_colleges[cid]["name"], key=f"college_{uni['id']}")]
        else:
            college = all_colleges[cols[0].selectbox("College / Faculty", list(all_colleges), format_func=lambda cid: all_colleges[cid]["name"], key=f"college_{uni['id']}")]
    else:
        college = all_colleges[cols[0].selectbox("College / Faculty", list(all_colleges), format_func=lambda cid: all_colleges[cid]["name"], key=f"college_{uni['id']}")]
    if not college["schools"]:
        st.info("No schools or departments have been added for this college yet.")
        return
    schools = {s["id"]: s for s in college["schools"]}
    school = schools[cols[1].selectbox("School / Department", list(schools), format_func=lambda sid: schools[sid]["name"], key=f"school_{college['id']}")]
    if not school["programmes"]:
        st.info("No courses have been added for this school yet.")
        return
    programmes = {p["id"]: p for p in school["programmes"]}
    if len(programmes) == 1:
        # Schools from lib/UNIVERSITIES QNBANK.py hold their course units directly: no course to choose.
        programme = next(iter(programmes.values()))
    else:
        programme = programmes[cols[2].selectbox(
            "Course", list(programmes),
            format_func=lambda pid: f"{programmes[pid]['name']} ({programmes[pid]['duration_years']} yrs)",
            key=f"programme_{school['id']}",
        )]
    years = sorted({unit["year"] for unit in programme["course_units"]})
    if not years:
        st.info("No course units have been added for this school yet. Choose another school or department.")
        return

    if college["name"] == ENTRANCE_COLLEGE:
        for unit in programme["course_units"]:
            render_course_unit_row(uni, college, school, programme, unit, papers, purchased)
        return
    year_key = f"year_{programme['id']}"
    if st.session_state.get(year_key) not in years:
        st.session_state[year_key] = years[0]
    controls = st.columns([3, 2], vertical_alignment="bottom")
    year = controls[0].segmented_control("Year of study", years, format_func=lambda y: f"Year {y}", key=year_key, required=True)
    only_with_papers = controls[1].toggle("Only course units with papers", key="only_with_papers")
    st.markdown(
        f'<div class="up-crumbs">{escape(uni["acronym"])} › {escape(college["name"])} › '
        + (f'{escape(school["name"])} › <b>{escape(programme["name"])}' if programme["name"] != school["name"] else f'<b>{escape(school["name"])}')
        + f' · Year {year}</b></div>',
        unsafe_allow_html=True,
    )

    shown = 0
    for semester in (1, 2, 3):
        units = [u for u in programme["course_units"] if u["year"] == year and u["semester"] == semester]
        if only_with_papers:
            units = [u for u in units if papers_for(u, papers)]
        if not units:
            continue
        st.markdown(f"##### {semester_label(semester)}")
        for unit in units:
            render_course_unit_row(uni, college, school, programme, unit, papers, purchased)
            shown += 1
    if not shown:
        st.info(f"No papers have been uploaded for Year {year} of this course yet. Turn off the filter to see every course unit.")


def render_purchase_list(history, limit=None):
    seen = set()
    rows = []
    for university, college, school, course_code, course_name, amount, reference, phone, paid_at, paper_id in history:
        marker = paper_id if paper_id else (course_code, paid_at)
        if marker in seen:
            continue
        seen.add(marker)
        rows.append((university, course_code, course_name, amount, reference, paid_at, paper_id, college))
    for university, course_code, course_name, amount, reference, paid_at, paper_id, college in rows[:limit]:
        paper = get_paper(paper_id) if paper_id else None
        with st.container(border=True):
            cols = st.columns([5, 3, 2], vertical_alignment="center")
            title = f"{course_code} — {course_name}" + (f" ({paper['year']})" if paper else "")
            cols[0].markdown(f"**{title}**  \n<span class='up-muted'>{escape(university)}</span>", unsafe_allow_html=True)
            cols[1].caption(f"Paid {format_price(amount)} on {paid_at[:10]} · Ref {reference}")
            if paper and os.path.exists(paper["path"]):
                cols[2].button(
                    "📖 Read", key=f"history_open_{paper_id}", type="primary", on_click=open_paper,
                    args=(paper_id, university, college), width="stretch",
                )
            else:
                cols[2].caption("File no longer available")
    return rows


def render_my_downloads():
    hero("My Papers", "Every paper you have paid for. Open them again at any time at no extra cost.", compact=True)
    history = get_download_history(st.session_state.current_user)
    if not history:
        st.info("You have not unlocked any papers yet.")
        st.button("Browse universities →", type="primary", on_click=go_to, args=(NAV_BROWSE,))
        return
    rows_holder = st.container()
    rows = render_purchase_list(history)
    with rows_holder:
        cols = st.columns(2)
        cols[0].metric("Papers unlocked", len(rows))
        cols[1].metric("Total spent", format_price(sum(row[3] for row in rows)))


def home_search_submitted():
    query = st.session_state.get("home_search", "").strip()
    if query:
        st.session_state.search_query = query
        st.session_state.selected_university = None
        st.session_state.home_search = ""
        go_to(NAV_BROWSE)


TRENDING_TOP_COLLEGES = 6
TRENDING_PER_COLLEGE = 3
NEW_PAPER_DAYS = 7


def catalog_lookup():
    """Map each course unit to its place in the catalog, by unit id and by (university, college, code)."""
    by_unit, by_place = {}, {}
    for uni in load_catalog():
        for college, school, programme in all_programmes(uni):
            for unit in programme["course_units"]:
                place = (uni, college, school, programme, unit)
                by_unit[unit["id"]] = place
                by_place.setdefault((uni["name"], college["name"], unit["code"].replace(" ", "").upper()), place)
    return by_unit, by_place


def place_of_paper(paper, by_unit, by_place, university=None, college=None):
    """Where a paper sits in the catalog: its linked unit, or (for code-only uploads) the unit in the given college."""
    if paper["unit_id"] in by_unit:
        return by_unit[paper["unit_id"]]
    if university and college:
        return by_place.get((university, college, paper["code"]))
    return None


def render_trending_by_college(papers, purchased, by_unit, by_place):
    rows = db_rows(
        """
        SELECT university, college, paper_id, COUNT(*) AS reads, COUNT(DISTINCT email) AS readers
        FROM paper_views GROUP BY university, college, paper_id
        """
    )
    available = {paper["id"]: paper for paper in papers}
    by_college = {}
    for university, college, paper_id, reads, readers in rows:
        if paper_id in available:
            by_college.setdefault((university, college), []).append((reads, readers, paper_id))
    st.markdown("#### 🔥 Most accessed papers by college")
    if not by_college:
        st.caption("No papers have been read yet — this fills up as students open papers.")
        return
    ranked = sorted(by_college, key=lambda place: -sum(item[0] for item in by_college[place]))
    acronyms = {uni["name"]: uni["acronym"] for uni in load_catalog()}
    labels = {f"{acronyms.get(university, university)} · {college}": (university, college) for university, college in ranked}
    if st.session_state.get("trending_college") not in [None] + list(labels):
        st.session_state.trending_college = None
    choice_label = st.selectbox(
        "College", [None] + list(labels), key="trending_college",
        format_func=lambda label: "All colleges (busiest first)" if label is None else label,
    )
    choice = labels.get(choice_label)
    places = [choice] if choice else ranked[:TRENDING_TOP_COLLEGES]
    limit = 10 if choice else TRENDING_PER_COLLEGE
    for university, college in places:
        if not choice:
            st.markdown(f"**{acronyms.get(university, university)} · {college}**")
        for reads, readers, paper_id in sorted(by_college[(university, college)], reverse=True)[:limit]:
            place = place_of_paper(available[paper_id], by_unit, by_place, university, college)
            if not place:
                continue
            uni, col, school, programme, unit = place
            render_course_unit_row(
                uni, col, school, programme, unit, papers, purchased, show_context=True, key_prefix="hot_",
                only_paper_id=paper_id,
                note=f"👁 Read {reads} time{'s' if reads != 1 else ''} by {readers} student{'s' if readers != 1 else ''}",
            )


def render_new_this_week(papers, purchased, by_unit, by_place):
    since = (datetime.now() - timedelta(days=NEW_PAPER_DAYS)).isoformat()
    new_ids = [row[0] for row in db_rows("SELECT id FROM papers WHERE uploaded_at >= ? ORDER BY uploaded_at DESC", (since,))]
    available = {paper["id"]: paper for paper in papers}
    st.markdown("#### 🆕 New this week")
    shown = 0
    for paper_id in new_ids:
        paper = available.get(paper_id)
        place = place_of_paper(paper, by_unit, by_place) if paper else None
        if not place:
            continue
        uploaded = db_rows("SELECT uploaded_at FROM papers WHERE id = ?", (paper_id,))[0][0]
        uni, college, school, programme, unit = place
        render_course_unit_row(
            uni, college, school, programme, unit, papers, purchased, show_context=True, key_prefix="new_",
            only_paper_id=paper_id, note=f"🆕 Added {datetime.fromisoformat(uploaded):%a %d %b} · {college['name']}",
        )
        shown += 1
    if not shown:
        st.caption(f"No new papers in the last {NEW_PAPER_DAYS} days. Check back soon.")


def render_home(papers):
    catalog = load_catalog()
    programmes = [p for u in catalog for _, _, p in all_programmes(u)]
    # Show university-branded header if student has a university set.
    if not is_admin():
        uni_slug, _ = get_user_college(st.session_state.current_user)
        if uni_slug:
            uni = next((u for u in catalog if u["slug"] == uni_slug), None)
            render_brand_header(uni_slug, uni["name"] if uni else None, uni["acronym"] if uni else None)
        else:
            hero(
                "Revise with real past papers",
                f"Past examination papers from {len(catalog)} Ugandan universities. Find your course unit, pay UGX {PRICE_PER_PAPER:,} per paper and start revising.",
            )
    else:
        hero(
            "Revise with real past papers",
            f"Past examination papers from {len(catalog)} Ugandan universities. Find your course unit, pay UGX {PRICE_PER_PAPER:,} per paper and start revising.",
        )
    st.text_input(
        "Find your paper", key="home_search", on_change=home_search_submitted,
        placeholder="🔍  Type a course unit code or name and press Enter, e.g. BIT1101",
    )
    stats = st.columns(4)
    stats[0].metric("Universities", len(catalog))
    stats[1].metric("Schools / departments", f"{sum(len(c['schools']) for u in catalog for c in u['colleges']):,}")
    stats[2].metric("Course units", f"{sum(len(p['course_units']) for p in programmes):,}")
    stats[3].metric("Papers available", len(papers))

    purchased = purchased_paper_ids(st.session_state.current_user)
    by_unit, by_place = catalog_lookup()
    render_new_this_week(papers, purchased, by_unit, by_place)
    render_trending_by_college(papers, purchased, by_unit, by_place)

    st.markdown("#### How it works")
    steps = st.columns(3)
    for col, (number, title, text) in zip(steps, [
        ("1", "Find your course unit", "Search by code, or pick university → college → school → year → semester."),
        ("2", f"UGX {PRICE_PER_PAPER:,} per paper", "Pay once per paper with MTN MoMo or Airtel Money."),
        ("3", "Read and study online", "Read the paper in the app at any time and ask Gemini to explain questions."),
    ]):
        with col.container(border=True, height="stretch"):
            st.markdown(f'<div class="up-step">{number}</div>', unsafe_allow_html=True)
            st.markdown(f"**{title}**")
            st.caption(text)

    history = get_download_history(st.session_state.current_user)
    if history:
        head = st.columns([4, 1], vertical_alignment="bottom")
        head[0].markdown("#### Continue revising")
        head[1].button("All my papers →", type="tertiary", on_click=go_to, args=(NAV_MINE,))
        render_purchase_list(history, limit=3)

    head = st.columns([4, 1], vertical_alignment="bottom")
    head[0].markdown("#### Universities")
    if not is_admin():
        uni_slug, _ = get_user_college(st.session_state.current_user)
        uni_list = [u for u in catalog if u["slug"] == uni_slug] if uni_slug else catalog[:6]
    else:
        head[1].button("See all →", type="tertiary", on_click=go_to, args=(NAV_BROWSE,), key="see_all_unis")
        uni_list = catalog[:6]
    render_university_grid(uni_list, "home_uni")


# ---------------------------------------------------------------------------
# Admin pages
# ---------------------------------------------------------------------------

def select_by_id(label, rows, key, format_row=lambda row: row[1]):
    """Selectbox over (id, name, ...) rows with a placeholder; returns the chosen id or None."""
    options = {row[0]: row for row in rows}
    choice = st.selectbox(label, [None] + list(options), format_func=lambda rid: "-- Select --" if rid is None else format_row(options[rid]), key=key)
    return choice


def render_paper_upload():
    """Cascading upload: University → College → School → Year → Semester → Course → Course Unit → PDF."""
    st.markdown("#### Upload a past paper")
    catalog = load_catalog()
    if not catalog:
        st.warning("No universities in the catalog yet. Add one in the Catalog tab first.")
        return

    r1a, r1b = st.columns(2)
    unis = {u["id"]: u for u in catalog}
    uni_id = r1a.selectbox(
        "University", [None] + list(unis),
        format_func=lambda uid: "— Select university —" if uid is None else unis[uid]["name"],
        key="up_uni",
    )
    uni = unis.get(uni_id)
    colleges = {c["id"]: c for c in uni["colleges"]} if uni else {}
    col_id = r1b.selectbox(
        "College / Faculty", [None] + list(colleges),
        format_func=lambda cid: "— Select college —" if cid is None else colleges[cid]["name"],
        key="up_col",
    )
    college = colleges.get(col_id)

    r2a, r2b = st.columns(2)
    schools = {s["id"]: s for s in college["schools"]} if college else {}
    sch_id = r2a.selectbox(
        "School / Department", [None] + list(schools),
        format_func=lambda sid: "— Select school —" if sid is None else schools[sid]["name"],
        key="up_sch",
    )
    school = schools.get(sch_id)
    programmes = {p["id"]: p for p in school["programmes"]} if school else {}
    prog_id = r2b.selectbox(
        "Course / Programme", [None] + list(programmes),
        format_func=lambda pid: "— Select course —" if pid is None else programmes[pid]["name"],
        key="up_prog",
    )
    programme = programmes.get(prog_id)

    all_units = programme["course_units"] if programme else []
    available_years = sorted({u["year"] for u in all_units}) if all_units else list(range(1, 6))
    r3a, r3b = st.columns(2)
    sel_year = r3a.selectbox(
        "Year of study",
        [None] + available_years,
        format_func=lambda y: "— Select year —" if y is None else f"Year {y}",
        key="up_year",
    )
    units_in_year = [u for u in all_units if u["year"] == sel_year] if sel_year else []
    available_sems = sorted({u["semester"] for u in units_in_year}) if units_in_year else [1, 2, 3]
    sel_sem = r3b.selectbox(
        "Semester",
        [None] + available_sems,
        format_func=lambda s: "— Select semester —" if s is None else semester_label(s),
        key="up_sem",
    )

    units_filtered = {u["id"]: u for u in units_in_year if u["semester"] == sel_sem} if sel_sem else {}
    unit_id = st.selectbox(
        "Course unit",
        [None] + list(units_filtered),
        format_func=lambda uid: "— Select course unit —" if uid is None
                                else f"{units_filtered[uid]['code']} — {units_filtered[uid]['name']}",
        key="up_unit",
    )
    unit = units_filtered.get(unit_id)

    if unit:
        existing = get_papers_for_unit(unit["id"], unit["code"])
        if existing:
            st.info(f"**{len(existing)} paper(s) already uploaded for {unit['code']}:** " +
                    ", ".join(p["year"] for p in existing))
    st.divider()
    # Live PDF preview extracted outside the form so it updates immediately on file select
    uploaded_file = st.file_uploader("Past paper PDF", type=["pdf"], key="up_pdf_file")
    pdf_meta = {}
    if uploaded_file:
        pdf_bytes = uploaded_file.getvalue()
        if pdf_bytes.startswith(b"%PDF"):
            pdf_meta = extract_pdf_metadata(pdf_bytes)
            with st.container(border=True):
                st.markdown("**📄 PDF details**")
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("File name",  uploaded_file.name[:30] + ("…" if len(uploaded_file.name) > 30 else ""))
                m2.metric("Pages",      pdf_meta.get("pages") or "—")
                m3.metric("Size",       f"{pdf_meta.get('size_kb', 0):.0f} KB")
                m4.metric("PDF date",   pdf_meta.get("date") or "—")
                if pdf_meta.get("title"):
                    st.caption(f"📝 PDF title: {pdf_meta['title']}")
        else:
            st.error("That file is not a valid PDF.")
            uploaded_file = None

    with st.form("upload_paper_form", clear_on_submit=True):
        exam_year = st.text_input("Academic / examination year", placeholder="e.g. 2024/2025 or 2024")
        submitted = st.form_submit_button("📤 Upload paper", type="primary", use_container_width=True)
        if submitted:
            errors = (
                (not uni,               "Select a university."),
                (not college,           "Select a college / faculty."),
                (not school,            "Select a school / department."),
                (not programme,         "Select a course / programme."),
                (not sel_year,          "Select the year of study."),
                (not sel_sem,           "Select the semester."),
                (not unit,              "Select a course unit."),
                (not exam_year.strip(), "Enter the examination year, e.g. 2024/2025."),
                (not uploaded_file,     "Attach a PDF file above the form."),
            )
            for cond, msg in errors:
                if cond:
                    st.error(msg)
                    break
            else:
                ey        = exam_year.strip()
                safe_ey   = ey.replace("/", "-").replace("\\", "-")
                safe_name = os.path.basename(uploaded_file.name).replace(" ", "_")
                filename  = f"{unit['code']}_{unit['id']}_{safe_ey}_{safe_name}"
                try:
                    with open(os.path.join(UPLOAD_DIR, filename), "wb") as fh:
                        fh.write(uploaded_file.getbuffer())
                except OSError as exc:
                    st.error(f"Could not save the file: {exc.strerror}")
                else:
                    save_paper_metadata(
                        unit["code"], ey, filename, unit["id"],
                        page_count   = pdf_meta.get("pages"),
                        file_size_kb = pdf_meta.get("size_kb"),
                        pdf_title    = pdf_meta.get("title"),
                        pdf_date     = pdf_meta.get("date"),
                    )
                    load_catalog.clear()
                    pages_str = f" · {pdf_meta['pages']} pages" if pdf_meta.get("pages") else ""
                    size_str  = f" · {pdf_meta['size_kb']:.0f} KB" if pdf_meta.get("size_kb") else ""
                    st.success(
                        f"✅ Uploaded **{unit['code']} — {unit['name']}** ({ey}){pages_str}{size_str}\n"
                        f"{uni['name']} · {college['name']} · {school['name']} "
                        f"· Year {sel_year} · {semester_label(sel_sem)}"
                    )

def render_admin_papers():
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT papers.id, papers.course_code, papers.year, papers.file_name, universities.name, programmes.name
        FROM papers
        LEFT JOIN course_units ON course_units.id = papers.course_unit_id
        LEFT JOIN programmes ON programmes.id = course_units.programme_id
        LEFT JOIN schools ON schools.id = programmes.school_id
        LEFT JOIN colleges ON colleges.id = schools.college_id
        LEFT JOIN universities ON universities.id = colleges.university_id
        ORDER BY papers.id DESC
        """
    ).fetchall()
    conn.close()
    if not rows:
        st.info("No papers uploaded yet.")
        return
    st.dataframe(
        [
            {
                "ID": paper_id, "Course code": code, "Exam year": year,
                "University": uni or "Any (matched by course code)", "Course": programme or "—",
                "File": file_name, "File on disk": "✅" if os.path.exists(os.path.join(UPLOAD_DIR, file_name)) else "❌ missing",
            }
            for paper_id, code, year, file_name, uni, programme in rows
        ],
        hide_index=True,
        width="stretch",
    )


def render_admin_payments():
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT downloaded_at, email, university, course_code, course_name, amount, payment_reference, phone FROM downloads ORDER BY downloaded_at DESC"
    ).fetchall()
    conn.close()
    cols = st.columns(3)
    cols[0].metric("Payments", len(rows))
    cols[1].metric("Revenue", format_price(sum(row[5] for row in rows)))
    cols[2].metric("Paying students", len({row[1] for row in rows}))
    if not rows:
        st.info("No payments yet.")
        return
    st.dataframe(
        [
            {"Paid at": paid_at[:16].replace("T", " "), "Student": email, "University": uni, "Course unit": f"{code} {name}",
             "Amount": amount, "Reference": ref, "Phone": phone}
            for paid_at, email, uni, code, name, amount, ref, phone in rows
        ],
        hide_index=True,
        width="stretch",
    )


# ---------------------------------------------------------------------------
# Admin: database (view, edit, backup and restore)
# ---------------------------------------------------------------------------

BACKUP_DB_NAME = "portal.db"
BACKUP_PAPERS_DIR = "uploaded_papers/"
SQLITE_HEADER = b"SQLite format 3\x00"


def build_backup_zip():
    """A .zip with a consistent copy of the database plus every uploaded paper file."""
    with tempfile.TemporaryDirectory() as tmp:
        copy_path = os.path.join(tmp, BACKUP_DB_NAME)
        source, target = get_db_connection(), sqlite3.connect(copy_path)
        source.backup(target)  # safe while the app is running
        source.close()
        target.close()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(copy_path, BACKUP_DB_NAME)
            for name in sorted(os.listdir(UPLOAD_DIR)):
                path = os.path.join(UPLOAD_DIR, name)
                if os.path.isfile(path):
                    archive.write(path, BACKUP_PAPERS_DIR + name)
        return buffer.getvalue()


def restore_backup_zip(data):
    """Replace the database and paper files with those in a backup .zip. Returns (ok, message)."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return False, "That file is not a UNIPAST backup (.zip)."
    with archive:
        names = archive.namelist()
        if BACKUP_DB_NAME not in names:
            return False, "This backup has no portal.db inside."
        db_bytes = archive.read(BACKUP_DB_NAME)
        if not db_bytes.startswith(SQLITE_HEADER):
            return False, "portal.db in this backup is not a database file."
        with tempfile.TemporaryDirectory() as tmp:
            candidate_path = os.path.join(tmp, "restore.db")
            with open(candidate_path, "wb") as candidate_file:
                candidate_file.write(db_bytes)
            candidate = sqlite3.connect(candidate_path)
            try:
                healthy = candidate.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                has_users = candidate.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'users'").fetchone()
            except sqlite3.DatabaseError:
                healthy = has_users = False
            if not (healthy and has_users):
                candidate.close()
                return False, "portal.db in this backup is damaged or is not a UNIPAST database."
            target = get_db_connection()
            candidate.backup(target)  # replaces the whole live database
            candidate.close()
            target.close()
        restored = 0
        for name in names:
            file_name = os.path.basename(name)  # never trust folders inside the zip
            if name.startswith(BACKUP_PAPERS_DIR) and file_name.lower().endswith(".pdf") and not file_name.startswith("."):
                with open(os.path.join(UPLOAD_DIR, file_name), "wb") as paper_file:
                    paper_file.write(archive.read(name))
                restored += 1
    init_db()  # brings an older backup up to the current tables and catalog
    load_catalog.clear()
    return True, f"Restored the database and {restored} paper file(s)."


def db_rows(sql, params=()):
    conn = get_db_connection()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def db_write(statements):
    """Run (sql, params) pairs in one transaction."""
    conn = get_db_connection()
    with conn:
        for sql, params in statements:
            conn.execute(sql, params)
    conn.close()


def pick_row(label, options, key, format_func):
    """Selectbox whose choice can be changed after a save (via key + '_next') without a Streamlit error."""
    if key + "_next" in st.session_state:
        st.session_state[key] = st.session_state.pop(key + "_next")
    if st.session_state.get(key) not in options:
        st.session_state[key] = None
    return st.selectbox(label, [None] + options, format_func=lambda v: "— Choose —" if v is None else format_func(v), key=key)


def matches(query, *values):
    return not query or any(query in str(value or "").lower() for value in values)


def render_db_overview():
    counts = {
        "Users": db_rows("SELECT COUNT(*) FROM users")[0][0],
        "Payments": db_rows("SELECT COUNT(*) FROM downloads")[0][0],
        "Papers": db_rows("SELECT COUNT(*) FROM papers")[0][0],
        "Course units": db_rows("SELECT COUNT(*) FROM course_units")[0][0],
    }
    cols = st.columns(len(counts) + 1)
    for col, (label, value) in zip(cols, counts.items()):
        col.metric(label, f"{value:,}")
    files = [os.path.join(UPLOAD_DIR, n) for n in os.listdir(UPLOAD_DIR) if os.path.isfile(os.path.join(UPLOAD_DIR, n))]
    size_mb = (os.path.getsize(DB_PATH) + sum(os.path.getsize(f) for f in files)) / 1_048_576
    cols[-1].metric("Data size", f"{size_mb:.1f} MB")
    if PRODUCTION:
        st.warning(
            "On the current hosting plan this server's data is wiped whenever it restarts, redeploys or sleeps. "
            "Download a backup after making changes, and restore it after a restart (Backup & restore tab)."
        )


def render_db_users():
    query = st.text_input("Search users", key="db_user_search", placeholder="Email, student number or phone").strip().lower()
    rows = db_rows(
        """
        SELECT users.email, users.student_number, users.phone, users.verified,
               (SELECT COUNT(*) FROM downloads WHERE downloads.email = users.email),
               COALESCE(users.role,'student')
        FROM users ORDER BY users.email
        """
    )
    rows = [row for row in rows if matches(query, *row[:3])]
    st.dataframe(
        [{"Email": e, "Student number": n or "—", "Phone": local_phone(p) or "—",
          "Verified": "✅" if v else "—", "Payments": c, "Role": role}
         for e, n, p, v, c, role in rows],
        hide_index=True, width="stretch",
    )
    email = pick_row("Edit a user", [row[0] for row in rows], "db_user_pick", lambda e: e)
    if not email:
        return
    _, number, phone, verified, payments, cur_role = next(row for row in rows if row[0] == email)
    with st.form("db_edit_user"):
        st.markdown(f"**Edit {email}**")
        new_email = st.text_input("Email", value=email).strip().lower()
        cols = st.columns(3)
        new_number = cols[0].text_input("Student number", value=number or "")
        new_phone = cols[1].text_input("Phone number", value=local_phone(phone))
        new_role = cols[2].selectbox("Role", ["student", "lecturer", "admin"], index=["student", "lecturer", "admin"].index(cur_role if cur_role in ("student","lecturer","admin") else "student"))
        new_verified = st.checkbox("Verified", value=bool(verified))
        if st.form_submit_button("Save changes", type="primary"):
            problem, student_number, phone_value = check_student_details(new_number, new_phone, except_email=email)
            if not EMAIL_PATTERN.match(new_email):
                st.error("Enter a valid email address.")
            elif new_email != email and db_rows("SELECT 1 FROM users WHERE email = ?", (new_email,)):
                st.error("Another account already uses that email.")
            elif new_email == ADMIN_EMAIL:
                st.error("That email is reserved for the admin.")
            elif problem:
                st.error(problem)
            else:
                db_write([
                    ("UPDATE users SET email = ?, student_number = ?, phone = ?, verified = ?, role = ? WHERE email = ?",
                     (new_email, student_number, phone_value, int(new_verified), new_role, email)),
                    ("UPDATE downloads SET email = ? WHERE email = ?", (new_email, email)),
                    ("DELETE FROM login_failures WHERE email = ?", (email,)),
                    ("DELETE FROM verification_codes WHERE email = ?", (email,)),
                ])
                audit_log(st.session_state.current_user, "edit_user",
                          f"email={email}→{new_email} role={cur_role}→{new_role}")
                st.session_state.db_user_pick_next = new_email
                st.session_state.flash = f"Saved {new_email}."
                st.rerun()
    cols = st.columns(2)
    with cols[0].form("db_user_password", clear_on_submit=True):
        st.markdown("**Set a new password**")
        new_password = st.text_input("New password (8+ characters)", type="password")
        if st.form_submit_button("Set password"):
            if len(new_password) < 8:
                st.error("Password must be at least 8 characters.")
            else:
                db_write([
                    ("UPDATE users SET password = ? WHERE email = ?", (hash_password(new_password), email)),
                    ("DELETE FROM login_failures WHERE email = ?", (email,)),
                ])
                st.success("Password changed. Tell the student their new password.")
    with cols[1].form("db_user_delete"):
        st.markdown("**Delete this user**")
        st.caption(f"Their {payments} payment record(s) are kept for your accounts.")
        sure = st.checkbox(f"Yes, delete {email}")
        if st.form_submit_button("Delete user"):
            if not sure:
                st.error("Tick the box to confirm.")
            else:
                db_write([
                    ("DELETE FROM users WHERE email = ?", (email,)),
                    ("DELETE FROM login_failures WHERE email = ?", (email,)),
                    ("DELETE FROM verification_codes WHERE email = ?", (email,)),
                ])
                audit_log(st.session_state.current_user, "delete_user", f"email={email}")
                st.session_state.db_user_pick_next = None
                st.session_state.flash = f"Deleted {email}."
                st.rerun()


def render_db_payments():
    query = st.text_input("Search payments", key="db_pay_search", placeholder="Student, course code, reference or phone").strip().lower()
    rows = db_rows(
        "SELECT id, downloaded_at, email, course_code, course_name, amount, payment_reference, phone FROM downloads ORDER BY downloaded_at DESC"
    )
    rows = [row for row in rows if matches(query, row[2], row[3], row[4], row[6], row[7])]
    st.dataframe(
        [{"ID": i, "Paid at": t[:16].replace("T", " "), "Student": e, "Course unit": f"{c} {n}", "Amount": a, "Reference": r, "Phone": local_phone(p)}
         for i, t, e, c, n, a, r, p in rows],
        hide_index=True, width="stretch",
    )
    by_id = {row[0]: row for row in rows}
    payment_id = pick_row("Edit a payment", list(by_id), "db_pay_pick", lambda i: f"#{i} · {by_id[i][2]} · {by_id[i][3]} · {by_id[i][6]}")
    if not payment_id:
        return
    _, _, email, code, _, amount, reference, phone = by_id[payment_id]
    with st.form("db_edit_payment"):
        st.markdown(f"**Edit payment #{payment_id}** ({email}, {code})")
        cols = st.columns(3)
        new_amount = cols[0].number_input("Amount (UGX)", min_value=0, value=int(amount), step=100)
        new_reference = cols[1].text_input("Reference", value=reference or "")
        new_phone = cols[2].text_input("Phone", value=local_phone(phone))
        if st.form_submit_button("Save changes", type="primary"):
            phone_value = normalize_phone(new_phone) if new_phone.strip() else None
            if new_phone.strip() and not phone_value:
                st.error("Enter a valid phone number.")
            else:
                db_write([("UPDATE downloads SET amount = ?, payment_reference = ?, phone = ? WHERE id = ?",
                           (int(new_amount), new_reference.strip(), phone_value, payment_id))])
                st.session_state.flash = f"Saved payment #{payment_id}."
                st.rerun()
    with st.form("db_delete_payment"):
        sure = st.checkbox(f"Yes, delete payment #{payment_id} (the student loses access to that paper)")
        if st.form_submit_button("Delete payment"):
            if not sure:
                st.error("Tick the box to confirm.")
            else:
                db_write([("DELETE FROM downloads WHERE id = ?", (payment_id,))])
                st.session_state.db_pay_pick_next = None
                st.session_state.flash = f"Deleted payment #{payment_id}."
                st.rerun()


def render_db_papers():
    query = st.text_input("Search papers", key="db_paper_search", placeholder="Course code, year or file name").strip().lower()
    rows = db_rows("SELECT id, course_code, year, file_name, course_unit_id FROM papers ORDER BY id DESC")
    rows = [row for row in rows if matches(query, row[1], row[2], row[3])]
    st.dataframe(
        [{"ID": i, "Course code": c, "Exam year": y, "Course unit ID": u or "— (matched by code)", "File": f,
          "File on disk": "✅" if os.path.exists(os.path.join(UPLOAD_DIR, f)) else "❌ missing"}
         for i, c, y, f, u in rows],
        hide_index=True, width="stretch",
    )
    by_id = {row[0]: row for row in rows}
    paper_id = pick_row("Edit a paper", list(by_id), "db_paper_pick", lambda i: f"#{i} · {by_id[i][1]} · {by_id[i][2]}")
    if not paper_id:
        return
    _, code, year, file_name, unit_id = by_id[paper_id]
    with st.form("db_edit_paper"):
        st.markdown(f"**Edit paper #{paper_id}** ({file_name})")
        cols = st.columns(3)
        new_code = cols[0].text_input("Course code", value=code)
        new_year = cols[1].text_input("Exam year", value=year)
        new_unit = cols[2].text_input("Course unit ID (blank = match by code)", value=str(unit_id or ""))
        if st.form_submit_button("Save changes", type="primary"):
            unit_value = new_unit.strip()
            if not new_code.strip() or not new_year.strip():
                st.error("Course code and exam year are required.")
            elif unit_value and not (unit_value.isdigit() and db_rows("SELECT 1 FROM course_units WHERE id = ?", (int(unit_value),))):
                st.error("No course unit has that ID.")
            else:
                db_write([("UPDATE papers SET course_code = ?, year = ?, course_unit_id = ? WHERE id = ?",
                           (new_code.strip(), new_year.strip(), int(unit_value) if unit_value else None, paper_id))])
                st.session_state.flash = f"Saved paper #{paper_id}."
                st.rerun()
    with st.form("db_delete_paper"):
        sure = st.checkbox(f"Yes, delete paper #{paper_id} and its PDF file")
        if st.form_submit_button("Delete paper"):
            if not sure:
                st.error("Tick the box to confirm.")
            else:
                db_write([("DELETE FROM papers WHERE id = ?", (paper_id,))])
                path = os.path.join(UPLOAD_DIR, os.path.basename(file_name))
                if os.path.exists(path):
                    os.remove(path)
                audit_log(st.session_state.current_user, "delete_paper",
                          f"paper_id={paper_id} file={file_name}")
                st.session_state.db_paper_pick_next = None
                st.session_state.flash = f"Deleted paper #{paper_id}."
                st.rerun()


def render_db_backup():
    st.markdown("**Download a backup**")
    st.caption("One .zip file with the whole database (users, payments, papers, catalog) and every uploaded PDF.")
    if st.button("Prepare backup"):
        st.session_state.db_backup = (build_backup_zip(), f"unipast-backup-{datetime.now():%Y-%m-%d-%H%M}.zip")
    if st.session_state.get("db_backup"):
        data, name = st.session_state.db_backup
        st.download_button(f"⬇️ Download {name} ({len(data) / 1_048_576:.1f} MB)", data=data, file_name=name,
                           mime="application/zip", type="primary", on_click="ignore")
    st.divider()
    st.markdown("**Restore from a backup**")
    st.caption("Replaces everything on this server with the backup. Download a fresh backup first if you may need today's data.")
    with st.form("db_restore", clear_on_submit=True):
        uploaded = st.file_uploader("Backup file (.zip)", type=["zip"])
        sure = st.checkbox("Yes, replace the current data with this backup")
        if st.form_submit_button("Restore backup", type="primary"):
            if not uploaded:
                st.error("Choose a backup .zip file.")
            elif not sure:
                st.error("Tick the box to confirm.")
            else:
                ok, message = restore_backup_zip(uploaded.getvalue())
                if ok:
                    st.session_state.db_backup = None
                    st.session_state.flash = message
                    st.rerun()
                st.error(message)


def render_admin_database():
    render_db_overview()
    users_tab, payments_tab, papers_tab, backup_tab = st.tabs(["👥 Users", "💳 Payments", "📄 Papers", "💾 Backup & restore"])
    with users_tab:
        render_db_users()
    with payments_tab:
        render_db_payments()
    with papers_tab:
        render_db_papers()
    with backup_tab:
        render_db_backup()


# ---------------------------------------------------------------------------
# Admin: papers management (upload + edit + delete)
# ---------------------------------------------------------------------------

def render_bulk_upload():
    """Upload multiple PDFs at once; auto-index course code from filename."""
    st.markdown("#### Bulk PDF Upload")
    st.caption("Upload several past-paper PDFs at once. The course code is detected from each filename (e.g. `BIT1101_2023.pdf`).")
    files = st.file_uploader(
        "Drop PDF files here or click to browse",
        type=["pdf"],
        accept_multiple_files=True,
        key="bulk_pdf_files",
        help="Drag and drop multiple files or click to pick them.",
    )
    if not files:
        return
    catalog = load_catalog()
    # Build a code → (unit_id, unit_name) lookup for auto-indexing
    code_index = {}
    for u in catalog:
        for _, _, prog in all_programmes(u):
            for unit in prog.get("course_units", []):
                code_index[unit["code"].replace(" ", "").upper()] = unit["id"]

    exam_year = st.text_input("Exam year (applied to all files)", value=str(datetime.now().year), key="bulk_exam_year")
    if st.button("Upload all", type="primary", key="bulk_upload_btn"):
        success, skipped = 0, 0
        actor = st.session_state.current_user
        for f in files:
            raw_name = f.name
            # Auto-detect course code: uppercase letters/digits sequence at start of filename
            m = re.match(r"([A-Za-z]{2,6}\s*\d{3,4}[A-Za-z]?)", raw_name.replace("_", " ").replace("-", " "))
            detected_code = m.group(1).replace(" ", "").upper() if m else raw_name.rsplit(".", 1)[0].upper()
            unit_id = code_index.get(detected_code)
            pdf_bytes = f.read()
            meta = extract_pdf_metadata(pdf_bytes)
            safe_name = f"{detected_code}_{exam_year}_{uuid.uuid4().hex[:8]}.pdf"
            dest = os.path.join(UPLOAD_DIR, safe_name)
            with open(dest, "wb") as fh:
                fh.write(pdf_bytes)
            conn = get_db_connection()
            conn.execute(
                "INSERT INTO papers (course_code, year, file_name, course_unit_id, uploaded_at, page_count, file_size_kb, pdf_title, pdf_date)"
                " VALUES (?, ?, ?, ?, datetime('now'), ?, ?, ?, ?)",
                (detected_code, exam_year, safe_name, unit_id,
                 meta["page_count"], meta["size_kb"], meta["title"], meta["date"]),
            )
            conn.commit()
            conn.close()
            audit_log(actor, "bulk_upload", f"{detected_code} {exam_year} → {safe_name}")
            success += 1
        st.success(f"Uploaded {success} paper(s). {skipped} skipped.")
        st.rerun()

    # Preview table of detected codes
    if files:
        st.markdown("**Auto-detected course codes:**")
        for f in files:
            m = re.match(r"([A-Za-z]{2,6}\s*\d{3,4}[A-Za-z]?)", f.name.replace("_", " ").replace("-", " "))
            detected = m.group(1).replace(" ", "").upper() if m else "?"
            indexed = "✅ indexed" if detected in code_index else "⚠️ not in catalog"
            st.caption(f"**{f.name}** → `{detected}` {indexed}")


def render_admin_papers_tab():
    """Full papers management: upload, search/filter by university, edit metadata, delete."""
    up_col, bulk_col, mgmt_col = st.tabs(["📤 Upload new paper", "📦 Bulk upload", "📋 Manage papers"])

    with up_col:
        render_paper_upload()

    with bulk_col:
        render_bulk_upload()

    with mgmt_col:
        st.markdown("#### All uploaded papers")
        uni_rows = get_universities_for_select()
        uni_map = {r[0]: r[1] for r in uni_rows}
        filter_uni = st.selectbox(
            "Filter by university",
            [None] + list(uni_map),
            format_func=lambda uid: "All universities" if uid is None else uni_map[uid],
            key="mgmt_filter_uni",
        )
        conn = get_db_connection()
        if filter_uni:
            rows = conn.execute(
                """SELECT p.id, p.course_code, p.year, p.file_name, u.name, prog.name, p.uploaded_at
                   FROM papers p
                   LEFT JOIN course_units cu ON cu.id = p.course_unit_id
                   LEFT JOIN programmes prog ON prog.id = cu.programme_id
                   LEFT JOIN schools s ON s.id = prog.school_id
                   LEFT JOIN colleges c ON c.id = s.college_id
                   LEFT JOIN universities u ON u.id = c.university_id
                   WHERE u.id = ? ORDER BY p.id DESC""", (filter_uni,)
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT p.id, p.course_code, p.year, p.file_name, u.name, prog.name, p.uploaded_at
                   FROM papers p
                   LEFT JOIN course_units cu ON cu.id = p.course_unit_id
                   LEFT JOIN programmes prog ON prog.id = cu.programme_id
                   LEFT JOIN schools s ON s.id = prog.school_id
                   LEFT JOIN colleges c ON c.id = s.college_id
                   LEFT JOIN universities u ON u.id = c.university_id
                   ORDER BY p.id DESC"""
            ).fetchall()
        conn.close()

        search = st.text_input("Search", placeholder="Course code, year or file…", key="mgmt_paper_search").strip().lower()
        rows = [r for r in rows if not search or any(search in str(v or "").lower() for v in r)]

        if not rows:
            st.info("No papers found.")
            return

        PAGE_SIZE = 20
        total_pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
        page_key = "mgmt_papers_page"
        if page_key not in st.session_state:
            st.session_state[page_key] = 1
        # Reset to page 1 when filters change
        if f"{page_key}_last_search" not in st.session_state or st.session_state[f"{page_key}_last_search"] != search:
            st.session_state[page_key] = 1
            st.session_state[f"{page_key}_last_search"] = search

        pg_cols = st.columns([2, 1, 2])
        pg_cols[1].caption(f"Page {st.session_state[page_key]} / {total_pages}  ·  {len(rows)} papers")
        if pg_cols[0].button("← Prev", key="mgmt_pg_prev", disabled=st.session_state[page_key] <= 1):
            st.session_state[page_key] -= 1
            st.rerun()
        if pg_cols[2].button("Next →", key="mgmt_pg_next", disabled=st.session_state[page_key] >= total_pages):
            st.session_state[page_key] += 1
            st.rerun()

        start = (st.session_state[page_key] - 1) * PAGE_SIZE
        page_rows = rows[start: start + PAGE_SIZE]

        for paper_id, code, year, file_name, uni_name, prog_name, uploaded_at, page_count, file_size_kb, pdf_title, pdf_date in page_rows:
            on_disk = os.path.exists(os.path.join(UPLOAD_DIR, file_name))
            with st.container(border=True):
                h1, h2, h3 = st.columns([4, 2, 2], vertical_alignment="center")
                meta_parts = []
                if page_count:   meta_parts.append(f"{page_count} pages")
                if file_size_kb: meta_parts.append(f"{file_size_kb:.0f} KB")
                if pdf_date:     meta_parts.append(f"PDF date: {pdf_date}")
                meta_str = " · ".join(meta_parts)
                h1.markdown(
                    f"**{code}** — {year}  \n"
                    f"<span class='up-muted'>{escape(uni_name or '—')} · {escape(prog_name or '—')}</span>"
                    + (f"<br><span class='up-muted'>{escape(meta_str)}</span>" if meta_str else ""),
                    unsafe_allow_html=True,
                )
                caption_parts = ["✅ On disk" if on_disk else "❌ File missing"]
                if uploaded_at: caption_parts.append(f"Uploaded {uploaded_at[:10]}")
                if pdf_title:   caption_parts.append(f"“{pdf_title[:40]}”")
                h2.caption("  \n".join(caption_parts))

                edit_key = f"paper_edit_open_{paper_id}"
                if h3.button("✏️ Edit / Delete", key=f"paper_edit_btn_{paper_id}", use_container_width=True):
                    st.session_state[edit_key] = not st.session_state.get(edit_key, False)

                if st.session_state.get(edit_key):
                    with st.form(f"edit_paper_form_{paper_id}"):
                        c1, c2 = st.columns(2)
                        new_code = c1.text_input("Course code", value=code, key=f"ec_{paper_id}")
                        new_year = c2.text_input("Exam year", value=year, key=f"ey_{paper_id}")
                        col_save, col_del = st.columns(2)
                        save = col_save.form_submit_button("💾 Save changes", type="primary", use_container_width=True)
                        delete = col_del.form_submit_button("🗑 Delete paper", use_container_width=True)
                        if save:
                            if not new_code.strip() or not new_year.strip():
                                st.error("Code and year are required.")
                            else:
                                db_write([("UPDATE papers SET course_code=?, year=? WHERE id=?",
                                           (new_code.strip(), new_year.strip(), paper_id))])
                                st.session_state.flash = f"Paper #{paper_id} updated."
                                st.session_state[edit_key] = False
                                st.rerun()
                        if delete:
                            db_write([("DELETE FROM papers WHERE id=?", (paper_id,))])
                            path = os.path.join(UPLOAD_DIR, os.path.basename(file_name))
                            if os.path.exists(path):
                                os.remove(path)
                            st.session_state.flash = f"Paper #{paper_id} deleted."
                            st.session_state[edit_key] = False
                            st.rerun()


# ---------------------------------------------------------------------------
# Admin: catalog editor (universities, colleges, schools, courses, units)
# ---------------------------------------------------------------------------

def _catalog_section(label, icon, rows, key_prefix, on_add, on_edit, on_delete, add_fields_fn, edit_fields_fn, duration=None):
    """Generic reusable section: list existing items + add form + inline edit/delete."""
    st.markdown(f"#### {icon} {label}s")
    if not rows:
        st.caption(f"No {label.lower()}s yet.")
    for row_id, row_name, *rest in rows:
        with st.container(border=True):
            rc1, rc2 = st.columns([5, 2], vertical_alignment="center")
            rc1.markdown(f"**{row_name}**" + (f" <span class='up-muted'>({rest[0]} yr)</span>" if rest else ""), unsafe_allow_html=True)
            toggle_key = f"{key_prefix}_edit_{row_id}"
            if rc2.button("✏️ Edit / 🗑 Delete", key=f"{key_prefix}_btn_{row_id}", use_container_width=True):
                st.session_state[toggle_key] = not st.session_state.get(toggle_key, False)
            if st.session_state.get(toggle_key):
                with st.form(f"{key_prefix}_eform_{row_id}"):
                    new_vals = edit_fields_fn(row_id, row_name, *rest)
                    cs, cd = st.columns(2)
                    do_save   = cs.form_submit_button("💾 Save", type="primary", use_container_width=True)
                    do_delete = cd.form_submit_button("🗑 Delete", use_container_width=True)
                    if do_save:
                        on_edit(row_id, *new_vals)
                        st.session_state.flash = f"{label} updated."
                        st.session_state[toggle_key] = False
                        st.rerun()
                    if do_delete:
                        on_delete(row_id)
                        st.session_state.flash = f"{label} deleted."
                        st.session_state[toggle_key] = False
                        st.rerun()

    with st.expander(f"➕ Add new {label.lower()}"):
        with st.form(f"{key_prefix}_add_form", clear_on_submit=True):
            new_vals = add_fields_fn()
            if st.form_submit_button(f"Create {label}", type="primary"):
                if new_vals and new_vals[0]:
                    on_add(*new_vals)
                    st.session_state.flash = f"{label} added."
                    st.rerun()
                else:
                    st.error(f"Enter a name for the {label.lower()}.")


def render_catalog_editor():
    """Full CRUD catalog editor: university → college → school → course → course unit."""
    # ── Level 0: Universities ──
    uni_rows = get_universities_for_select()
    _catalog_section(
        "University", "🏛️", uni_rows, "cat_uni",
        on_add    = lambda n, ac, loc, desc: add_university(n, ac, loc, desc),
        on_edit   = lambda uid, n, ac, loc, desc: edit_university(uid, n, ac, loc, desc),
        on_delete = delete_university,
        add_fields_fn = lambda: (
            st.text_input("University name"),
            st.text_input("Acronym"),
            st.text_input("Location"),
            st.text_area("Description"),
        ),
        edit_fields_fn = lambda uid, name, *_: (
            st.text_input("University name", value=name, key=f"eu_n_{uid}"),
            st.text_input("Acronym", value=db_rows("SELECT acronym FROM universities WHERE id=?", (uid,))[0][0] or "", key=f"eu_ac_{uid}"),
            st.text_input("Location", value=db_rows("SELECT location FROM universities WHERE id=?", (uid,))[0][0] or "", key=f"eu_loc_{uid}"),
            st.text_area("Description", value=db_rows("SELECT description FROM universities WHERE id=?", (uid,))[0][0] or "", key=f"eu_desc_{uid}"),
        ),
    )
    st.divider()

    # ── Level 1: Colleges ──
    sel_uni = select_by_id("Select university to manage colleges", uni_rows, "cat_uni_sel")
    if not sel_uni:
        return
    college_rows = get_colleges_for_select(sel_uni)
    _catalog_section(
        "College / Faculty", "🏫", college_rows, f"cat_col_{sel_uni}",
        on_add    = lambda n: add_college(sel_uni, n),
        on_edit   = lambda cid, n: edit_college(cid, n),
        on_delete = delete_college,
        add_fields_fn  = lambda: (st.text_input("College / Faculty name"),),
        edit_fields_fn = lambda cid, name, *_: (st.text_input("College / Faculty name", value=name, key=f"ec_n_{cid}"),),
    )
    st.divider()

    # ── Level 2: Schools ──
    sel_col = select_by_id("Select college to manage schools", college_rows, f"cat_col_sel_{sel_uni}")
    if not sel_col:
        return
    school_rows = get_schools_for_select(sel_col)
    _catalog_section(
        "School / Department", "🏫", school_rows, f"cat_sch_{sel_col}",
        on_add    = lambda n: add_school(sel_col, n),
        on_edit   = lambda sid, n: edit_school(sid, n),
        on_delete = delete_school,
        add_fields_fn  = lambda: (st.text_input("School / Department name"),),
        edit_fields_fn = lambda sid, name, *_: (st.text_input("School / Department name", value=name, key=f"es_n_{sid}"),),
    )
    st.divider()

    # ── Level 3: Programmes ──
    sel_sch = select_by_id("Select school to manage programmes", school_rows, f"cat_sch_sel_{sel_col}")
    if not sel_sch:
        return
    prog_rows = get_programmes_for_select(sel_sch)
    _catalog_section(
        "Programme / Course", "📚", prog_rows, f"cat_prog_{sel_sch}",
        on_add    = lambda n, d: add_programme(sel_sch, n, int(d)),
        on_edit   = lambda pid, n, d: edit_programme(pid, n, int(d)),
        on_delete = delete_programme,
        add_fields_fn = lambda: (
            st.text_input("Programme name", placeholder="e.g. Bachelor of Science in Computer Science"),
            st.number_input("Duration (years)", min_value=1, max_value=7, value=3),
        ),
        edit_fields_fn = lambda pid, name, dur, *_: (
            st.text_input("Programme name", value=name, key=f"ep_n_{pid}"),
            st.number_input("Duration (years)", min_value=1, max_value=7, value=int(dur or 3), key=f"ep_d_{pid}"),
        ),
    )
    st.divider()

    # ── Level 4: Course units ──
    sel_prog = select_by_id("Select programme to manage course units", prog_rows, f"cat_prog_sel_{sel_sch}")
    if not sel_prog:
        return
    duration = next((r[2] for r in prog_rows if r[0] == sel_prog), 3) or 3
    unit_rows = db_rows(
        "SELECT id, code, name, credits, year_of_study, semester FROM course_units WHERE programme_id=? ORDER BY year_of_study, semester, code",
        (sel_prog,)
    )
    st.markdown("#### 📖 Course Units")
    if not unit_rows:
        st.caption("No course units yet.")
    for uid, code, name, credits, year, sem in unit_rows:
        with st.container(border=True):
            uc1, uc2 = st.columns([5, 2], vertical_alignment="center")
            uc1.markdown(
                f'<span class="up-code">{escape(code)}</span> <b>{escape(name)}</b>  '
                f'<span class="up-muted">{credits} cr · Year {year} · {semester_label(sem)}</span>',
                unsafe_allow_html=True,
            )
            toggle_key = f"cu_edit_{uid}"
            if uc2.button("✏️ Edit / 🗑 Delete", key=f"cu_btn_{uid}", use_container_width=True):
                st.session_state[toggle_key] = not st.session_state.get(toggle_key, False)
            if st.session_state.get(toggle_key):
                with st.form(f"cu_eform_{uid}"):
                    r1c1, r1c2 = st.columns(2)
                    new_code  = r1c1.text_input("Code",  value=code,  key=f"cu_code_{uid}")
                    new_name  = r1c2.text_input("Title", value=name,  key=f"cu_name_{uid}")
                    r2c1, r2c2, r2c3 = st.columns(3)
                    new_cred  = r2c1.number_input("Credits", min_value=0, value=int(credits or 3), key=f"cu_cr_{uid}")
                    new_year  = r2c2.selectbox("Year", list(range(1, duration + 1)), index=min(int(year or 1)-1, duration-1), key=f"cu_yr_{uid}")
                    new_sem   = r2c3.selectbox("Semester", [1, 2, 3], index=[1,2,3].index(int(sem or 1)), format_func=semester_label, key=f"cu_sem_{uid}")
                    cs, cd = st.columns(2)
                    if cs.form_submit_button("💾 Save", type="primary", use_container_width=True):
                        edit_course_unit(uid, new_code.strip(), new_name.strip(), int(new_cred), new_year, new_sem)
                        st.session_state.flash = f"Course unit {new_code} saved."
                        st.session_state[toggle_key] = False
                        st.rerun()
                    if cd.form_submit_button("🗑 Delete", use_container_width=True):
                        delete_course_unit(uid)
                        st.session_state.flash = f"Course unit {code} deleted."
                        st.session_state[toggle_key] = False
                        st.rerun()

    with st.expander("➕ Add new course unit"):
        with st.form("add_cu_form", clear_on_submit=True):
            ac1, ac2 = st.columns(2)
            new_code  = ac1.text_input("Course unit code", placeholder="e.g. CSC2107")
            new_title = ac2.text_input("Title", placeholder="e.g. Database Management Systems")
            bc1, bc2, bc3 = st.columns(3)
            new_cred  = bc1.number_input("Credits", min_value=0, value=3)
            new_year  = bc2.selectbox("Year of study", list(range(1, duration + 1)))
            new_sem   = bc3.selectbox("Semester", [1, 2, 3], format_func=semester_label)
            if st.form_submit_button("Add course unit", type="primary"):
                if new_code.strip() and new_title.strip():
                    add_course_unit(sel_prog, new_code.strip(), new_title.strip(), int(new_cred), new_year, new_sem)
                    st.session_state.flash = f"Course unit {new_code} added."
                    st.rerun()
                else:
                    st.error("Code and title are required.")


# ---------------------------------------------------------------------------
# Admin: main dashboard
# ---------------------------------------------------------------------------

def export_csv(rows, headers):
    """Return rows as a UTF-8 CSV bytes object."""
    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    w.writerows(rows)
    return buf.getvalue().encode()


def render_export_reports():
    st.markdown("#### Export reports")
    st.caption("Download as CSV or Excel (.xlsx).")

    col1, col2 = st.columns(2)

    with col1.container(border=True):
        st.markdown("**Students report**")
        st.caption("All registered students with reg number, phone, university, college and role.")
        if st.button("Prepare students export", key="exp_students"):
            hdrs = ["Email", "Student No.", "Phone", "Full Name", "Programme", "Year", "Verified", "University", "College", "Role", "Registered At"]
            rows = db_rows(
                """SELECT u.email, u.student_number, u.phone, u.full_name,
                          u.programme, u.year_of_study, u.verified,
                          univ.name, c.name, u.role, u.registered_at
                   FROM users u
                   LEFT JOIN universities univ ON univ.slug = u.university_slug
                   LEFT JOIN colleges c ON c.id = u.college_id
                   WHERE u.email != ?
                   ORDER BY u.email""",
                (ADMIN_EMAIL,)
            )
            bc1, bc2 = st.columns(2)
            bc1.download_button("⬇️ CSV", data=export_csv(rows, hdrs),
                file_name=f"students_{datetime.now():%Y-%m-%d}.csv", mime="text/csv", on_click="ignore")
            bc2.download_button("⬇️ Excel", data=_to_excel(rows, hdrs),
                file_name=f"students_{datetime.now():%Y-%m-%d}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")

    with col2.container(border=True):
        st.markdown("**Payments / Downloads report**")
        st.caption("Every payment record with student, course, amount and reference.")
        if st.button("Prepare payments export", key="exp_payments"):
            hdrs = ["Date", "Student", "University", "College", "School", "Course Code", "Course Name", "Amount (UGX)", "Reference", "Phone"]
            rows = db_rows(
                "SELECT downloaded_at, email, university, college, school, course_code, course_name, amount, payment_reference, phone FROM downloads ORDER BY downloaded_at DESC"
            )
            bc1, bc2 = st.columns(2)
            bc1.download_button("⬇️ CSV", data=export_csv(rows, hdrs),
                file_name=f"payments_{datetime.now():%Y-%m-%d}.csv", mime="text/csv", on_click="ignore")
            bc2.download_button("⬇️ Excel", data=_to_excel(rows, hdrs),
                file_name=f"payments_{datetime.now():%Y-%m-%d}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")

    col3, col4 = st.columns(2)

    with col3.container(border=True):
        st.markdown("**Papers report**")
        st.caption("All uploaded papers with university, college, course code and exam year.")
        if st.button("Prepare papers export", key="exp_papers"):
            hdrs = ["ID", "Course Code", "Exam Year", "File", "University", "College", "School", "Programme", "Uploaded At"]
            rows = db_rows(
                """SELECT p.id, p.course_code, p.year, p.file_name,
                          u.name, c.name, s.name, prog.name, p.uploaded_at
                   FROM papers p
                   LEFT JOIN course_units cu ON cu.id = p.course_unit_id
                   LEFT JOIN programmes prog ON prog.id = cu.programme_id
                   LEFT JOIN schools s ON s.id = prog.school_id
                   LEFT JOIN colleges c ON c.id = s.college_id
                   LEFT JOIN universities u ON u.id = c.university_id
                   ORDER BY p.id DESC"""
            )
            bc1, bc2 = st.columns(2)
            bc1.download_button("⬇️ CSV", data=export_csv(rows, hdrs),
                file_name=f"papers_{datetime.now():%Y-%m-%d}.csv", mime="text/csv", on_click="ignore")
            bc2.download_button("⬇️ Excel", data=_to_excel(rows, hdrs),
                file_name=f"papers_{datetime.now():%Y-%m-%d}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")

    with col4.container(border=True):
        st.markdown("**Revenue summary**")
        st.caption("Total revenue grouped by university and college.")
        if st.button("Prepare revenue export", key="exp_revenue"):
            hdrs = ["University", "College", "Sales", "Revenue (UGX)"]
            rows = db_rows(
                "SELECT university, college, COUNT(*) AS sales, SUM(amount) AS revenue"
                " FROM downloads GROUP BY university, college ORDER BY revenue DESC"
            )
            bc1, bc2 = st.columns(2)
            bc1.download_button("⬇️ CSV", data=export_csv(rows, hdrs),
                file_name=f"revenue_{datetime.now():%Y-%m-%d}.csv", mime="text/csv", on_click="ignore")
            bc2.download_button("⬇️ Excel", data=_to_excel(rows, hdrs),
                file_name=f"revenue_{datetime.now():%Y-%m-%d}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")


def render_catalog_sync():
    """Sync / Import tab — merge from source file or upload a JSON structure."""
    st.markdown("#### Sync catalog from built-in source file")
    st.info(
        "This merges the university/college/school/course structure from the bundled source file "
        "(`lib/UNIVERSITIES QNBANK.py`) into the database. "
        "**New items are added; existing items are updated; nothing is deleted.** "
        "Papers and admin-added entries are preserved.",
        icon="ℹ️",
    )

    # Dry-run preview
    if st.button("🔍 Preview changes (dry run)", key="catalog_dry_run"):
        conn = get_db_connection()
        cursor = conn.cursor()
        # Count what's already in DB
        db_unis   = {r[0] for r in cursor.execute("SELECT slug FROM universities").fetchall()}
        db_cols   = {(r[0], r[1]) for r in cursor.execute("SELECT university_id, name FROM colleges").fetchall()}
        db_schs   = {(r[0], r[1]) for r in cursor.execute("SELECT college_id, name FROM schools").fetchall()}
        db_units  = {(r[0], r[1]) for r in cursor.execute("SELECT programme_id, code FROM course_units").fetchall()}
        conn.close()
        source = CATALOG_SOURCE.build_catalog()
        new_unis_list, new_units_list = [], []
        for u in source:
            if u["slug"] not in db_unis:
                new_unis_list.append(u["name"])
            for _, _, prog in all_programmes(u):
                for unit in prog["course_units"]:
                    pass  # would need prog_id mapping for full preview
        updated_unis = [u["name"] for u in source if u["slug"] in db_unis]
        new_unis_count = len([u for u in source if u["slug"] not in db_unis])
        st.markdown(
            f"**{new_unis_count} new universities** will be added.  \n"
            f"**{len(updated_unis)} universities** will have their metadata updated.  \n"
            f"**0 entries will be deleted.**"
        )
        if new_unis_list:
            st.markdown("New universities: " + ", ".join(new_unis_list))

    if st.button("✅ Run sync now", type="primary", key="catalog_sync_run"):
        conn = get_db_connection()
        cursor = conn.cursor()
        counts = merge_catalog_from_source(cursor)
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('catalog_version', ?)",
            (str(CATALOG_VERSION),),
        )
        conn.commit()
        conn.close()
        audit_log(st.session_state.current_user, "catalog_sync",
                  f"+unis={counts['universities']} +cols={counts['colleges']} "
                  f"+schs={counts['schools']} +progs={counts['programmes']} +units={counts['course_units']}")
        st.success(
            f"Sync complete — "
            f"**{counts['universities']}** new universities, "
            f"**{counts['colleges']}** new colleges, "
            f"**{counts['schools']}** new schools, "
            f"**{counts['programmes']}** new programmes, "
            f"**{counts['course_units']}** new course units added."
        )
        st.cache_data.clear()

    st.divider()
    st.markdown("#### Import academic structure from JSON")
    st.caption(
        "Upload a JSON file in the same format as `build_catalog()` output "
        "(a list of university objects with nested colleges → schools → course units). "
        "This is useful when Makerere or another university publishes a new academic structure."
    )

    if st.button("📥 Show expected JSON format", key="show_json_fmt"):
        st.code(
            '''[
  {
    "slug": "makerere-university",
    "name": "Makerere University",
    "acronym": "MAK",
    "location": "Kampala",
    "description": "...",
    "colleges": [
      {
        "name": "College of Computing and Information Sciences",
        "schools": [
          {
            "name": "School of Computing and Informatics Technology",
            "units": [
              {"code": "BIT1101", "title": "Introduction to Computing", "credits": 3, "year": 1, "semester": 1}
            ]
          }
        ]
      }
    ]
  }
]''',
            language="json",
        )

    json_file = st.file_uploader("Upload JSON structure file", type=["json"], key="catalog_json_upload")
    if json_file:
        try:
            raw = json.loads(json_file.read().decode("utf-8"))
            if not isinstance(raw, list):
                st.error("JSON must be a list of university objects.")
            else:
                st.success(f"File parsed — {len(raw)} universities found. Click Import to merge.")
                if st.button("🚀 Import JSON into catalog", type="primary", key="catalog_json_import"):
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    counts = merge_catalog_from_source(cursor, source=raw)
                    conn.commit()
                    conn.close()
                    audit_log(st.session_state.current_user, "catalog_json_import",
                              f"file={json_file.name} +unis={counts['universities']} +units={counts['course_units']}")
                    st.success(
                        f"Import complete — "
                        f"**{counts['universities']}** new universities, "
                        f"**{counts['colleges']}** new colleges, "
                        f"**{counts['schools']}** new schools, "
                        f"**{counts['course_units']}** new course units."
                    )
                    st.cache_data.clear()
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            st.error(f"Could not parse JSON: {exc}")

    st.divider()
    st.markdown("#### Export current catalog as JSON")
    st.caption("Download the full database catalog as JSON for backup or editing.")
    if st.button("📤 Export catalog JSON", key="catalog_export_json"):
        catalog = load_catalog()
        # Strip internal DB ids before export
        def clean(obj):
            skip = {"id", "university_id", "college_id", "school_id", "programme_id"}
            if isinstance(obj, dict):
                return {k: clean(v) for k, v in obj.items() if k not in skip}
            if isinstance(obj, list):
                return [clean(i) for i in obj]
            return obj
        data = json.dumps(clean(catalog), indent=2, ensure_ascii=False).encode("utf-8")
        st.download_button(
            "⬇️ Download catalog.json", data=data,
            file_name=f"catalog_{datetime.now():%Y-%m-%d}.json", mime="application/json",
        )


def render_admin_notifications():
    st.markdown("#### Send a Notification")
    with st.form("send_notif_form", clear_on_submit=True):
        target = st.radio("Send to", ["All students", "One student"], horizontal=True, key="notif_target")
        to_email = None
        if target == "One student":
            to_email = st.text_input("Student email")
        title = st.text_input("Title", max_chars=120)
        body  = st.text_area("Message body")
        if st.form_submit_button("Send", type="primary"):
            if not title.strip():
                st.error("Title is required.")
            else:
                recipient = to_email.strip() if (target == "One student" and to_email) else None
                add_notification(recipient, title.strip(), body.strip())
                audit_log(st.session_state.current_user, "send_notification",
                          f"to={'all' if recipient is None else recipient} title={title[:60]}")
                st.success("Notification sent.")
    st.divider()
    st.markdown("#### Recent Notifications Sent")
    rows = db_rows(
        "SELECT id, COALESCE(to_email,'[all students]'), title, created_at FROM notifications ORDER BY created_at DESC LIMIT 50"
    )
    if rows:
        import pandas as pd
        df = pd.DataFrame(rows, columns=["ID", "Recipient", "Title", "Sent At"])
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.info("No notifications sent yet.")


def render_audit_log():
    st.markdown("#### Admin Activity Log")
    srch = st.text_input("Search audit log", placeholder="actor, action or detail…", key="audit_search")
    logs = get_audit_logs(limit=300, search=srch.strip())
    if not logs:
        st.info("No audit entries yet." if not srch else "No results for that search.")
        return
    import pandas as pd
    df = pd.DataFrame(
        [(l["created_at"][:16], l["actor"], l["action"], l["detail"] or "") for l in logs],
        columns=["Time", "Actor", "Action", "Detail"],
    )
    st.dataframe(df, use_container_width=True, hide_index=True)
    xlsx = _to_excel(df.values.tolist(), list(df.columns))
    st.download_button("⬇️ Export audit log (.xlsx)", data=xlsx,
                       file_name=f"audit_log_{datetime.now():%Y-%m-%d}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def render_analytics_tab():
    import pandas as pd
    import altair as alt
    from datetime import datetime, timedelta

    st.markdown("#### Analytics Dashboard")

    # ── KPI row (today vs yesterday) ─────────────────────────────────────────
    today = datetime.utcnow().strftime("%Y-%m-%d")
    yest  = (datetime.utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")

    def day_count(table, date_col, day):
        rows = db_rows(f"SELECT COUNT(*) FROM {table} WHERE date({date_col}) = ?", (day,))
        return rows[0][0] if rows else 0

    def day_sum(col, day):
        rows = db_rows(f"SELECT COALESCE(SUM({col}),0) FROM downloads WHERE date(downloaded_at) = ?", (day,))
        return rows[0][0] if rows else 0

    dl_today   = day_count("downloads", "downloaded_at", today)
    dl_yest    = day_count("downloads", "downloaded_at", yest)
    rev_today  = day_sum("amount", today)
    rev_yest   = day_sum("amount", yest)
    reg_today  = day_count("users", "registered_at", today)
    reg_yest   = day_count("users", "registered_at", yest)

    kc = st.columns(3)
    kc[0].metric("Downloads today",       dl_today,            delta=dl_today - dl_yest)
    kc[1].metric("Revenue today (UGX)",   f"{rev_today:,.0f}", delta=f"{rev_today - rev_yest:+,.0f}")
    kc[2].metric("New registrations today", reg_today,         delta=reg_today - reg_yest)
    st.divider()

    # ── Downloads & revenue per day (last 30 days) ────────────────────────────
    rows_30 = db_rows(
        "SELECT date(downloaded_at) as day, COUNT(*) as downloads, COALESCE(SUM(amount),0) as revenue"
        " FROM downloads WHERE downloaded_at >= date('now','-30 days')"
        " GROUP BY day ORDER BY day"
    )
    if rows_30:
        df30 = pd.DataFrame(rows_30, columns=["day", "downloads", "revenue"])
        df30["day"] = pd.to_datetime(df30["day"])
        col_dl, col_rev = st.columns(2)
        with col_dl:
            st.markdown("**Downloads per day — last 30 days**")
            ch = (
                alt.Chart(df30)
                .mark_area(
                    line={"color": "var(--up-primary, #C00000)", "strokeWidth": 2},
                    color=alt.Gradient(
                        gradient="linear",
                        stops=[
                            alt.GradientStop(color="rgba(192,0,0,0.6)", offset=0),
                            alt.GradientStop(color="rgba(192,0,0,0.05)", offset=1),
                        ],
                        x1=0, x2=0, y1=1, y2=0,
                    ),
                )
                .encode(
                    x=alt.X("day:T", title=None, axis=alt.Axis(format="%b %d", labelAngle=-45)),
                    y=alt.Y("downloads:Q", title="Downloads"),
                    tooltip=[alt.Tooltip("day:T", title="Date", format="%b %d"), alt.Tooltip("downloads:Q", title="Downloads")],
                )
                .properties(height=200)
            )
            st.altair_chart(ch, use_container_width=True)
        with col_rev:
            st.markdown("**Revenue per day (UGX) — last 30 days**")
            ch2 = (
                alt.Chart(df30)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color="#C00000")
                .encode(
                    x=alt.X("day:T", title=None, axis=alt.Axis(format="%b %d", labelAngle=-45)),
                    y=alt.Y("revenue:Q", title="Revenue (UGX)"),
                    tooltip=[alt.Tooltip("day:T", title="Date", format="%b %d"), alt.Tooltip("revenue:Q", title="Revenue (UGX)", format=",.0f")],
                )
                .properties(height=200)
            )
            st.altair_chart(ch2, use_container_width=True)
    else:
        st.info("No download data yet — charts will appear once students start downloading papers.")

    # ── New registrations per day ─────────────────────────────────────────────
    reg_rows = db_rows(
        "SELECT date(registered_at) as day, COUNT(*) as regs"
        " FROM users WHERE registered_at IS NOT NULL AND registered_at >= date('now','-30 days')"
        " GROUP BY day ORDER BY day"
    )
    if reg_rows:
        df_reg = pd.DataFrame(reg_rows, columns=["day", "regs"])
        df_reg["day"] = pd.to_datetime(df_reg["day"])
        st.markdown("**New registrations per day — last 30 days**")
        ch_reg = (
            alt.Chart(df_reg)
            .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color="#2255aa")
            .encode(
                x=alt.X("day:T", title=None, axis=alt.Axis(format="%b %d", labelAngle=-45)),
                y=alt.Y("regs:Q", title="New students"),
                tooltip=[alt.Tooltip("day:T", title="Date", format="%b %d"), alt.Tooltip("regs:Q", title="Registrations")],
            )
            .properties(height=160)
        )
        st.altair_chart(ch_reg, use_container_width=True)

    st.divider()

    # ── Most downloaded courses & by university ───────────────────────────────
    course_rows = db_rows(
        "SELECT COALESCE(NULLIF(d.course_name,''), p.course_code, 'Unknown') as course,"
        "       COUNT(*) as cnt"
        " FROM downloads d LEFT JOIN papers p ON p.id = d.paper_id"
        " GROUP BY course ORDER BY cnt DESC LIMIT 12"
    )
    uni_rows = db_rows(
        "SELECT COALESCE(NULLIF(university,''), 'Unknown') as uni, COUNT(*) as cnt"
        " FROM downloads GROUP BY uni ORDER BY cnt DESC LIMIT 10"
    )
    col_c, col_u = st.columns(2)
    if course_rows:
        with col_c:
            st.markdown("**Most downloaded courses**")
            dfc = pd.DataFrame(course_rows, columns=["course", "downloads"])
            ch_c = (
                alt.Chart(dfc)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color="#C00000")
                .encode(
                    y=alt.Y("course:N", sort="-x", title=None),
                    x=alt.X("downloads:Q", title="Downloads"),
                    tooltip=["course:N", "downloads:Q"],
                )
                .properties(height=max(180, len(course_rows) * 26))
            )
            st.altair_chart(ch_c, use_container_width=True)
    if uni_rows:
        with col_u:
            st.markdown("**Downloads by university**")
            dfu = pd.DataFrame(uni_rows, columns=["university", "downloads"])
            ch_u = (
                alt.Chart(dfu)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color="#336699")
                .encode(
                    y=alt.Y("university:N", sort="-x", title=None),
                    x=alt.X("downloads:Q", title="Downloads"),
                    tooltip=["university:N", "downloads:Q"],
                )
                .properties(height=max(180, len(uni_rows) * 26))
            )
            st.altair_chart(ch_u, use_container_width=True)

    st.divider()

    # ── Most active students ──────────────────────────────────────────────────
    student_rows = db_rows(
        "SELECT d.email, COUNT(*) as downloads, COALESCE(SUM(d.amount),0) as spent,"
        "       MAX(d.downloaded_at) as last_active"
        " FROM downloads d GROUP BY d.email ORDER BY downloads DESC LIMIT 15"
    )
    if student_rows:
        st.markdown("**Most active students**")
        df_s = pd.DataFrame(student_rows, columns=["Email", "Downloads", "Total Spent (UGX)", "Last Active"])
        df_s["Total Spent (UGX)"] = df_s["Total Spent (UGX)"].map(lambda x: f"{x:,.0f}")
        df_s["Last Active"] = pd.to_datetime(df_s["Last Active"]).dt.strftime("%Y-%m-%d %H:%M")
        st.dataframe(df_s, use_container_width=True, hide_index=True)


def render_admin_upload():
    hero("Admin Dashboard", "Manage papers, catalog, students, payments and backups.", compact=True)

    # Quick stats bar
    catalog = load_catalog()
    programmes = [p for u in catalog for _, _, p in all_programmes(u)]
    total_papers  = db_rows("SELECT COUNT(*) FROM papers")[0][0]
    total_users   = db_rows("SELECT COUNT(*) FROM users")[0][0]
    total_revenue = db_rows("SELECT COALESCE(SUM(amount),0) FROM downloads")[0][0]
    total_payments = db_rows("SELECT COUNT(*) FROM downloads")[0][0]
    mc = st.columns(5)
    mc[0].metric("Universities",  len(catalog))
    mc[1].metric("Papers",        f"{total_papers:,}")
    mc[2].metric("Students",      f"{total_users:,}")
    mc[3].metric("Payments",      f"{total_payments:,}")
    mc[4].metric("Revenue",       format_price(total_revenue))
    st.divider()

    analytics_tab, papers_tab, mature_tab, law_tab, catalog_tab, students_tab, downloads_tab, reports_tab, notif_tab, audit_tab, backup_tab = st.tabs(
        ["📈 Analytics", "📄 Papers", *ADMIN_EXAM_PAGES, "🗂️ Catalog", "👥 Students", "💳 Downloads", "📊 Reports", "🔔 Notifications", "🔍 Audit Log", "💾 Backup"]
    )

    with analytics_tab:
        render_analytics_tab()

    with papers_tab:
        render_admin_papers_tab()

    papers = available_papers()
    with mature_tab:
        render_applicant_exams("mature", papers, set())
    with law_tab:
        render_applicant_exams("law", papers, set())

    with catalog_tab:
        cat_add_tab, cat_edit_tab, cat_sync_tab = st.tabs(["➕ Add College / School", "✏️ Edit Catalog", "🔄 Sync / Import"])
        with cat_add_tab:
            st.markdown("#### Add a College or School to an existing university")
            uni_rows = get_universities_for_select()
            add_uni_sel = select_by_id("University", uni_rows, "quick_add_uni_sel")
            if add_uni_sel:
                ca, cb = st.columns(2)
                with ca.form("quick_add_college", clear_on_submit=True):
                    st.markdown("**Add College / Faculty**")
                    cname = st.text_input("College / Faculty name")
                    if st.form_submit_button("Add College", type="primary"):
                        if cname.strip():
                            add_college(add_uni_sel, cname.strip())
                            st.session_state.flash = f"College '{cname}' added."
                            st.rerun()
                        else:
                            st.error("Enter a name.")
                col_rows = get_colleges_for_select(add_uni_sel)
                add_col_sel = select_by_id("College (to add school under)", col_rows, "quick_add_col_sel")
                if add_col_sel:
                    with cb.form("quick_add_school", clear_on_submit=True):
                        st.markdown("**Add School / Department**")
                        sname = st.text_input("School / Department name")
                        if st.form_submit_button("Add School", type="primary"):
                            if sname.strip():
                                add_school(add_col_sel, sname.strip())
                                st.session_state.flash = f"School '{sname}' added."
                                st.rerun()
                            else:
                                st.error("Enter a name.")
        with cat_edit_tab:
            st.caption("Full hierarchy editor — add, edit or delete universities, colleges, schools, courses and course units.")
            render_catalog_editor()

        with cat_sync_tab:
            render_catalog_sync()

    with students_tab:
        render_db_users()

    with downloads_tab:
        render_admin_payments()
        st.divider()
        render_db_payments()

    with reports_tab:
        render_export_reports()

    with notif_tab:
        render_admin_notifications()

    with audit_tab:
        render_audit_log()

    with backup_tab:
        render_db_backup()


# ---------------------------------------------------------------------------
# Sign in, registration and verification screens
# ---------------------------------------------------------------------------

def start_verification(email, channel):
    """Send a code and move to the verification screen; the outcome is shown there after the rerun."""
    ok, message, shown_code = issue_verification_code(email, channel)
    st.session_state.pending_verification = email
    if ok:
        st.session_state.dev_code = shown_code
        st.session_state.auth_notice = message
    else:
        st.session_state.auth_error = message
    st.rerun()


def render_verification_screen(email):
    st.subheader("Verify your account")
    st.write(f"Enter the 6-digit code sent for **{email}**. Codes expire after {CODE_TTL_SECONDS // 60} minutes.")
    if st.session_state.get("dev_code"):
        st.info(
            f"Development mode: no email or SMS provider is configured, so the code is shown here: **{st.session_state.dev_code}**"
        )
    with st.form("verify_form"):
        code = st.text_input("Verification code", max_chars=6)
        if st.form_submit_button("Verify"):
            ok, message = confirm_verification_code(email, code)
            if ok:
                st.session_state.pending_verification = None
                st.session_state.dev_code = None
                st.session_state.logged_in = True
                st.session_state.current_user = email
                st.session_state.flash = "Your account is verified. Welcome to UNIPAST!"
                st.rerun()
            else:
                st.error(message)

    cols = st.columns(3)
    if cols[0].button("Send code by email"):
        start_verification(email, "email")
    if get_user_phone(email) and cols[1].button("Send code by SMS"):
        start_verification(email, "sms")
    if cols[2].button("Back to sign in"):
        st.session_state.pending_verification = None
        st.session_state.dev_code = None
        st.rerun()


def leave_password_reset():
    st.session_state.reset_mode = False
    st.session_state.reset_email = None
    st.session_state.reset_step = 1
    st.session_state.reset_otp_verified = False
    st.session_state.dev_code = None
    st.rerun()


def send_reset_code(email, channel):
    ok, message, shown_code = issue_verification_code(email, channel, purpose="reset")
    if ok:
        st.session_state.reset_email = email
        st.session_state.dev_code = shown_code
        st.session_state.auth_notice = message
    else:
        st.session_state.auth_error = message
    st.rerun()


def _reset_stepper(current):
    """Render a 3-step progress bar for the reset flow."""
    labels = ["Forgot password", "Enter OTP", "Reset password"]
    cols = st.columns(3)
    for i, (col, label) in enumerate(zip(cols, labels), start=1):
        done   = i < current
        active = i == current
        if done:
            colour, icon = "#009900", "✓"
        elif active:
            colour, icon = "#C00000", str(i)
        else:
            colour, icon = "#aaaaaa", str(i)
        col.markdown(
            f"""<div style="display:flex;align-items:center;gap:8px;padding:6px 0;">
              <div style="width:28px;height:28px;border-radius:50%;background:{colour};
                color:#fff;font-weight:700;font-size:.85rem;display:flex;
                align-items:center;justify-content:center;flex-shrink:0;">{icon}</div>
              <span style="font-size:.88rem;font-weight:{'700' if active else '400'};
                color:{colour};">{label}</span></div>""",
            unsafe_allow_html=True,
        )
    st.divider()


def render_password_reset_screen():
    step  = st.session_state.get("reset_step", 1)
    email = st.session_state.get("reset_email")

    # ── Step 1: Forgot password — collect email ──────────────────────────
    if step == 1:
        _reset_stepper(1)
        st.markdown("### Forgot your password?")
        st.write("Enter your email address and we will send you a one-time code to reset your password.")
        with st.form("forgot_password_form"):
            entered = st.text_input("Email address", placeholder="student@example.com").strip().lower()
            available = []
            if email_delivery_configured() or dev_mode():
                available.append("Email")
            if sms_delivery_configured() or dev_mode():
                available.append("SMS")
            channel = st.radio(
                "Send my OTP by",
                available if available else ["Email"],
                horizontal=True,
            )
            submitted = st.form_submit_button("Send OTP →", type="primary", width="stretch")
            if submitted:
                if not EMAIL_PATTERN.match(entered):
                    st.error("Enter a valid email address, e.g. student@example.com.")
                elif entered == ADMIN_EMAIL:
                    st.error("The admin password cannot be reset here.")
                else:
                    ok, message, shown_code = issue_verification_code(entered, channel.lower(), purpose="reset")
                    if ok:
                        st.session_state.reset_email = entered
                        st.session_state.reset_step  = 2
                        st.session_state.dev_code    = shown_code
                        st.session_state.auth_notice = message
                    else:
                        st.error(message)
                    st.rerun()
        st.button("← Back to sign in", type="tertiary", on_click=leave_password_reset)

    # ── Step 2: Enter OTP ────────────────────────────────────────────────
    elif step == 2 and email:
        _reset_stepper(2)
        st.markdown("### Enter your OTP")
        st.write(f"A 6-digit code was sent to **{email}**. It expires in {CODE_TTL_SECONDS // 60} minutes.")
        if st.session_state.get("dev_code"):
            st.info(f"Development mode — OTP: **{st.session_state.dev_code}**")
        with st.form("otp_form"):
            code = st.text_input("6-digit OTP", max_chars=6, placeholder="______")
            submitted = st.form_submit_button("Verify OTP →", type="primary", width="stretch")
            if submitted:
                # Peek at the code without consuming it (we consume it on password set)
                conn = get_db_connection()
                row = conn.execute(
                    "SELECT code_hash, expires_at, attempts FROM verification_codes WHERE email = ?", (email,)
                ).fetchone()
                conn.close()
                if not row:
                    st.error("Code not found or already used. Request a new one.")
                elif time.time() > row[1]:
                    st.error("This code has expired. Request a new one.")
                elif row[2] >= 5:
                    st.error("Too many wrong attempts. Request a new code.")
                elif not hmac.compare_digest(row[0], verification_code_hash(email, code.strip())):
                    conn2 = get_db_connection()
                    conn2.execute("UPDATE verification_codes SET attempts = attempts + 1 WHERE email = ?", (email,))
                    conn2.commit()
                    conn2.close()
                    st.error("Incorrect code. Try again.")
                else:
                    st.session_state.reset_step          = 3
                    st.session_state.reset_otp_verified  = True
                    st.session_state.dev_code            = None
                    st.rerun()

        resend_cols = st.columns([1, 1, 2])
        if resend_cols[0].button("Resend by email"):
            ok, msg, shown = issue_verification_code(email, "email", purpose="reset")
            if ok:
                st.session_state.dev_code = shown
                st.success(msg)
            else:
                st.error(msg)
        if get_user_phone(email) and resend_cols[1].button("Resend by SMS"):
            ok, msg, shown = issue_verification_code(email, "sms", purpose="reset")
            if ok:
                st.session_state.dev_code = shown
                st.success(msg)
            else:
                st.error(msg)
        st.button("← Back", type="tertiary", on_click=lambda: setattr(st.session_state, "reset_step", 1) or st.rerun())
        if st.button("← Cancel", type="tertiary", key="cancel_otp"):
            leave_password_reset()

    # ── Step 3: Reset password ───────────────────────────────────────────
    elif step == 3 and email and st.session_state.get("reset_otp_verified"):
        _reset_stepper(3)
        st.markdown("### Create a new password")
        st.write(f"OTP verified for **{email}**. Choose a strong new password.")
        with st.form("reset_password_form"):
            password = st.text_input("New password (at least 8 characters)", type="password")
            confirm  = st.text_input("Confirm new password", type="password")
            submitted = st.form_submit_button("Reset password ✓", type="primary", width="stretch")
            if submitted:
                if len(password) < 8:
                    st.error("Password must be at least 8 characters.")
                elif password != confirm:
                    st.error("Passwords do not match.")
                else:
                    # OTP was verified in step 2; just update the password directly
                    conn = get_db_connection()
                    conn.execute("UPDATE users SET password = ? WHERE email = ?", (hash_password(password), email))
                    conn.execute("DELETE FROM verification_codes WHERE email = ?", (email,))
                    conn.commit()
                    conn.close()
                    st.session_state.auth_notice = "Password reset successfully. Please sign in with your new password."
                    leave_password_reset()
        st.button("← Cancel", type="tertiary", on_click=leave_password_reset)

    else:
        # Fallback: bad state, restart
        st.session_state.reset_step = 1
        st.rerun()



def _college_pickers(form_key_prefix):
    """University + college selectboxes for use inside a form. Returns (university_slug, college_id) or (None, None)."""
    unis = get_universities_for_select()
    uni_options = {r[0]: r[1] for r in unis}
    uni_id = st.selectbox(
        "Your university",
        [None] + list(uni_options),
        format_func=lambda uid: "-- Select your university --" if uid is None else uni_options[uid],
        key=f"{form_key_prefix}_uni",
    )
    if uni_id is None:
        return None, None
    colleges = [row for row in get_colleges_for_select(uni_id) if row[1] != MASTERS_COLLEGE]
    if st.session_state.get("login_type") == "masters":   # no college to choose
        conn = get_db_connection()
        slug_row = conn.execute("SELECT slug FROM universities WHERE id = ?", (uni_id,)).fetchone()
        conn.close()
        return (slug_row[0] if slug_row else None), next(
            (row[0] for row in get_colleges_for_select(uni_id) if row[1] == MASTERS_COLLEGE), None)
    if not colleges:
        st.caption("No colleges listed for this university yet.")
        return None, None
    col_options = {r[0]: r[1] for r in colleges}
    college_id = st.selectbox(
        "Your college / faculty",
        [None] + list(col_options),
        format_func=lambda cid: "-- Select your college --" if cid is None else col_options[cid],
        key=f"{form_key_prefix}_col",
    )
    uni_slug = next((r[0] for r in get_universities_for_select() if r[0] == uni_id), None)
    # get slug from DB
    conn = get_db_connection()
    slug_row = conn.execute("SELECT slug FROM universities WHERE id = ?", (uni_id,)).fetchone()
    conn.close()
    return (slug_row[0] if slug_row else None), college_id


USER_TYPES = {"student": "🎓 Bachelor's / Diploma", "masters": "📘 Master's", "mature": "🧑‍💼 Mature Entry", "law": "⚖️ Law Pre-Entry"}
APPLICANT_EXAMS = {"mature": "Mature Age Entry", "law": "Law Pre-Entry"}   # school names in the catalog


def is_masters():
    return not is_admin() and st.session_state.get("user_type") == "masters"


def is_applicant():
    return not is_admin() and st.session_state.get("user_type") in APPLICANT_EXAMS


def exam_universities(user_type):
    """[(university, college, school)] for every university offering this entry exam."""
    return [
        (uni, college, school)
        for uni in load_catalog()
        for college in uni["colleges"] if college["name"] == ENTRANCE_COLLEGE
        for school in college["schools"] if school["name"] == APPLICANT_EXAMS[user_type]
    ]


def _applicant_university_picker(user_type, key):
    names = {uni["slug"]: uni["name"] for uni, _, _ in exam_universities(user_type)}
    return st.selectbox(
        "University you are applying to", [None] + list(names),
        format_func=lambda slug: "-- Select a university --" if slug is None else names[slug], key=key,
    )


def render_exam_upload(user_type, school):
    """Admin: add a PDF to this entry exam without going through year and semester."""
    units = {unit["id"]: unit for programme in school["programmes"] for unit in programme["course_units"]}
    with st.form(f"exam_upload_{user_type}_{school['id']}", clear_on_submit=True):
        st.markdown("**Upload a past paper**")
        unit_id = st.selectbox("Paper", list(units), format_func=lambda uid: units[uid]["name"])
        exam_year = st.text_input("Examination year", placeholder="e.g. 2025").strip()
        uploaded = st.file_uploader("PDF", type=["pdf"])
        if not st.form_submit_button("📤 Upload paper", type="primary", width="stretch"):
            return
        if not unit_id or not exam_year or not uploaded:
            st.error("Choose the paper, enter the examination year and attach a PDF.")
            return
        data = uploaded.getvalue()
        if not data.startswith(b"%PDF"):
            st.error("That file is not a valid PDF.")
            return
        unit = units[unit_id]
        safe_year = re.sub(r"[^0-9A-Za-z-]", "-", exam_year)
        filename = f"{unit['code']}_{unit_id}_{safe_year}_{os.path.basename(uploaded.name).replace(' ', '_')}"
        with open(os.path.join(UPLOAD_DIR, filename), "wb") as handle:
            handle.write(data)
        meta = extract_pdf_metadata(data)
        save_paper_metadata(unit["code"], exam_year, filename, unit_id, page_count=meta.get("pages"),
                            file_size_kb=meta.get("size_kb"), pdf_title=meta.get("title"), pdf_date=meta.get("date"))
        load_catalog.clear()
        st.session_state.flash = f"Uploaded {unit['name']} ({exam_year})."
        st.rerun()


def render_applicant_exams(user_type, papers, purchased):
    """The entry exam papers: the only catalog page an applicant sees; the admin can also upload here."""
    exam = APPLICANT_EXAMS[user_type]
    hero(f"{exam} past papers", f"Choose a university. Each PDF costs UGX {ENTRANCE_PRICES[exam]:,}.", compact=True)
    offered = {uni["slug"]: (uni, college, school) for uni, college, school in exam_universities(user_type)}
    if not offered:
        st.info(f"No university has {exam} papers listed yet.")
        return
    mine, _ = get_user_college(st.session_state.current_user)
    slug = st.selectbox(
        "University", list(offered), index=list(offered).index(mine) if mine in offered else 0,
        format_func=lambda value: offered[value][0]["name"], key=f"applicant_uni_{user_type}",
    )
    uni, college, school = offered[slug]
    for programme in school["programmes"]:
        for unit in programme["course_units"]:
            render_course_unit_row(uni, college, school, programme, unit, papers, purchased)
    if is_admin():
        render_exam_upload(user_type, school)


def render_simple_registration():
    """Sign-up without a verification code: the email only has to look valid. The account works at once."""
    user_type = st.session_state.login_type
    applicant = user_type in APPLICANT_EXAMS
    with st.form("register_form"):
        email = st.text_input("Email address", placeholder="student@example.com").strip().lower()
        student_raw = "" if applicant else st.text_input("Student number", placeholder="e.g. 2100712345 or 21/U/12345")
        phone_raw = st.text_input("Phone number", placeholder="07XXXXXXXX or +2567XXXXXXXX")
        if applicant:
            university_slug, college_id = _applicant_university_picker(user_type, f"simple_reg_{user_type}"), None
        else:
            university_slug, college_id = _college_pickers("simple_reg")
        cols = st.columns(2)
        password = cols[0].text_input("Password (8+ characters)", type="password")
        confirm = cols[1].text_input("Confirm password", type="password")
        if st.form_submit_button("Create account", type="primary", width="stretch"):
            problem, student_number, phone = check_student_details(student_raw, phone_raw, need_student_number=not applicant)
            if not EMAIL_PATTERN.match(email):
                st.error("Enter a valid email address, e.g. student@example.com.")
            elif not university_slug:
                st.error("Please select your university.")
            elif not college_id and not applicant:
                st.error("Please select your college / faculty.")
            elif problem:
                st.error(problem)
            elif len(password) < 8:
                st.error("Password must be at least 8 characters.")
            elif password != confirm:
                st.error("Passwords do not match.")
            elif email == ADMIN_EMAIL or not register_user(email, password, phone, verified=True, student_number=student_number, university_slug=university_slug, college_id=college_id):
                st.error("This email is already registered. Please sign in.")
            else:
                st.session_state.logged_in = True
                st.session_state.current_user = email
                st.session_state.user_type = user_type
                st.session_state.flash = "Welcome to UNIPAST! Your account is ready."
                st.rerun()


def render_auth_screen():
    _, center, _ = st.columns([1, 2.4, 1])
    with center:
        hero("🎓 UNIPAST", f"Past examination papers from {len(load_catalog())} Ugandan universities. Sign in or create a free account to start revising.")
        if st.session_state.get("auth_notice"):
            st.success(st.session_state.auth_notice)
            st.session_state.auth_notice = None
        if st.session_state.get("auth_error"):
            st.error(st.session_state.auth_error)
            st.session_state.auth_error = None
        if st.session_state.pending_verification:
            render_verification_screen(st.session_state.pending_verification)
            return
        if st.session_state.reset_mode:
            render_password_reset_screen()
            return

        user_type = st.radio("Your level", list(USER_TYPES), format_func=USER_TYPES.get, horizontal=True, key="login_type")
        applicant = user_type in APPLICANT_EXAMS
        sign_in_tab, register_tab = st.tabs(["Sign in", "Create account"])
        with sign_in_tab:
            with st.form("sign_in_form"):
                identifier = st.text_input("Email, student number or phone number", placeholder="student@example.com, 2100712345 or 0772123456")
                email = email_for_login(identifier)
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign in", type="primary", width="stretch"):
                    status = authenticate(email, password) if email and password else "invalid"
                    if status in ("ok", "unverified"):
                        st.session_state.user_type = user_type
                    if status == "ok":
                        st.session_state.logged_in = True
                        st.session_state.current_user = email
                        st.rerun()
                    elif status == "unverified":
                        start_verification(email, "sms" if get_user_phone(email) and not email_delivery_configured() else "email")
                    elif status == "locked":
                        st.error(f"Too many failed sign-ins. Try again in {login_locked_for(email) // 60 + 1} minute(s), or reset your password.")
                    else:
                        st.error("Invalid sign-in details or password.")
            if st.button("Forgot your password?", type="tertiary"):
                st.session_state.reset_mode = True
                st.rerun()

        with register_tab:
            if not REQUIRE_EMAIL_VERIFICATION:
                render_simple_registration()
                return
            available = []
            if email_delivery_configured() or dev_mode():
                available.append("Email")
            if sms_delivery_configured() or dev_mode():
                available.append("SMS")
            if not available:
                st.info("New sign-ups open soon. Account verification by email is being set up — please check back later.")
                return
            if dev_mode():
                st.caption("🧪 Test mode: no email or SMS provider is set up, so verification codes appear on screen.")
            with st.form("register_form"):
                email = st.text_input("Email address", placeholder="student@example.com").strip().lower()
                student_raw = "" if applicant else st.text_input("Student number", placeholder="e.g. 2100712345 or 21/U/12345")
                phone_raw = st.text_input("Phone number", placeholder="07XXXXXXXX or +2567XXXXXXXX")
                if applicant:
                    university_slug, college_id = _applicant_university_picker(user_type, f"verif_reg_{user_type}"), None
                else:
                    university_slug, college_id = _college_pickers("verif_reg")
                cols = st.columns(2)
                password = cols[0].text_input("Password (8+ characters)", type="password")
                confirm = cols[1].text_input("Confirm password", type="password")
                channel = st.radio("Send my verification code by", available, horizontal=True)
                if st.form_submit_button("Create account", type="primary", width="stretch"):
                    problem, student_number, phone = check_student_details(student_raw, phone_raw, except_email=email, need_student_number=not applicant)
                    if not EMAIL_PATTERN.match(email):
                        st.error("Enter a valid email address, e.g. student@example.com.")
                    elif not university_slug:
                        st.error("Please select your university.")
                    elif not college_id and not applicant:
                        st.error("Please select your college / faculty.")
                    elif problem:
                        st.error(problem)
                    elif len(password) < 8:
                        st.error("Password must be at least 8 characters.")
                    elif password != confirm:
                        st.error("Passwords do not match.")
                    elif email == ADMIN_EMAIL or not register_user(email, password, phone, student_number=student_number, university_slug=university_slug, college_id=college_id):
                        st.error("This email is already registered. Please sign in.")
                    else:
                        st.session_state.user_type = user_type
                        start_verification(email, channel.lower())


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

def sign_out():
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def render_student_details_form(form_key, current_number="", current_phone="", button="Save"):
    """Student number + phone form (both required). Returns True once saved."""
    with st.form(form_key, border=False):
        raw_number = st.text_input("Student number", value=current_number, placeholder="e.g. 2100712345 or 21/U/12345")
        raw_phone = st.text_input("Phone number", value=current_phone, placeholder="07XXXXXXXX")
        if st.form_submit_button(button, type="primary", width="stretch"):
            problem, student_number, phone = check_student_details(raw_number, raw_phone, except_email=st.session_state.current_user)
            if problem:
                st.error(problem)
                return False
            set_student_details(st.session_state.current_user, student_number, phone)
            return True
    return False


def local_phone(phone):
    return "0" + phone[4:] if phone and phone.startswith("+256") else (phone or "")


def render_student_details_box():
    email = st.session_state.current_user
    with st.expander("👤 My details"):
        st.caption(f"Email: {email}")
        if render_student_details_form("my_details_form", get_student_number(email) or "", local_phone(get_user_phone(email))):
            st.session_state.flash = "Your details were saved."
            st.rerun()


def render_complete_profile():
    """Accounts created before student number and phone were required must add them before continuing."""
    hero("Complete your profile", "Your student number and phone number are now required. Add them once to continue.", compact=True)
    email = st.session_state.current_user
    _, center, _ = st.columns([1, 2, 1])
    with center:
        st.caption(f"Signed in as {email}")
        if render_student_details_form("complete_profile_form", get_student_number(email) or "", local_phone(get_user_phone(email)), "Save and continue"):
            st.session_state.flash = "Thanks! Your profile is complete."
            st.rerun()



# ---------------------------------------------------------------------------
# Bookmark helpers
# ---------------------------------------------------------------------------

def toggle_bookmark(paper_id):
    email = st.session_state.current_user
    conn = get_db_connection()
    row = conn.execute("SELECT id FROM bookmarks WHERE email = ? AND paper_id = ?", (email, paper_id)).fetchone()
    if row:
        conn.execute("DELETE FROM bookmarks WHERE email = ? AND paper_id = ?", (email, paper_id))
    else:
        conn.execute("INSERT INTO bookmarks (email, paper_id, bookmarked_at) VALUES (?, ?, ?)",
                     (email, paper_id, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def is_bookmarked(paper_id):
    email = st.session_state.current_user
    conn = get_db_connection()
    row = conn.execute("SELECT id FROM bookmarks WHERE email = ? AND paper_id = ?", (email, paper_id)).fetchone()
    conn.close()
    return row is not None

def get_bookmarks(email):
    conn = get_db_connection()
    rows = conn.execute(
        """SELECT b.paper_id, p.course_code, p.year, p.file_name, b.bookmarked_at
           FROM bookmarks b JOIN papers p ON p.id = b.paper_id
           WHERE b.email = ? ORDER BY b.bookmarked_at DESC""",
        (email,)
    ).fetchall()
    conn.close()
    return rows

def get_user_profile(email):
    conn = get_db_connection()
    row = conn.execute(
        "SELECT full_name, student_number, phone, university_slug, college_id, programme, year_of_study FROM users WHERE email = ?",
        (email,)
    ).fetchone()
    conn.close()
    if not row:
        return {}
    return {
        "full_name": row[0] or "",
        "student_number": row[1] or "",
        "phone": row[2] or "",
        "university_slug": row[3] or "",
        "college_id": row[4],
        "programme": row[5] or "",
        "year_of_study": row[6],
    }

def save_user_profile(email, full_name, programme, year_of_study):
    conn = get_db_connection()
    conn.execute(
        "UPDATE users SET full_name = ?, programme = ?, year_of_study = ? WHERE email = ?",
        (full_name.strip(), programme.strip(), year_of_study, email)
    )
    conn.commit()
    conn.close()

def get_college_name(college_id):
    if not college_id:
        return "—"
    conn = get_db_connection()
    row = conn.execute("SELECT name FROM colleges WHERE id = ?", (college_id,)).fetchone()
    conn.close()
    return row[0] if row else "—"

def get_university_name_from_slug(slug):
    if not slug:
        return "—"
    conn = get_db_connection()
    row = conn.execute("SELECT name FROM universities WHERE slug = ?", (slug,)).fetchone()
    conn.close()
    return row[0] if row else "—"


def get_programmes_for_college(college_id):
    """Return list of (id, name) for all programmes belonging to schools in this college."""
    if not college_id:
        return []
    conn = get_db_connection()
    rows = conn.execute(
        """SELECT p.id, p.name FROM programmes p
           JOIN schools s ON s.id = p.school_id
           WHERE s.college_id = ? ORDER BY p.name""",
        (college_id,),
    ).fetchall()
    conn.close()
    return [(r[0], r[1]) for r in rows]


def get_course_units_for_programme(college_id, programme_name):
    """Return (year, semester, code, name, credits) rows for a named programme in a college."""
    if not college_id or not programme_name:
        return []
    conn = get_db_connection()
    rows = conn.execute(
        """SELECT cu.year_of_study, cu.semester, cu.code, cu.name, cu.credits
           FROM course_units cu
           JOIN programmes p ON p.id = cu.programme_id
           JOIN schools s ON s.id = p.school_id
           WHERE s.college_id = ? AND LOWER(p.name) = LOWER(?)
           ORDER BY cu.year_of_study, cu.semester, cu.code""",
        (college_id, programme_name),
    ).fetchall()
    conn.close()
    return rows


# ---------------------------------------------------------------------------
# Recently viewed
# ---------------------------------------------------------------------------

def track_view(email, paper_id):
    if not email or not paper_id or is_admin():
        return
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO recently_viewed (email, paper_id, viewed_at) VALUES (?, ?, datetime('now'))"
        " ON CONFLICT(email, paper_id) DO UPDATE SET viewed_at = datetime('now')",
        (email, paper_id),
    )
    conn.commit()
    conn.close()


def get_recently_viewed(email, limit=12):
    rows = db_rows(
        "SELECT rv.paper_id, p.course_code, p.year, rv.viewed_at"
        " FROM recently_viewed rv JOIN papers p ON p.id = rv.paper_id"
        " WHERE rv.email = ? ORDER BY rv.viewed_at DESC LIMIT ?",
        (email, limit),
    )
    return [{"id": r[0], "code": r[1], "year": r[2], "viewed_at": r[3]} for r in rows]


def get_recently_downloaded(email, limit=12):
    rows = db_rows(
        "SELECT d.paper_id, d.course_code, d.course_name, d.downloaded_at"
        " FROM downloads d WHERE d.email = ? AND d.paper_id IS NOT NULL"
        " ORDER BY d.downloaded_at DESC LIMIT ?",
        (email, limit),
    )
    return [{"id": r[0], "code": r[1], "name": r[2], "downloaded_at": r[3]} for r in rows]


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------

def add_notification(to_email_or_none, title, body):
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO notifications (to_email, title, body, created_at) VALUES (?, ?, ?, datetime('now'))",
        (to_email_or_none, title, body),
    )
    conn.commit()
    conn.close()


def get_notifications(email, limit=30):
    """Notifications addressed to this user OR broadcast (to_email IS NULL)."""
    rows = db_rows(
        "SELECT id, title, body, is_read, created_at FROM notifications"
        " WHERE (to_email = ? OR to_email IS NULL) ORDER BY created_at DESC LIMIT ?",
        (email, limit),
    )
    return [{"id": r[0], "title": r[1], "body": r[2], "is_read": r[3], "created_at": r[4]} for r in rows]


def mark_notification_read(notif_id):
    conn = get_db_connection()
    conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
    conn.commit()
    conn.close()


def mark_all_notifications_read(email):
    conn = get_db_connection()
    conn.execute(
        "UPDATE notifications SET is_read = 1 WHERE (to_email = ? OR to_email IS NULL) AND is_read = 0",
        (email,),
    )
    conn.commit()
    conn.close()


def unread_notification_count(email):
    rows = db_rows(
        "SELECT COUNT(*) FROM notifications WHERE (to_email = ? OR to_email IS NULL) AND is_read = 0",
        (email,),
    )
    return rows[0][0] if rows else 0


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

def audit_log(actor, action, detail=""):
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO audit_logs (actor, action, detail, created_at) VALUES (?, ?, ?, datetime('now'))",
        (actor, action, detail),
    )
    conn.commit()
    conn.close()


def get_audit_logs(limit=200, search=""):
    if search:
        rows = db_rows(
            "SELECT id, actor, action, detail, created_at FROM audit_logs"
            " WHERE actor LIKE ? OR action LIKE ? OR detail LIKE ?"
            " ORDER BY created_at DESC LIMIT ?",
            (f"%{search}%", f"%{search}%", f"%{search}%", limit),
        )
    else:
        rows = db_rows(
            "SELECT id, actor, action, detail, created_at FROM audit_logs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
    return [{"id": r[0], "actor": r[1], "action": r[2], "detail": r[3], "created_at": r[4]} for r in rows]


# ---------------------------------------------------------------------------
# Role-based access
# ---------------------------------------------------------------------------

def get_user_role(email):
    if email == ADMIN_EMAIL:
        return "admin"
    rows = db_rows("SELECT role FROM users WHERE email = ?", (email,))
    return rows[0][0] if rows else "student"


def set_user_role(email, role):
    conn = get_db_connection()
    conn.execute("UPDATE users SET role = ? WHERE email = ?", (role, email))
    conn.commit()
    conn.close()


def is_lecturer():
    return get_user_role(st.session_state.current_user) in ("lecturer", "admin")


# ---------------------------------------------------------------------------
# Excel export helper
# ---------------------------------------------------------------------------

def _to_excel(rows, headers):
    """Return bytes of an Excel workbook with one sheet."""
    import io
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = openpyxl.Workbook()
    ws = wb.active
    hdr_fill = PatternFill(fill_type="solid", fgColor="C00000")
    hdr_font = Font(bold=True, color="FFFFFF")
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center")
    for ri, row in enumerate(rows, 2):
        for ci, val in enumerate(row, 1):
            ws.cell(row=ri, column=ci, value=val)
    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=8)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 50)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Student dashboard
# ---------------------------------------------------------------------------

def render_student_dashboard():
    email = st.session_state.current_user
    profile = get_user_profile(email)
    display_name = profile.get("full_name") or email.split("@")[0].title()

    hero(f"Welcome, {display_name}", "Your personal study hub — profile, papers, bookmarks and settings.", compact=True)

    unread = unread_notification_count(email)
    notif_label = f"🔔 Notifications ({unread})" if unread else "🔔 Notifications"
    tab_profile, tab_programme, tab_downloads, tab_bookmarks, tab_recent, tab_notif, tab_settings = st.tabs(
        ["👤 Profile", "📚 My Programme", "📥 Downloads", "🔖 Bookmarks", "🕐 Recent", notif_label, "⚙️ Settings"]
    )

    # ── Profile tab ──
    with tab_profile:
        col_avatar, col_info = st.columns([1, 3], gap="large")
        with col_avatar:
            initials = "".join(w[0].upper() for w in display_name.split()[:2]) or "?"
            st.markdown(
                f"""<div style="width:90px;height:90px;border-radius:50%;background:#C00000;
                display:flex;align-items:center;justify-content:center;
                font-size:2rem;font-weight:700;color:#fff;margin:8px auto 16px;">{initials}</div>""",
                unsafe_allow_html=True,
            )
        with col_info:
            uni_name    = get_university_name_from_slug(profile.get("university_slug"))
            college_name = get_college_name(profile.get("college_id"))
            year_label  = f"Year {profile['year_of_study']}" if profile.get("year_of_study") else "—"
            rows = [
                ("Full name",          display_name),
                ("Email",              email),
                ("Registration no.",   profile.get("student_number") or "—"),
                ("Phone",              local_phone(profile.get("phone")) or "—"),
                ("University",         uni_name),
                ("College / Faculty",  college_name),
                ("Programme",          profile.get("programme") or "—"),
                ("Year of study",      year_label),
            ]
            for label, value in rows:
                c1, c2 = st.columns([1.4, 2.6])
                c1.markdown(f"**{label}**")
                c2.markdown(value)
            st.divider()

        st.markdown("#### Edit profile")
        with st.form("dashboard_profile_form"):
            new_name = st.text_input("Full name", value=profile.get("full_name") or "", placeholder="e.g. Aisha Nakato")
            cur_prog = profile.get("programme") or ""
            college_progs = get_programmes_for_college(profile.get("college_id"))
            prog_names = [p[1] for p in college_progs]
            if prog_names:
                _opts = ["— select programme —"] + prog_names
                _idx = (prog_names.index(cur_prog) + 1) if cur_prog in prog_names else 0
                _sel = st.selectbox("Programme", _opts, index=_idx)
                new_prog = "" if _sel.startswith("—") else _sel
            else:
                new_prog = st.text_input("Programme", value=cur_prog,
                                         placeholder="e.g. Bachelor of Science in Computer Science")
            year_opts = ["—"] + [f"Year {y}" for y in range(1, 6)]
            cur_year  = f"Year {profile['year_of_study']}" if profile.get("year_of_study") else "—"
            new_year_label = st.selectbox("Year of study", year_opts,
                                          index=year_opts.index(cur_year) if cur_year in year_opts else 0)
            new_year = int(new_year_label.split()[-1]) if new_year_label != "—" else None
            if st.form_submit_button("Save profile", type="primary"):
                save_user_profile(email, new_name, new_prog, new_year)
                st.session_state.flash = "Profile updated."
                st.rerun()

        st.markdown("#### Update registration number & phone")
        if render_student_details_form("dashboard_details_form",
                                       profile.get("student_number") or "",
                                       local_phone(profile.get("phone") or "")):
            st.session_state.flash = "Details saved."
            st.rerun()

    # ── My Programme tab ──
    with tab_programme:
        _college_id  = profile.get("college_id")
        _prog_name   = profile.get("programme") or ""
        _year_now    = profile.get("year_of_study")

        if not _college_id or not _prog_name:
            st.info("Go to the **Profile** tab, set your programme and year of study, then come back here.")
        else:
            _units = get_course_units_for_programme(_college_id, _prog_name)
            if not _units:
                st.info(
                    f"No course units found for **{_prog_name}**. "
                    "The catalogue for your programme may not have been loaded yet — contact support."
                )
            else:
                st.markdown(f"### {_prog_name}")
                st.caption(f"{len(_units)} course units")
                # Group by year → semester
                _by_year: dict = {}
                for _yr, _sem, _code, _uname, _cr in _units:
                    _by_year.setdefault(_yr, {}).setdefault(_sem, []).append((_code, _uname, _cr))

                for _yr in sorted(_by_year):
                    _highlight = (_yr == _year_now)
                    _yr_label  = f"Year {_yr}" + (" ← your current year" if _highlight else "")
                    with st.expander(_yr_label, expanded=_highlight):
                        _sems = _by_year[_yr]
                        _sem_cols = st.columns(len(_sems))
                        for _col, _sem in zip(_sem_cols, sorted(_sems)):
                            with _col:
                                st.markdown(f"**Semester {_sem}**")
                                for _code, _uname, _cr in _sems[_sem]:
                                    _cr_txt = f" · {_cr} cr" if _cr else ""
                                    st.markdown(f"- `{_code}` {_uname}{_cr_txt}")

    # ── Downloads tab ──
    with tab_downloads:
        history = get_download_history(email)
        if not history:
            st.info("You have not unlocked any papers yet.")
            st.button("Browse papers →", type="primary", on_click=go_to, args=(NAV_BROWSE,))
        else:
            seen, rows = set(), []
            for university, college, school, course_code, course_name, amount, reference, phone, paid_at, paper_id in history:
                marker = paper_id if paper_id else (course_code, paid_at)
                if marker in seen:
                    continue
                seen.add(marker)
                rows.append((university, college, school, course_code, course_name, amount, reference, paid_at, paper_id))

            m1, m2 = st.columns(2)
            m1.metric("Papers unlocked", len(rows))
            m2.metric("Total spent", format_price(sum(r[5] for r in rows)))
            st.divider()

            for university, college, school, course_code, course_name, amount, reference, paid_at, paper_id in rows:
                paper = get_paper(paper_id) if paper_id else None
                bookmarked = is_bookmarked(paper_id) if paper_id else False
                with st.container(border=True):
                    c1, c2, c3, c4 = st.columns([4, 2.5, 1.2, 1.2], vertical_alignment="center")
                    title = f"{course_code} — {course_name}" + (f" ({paper['year']})" if paper else "")
                    c1.markdown(f"**{title}**  \n<span class='up-muted'>{escape(university)}</span>", unsafe_allow_html=True)
                    c2.caption(f"Paid {format_price(amount)} · {paid_at[:10]}")
                    if paper and os.path.exists(paper["path"]):
                        c3.button("📖 Read", key=f"dash_read_{paper_id}", type="primary",
                                  on_click=open_paper, args=(paper_id, university, college), width="stretch")
                    else:
                        c3.caption("Unavailable")
                    bm_label = "🔖" if bookmarked else "☆"
                    if paper_id:
                        c4.button(bm_label, key=f"dash_bm_{paper_id}",
                                  help="Remove bookmark" if bookmarked else "Bookmark this paper",
                                  on_click=toggle_bookmark, args=(paper_id,), width="stretch")

    # ── Bookmarks tab ──
    with tab_bookmarks:
        bookmarks = get_bookmarks(email)
        purchased = purchased_paper_ids(email)
        if not bookmarks:
            st.info("No bookmarks yet. Use the ☆ button on any paper you have unlocked.")
        else:
            st.markdown(f"**{len(bookmarks)} bookmarked paper{'s' if len(bookmarks) != 1 else ''}**")
            st.divider()
            for paper_id, course_code, paper_year, file_name, bookmarked_at in bookmarks:
                paper = get_paper(paper_id)
                with st.container(border=True):
                    c1, c2, c3 = st.columns([5, 2, 1.5], vertical_alignment="center")
                    c1.markdown(f"**{course_code} — {paper_year}**  \n<span class='up-muted'>{escape(file_name)}</span>",
                                unsafe_allow_html=True)
                    c2.caption(f"Bookmarked {bookmarked_at[:10]}")
                    if paper and os.path.exists(paper["path"]) and paper_id in purchased:
                        c3.button("📖 Read", key=f"bm_read_{paper_id}", type="primary",
                                  on_click=open_paper, args=(paper_id, "", ""), width="stretch")
                    else:
                        c3.caption("Unlock to read")
                    if c3.button("🗑 Remove", key=f"bm_del_{paper_id}", type="tertiary"):
                        toggle_bookmark(paper_id)
                        st.rerun()

    # ── Recent tab ──
    with tab_recent:
        viewed = get_recently_viewed(email)
        dled   = get_recently_downloaded(email)
        rc1, rc2 = st.columns(2)
        with rc1:
            st.markdown("#### Recently Viewed")
            if viewed:
                for item in viewed:
                    with st.container(border=True):
                        st.markdown(f'<span class="up-code">{escape(item["code"])}</span> · {item["year"]} paper', unsafe_allow_html=True)
                        st.caption(f"🕐 {item['viewed_at'][:16]}")
            else:
                st.info("No papers viewed yet.")
        with rc2:
            st.markdown("#### Recently Downloaded")
            if dled:
                for item in dled:
                    with st.container(border=True):
                        st.markdown(f'<span class="up-code">{escape(item["code"])}</span>', unsafe_allow_html=True)
                        st.caption(f"{item['name']}  ·  {item['downloaded_at'][:16]}")
            else:
                st.info("No downloads yet.")

    # ── Notifications tab ──
    with tab_notif:
        st.markdown("#### Notifications")
        notifs = get_notifications(email)
        if not notifs:
            st.info("You have no notifications.")
        else:
            if any(n["is_read"] == 0 for n in notifs):
                if st.button("Mark all as read", key="mark_all_read"):
                    mark_all_notifications_read(email)
                    st.rerun()
            for n in notifs:
                bg = "#1a1a1a" if n["is_read"] else "#1f0000"
                dot = "" if n["is_read"] else "🔴 "
                st.markdown(
                    f'<div style="background:{bg};border-radius:10px;padding:10px 14px;margin-bottom:8px;">'
                    f'<b>{dot}{escape(n["title"])}</b><br>'
                    f'<span style="font-size:.9rem;">{escape(n["body"])}</span><br>'
                    f'<span style="font-size:.78rem;color:#888;">{n["created_at"][:16]}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                if not n["is_read"]:
                    if st.button("Mark read", key=f"notif_read_{n['id']}"):
                        mark_notification_read(n["id"])
                        st.rerun()

    # ── Settings tab ──
    with tab_settings:
        st.markdown("#### Change password")
        with st.form("dashboard_pw_form"):
            current_pw = st.text_input("Current password", type="password")
            new_pw     = st.text_input("New password (8+ characters)", type="password")
            confirm_pw = st.text_input("Confirm new password", type="password")
            if st.form_submit_button("Update password", type="primary"):
                status = authenticate(email, current_pw)
                if status != "ok":
                    st.error("Current password is incorrect.")
                elif len(new_pw) < 8:
                    st.error("New password must be at least 8 characters.")
                elif new_pw != confirm_pw:
                    st.error("Passwords do not match.")
                else:
                    conn = get_db_connection()
                    conn.execute("UPDATE users SET password = ? WHERE email = ?", (hash_password(new_pw), email))
                    conn.commit()
                    conn.close()
                    st.session_state.flash = "Password changed successfully."
                    st.rerun()

        st.divider()
        st.markdown("#### Account")
        st.caption(f"Signed in as **{email}**")
        if st.button("Sign out", type="secondary"):
            sign_out()
            st.rerun()


def render_sidebar():
    with st.sidebar:
        st.markdown("## 🎓 UNIPAST")
        role = ("Administrator" if is_admin() else "Master's student" if is_masters() else
                f"{APPLICANT_EXAMS[st.session_state.user_type]} applicant" if is_applicant() else "Student")
        st.markdown(
            f'<div class="up-user">{role}<br><b>{escape(st.session_state.current_user)}</b></div>',
            unsafe_allow_html=True,
        )
        if not is_admin() and not is_applicant():
            render_student_details_box()
        options = [NAV_HOME, NAV_BROWSE, NAV_MINE, NAV_DASHBOARD] + (list(ADMIN_EXAM_PAGES) + [NAV_ADMIN] if is_admin() else [])
        if is_applicant():
            options = [NAV_HOME, NAV_MINE]
        st.radio("Navigate", options, key="nav", label_visibility="collapsed", on_change=close_paper)
        st.divider()
        price = ENTRANCE_PRICES[APPLICANT_EXAMS[st.session_state.user_type]] if is_applicant() else PRICE_PER_PAPER
        st.caption(f"💳 UGX {price:,} per paper · paid once")
        st.caption("🔒 Papers are read online in the app only. Downloading, printing and screenshots are blocked.")
        st.button("Sign out", on_click=sign_out, width="stretch")


init_db()

for key, default in {
    "logged_in": False,
    "user_type": "student",
    "current_user": None,
    "nav": NAV_HOME,
    "selected_university": None,
    "open_paper_id": None,
    "pending_payment": None,
    "search_query": "",
    "pending_verification": None,
    "reset_mode": False,
    "reset_email": None,
    "reset_step": 1,
    "reset_otp_verified": False,
    "dev_code": None,
    "auth_notice": None,
    "auth_error": None,
    "flash": None,
    "flash_error": None,
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

if not st.session_state.logged_in:
    render_auth_screen()
    st.stop()

keep_widget_state()
render_sidebar()

if not is_admin() and not is_applicant() and student_details_missing(st.session_state.current_user):
    render_complete_profile()
    st.stop()

if st.session_state.flash:
    st.toast(st.session_state.flash, icon="✅")
    st.session_state.flash = None
if st.session_state.flash_error:
    st.error(st.session_state.flash_error)
    st.session_state.flash_error = None

if st.session_state.open_paper_id:
    render_open_paper()
    st.stop()

if st.session_state.pending_payment:
    payment_dialog(st.session_state.pending_payment)

if st.session_state.nav == NAV_MINE:
    settle_open_payments(st.session_state.current_user)
current_papers = available_papers()
current_purchases = purchased_paper_ids(st.session_state.current_user)
section = st.session_state.nav
if is_applicant() and section != NAV_MINE:
    render_applicant_exams(st.session_state.user_type, current_papers, current_purchases)
elif is_admin() and section in ADMIN_EXAM_PAGES:
    render_applicant_exams(ADMIN_EXAM_PAGES[section], current_papers, current_purchases)
elif section == NAV_BROWSE:
    render_browse(current_papers, current_purchases)
elif section == NAV_MINE:
    render_my_downloads()
elif section == NAV_DASHBOARD and not is_admin():
    render_student_dashboard()
elif section == NAV_ADMIN and is_admin():
    render_admin_upload()
else:
    render_home(current_papers)
