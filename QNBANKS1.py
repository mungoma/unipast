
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

st.set_page_config(page_title="UNIPAST Past Papers Portal", page_icon="🎓", layout="wide")

# Makerere colours (the base theme lives in .streamlit/config.toml): a red/green/black band
# across the top, a hero banner and card styling.
st.markdown(
    """
<style>
  [data-testid="stHeader"] { border-top: 6px solid; border-image: linear-gradient(90deg, #111111 0 33.3%, #C00000 33.3% 66.6%, #009900 66.6% 100%) 1; }
  [data-testid="stMainBlockContainer"] { padding-top: 2.2rem; max-width: 1200px; }
  [data-testid="stMain"] h1 { color: #C00000; }
  [data-testid="stSidebar"] { border-right: 4px solid #C00000; }
  .up-hero { background: linear-gradient(120deg, #111111 0%, #2a0000 55%, #C00000 100%); color: #fff;
    border-radius: 14px; padding: 26px 30px; margin-bottom: 18px; }
  .up-hero h1 { color: #fff !important; margin: 0 0 6px; font-size: 2rem; padding: 0; }
  .up-hero p { margin: 0; opacity: .9; font-size: 1.02rem; }
  .up-hero.compact { padding: 16px 22px; }
  .up-hero.compact h1 { font-size: 1.45rem; }
  .up-crumbs { color: #555; font-size: .9rem; margin: 2px 0 10px; }
  .up-crumbs b { color: #C00000; }
  .up-step { font-size: 1.9rem; font-weight: 700; color: #C00000; line-height: 1; }
  .up-muted { color: #666; font-size: .88rem; }
  .up-code { font-family: ui-monospace, monospace; font-weight: 700; color: #007A00; }
  .up-user { background: #262626; border-radius: 10px; padding: 10px 12px; margin-bottom: 6px; font-size: .88rem; word-break: break-all; }
</style>
""",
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

PAYMENT_AMOUNT = 200
# UNIPAST_ENV=production (set in the Dockerfile) turns off everything meant only for local testing:
# verification codes are never shown on screen and the built-in admin password is refused.
PRODUCTION = os.environ.get("UNIPAST_ENV", "").strip().lower() == "production"
# Built-in admin login: admin@muk.com. Only a hash of its password is kept here. An ADMIN_EMAIL /
# ADMIN_PASSWORD environment variable on the server replaces it.
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@muk.com").strip().lower()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
ADMIN_PASSWORD_HASH = "pbkdf2_sha256$200000$9f605c4764071a427c884f76c00d1228$5c2c6138482ff45fc780b65ec8991eb9683c9c1095727de73e6c8824f35b682b"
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


def reseed_catalog(cursor):
    """Rebuild the university catalog from lib/UNIVERSITIES QNBANK.py.

    Users, papers and payments are kept; papers already linked to a course unit are re-linked by
    (university, course unit code). Items added through the admin page are replaced, so make
    permanent changes in lib/UNIVERSITIES QNBANK.py and bump its CATALOG_VERSION.

    That file has no programme level (University -> College/Faculty -> School/Department -> course units),
    so each school gets one programme with the school's name that holds its course units.
    """
    paper_links = []
    if table_exists(cursor, "programmes"):
        paper_links = cursor.execute(
            """
            SELECT papers.id, universities.slug, course_units.code
            FROM papers
            JOIN course_units ON course_units.id = papers.course_unit_id
            JOIN programmes ON programmes.id = course_units.programme_id
            JOIN schools ON schools.id = programmes.school_id
            JOIN colleges ON colleges.id = schools.college_id
            JOIN universities ON universities.id = colleges.university_id
            """
        ).fetchall()

    for table in ("course_units", "programmes", "schools", "colleges", "universities"):
        cursor.execute(f"DROP TABLE IF EXISTS {table}")
    cursor.execute(
        "CREATE TABLE universities (id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL, acronym TEXT, location TEXT, description TEXT)"
    )
    cursor.execute(
        "CREATE TABLE colleges (id INTEGER PRIMARY KEY AUTOINCREMENT, university_id INTEGER NOT NULL, name TEXT NOT NULL, FOREIGN KEY(university_id) REFERENCES universities(id))"
    )
    cursor.execute(
        "CREATE TABLE schools (id INTEGER PRIMARY KEY AUTOINCREMENT, college_id INTEGER NOT NULL, name TEXT NOT NULL, FOREIGN KEY(college_id) REFERENCES colleges(id))"
    )
    cursor.execute(
        "CREATE TABLE programmes (id INTEGER PRIMARY KEY AUTOINCREMENT, school_id INTEGER NOT NULL, name TEXT NOT NULL, duration_years INTEGER NOT NULL, FOREIGN KEY(school_id) REFERENCES schools(id))"
    )
    cursor.execute(
        "CREATE TABLE course_units (id INTEGER PRIMARY KEY AUTOINCREMENT, programme_id INTEGER NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL, credits INTEGER, year_of_study INTEGER NOT NULL, semester INTEGER NOT NULL, FOREIGN KEY(programme_id) REFERENCES programmes(id))"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_course_units_programme ON course_units(programme_id)")
    cursor.execute("UPDATE papers SET course_unit_id = NULL")

    for university in CATALOG_SOURCE.build_catalog():
        cursor.execute(
            "INSERT INTO universities (slug, name, acronym, location, description) VALUES (?, ?, ?, ?, ?)",
            (university["slug"], university["name"], university["acronym"], university["location"], university["description"]),
        )
        uni_id = cursor.lastrowid
        for college in university["colleges"]:
            cursor.execute("INSERT INTO colleges (university_id, name) VALUES (?, ?)", (uni_id, college["name"]))
            college_id = cursor.lastrowid
            for school in college["schools"]:
                cursor.execute("INSERT INTO schools (college_id, name) VALUES (?, ?)", (college_id, school["name"]))
                school_id = cursor.lastrowid
                programmes = list(school.get("programmes", []))
                if school["units"] or not programmes:
                    # Units listed straight under the school form a programme named after the school.
                    programmes.insert(0, {"name": school["name"], "units": school["units"]})
                for programme in programmes:
                    units = programme["units"]
                    cursor.execute(
                        "INSERT INTO programmes (school_id, name, duration_years) VALUES (?, ?, ?)",
                        (school_id, programme["name"], max([unit["year"] for unit in units], default=1)),
                    )
                    programme_id = cursor.lastrowid
                    cursor.executemany(
                        "INSERT INTO course_units (programme_id, code, name, credits, year_of_study, semester) VALUES (?, ?, ?, ?, ?, ?)",
                        [(programme_id, u["code"], u["title"], u["credits"], u["year"], u["semester"]) for u in units],
                    )

    for paper_id, slug, code in paper_links:
        row = cursor.execute(
            """
            SELECT course_units.id FROM course_units
            JOIN programmes ON programmes.id = course_units.programme_id
            JOIN schools ON schools.id = programmes.school_id
            JOIN colleges ON colleges.id = schools.college_id
            JOIN universities ON universities.id = colleges.university_id
            WHERE universities.slug = ? AND REPLACE(UPPER(course_units.code), ' ', '') = REPLACE(UPPER(?), ' ', '')
            """,
            (slug, code),
        ).fetchone()
        if row:
            cursor.execute("UPDATE papers SET course_unit_id = ? WHERE id = ?", (row[0], paper_id))


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS users (email TEXT PRIMARY KEY, password TEXT NOT NULL)")
    add_column_if_missing(cursor, "users", "phone", "TEXT")
    add_column_if_missing(cursor, "users", "student_number", "TEXT")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_student_number ON users(student_number) WHERE student_number IS NOT NULL")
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
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS paper_views (id INTEGER PRIMARY KEY AUTOINCREMENT, paper_id INTEGER NOT NULL, email TEXT NOT NULL, university TEXT NOT NULL, college TEXT NOT NULL, viewed_at TEXT NOT NULL)"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_paper_views_college ON paper_views(university, college)")
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS downloads (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL, university TEXT NOT NULL, college TEXT NOT NULL, school TEXT NOT NULL, course_code TEXT NOT NULL, course_name TEXT NOT NULL, amount INTEGER NOT NULL, payment_reference TEXT, phone TEXT, downloaded_at TEXT NOT NULL)"
    )
    add_column_if_missing(cursor, "downloads", "paper_id", "INTEGER")
    cursor.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    version = cursor.execute("SELECT value FROM meta WHERE key = 'catalog_version'").fetchone()
    if not version or int(version[0]) != CATALOG_VERSION:
        reseed_catalog(cursor)
        cursor.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('catalog_version', ?)", (str(CATALOG_VERSION),))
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


def check_student_details(student_raw, phone_raw, except_email=None):
    """Validate the required student number and phone. Returns (error or None, student_number, phone)."""
    student_number = normalize_student_number(student_raw)
    phone = normalize_phone(phone_raw)
    if not student_raw.strip():
        return "Enter your student number.", None, None
    if not student_number:
        return "Enter your student number as printed on your student ID, e.g. 2100712345 or 21/U/12345.", None, None
    if student_number_taken(student_number, except_email):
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


def register_user(email, password, phone, verified=False, student_number=None):
    """Create an account (unverified unless verified=True). An unverified account can be registered again (e.g. typo in phone)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    row = cursor.execute("SELECT verified FROM users WHERE email = ?", (email,)).fetchone()
    if row and row[0]:
        conn.close()
        return False
    if row:
        cursor.execute(
            "UPDATE users SET password = ?, phone = ?, verified = ?, student_number = ? WHERE email = ?",
            (hash_password(password), phone, int(verified), student_number, email),
        )
    else:
        cursor.execute(
            "INSERT INTO users (email, password, phone, verified, student_number) VALUES (?, ?, ?, ?, ?)",
            (email, hash_password(password), phone, int(verified), student_number),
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
    if login_locked_for(email):
        return "locked"
    admin_ok = hmac.compare_digest(password, ADMIN_PASSWORD) if ADMIN_PASSWORD else password_matches(ADMIN_PASSWORD_HASH, password)
    if email == ADMIN_EMAIL and admin_ok:
        record_login_result(email, True)
        return "ok"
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
# Papers and downloads
# ---------------------------------------------------------------------------

def save_paper_metadata(course_code, year, file_name, course_unit_id):
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO papers (course_code, year, file_name, course_unit_id, uploaded_at) VALUES (?, ?, ?, ?, ?)",
        (course_code, year, file_name, course_unit_id, datetime.now().isoformat()),
    )
    conn.commit()
    conn.close()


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
    row = conn.execute("SELECT id, course_code, year, file_name FROM papers WHERE id = ?", (paper_id,)).fetchone()
    conn.close()
    if not row:
        return None
    return {"id": row[0], "course_code": row[1], "year": row[2], "file_name": row[3], "path": os.path.join(UPLOAD_DIR, row[3])}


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
  #bar { height: 36px; box-sizing: border-box; background: #111827; color: #f9fafb; padding: 9px 12px;
    font-size: 13px; display: flex; justify-content: space-between; }
  #pages { height: calc(100% - 36px); overflow-y: auto; padding: 12px; box-sizing: border-box; }
  #pages canvas { display: block; margin: 0 auto 12px; max-width: 100%; background: #fff;
    box-shadow: 0 2px 8px rgba(0, 0, 0, .4); pointer-events: none; }
  #shield { position: fixed; inset: 36px 0 0 0; display: none; align-items: center; justify-content: center;
    background: #111827; color: #f9fafb; text-align: center; padding: 24px; font-size: 15px; line-height: 1.6; }
  body.concealed #shield { display: flex; }
  body.concealed #pages { visibility: hidden; }
  @media print { body { display: none !important; } }
</style></head>
<body class="concealed">
<div id="bar"><span>Protected reader &mdash; read only in UNIPAST</span><span id="status">Loading&hellip;</span></div>
<div id="pages"></div>
<div id="shield"><div><strong>Paper hidden</strong><br>Keep your mouse over this reader to continue reading.<br>
  <small>Screenshots and screen recording of papers are not allowed.</small></div></div>
<script>
(function () {
  // Pages arrive as watermarked images rendered on the server: the PDF itself never reaches the browser.
  const PAGES = __PAGES__;
  const statusLabel = document.getElementById('status');
  const pages = document.getElementById('pages');
  let topDoc = document;
  try { topDoc = window.parent.document; } catch (e) {}
  let hovering = false;
  let lockedUntil = 0;

  const conceal = () => document.body.classList.add('concealed');
  const refresh = () => {
    const visible = hovering && Date.now() >= lockedUntil && topDoc.hasFocus() && !topDoc.hidden;
    document.body.classList.toggle('concealed', !visible);
  };
  const lock = (ms) => {
    lockedUntil = Date.now() + ms;
    conceal();
    setTimeout(refresh, ms + 50);
  };
  const scrubClipboard = () => {
    try { navigator.clipboard.writeText('Screenshots of UNIPAST papers are not allowed.'); } catch (e) {}
  };
  const onKey = (event) => {
    const key = (event.key || '').toLowerCase();
    const combo = event.ctrlKey || event.metaKey;
    if (key === 'printscreen' || event.keyCode === 44) {
      event.preventDefault();
      scrubClipboard();
      lock(3000);
    } else if (key === 'meta' || key === 'os' || (event.metaKey && event.shiftKey)) {
      // Windows key (Win+Shift+S snipping) and macOS Cmd+Shift+3/4/5 screenshots.
      lock(2000);
    } else if (combo && ['p', 's', 'c', 'u'].includes(key)) {
      event.preventDefault();
      lock(1000);
    }
  };

  document.documentElement.addEventListener('mouseenter', () => { hovering = true; refresh(); });
  document.documentElement.addEventListener('mouseleave', () => { hovering = false; conceal(); });
  document.addEventListener('touchstart', () => { hovering = true; refresh(); }, { passive: true });
  [window, window.parent].forEach((target) => {
    try {
      target.addEventListener('blur', conceal);
      target.addEventListener('focus', refresh);
      target.addEventListener('beforeprint', conceal);
      target.addEventListener('keydown', onKey, true);
      target.addEventListener('keyup', onKey, true);
    } catch (e) {}
  });
  [document, topDoc].forEach((doc) => doc.addEventListener('visibilitychange', () => doc.hidden ? conceal() : refresh()));
  ['contextmenu', 'copy', 'cut', 'dragstart', 'selectstart'].forEach((name) =>
    document.addEventListener(name, (event) => event.preventDefault()));

  if (!PAGES.length) {
    statusLabel.textContent = 'This paper has no pages to show.';
    return;
  }
  const cssWidth = Math.min(pages.clientWidth - 24, 1000);
  let loaded = 0;
  PAGES.forEach((data) => {
    const canvas = document.createElement('canvas');
    canvas.style.width = cssWidth + 'px';
    pages.appendChild(canvas);
    const image = new Image();
    image.onload = () => {
      canvas.width = image.naturalWidth;
      canvas.height = image.naturalHeight;
      canvas.getContext('2d').drawImage(image, 0, 0);
      image.src = '';
      loaded += 1;
      statusLabel.textContent = loaded === PAGES.length ? PAGES.length + ' page(s)' : 'Loading page ' + loaded + ' of ' + PAGES.length;
    };
    image.src = 'data:image/jpeg;base64,' + data;
  });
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

NAV_HOME, NAV_BROWSE, NAV_MINE, NAV_ADMIN = "🏠 Home", "🏛️ Universities", "📚 My Papers", "🛠️ Admin"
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

def start_payment(pending):
    st.session_state.pending_payment = pending


def cancel_payment():
    st.session_state.pending_payment = None


@st.dialog("Unlock this paper", width="medium", on_dismiss=cancel_payment)
def payment_dialog(pending):
    st.markdown(f"**{pending['course_code']} — {pending['course_name']}**")
    st.caption(f"{pending['paper_year']} paper · {pending['university']}")
    st.markdown(f"## {format_price(PAYMENT_AMOUNT)}")
    merchant = os.environ.get("PAYMENT_MOMO_NUMBER")
    send_to = f" to **{merchant}**" if merchant else ""
    st.markdown(
        f"1. Send **{format_price(PAYMENT_AMOUNT)}**{send_to} with MTN MoMo or Airtel Money.\n"
        "2. Enter the number you paid from and the transaction ID from the confirmation SMS.\n"
        "3. The paper opens straight away and stays in **My Papers**, where you can read it online at any time."
    )
    saved_phone = get_user_phone(st.session_state.current_user) or ""
    if saved_phone.startswith("+256"):
        saved_phone = "0" + saved_phone[4:]
    with st.form("payment_form", border=False):
        phone = st.text_input("Mobile Money number", value=saved_phone, placeholder="07XXXXXXXX")
        reference = st.text_input("Transaction ID", placeholder="e.g. MP240612.1234.A56789")
        if st.form_submit_button(f"Confirm payment of {format_price(PAYMENT_AMOUNT)}", type="primary", width="stretch"):
            normalized = normalize_phone(phone)
            if not normalized:
                st.error("Enter a valid phone number, e.g. 0772123456.")
            elif len(reference.strip()) < 4:
                st.error("Enter the transaction ID from your Mobile Money confirmation SMS.")
            elif not get_paper(pending["paper_id"]):
                st.error("This paper is no longer available. Please contact the administrator.")
            else:
                record_download(
                    st.session_state.current_user, pending["university"], pending["college"], pending["school"],
                    pending["course_code"], pending["course_name"], PAYMENT_AMOUNT, reference.strip(), normalized,
                    pending["paper_id"],
                )
                st.session_state.pending_payment = None
                record_paper_view(pending["paper_id"], pending["university"], pending["college"])
                st.session_state.open_paper_id = pending["paper_id"]
                st.session_state.flash = "Payment recorded — your paper is open. You can find it again in My Papers."
                st.rerun()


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
                f'<span class="up-muted">{unit["credits"]} credit units · Year {unit["year"]}, {semester_label(unit["semester"])}</span>',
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
                    f"Pay {format_price(PAYMENT_AMOUNT)}", key=f"pay_{key_prefix}{unit['id']}", width="stretch",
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
    hero("Universities", "Choose your university, or search for a course unit code, course unit, course or university.", compact=True)
    st.text_input(
        "Search", key="search_query", label_visibility="collapsed",
        placeholder="🔍  Search e.g. BIT1101, Database Systems, Bachelor of Commerce, Gulu…",
    )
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
    st.button("← All universities", key="back_to_list", on_click=back_to_university_list, type="tertiary")
    hero(f"{uni['name']} ({uni['acronym']})", f"📍 {uni['location']} — {uni['description']}", compact=True)
    if not uni["colleges"]:
        st.info("No colleges or faculties have been added for this university yet.")
        return

    cols = st.columns(3)
    colleges = {c["id"]: c for c in uni["colleges"]}
    college = colleges[cols[0].selectbox("College / Faculty", list(colleges), format_func=lambda cid: colleges[cid]["name"], key=f"college_{uni['id']}")]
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
    hero(
        "Revise with real past papers",
        f"Past examination papers from {len(catalog)} Ugandan universities. Find your course unit, pay {format_price(PAYMENT_AMOUNT)} and start revising.",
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
        ("2", f"Pay {format_price(PAYMENT_AMOUNT)}", "Pay once per paper with MTN MoMo or Airtel Money."),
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
    head[1].button("See all →", type="tertiary", on_click=go_to, args=(NAV_BROWSE,), key="see_all_unis")
    render_university_grid(catalog[:6], "home_uni")


# ---------------------------------------------------------------------------
# Admin pages
# ---------------------------------------------------------------------------

def select_by_id(label, rows, key, format_row=lambda row: row[1]):
    """Selectbox over (id, name, ...) rows with a placeholder; returns the chosen id or None."""
    options = {row[0]: row for row in rows}
    choice = st.selectbox(label, [None] + list(options), format_func=lambda rid: "-- Select --" if rid is None else format_row(options[rid]), key=key)
    return choice


def render_paper_upload():
    catalog = load_catalog()
    unis = {u["id"]: u for u in catalog}
    cols = st.columns(2)
    uni = unis.get(cols[0].selectbox("University", list(unis), format_func=lambda uid: unis[uid]["name"], key="upload_uni"))
    colleges = {c["id"]: c for c in uni["colleges"]} if uni else {}
    college = colleges.get(cols[1].selectbox("College / Faculty", list(colleges), format_func=lambda cid: colleges[cid]["name"], key="upload_college"))
    schools = {s["id"]: s for s in college["schools"]} if college else {}
    school = schools.get(cols[0].selectbox("School / Department", list(schools), format_func=lambda sid: schools[sid]["name"], key="upload_school"))
    programmes = {p["id"]: p for p in school["programmes"]} if school else {}
    programme = programmes.get(cols[1].selectbox("Course", list(programmes), format_func=lambda pid: programmes[pid]["name"], key="upload_programme"))
    units = {u["id"]: u for u in programme["course_units"]} if programme else {}
    unit = units.get(st.selectbox(
        "Course unit",
        list(units),
        format_func=lambda unit_id: f"Year {units[unit_id]['year']} {semester_label(units[unit_id]['semester'])} — {units[unit_id]['code']} {units[unit_id]['name']}",
        key="upload_unit",
    ))
    with st.form("upload_paper_form", clear_on_submit=True):
        exam_year = st.text_input("Academic examination year", placeholder="e.g. 2024/2025")
        uploaded_file = st.file_uploader("Past paper (PDF only)", type=["pdf"])
        if st.form_submit_button("Upload paper", type="primary"):
            if not (unit and exam_year.strip() and uploaded_file):
                st.warning("Choose a course unit, enter the exam year, and attach a PDF before uploading.")
            elif not uploaded_file.getvalue().startswith(b"%PDF"):
                st.error("That file is not a valid PDF.")
            else:
                exam_year = exam_year.strip()
                safe_year = exam_year.replace("/", "-").replace("\\", "-")
                safe_filename = os.path.basename(uploaded_file.name).replace(" ", "_")
                clean_filename = f"{unit['code']}_{unit['id']}_{safe_year}_{safe_filename}"
                try:
                    with open(os.path.join(UPLOAD_DIR, clean_filename), "wb") as f:
                        f.write(uploaded_file.getbuffer())
                except OSError as exc:
                    st.error(f"Could not save the file in '{UPLOAD_DIR}': {exc.strerror}. Check that the folder is writable.")
                else:
                    save_paper_metadata(unit["code"], exam_year, clean_filename, unit["id"])
                    st.success(f"Paper uploaded for {unit['code']} ({exam_year}) — {uni['name']}.")
    if unit:
        papers = get_papers_for_unit(unit["id"], unit["code"])
        if papers:
            st.markdown("**Papers already uploaded for this course unit**")
            for paper in papers:
                st.write(f"• {paper['year']} — {paper['file_name']}")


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
               (SELECT COUNT(*) FROM downloads WHERE downloads.email = users.email)
        FROM users ORDER BY users.email
        """
    )
    rows = [row for row in rows if matches(query, *row[:3])]
    st.dataframe(
        [{"Email": e, "Student number": n or "—", "Phone": local_phone(p) or "—", "Verified": "✅" if v else "—", "Payments": c}
         for e, n, p, v, c in rows],
        hide_index=True, width="stretch",
    )
    email = pick_row("Edit a user", [row[0] for row in rows], "db_user_pick", lambda e: e)
    if not email:
        return
    _, number, phone, verified, payments = next(row for row in rows if row[0] == email)
    with st.form("db_edit_user"):
        st.markdown(f"**Edit {email}**")
        new_email = st.text_input("Email", value=email).strip().lower()
        cols = st.columns(2)
        new_number = cols[0].text_input("Student number", value=number or "")
        new_phone = cols[1].text_input("Phone number", value=local_phone(phone))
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
                    ("UPDATE users SET email = ?, student_number = ?, phone = ?, verified = ? WHERE email = ?",
                     (new_email, student_number, phone_value, int(new_verified), email)),
                    ("UPDATE downloads SET email = ? WHERE email = ?", (new_email, email)),
                    ("DELETE FROM login_failures WHERE email = ?", (email,)),
                    ("DELETE FROM verification_codes WHERE email = ?", (email,)),
                ])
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


def render_admin_upload():
    hero("Admin dashboard", "Upload papers, manage the database, review payments and edit the university catalog.", compact=True)
    upload_tab, database_tab, papers_tab, payments_tab, catalog_tab = st.tabs(
        ["📤 Upload paper", "🗄️ Database", "📄 Papers", "💳 Payments", "🗂️ Catalog"]
    )
    with upload_tab:
        render_paper_upload()
    with database_tab:
        render_admin_database()
    with papers_tab:
        render_admin_papers()
    with payments_tab:
        render_admin_payments()
    with catalog_tab:
        catalog = load_catalog()
        programmes = [p for u in catalog for _, _, p in all_programmes(u)]
        cols = st.columns(5)
        cols[0].metric("Universities", len(catalog))
        cols[1].metric("Colleges", sum(len(u["colleges"]) for u in catalog))
        cols[2].metric("Schools", sum(len(c["schools"]) for u in catalog for c in u["colleges"]))
        cols[3].metric("Courses", len(programmes))
        cols[4].metric("Course units", f"{sum(len(p['course_units']) for p in programmes):,}")
        st.caption("The catalog comes from lib/UNIVERSITIES QNBANK.py. Make permanent changes there and bump its CATALOG_VERSION; items added here are replaced when it reseeds.")
        with st.expander("Add a new university"):
            with st.form("add_university_form", clear_on_submit=True):
                uni_name = st.text_input("University Name")
                uni_acronym = st.text_input("Acronym")
                uni_location = st.text_input("Location")
                uni_description = st.text_area("Description")
                if st.form_submit_button("Create University"):
                    if uni_name and uni_location and uni_description:
                        add_university(uni_name, uni_acronym, uni_location, uni_description)
                        st.success(f"University '{uni_name}' added to the catalog.")
                    else:
                        st.warning("Provide name, location, and description.")
        with st.expander("Add colleges, schools, courses and course units", expanded=True):
            render_catalog_editor()


def render_catalog_editor():
    uni_id = select_by_id("University", get_universities_for_select(), "catalog_uni_select")
    if not uni_id:
        return
    with st.form("add_college_form", clear_on_submit=True):
        college_name = st.text_input("New College/Faculty Name")
        if st.form_submit_button("Create College/Faculty"):
            if college_name:
                add_college(uni_id, college_name)
                st.success(f"College/Faculty '{college_name}' added.")
            else:
                st.warning("Enter the college or faculty name.")

    college_id = select_by_id("College / Faculty", get_colleges_for_select(uni_id), "catalog_college_select")
    if not college_id:
        return
    with st.form("add_school_form", clear_on_submit=True):
        school_name = st.text_input("New School/Department Name")
        if st.form_submit_button("Create School/Department"):
            if school_name:
                add_school(college_id, school_name)
                st.success(f"School '{school_name}' added.")
            else:
                st.warning("Enter the school or department name.")

    school_id = select_by_id("School / Department", get_schools_for_select(college_id), "catalog_school_select")
    if not school_id:
        return
    with st.form("add_programme_form", clear_on_submit=True):
        programme_name = st.text_input("New Course Name", placeholder="e.g. Bachelor of Science in Computer Science")
        duration = st.number_input("Duration (years)", min_value=1, max_value=7, value=3)
        if st.form_submit_button("Create Course"):
            if programme_name:
                add_programme(school_id, programme_name, int(duration))
                st.success(f"Course '{programme_name}' added.")
            else:
                st.warning("Enter the course name.")

    programme_rows = get_programmes_for_select(school_id)
    programme_id = select_by_id("Course", programme_rows, "catalog_programme_select")
    if not programme_id:
        return
    duration = next(row[2] for row in programme_rows if row[0] == programme_id)
    with st.form("add_course_form", clear_on_submit=True):
        course_code = st.text_input("Course Unit Code")
        course_title = st.text_input("Course Unit Title")
        cols = st.columns(3)
        course_credits = cols[0].number_input("Credits", min_value=0, value=3)
        year_of_study = cols[1].selectbox("Year of study", list(range(1, duration + 1)))
        semester = cols[2].selectbox("Semester", [1, 2, 3], format_func=semester_label)
        if st.form_submit_button("Create Course Unit"):
            if course_code and course_title:
                add_course_unit(programme_id, course_code.strip(), course_title.strip(), int(course_credits), year_of_study, semester)
                st.success(f"Course unit '{course_code}' added to Year {year_of_study}, {semester_label(semester)}.")
            else:
                st.warning("Enter both a course code and title.")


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


def render_password_reset_screen():
    st.subheader("Reset your password")
    email = st.session_state.reset_email
    if not email:
        st.write("Enter the email address of your account and we will send you a code to reset your password.")
        with st.form("forgot_password_form"):
            entered = st.text_input("Email Address", placeholder="student@example.com").strip().lower()
            channel = st.radio("Send the code by", ["Email", "SMS"], horizontal=True)
            if st.form_submit_button("Send reset code"):
                if not EMAIL_PATTERN.match(entered):
                    st.error("Enter a valid email address.")
                elif entered == ADMIN_EMAIL:
                    st.error("The admin password cannot be reset here.")
                else:
                    send_reset_code(entered, channel.lower())
        if st.button("Back to sign in"):
            leave_password_reset()
        return

    st.write(f"Enter the 6-digit code sent for **{email}** and choose a new password. Codes expire after {CODE_TTL_SECONDS // 60} minutes.")
    if st.session_state.get("dev_code"):
        st.info(
            f"Development mode: no email or SMS provider is configured, so the code is shown here: **{st.session_state.dev_code}**"
        )
    with st.form("reset_password_form"):
        code = st.text_input("Reset code", max_chars=6)
        password = st.text_input("New password (at least 8 characters)", type="password")
        confirm = st.text_input("Confirm new password", type="password")
        if st.form_submit_button("Reset password"):
            if len(password) < 8:
                st.error("Password must be at least 8 characters.")
            elif password != confirm:
                st.error("Passwords do not match.")
            else:
                ok, message = confirm_verification_code(email, code, new_password=password)
                if ok:
                    st.session_state.auth_notice = message
                    leave_password_reset()
                else:
                    st.error(message)

    cols = st.columns(3)
    if cols[0].button("Resend code by email"):
        send_reset_code(email, "email")
    if get_user_phone(email) and cols[1].button("Resend code by SMS"):
        send_reset_code(email, "sms")
    if cols[2].button("Back to sign in"):
        leave_password_reset()


def render_simple_registration():
    """Sign-up without a verification code: the email only has to look valid. The account works at once."""
    with st.form("register_form"):
        email = st.text_input("Email address", placeholder="student@example.com").strip().lower()
        student_raw = st.text_input("Student number", placeholder="e.g. 2100712345 or 21/U/12345")
        phone_raw = st.text_input("Phone number", placeholder="07XXXXXXXX or +2567XXXXXXXX")
        cols = st.columns(2)
        password = cols[0].text_input("Password (8+ characters)", type="password")
        confirm = cols[1].text_input("Confirm password", type="password")
        if st.form_submit_button("Create account", type="primary", width="stretch"):
            problem, student_number, phone = check_student_details(student_raw, phone_raw)
            if not EMAIL_PATTERN.match(email):
                st.error("Enter a valid email address, e.g. student@example.com.")
            elif problem:
                st.error(problem)
            elif len(password) < 8:
                st.error("Password must be at least 8 characters.")
            elif password != confirm:
                st.error("Passwords do not match.")
            elif email == ADMIN_EMAIL or not register_user(email, password, phone, verified=True, student_number=student_number):
                st.error("This email is already registered. Please sign in.")
            else:
                st.session_state.logged_in = True
                st.session_state.current_user = email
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

        sign_in_tab, register_tab = st.tabs(["Sign in", "Create account"])
        with sign_in_tab:
            with st.form("sign_in_form"):
                identifier = st.text_input("Email, student number or phone number", placeholder="student@example.com, 2100712345 or 0772123456")
                email = email_for_login(identifier)
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Sign in", type="primary", width="stretch"):
                    status = authenticate(email, password) if email and password else "invalid"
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
                student_raw = st.text_input("Student number", placeholder="e.g. 2100712345 or 21/U/12345")
                phone_raw = st.text_input("Phone number", placeholder="07XXXXXXXX or +2567XXXXXXXX")
                cols = st.columns(2)
                password = cols[0].text_input("Password (8+ characters)", type="password")
                confirm = cols[1].text_input("Confirm password", type="password")
                channel = st.radio("Send my verification code by", available, horizontal=True)
                if st.form_submit_button("Create account", type="primary", width="stretch"):
                    problem, student_number, phone = check_student_details(student_raw, phone_raw, except_email=email)
                    if not EMAIL_PATTERN.match(email):
                        st.error("Enter a valid email address, e.g. student@example.com.")
                    elif problem:
                        st.error(problem)
                    elif len(password) < 8:
                        st.error("Password must be at least 8 characters.")
                    elif password != confirm:
                        st.error("Passwords do not match.")
                    elif email == ADMIN_EMAIL or not register_user(email, password, phone, student_number=student_number):
                        st.error("This email is already registered. Please sign in.")
                    else:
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


def render_sidebar():
    with st.sidebar:
        st.markdown("## 🎓 UNIPAST")
        role = "Administrator" if is_admin() else "Student"
        st.markdown(
            f'<div class="up-user">{role}<br><b>{escape(st.session_state.current_user)}</b></div>',
            unsafe_allow_html=True,
        )
        if not is_admin():
            render_student_details_box()
        options = [NAV_HOME, NAV_BROWSE, NAV_MINE] + ([NAV_ADMIN] if is_admin() else [])
        st.radio("Navigate", options, key="nav", label_visibility="collapsed", on_change=close_paper)
        st.divider()
        st.caption(f"💳 {format_price(PAYMENT_AMOUNT)} per paper, paid once")
        st.caption("🔒 Papers are read online in the app only. Downloading, printing and screenshots are blocked.")
        st.button("Sign out", on_click=sign_out, width="stretch")


init_db()

for key, default in {
    "logged_in": False,
    "current_user": None,
    "nav": NAV_HOME,
    "selected_university": None,
    "open_paper_id": None,
    "pending_payment": None,
    "search_query": "",
    "pending_verification": None,
    "reset_mode": False,
    "reset_email": None,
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

if not is_admin() and student_details_missing(st.session_state.current_user):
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

current_papers = available_papers()
current_purchases = purchased_paper_ids(st.session_state.current_user)
section = st.session_state.nav
if section == NAV_BROWSE:
    render_browse(current_papers, current_purchases)
elif section == NAV_MINE:
    render_my_downloads()
elif section == NAV_ADMIN and is_admin():
    render_admin_upload()
else:
    render_home(current_papers)
