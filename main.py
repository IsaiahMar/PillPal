"""PillPal - medication tracking for older adults and their caregivers.

Run locally:
    pip install -r requirements.txt
    python seed.py        # optional: create demo accounts with made-up data
    python main.py        # then open http://127.0.0.1:5000
"""

import os
import re
import secrets
from datetime import date, datetime, timedelta
from functools import wraps

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import db as database
from db import IntegrityError
from drugdata.labelcheck import check_label
from drugdata.lookup import search as search_drugs
from ml.predict import predict_today

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

try:  # load settings such as DATABASE_URL from a .env file (see .env.example)
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE_DIR, ".env"))
except ImportError:
    pass

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("PILLPAL_SECRET_KEY", "dev-only-change-me"),
    # SQLite file, used when DATABASE_URL is not set.
    DATABASE=os.environ.get("PILLPAL_DB", os.path.join(BASE_DIR, "instance", "pillpal.db")),
    # mysql://user:password@host:3306/dbname to use MySQL instead (set it in .env).
    DATABASE_URL=os.environ.get("DATABASE_URL") or None,
    # Reference photos of each pill. Kept out of static/ so only allowed people can see them.
    PHOTO_DIR=os.environ.get("PILLPAL_PHOTO_DIR", os.path.join(BASE_DIR, "instance", "pill_photos")),
    # Largest upload accepted (phone photos are usually 2-6 MB).
    MAX_CONTENT_LENGTH=15 * 1024 * 1024,
)

PHOTO_MAX_SIDE = 1000        # pixels; saved photos are shrunk to this size
MAX_IMPRINT_LENGTH = 40

# A dose counts as "missed" this many minutes after its scheduled time.
MISSED_AFTER_MINUTES = 60
# Show a "running low" warning when fewer than this many days of pills are left.
LOW_SUPPLY_DAYS = 7
MAX_TIMES_PER_DAY = 4
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


# ---------------------------------------------------------------- database

def connect_db():
    """A new connection to MySQL (if DATABASE_URL is set) or the SQLite file."""
    return database.connect(app.config["DATABASE"], app.config.get("DATABASE_URL"))


def using_mysql():
    return database.is_mysql(app.config.get("DATABASE_URL"))


def database_exists():
    """For SQLite: has the file been created yet? (A MySQL database is created by setup_mysql.py.)"""
    return using_mysql() or os.path.exists(app.config["DATABASE"])


def get_db():
    if "db" not in g:
        g.db = connect_db()
        upgrade_db_once(g.db)
    return g.db


_upgraded = set()


def upgrade_db_once(db):
    """Add columns that are newer than the database (e.g. pill photos), once per database."""
    key = app.config.get("DATABASE_URL") or app.config["DATABASE"]
    if key in _upgraded:
        return
    added = database.add_missing_columns(db)
    if added:
        app.logger.warning("Upgraded the database: added %s", ", ".join(added))
    _upgraded.add(key)


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Erase all data and create fresh tables (schema.sql or schema_mysql.sql)."""
    db = connect_db()
    with open(database.schema_path(app.config.get("DATABASE_URL")), encoding="utf-8") as f:
        db.executescript(f.read())
    db.close()
    _upgraded.discard(app.config.get("DATABASE_URL") or app.config["DATABASE"])


@app.cli.command("init-db")
def init_db_command():
    """Erase all data and create fresh tables."""
    init_db()
    print("Initialized the database.")


# ---------------------------------------------------------- auth & security

@app.before_request
def load_user_and_check_csrf():
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    if request.method == "POST":
        token = session.get("csrf_token")
        if not token or token != request.form.get("csrf_token"):
            abort(400, "Your form expired. Please go back and try again.")


@app.context_processor
def inject_helpers():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return {"csrf_token": session["csrf_token"]}


def login_required(role=None):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("login"))
            if role and g.user["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


# ----------------------------------------------------------------- helpers

@app.template_filter("time12")
def time12(hhmm):
    """'20:30' -> '8:30 PM' (easier to read than 24-hour time)."""
    return datetime.strptime(hhmm, "%H:%M").strftime("%I:%M %p").lstrip("0")


@app.template_global()
def pill_photo_url(med_id, filename):
    """URL of a medication's photo. Changes when the photo does, so browsers don't show an old one."""
    return url_for("pill_photo", med_id=med_id, v=filename[:8]) if filename else None


@app.template_filter("clock")
def clock(iso_ts):
    return datetime.fromisoformat(iso_ts).strftime("%I:%M %p").lstrip("0")


def todays_schedule(user_id):
    """Every dose the user should take today, with its status."""
    today = date.today()
    now = datetime.now()
    rows = get_db().execute(
        """
        SELECT m.id AS med_id, m.name, m.dose, m.instructions, m.pills_per_dose, m.pill_photo, m.imprint,
               m.pills_remaining, t.time_of_day, l.taken_at
        FROM medications m
        JOIN med_times t ON t.medication_id = m.id
        LEFT JOIN dose_logs l ON l.medication_id = m.id
             AND l.scheduled_date = ? AND l.scheduled_time = t.time_of_day
        WHERE m.user_id = ? AND m.active = 1
        ORDER BY t.time_of_day, m.name
        """,
        (today.isoformat(), user_id),
    ).fetchall()

    risks = miss_risks(user_id)
    doses = []
    for r in rows:
        due_at = datetime.combine(today, datetime.strptime(r["time_of_day"], "%H:%M").time())
        if r["taken_at"]:
            status = "taken"
        elif now > due_at + timedelta(minutes=MISSED_AFTER_MINUTES):
            status = "missed"
        elif now >= due_at:
            status = "due"
        else:
            status = "upcoming"
        risk = risks.get((r["med_id"], r["time_of_day"]), {})
        doses.append({**dict(r), "status": status,
                      "risk": risk.get("risk"),
                      # Only warn about doses that can still be taken.
                      "high_risk": risk.get("high", False) and status in ("upcoming", "due")})
    return doses


def miss_risks(user_id):
    """ML predictions for today's doses. Never lets a model problem break the dashboard."""
    try:
        return predict_today(get_db(), user_id)
    except Exception:
        app.logger.exception("Missed-dose model failed; showing dashboard without predictions")
        return {}


def medications_with_supply(user_id):
    db = get_db()
    meds = db.execute(
        "SELECT * FROM medications WHERE user_id = ? AND active = 1 ORDER BY name", (user_id,)
    ).fetchall()
    result = []
    for m in meds:
        times = [r["time_of_day"] for r in db.execute(
            "SELECT time_of_day FROM med_times WHERE medication_id = ? ORDER BY time_of_day", (m["id"],))]
        pills_per_day = m["pills_per_dose"] * max(len(times), 1)
        days_left = m["pills_remaining"] // pills_per_day
        result.append({**dict(m), "times": times, "days_left": days_left,
                       "low": days_left < LOW_SUPPLY_DAYS})
    return result


def patient_dashboard_context(patient):
    doses = todays_schedule(patient["id"])
    contacts = get_db().execute(
        "SELECT * FROM emergency_contacts WHERE user_id = ? ORDER BY id", (patient["id"],)
    ).fetchall()
    return {
        "patient": patient,
        "doses": doses,
        "meds": medications_with_supply(patient["id"]),
        "contacts": contacts,
        "taken_count": sum(d["status"] == "taken" for d in doses),
        "today": date.today(),
    }


def get_own_medication(med_id):
    med = get_db().execute(
        "SELECT * FROM medications WHERE id = ? AND user_id = ? AND active = 1",
        (med_id, g.user["id"]),
    ).fetchone()
    if med is None:
        abort(404)
    return med


def read_medication_form():
    """Validate the add/edit medication form. Returns (data, errors)."""
    f = request.form
    errors = []
    data = {
        "name": f.get("name", "").strip(),
        "dose": f.get("dose", "").strip(),
        "instructions": f.get("instructions", "").strip(),
        "imprint": " ".join(f.get("imprint", "").split()).upper(),
        "times": sorted({t for t in f.getlist("times") if t.strip()}),
    }
    if len(data["imprint"]) > MAX_IMPRINT_LENGTH:
        errors.append(f"The pill imprint can be at most {MAX_IMPRINT_LENGTH} characters.")
    if not data["name"]:
        errors.append("Please enter the medication name.")
    if not data["dose"]:
        errors.append("Please enter the dose (for example, 10 mg).")
    if not data["times"]:
        errors.append("Please choose at least one time to take it.")
    if any(not TIME_RE.match(t) for t in data["times"]):
        errors.append("One of the times is not valid.")
    for field, label in (("pills_per_dose", "Pills per dose"), ("pills_remaining", "Pills on hand")):
        try:
            data[field] = int(f.get(field, ""))
            if data[field] < 0 or (field == "pills_per_dose" and data[field] == 0):
                raise ValueError
        except ValueError:
            errors.append(f"{label} must be a whole number.")
    return data, errors


# --------------------------------------------------------- pill photos

class PhotoError(ValueError):
    pass


def read_pill_photo():
    """The uploaded pill photo as clean JPEG bytes, or None if no photo was chosen.

    The image is decoded and saved again with Pillow, which checks it really is a picture,
    turns it the right way up, shrinks it, and drops hidden data such as GPS location."""
    upload = request.files.get("pill_photo")
    if upload is None or not upload.filename:
        return None
    from io import BytesIO

    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        with Image.open(upload.stream) as img:
            if img.width * img.height > 50_000_000:
                raise PhotoError("That photo is too large. Please take a new one.")
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
            out = BytesIO()
            img.save(out, "JPEG", quality=85)       # no EXIF is written
            return out.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise PhotoError("That file isn't a photo we can read. Please choose a JPG or PNG picture.")


def photo_path(filename):
    return os.path.join(app.config["PHOTO_DIR"], filename)


def save_pill_photo(med_id, jpeg_bytes, old_filename=None):
    """Store a new photo for a medication and delete the one it replaces."""
    os.makedirs(app.config["PHOTO_DIR"], exist_ok=True)
    filename = f"{secrets.token_hex(16)}.jpg"
    with open(photo_path(filename), "wb") as f:
        f.write(jpeg_bytes)
    get_db().execute("UPDATE medications SET pill_photo = ? WHERE id = ?", (filename, med_id))
    delete_photo_file(old_filename)
    return filename


def delete_photo_file(filename):
    if filename and re.fullmatch(r"[0-9a-f]{32}\.jpg", filename):
        try:
            os.remove(photo_path(filename))
        except FileNotFoundError:
            pass


def can_view_patient(patient_id):
    """The patient themself, a linked caregiver, or a linked doctor."""
    if g.user is None:
        return False
    if g.user["id"] == patient_id:
        return True
    db = get_db()
    if g.user["role"] == "caregiver":
        return db.execute("SELECT 1 FROM caregiver_links WHERE caregiver_id = ? AND patient_id = ?",
                          (g.user["id"], patient_id)).fetchone() is not None
    if g.user["role"] == "doctor":
        return db.execute("SELECT 1 FROM doctor_links WHERE doctor_id = ? AND patient_id = ?",
                          (g.user["id"], patient_id)).fetchone() is not None
    return False


@app.errorhandler(413)
def upload_too_large(_err):
    flash("That photo is too large (over 15 MB). Please take a new one or choose a smaller picture.", "error")
    return redirect(request.referrer or url_for("dashboard"))


# ------------------------------------------------------- mobile app (PWA)

@app.route("/sw.js")
def service_worker():
    # Served from the site root so it can control every page, not just /static/.
    response = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.route("/manifest.webmanifest")
def manifest():
    return send_from_directory(app.static_folder, "manifest.webmanifest",
                               mimetype="application/manifest+json")


# ------------------------------------------------------------------ routes

@app.route("/")
def index():
    return redirect(url_for("dashboard" if g.user else "login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "patient")
        error = None
        if not name or not email:
            error = "Please enter your name and email."
        elif len(password) < 8:
            error = "Your password must be at least 8 characters."
        elif role not in ("patient", "caregiver"):
            error = "Please choose an account type."
        if error is None:
            db = get_db()
            try:
                cur = db.execute(
                    "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                    (name, email, generate_password_hash(password), role),
                )
                db.commit()
            except IntegrityError:
                error = "An account with that email already exists."
            else:
                session.clear()
                session["user_id"] = cur.lastrowid
                flash(f"Welcome to PillPal, {name}!", "success")
                return redirect(url_for("dashboard"))
        flash(error, "error")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))
        flash("That email and password don't match. Please try again.", "error")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required()
def dashboard():
    if g.user['role'] == 'doctor':
        return redirect(url_for('doctor_dashboard'))
    if g.user["role"] == "caregiver":
        patients = get_db().execute(
            """SELECT u.* FROM users u JOIN caregiver_links c ON c.patient_id = u.id
               WHERE c.caregiver_id = ? ORDER BY u.name""",
            (g.user["id"],),
        ).fetchall()
        summaries = []
        for p in patients:
            doses = todays_schedule(p["id"])
            summaries.append({
                "patient": p,
                "total": len(doses),
                "taken": sum(d["status"] == "taken" for d in doses),
                "missed": sum(d["status"] == "missed" for d in doses),
                "at_risk": sum(d["high_risk"] for d in doses),
            })
        return render_template("caregiver_home.html", summaries=summaries)
    return render_template("dashboard.html", readonly=False, **patient_dashboard_context(g.user))


@app.route("/patients/<int:patient_id>")
@login_required(role="caregiver")
def view_patient(patient_id):
    patient = get_db().execute(
        """SELECT u.* FROM users u JOIN caregiver_links c ON c.patient_id = u.id
           WHERE u.id = ? AND c.caregiver_id = ?""",
        (patient_id, g.user["id"]),
    ).fetchone()
    if patient is None:
        abort(403)
    return render_template("dashboard.html", readonly=True, **patient_dashboard_context(patient))


# --- medications

# --- pill bottle check (photo of the label, read on the phone)

def meds_for_label_check(user_id):
    return [{"id": m["id"], "name": m["name"], "dose": m["dose"],
             "times": [time12(t) for t in m["times"]],
             "photo_url": pill_photo_url(m["id"], m["pill_photo"]), "imprint": m["imprint"]}
            for m in medications_with_supply(user_id)]


@app.get("/check")
@login_required(role="patient")
def check_bottle():
    """Take a photo of a pill bottle label to make sure it's the right medication.
    With ?med_id=&time= it checks against that dose; without, against all medications."""
    expected, time_of_day, already_taken = None, request.args.get("time", ""), False
    med_id = request.args.get("med_id", type=int)
    if med_id:
        expected = next((m for m in meds_for_label_check(g.user["id"]) if m["id"] == med_id), None)
        if expected is None:
            abort(404)
        if not TIME_RE.match(time_of_day):
            time_of_day = ""
        if time_of_day:
            already_taken = get_db().execute(
                "SELECT 1 FROM dose_logs WHERE medication_id = ? AND scheduled_date = ? AND scheduled_time = ?",
                (med_id, date.today().isoformat(), time_of_day)).fetchone() is not None
    return render_template("check_label.html", expected=expected, time_of_day=time_of_day,
                           already_taken=already_taken)


@app.post("/api/check-label")
@login_required(role="patient")
def check_label_api():
    """Compare the text read from a label photo with the patient's medications.
    Only the text is sent here; the photo stays on the phone."""
    text = request.form.get("text", "")[:5000]
    expected_id = request.form.get("med_id", type=int)
    return jsonify(check_label(text, meds_for_label_check(g.user["id"]), expected_id))


@app.get("/api/drugs")
@login_required(role="patient")
def drug_suggestions():
    """Medication name suggestions from the FDA NDC Directory, for the add-medication form."""
    return jsonify(search_drugs(request.args.get("q", "")[:60]))


@app.route("/medications/new", methods=["GET", "POST"])
@login_required(role="patient")
def add_medication():
    if request.method == "POST":
        data, errors = read_medication_form()
        photo = read_photo_or_error(errors)
        if not errors:
            db = get_db()
            cur = db.execute(
                """INSERT INTO medications (user_id, name, dose, pills_per_dose, pills_remaining,
                                            instructions, imprint)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (g.user["id"], data["name"], data["dose"], data["pills_per_dose"],
                 data["pills_remaining"], data["instructions"], data["imprint"]),
            )
            med_id = cur.lastrowid
            db.executemany("INSERT INTO med_times (medication_id, time_of_day) VALUES (?, ?)",
                           [(med_id, t) for t in data["times"]])
            if photo:
                save_pill_photo(med_id, photo)
            db.commit()
            flash(f"{data['name']} was added.", "success")
            return redirect(url_for("dashboard"))
        for e in errors:
            flash(e, "error")
        return render_template("medication_form.html", med=data, max_times=MAX_TIMES_PER_DAY)
    return render_template("medication_form.html", med=None, max_times=MAX_TIMES_PER_DAY)


@app.route("/medications/<int:med_id>/edit", methods=["GET", "POST"])
@login_required(role="patient")
def edit_medication(med_id):
    med = get_own_medication(med_id)
    db = get_db()
    if request.method == "POST":
        data, errors = read_medication_form()
        photo = read_photo_or_error(errors)
        if not errors:
            db.execute(
                """UPDATE medications SET name = ?, dose = ?, pills_per_dose = ?,
                   pills_remaining = ?, instructions = ?, imprint = ? WHERE id = ?""",
                (data["name"], data["dose"], data["pills_per_dose"], data["pills_remaining"],
                 data["instructions"], data["imprint"], med_id),
            )
            db.execute("DELETE FROM med_times WHERE medication_id = ?", (med_id,))
            db.executemany("INSERT INTO med_times (medication_id, time_of_day) VALUES (?, ?)",
                           [(med_id, t) for t in data["times"]])
            if photo:
                save_pill_photo(med_id, photo, old_filename=med["pill_photo"])
            elif request.form.get("remove_photo") and med["pill_photo"]:
                db.execute("UPDATE medications SET pill_photo = NULL WHERE id = ?", (med_id,))
                delete_photo_file(med["pill_photo"])
            db.commit()
            flash(f"{data['name']} was updated.", "success")
            return redirect(url_for("dashboard"))
        for e in errors:
            flash(e, "error")
        return render_template("medication_form.html",
                               med={**data, "id": med_id, "pill_photo": med["pill_photo"]},
                               max_times=MAX_TIMES_PER_DAY)
    times = [r["time_of_day"] for r in db.execute(
        "SELECT time_of_day FROM med_times WHERE medication_id = ? ORDER BY time_of_day", (med_id,))]
    return render_template("medication_form.html", med={**dict(med), "times": times},
                           max_times=MAX_TIMES_PER_DAY)


def read_photo_or_error(errors):
    try:
        return read_pill_photo()
    except PhotoError as e:
        errors.append(str(e))
        return None


@app.get("/medications/<int:med_id>/photo")
@login_required()
def pill_photo(med_id):
    """A medication's reference photo, for the patient and the people they've linked."""
    med = get_db().execute("SELECT user_id, pill_photo FROM medications WHERE id = ?",
                           (med_id,)).fetchone()
    if med is None or not med["pill_photo"] or not can_view_patient(med["user_id"]):
        abort(404)
    response = send_from_directory(app.config["PHOTO_DIR"], med["pill_photo"], mimetype="image/jpeg")
    response.headers["Cache-Control"] = "private, max-age=3600"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.post("/medications/<int:med_id>/delete")
@login_required(role="patient")
def delete_medication(med_id):
    med = get_own_medication(med_id)
    # Soft delete so past dose history is kept.
    get_db().execute("UPDATE medications SET active = 0 WHERE id = ?", (med_id,))
    get_db().commit()
    flash(f"{med['name']} was removed from your list.", "success")
    return redirect(url_for("dashboard"))


# --- dose logging

@app.post("/doses/take")
@login_required(role="patient")
def take_dose():
    med = get_own_medication(request.form.get("med_id", type=int))
    time_of_day = request.form.get("time", "")
    db = get_db()
    if db.execute("SELECT 1 FROM med_times WHERE medication_id = ? AND time_of_day = ?",
                  (med["id"], time_of_day)).fetchone() is None:
        abort(400)

    today = date.today().isoformat()
    existing = db.execute(
        "SELECT taken_at FROM dose_logs WHERE medication_id = ? AND scheduled_date = ? AND scheduled_time = ?",
        (med["id"], today, time_of_day),
    ).fetchone()
    if existing:
        flash(f"Careful! You already took your {time12(time_of_day)} {med['name']} "
              f"at {clock(existing['taken_at'])}. Do not take it again.", "warning")
        return redirect(url_for("dashboard"))

    try:
        db.execute(
            "INSERT INTO dose_logs (medication_id, scheduled_date, scheduled_time, taken_at) VALUES (?, ?, ?, ?)",
            (med["id"], today, time_of_day, datetime.now().isoformat(timespec="seconds")),
        )
        db.execute("UPDATE medications SET pills_remaining = CASE WHEN pills_remaining > pills_per_dose "
                   "THEN pills_remaining - pills_per_dose ELSE 0 END WHERE id = ?",
                   (med["id"],))
        db.commit()
    except IntegrityError:  # double-click race: the other request already logged it
        flash(f"Careful! That {med['name']} dose was already marked as taken.", "warning")
    else:
        flash(f"Got it: {med['name']} ({time12(time_of_day)}) marked as taken.", "success")
    return redirect(url_for("dashboard"))


@app.post("/doses/undo")
@login_required(role="patient")
def undo_dose():
    med = get_own_medication(request.form.get("med_id", type=int))
    db = get_db()
    cur = db.execute(
        "DELETE FROM dose_logs WHERE medication_id = ? AND scheduled_date = ? AND scheduled_time = ?",
        (med["id"], date.today().isoformat(), request.form.get("time", "")),
    )
    if cur.rowcount:
        db.execute("UPDATE medications SET pills_remaining = pills_remaining + pills_per_dose WHERE id = ?",
                   (med["id"],))
        flash(f"Undone: {med['name']} is no longer marked as taken.", "success")
    db.commit()
    return redirect(url_for("dashboard"))


# --- emergency contacts

@app.route("/contacts", methods=["GET", "POST"])
@login_required(role="patient")
def contacts():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        relationship = request.form.get("relationship", "").strip()
        if not name or not phone:
            flash("Please enter a name and phone number.", "error")
        else:
            db.execute("INSERT INTO emergency_contacts (user_id, name, relationship, phone) VALUES (?, ?, ?, ?)",
                       (g.user["id"], name, relationship, phone))
            db.commit()
            flash(f"{name} was added to your emergency contacts.", "success")
            return redirect(url_for("contacts"))
    rows = db.execute("SELECT * FROM emergency_contacts WHERE user_id = ? ORDER BY id",
                      (g.user["id"],)).fetchall()
    return render_template("contacts.html", contacts=rows)


@app.post("/contacts/<int:contact_id>/delete")
@login_required(role="patient")
def delete_contact(contact_id):
    get_db().execute("DELETE FROM emergency_contacts WHERE id = ? AND user_id = ?",
                     (contact_id, g.user["id"]))
    get_db().commit()
    flash("Contact removed.", "success")
    return redirect(url_for("contacts"))


# --- caregiver sharing

@app.route("/caregivers", methods=["GET", "POST"])
@login_required(role="patient")
def caregivers():
    db = get_db()
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        caregiver = db.execute("SELECT * FROM users WHERE email = ? AND role = 'caregiver'",
                               (email,)).fetchone()
        if caregiver is None:
            flash("No caregiver account uses that email. Ask them to sign up as a caregiver first.", "error")
        else:
            db.execute("INSERT OR IGNORE INTO caregiver_links (patient_id, caregiver_id) VALUES (?, ?)",
                       (g.user["id"], caregiver["id"]))
            db.commit()
            flash(f"{caregiver['name']} can now see your dashboard.", "success")
            return redirect(url_for("caregivers"))
    rows = db.execute(
        """SELECT u.id, u.name, u.email FROM users u JOIN caregiver_links c ON c.caregiver_id = u.id
           WHERE c.patient_id = ? ORDER BY u.name""",
        (g.user["id"],),
    ).fetchall()
    return render_template("caregivers.html", caregivers=rows)


@app.post("/caregivers/<int:caregiver_id>/remove")
@login_required(role="patient")
def remove_caregiver(caregiver_id):
    get_db().execute("DELETE FROM caregiver_links WHERE patient_id = ? AND caregiver_id = ?",
                     (g.user["id"], caregiver_id))
    get_db().commit()
    flash("That caregiver can no longer see your dashboard.", "success")
    return redirect(url_for("caregivers"))



@app.route('/doctor/login', methods=['GET', 'POST'])
def doctor_login():
    if request.method == 'POST':
        user = get_db().execute("SELECT * FROM users WHERE email = ? AND role = 'doctor'",
            (request.form.get('email', '').strip().lower(),)).fetchone()
        if user and check_password_hash(user['password_hash'], request.form.get('password', '')):
            session.clear()
            session['user_id'] = user['id']
            return redirect(url_for('doctor_dashboard'))
        flash('Doctor email or password is incorrect.', 'error')
    return render_template('doctor_login.html')


@app.route('/doctors', methods=['GET', 'POST'])
@login_required(role='patient')
def doctors():
    db = get_db()
    if request.method == 'POST':
        doctor = db.execute("SELECT id FROM users WHERE email = ? AND role = 'doctor'",
            (request.form.get('email', '').strip().lower(),)).fetchone()
        if doctor:
            db.execute('INSERT OR IGNORE INTO doctor_links VALUES (?, ?)', (g.user['id'], doctor['id']))
            db.commit()
            flash('Your doctor can now view your medication records.', 'success')
            return redirect(url_for('doctors'))
        flash('No doctor account found with that email.', 'error')
    rows = db.execute('SELECT u.id, u.name, u.email FROM users u JOIN doctor_links d ON d.doctor_id=u.id WHERE d.patient_id=?', (g.user['id'],)).fetchall()
    return render_template('doctors.html', doctors=rows)


@app.post('/doctors/<int:doctor_id>/remove')
@login_required(role='patient')
def remove_doctor(doctor_id):
    get_db().execute('DELETE FROM doctor_links WHERE patient_id=? AND doctor_id=?', (g.user['id'], doctor_id))
    get_db().commit()
    return redirect(url_for('doctors'))


@app.get('/doctor')
def doctor_dashboard():
    if g.user is None:
        return redirect(url_for('doctor_login'))
    if g.user['role'] != 'doctor':
        abort(403)
    rows = get_db().execute("SELECT u.* FROM users u JOIN doctor_links d ON d.patient_id=u.id WHERE d.doctor_id=? AND u.role='patient' ORDER BY u.name", (g.user['id'],)).fetchall()
    patients = []
    for user in rows:
        doses = todays_schedule(user['id'])
        confirmed = sum(d['status'] == 'taken' for d in doses)
        overdue = any(d['status'] == 'missed' for d in doses)
        medications = medications_with_supply(user['id'])
        patients.append(dict(patient_id=user['id'], id=f"PP-{user['id']}", name=user['name'],
            initials=''.join(part[0] for part in user['name'].split()[:2]),
            status='Needs review' if overdue else ('Up to date' if doses else 'No schedule'),
            confirmed=confirmed, scheduled=len(doses),
            medications=[dict(name=m['name'], dose=m['dose'], time=', '.join(m['times']), remaining=m['pills_remaining'], status='Active', instructions=m['instructions'], photo_url=pill_photo_url(m['id'], m['pill_photo']), imprint=m['imprint']) for m in medications],
            activity=[f"{d['time_of_day']} · {d['name']} · {'Confirmed' if d['status']=='taken' else d['status'].capitalize()}" for d in doses]))
    return render_template('doctor.html', patients=patients, today=date.today().isoformat(),
        confirmed=sum(p['confirmed'] for p in patients), scheduled=sum(p['scheduled'] for p in patients),
        review=sum(p['status']=='Needs review' for p in patients))



def assigned_patient(patient_id):
    if g.user is None or g.user['role'] != 'doctor':
        abort(403)
    if not get_db().execute('SELECT 1 FROM doctor_links WHERE patient_id=? AND doctor_id=?',
                           (patient_id, g.user['id'])).fetchone():
        abort(403)


@app.get('/doctor/patients/<int:patient_id>/records')
def doctor_records(patient_id):
    assigned_patient(patient_id)
    days = request.args.get('days', '7')
    if days not in ('7', '30'):
        abort(400)
    start = (date.today() - timedelta(days=int(days)-1)).isoformat()
    db = get_db()
    history = db.execute(
        """SELECT m.name, l.scheduled_date, l.scheduled_time, l.taken_at
        FROM dose_logs l JOIN medications m ON m.id=l.medication_id
        WHERE m.user_id=? AND l.scheduled_date BETWEEN ? AND ?
        ORDER BY l.scheduled_date DESC, l.scheduled_time DESC""",
        (patient_id, start, date.today().isoformat())).fetchall()
    notes = db.execute(
        """SELECT n.id,n.body,n.created_at,u.name AS author FROM doctor_notes n
        JOIN users u ON u.id=n.doctor_id WHERE n.patient_id=? AND n.doctor_id=?
        ORDER BY n.id DESC""", (patient_id,g.user['id'])).fetchall()
    review = db.execute('SELECT reviewed_at,follow_up FROM doctor_reviews WHERE patient_id=? AND doctor_id=?',
                        (patient_id,g.user['id'])).fetchone()
    response = jsonify(history=[dict(x) for x in history], notes=[dict(x) for x in notes], review=dict(review) if review else None)
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.post('/doctor/patients/<int:patient_id>/notes')
def save_doctor_note(patient_id):
    assigned_patient(patient_id)
    body = request.form.get('body','').strip()
    if not 1 <= len(body) <= 2000:
        return jsonify(error='Enter a note of 1–2000 characters.'), 400
    get_db().execute('INSERT INTO doctor_notes(patient_id,doctor_id,body,created_at) VALUES(?,?,?,?)',
                     (patient_id,g.user['id'],body,datetime.now().astimezone().isoformat(timespec='seconds')))
    get_db().commit()
    return jsonify(saved=True), 201


@app.post('/doctor/patients/<int:patient_id>/review')
def save_doctor_review(patient_id):
    assigned_patient(patient_id)
    follow_up = request.form.get('follow_up','').strip()
    if follow_up:
        try:
            if date.fromisoformat(follow_up) < date.today():
                raise ValueError()
        except ValueError:
            return jsonify(error='Choose today or a future follow-up date.'), 400
    reviewed_at = datetime.now().astimezone().isoformat(timespec='seconds')
    review_sql = ("INSERT INTO doctor_reviews VALUES(?,?,?,?) ON DUPLICATE KEY UPDATE reviewed_at=VALUES(reviewed_at),follow_up=VALUES(follow_up)"
                  if using_mysql() else "INSERT INTO doctor_reviews VALUES(?,?,?,?) ON CONFLICT(patient_id,doctor_id) DO UPDATE SET reviewed_at=excluded.reviewed_at,follow_up=excluded.follow_up")
    get_db().execute(review_sql,
        (patient_id,g.user['id'],reviewed_at,follow_up or None))
    get_db().commit()
    return jsonify(saved=True)


def conversation_access(conversation_id):
    if g.user is None or g.user['role'] not in ('patient','doctor'):
        abort(403)
    row = get_db().execute("""SELECT c.* FROM conversations c JOIN doctor_links d
        ON d.patient_id=c.patient_id AND d.doctor_id=c.doctor_id
        WHERE c.id=? AND (c.patient_id=? OR c.doctor_id=?)""",
        (conversation_id,g.user['id'],g.user['id'])).fetchone()
    if row is None:
        abort(403)
    return row


@app.get('/messages')
@login_required()
def messages_page():
    if g.user['role'] not in ('patient','doctor'):
        abort(403)
    doctors, medications = [], []
    if g.user['role'] == 'patient':
        doctors = get_db().execute('SELECT u.id,u.name FROM users u JOIN doctor_links d ON d.doctor_id=u.id WHERE d.patient_id=?', (g.user['id'],)).fetchall()
        medications = get_db().execute('SELECT id,name FROM medications WHERE user_id=? AND active=1', (g.user['id'],)).fetchall()
    return render_template('messages.html', doctors=doctors, medications=medications)


@app.get('/api/conversations')
def conversations_list():
    if g.user is None or g.user['role'] not in ('patient','doctor'):
        abort(403)
    rows = get_db().execute("""SELECT c.id,c.subject, p.name AS patient, d.name AS doctor,
        med.name AS medication,
        (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id AND m.sender_id!=? AND m.read_at IS NULL) AS unread
        FROM conversations c JOIN doctor_links link ON link.patient_id=c.patient_id AND link.doctor_id=c.doctor_id
        JOIN users p ON p.id=c.patient_id JOIN users d ON d.id=c.doctor_id
        LEFT JOIN medications med ON med.id=c.medication_id
        WHERE c.patient_id=? OR c.doctor_id=?
        ORDER BY (SELECT MAX(id) FROM messages WHERE conversation_id=c.id) DESC""",
        (g.user['id'],g.user['id'],g.user['id'])).fetchall()
    response=jsonify([dict(x) for x in rows]); response.headers['Cache-Control']='no-store'
    return response


@app.post('/api/conversations')
@login_required(role='patient')
def start_conversation():
    doctor_id=request.form.get('doctor_id','')
    subject=request.form.get('subject','').strip()
    body=request.form.get('body','').strip()
    medication_id=request.form.get('medication_id','') or None
    db=get_db()
    if not db.execute('SELECT 1 FROM doctor_links WHERE patient_id=? AND doctor_id=?',(g.user['id'],doctor_id)).fetchone():
        abort(403)
    if medication_id and not db.execute('SELECT 1 FROM medications WHERE id=? AND user_id=? AND active=1',(medication_id,g.user['id'])).fetchone():
        abort(403)
    if not 1 <= len(subject) <= 120 or not 1 <= len(body) <= 4000:
        return jsonify(error='Enter a subject (1–120 characters) and message (1–4000 characters).'),400
    cid=db.execute('INSERT INTO conversations(patient_id,doctor_id,medication_id,subject,created_at) VALUES(?,?,?,?,?)',
        (g.user['id'],doctor_id,medication_id,subject,datetime.now().astimezone().isoformat(timespec='seconds'))).lastrowid
    db.execute('INSERT INTO messages(conversation_id,sender_id,body,created_at) VALUES(?,?,?,?)',(cid,g.user['id'],body,datetime.now().astimezone().isoformat(timespec='seconds')))
    db.commit()
    return jsonify(id=cid),201


@app.get('/api/conversations/<int:conversation_id>')
def conversation_messages(conversation_id):
    conversation_access(conversation_id)
    rows=get_db().execute('SELECT m.id,m.body,m.created_at,m.sender_id,u.name AS author FROM messages m JOIN users u ON u.id=m.sender_id WHERE m.conversation_id=? ORDER BY m.id',(conversation_id,)).fetchall()
    response=jsonify([dict(x) for x in rows]);response.headers['Cache-Control']='no-store'
    return response


@app.post('/api/conversations/<int:conversation_id>/read')
def read_conversation(conversation_id):
    conversation_access(conversation_id)
    try: through_id=int(request.form.get('through_id','0'))
    except ValueError: abort(400)
    get_db().execute("UPDATE messages SET read_at=? WHERE conversation_id=? AND sender_id!=? AND id<=? AND read_at IS NULL",(datetime.now().astimezone().isoformat(timespec='seconds'),conversation_id,g.user['id'],through_id))
    get_db().commit()
    return jsonify(ok=True)


@app.post('/api/conversations/<int:conversation_id>/reply')
def reply_conversation(conversation_id):
    conversation_access(conversation_id)
    body=request.form.get('body','').strip()
    if not 1 <= len(body) <= 4000:
        return jsonify(error='Enter a message of 1–4000 characters.'),400
    get_db().execute('INSERT INTO messages(conversation_id,sender_id,body,created_at) VALUES(?,?,?,?)',(conversation_id,g.user['id'],body,datetime.now().astimezone().isoformat(timespec='seconds')))
    get_db().commit()
    return jsonify(ok=True),201

@app.cli.command('create-doctor')
def create_doctor():
    import click
    name = click.prompt('Doctor name').strip()
    email = click.prompt('Doctor email').strip().lower()
    password = click.prompt('Password', hide_input=True, confirmation_prompt=True)
    if not name or not email or len(password) < 8:
        raise click.ClickException('Name, email and a password of at least 8 characters are required.')
    try:
        get_db().execute("INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,'doctor')", (name,email,generate_password_hash(password)))
        get_db().commit()
    except IntegrityError:
        raise click.ClickException('An account already uses that email.')
    click.echo('Doctor account created.')


def lan_ip():
    """This computer's address on the local Wi-Fi network."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # no data is sent; this just picks the right network card
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    import sys
    if not database_exists():
        init_db()
    print(f"  Database: {'MySQL' if using_mysql() else 'SQLite file ' + app.config['DATABASE']}")
    if "--phone" in sys.argv:
        # Reachable from other devices on your Wi-Fi. The interactive debugger is turned
        # off because it would let anyone on the network run code on this computer.
        print(f"\n  On your phone (same Wi-Fi), open:  http://{lan_ip()}:5000\n")
        app.run(host="0.0.0.0", port=5000, debug=True, use_debugger=False)
    else:
        app.run(debug=True)
