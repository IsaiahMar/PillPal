"""Pill reference photos and imprint codes on medications."""

import os
import re
import sqlite3
from io import BytesIO

import pytest
from PIL import Image

import db as database
import main
import seed
from test_app import csrf, login


@pytest.fixture
def photo_dir(tmp_path, monkeypatch):
    folder = tmp_path / "photos"
    monkeypatch.setitem(main.app.config, "PHOTO_DIR", str(folder))
    return folder


def png_bytes(size=(1600, 1200), color=(200, 60, 60), exif=False):
    img = Image.new("RGB", size, color)
    out = BytesIO()
    if exif:
        data = Image.Exif()
        data[0x010F] = "SecretPhoneMaker"      # "Make" tag, stands in for GPS etc.
        img.save(out, "JPEG", exif=data)
    else:
        img.save(out, "PNG")
    out.seek(0)
    return out


def first_med_id(client):
    html = client.get("/dashboard").text
    return int(re.search(r"/medications/(\d+)/edit", html).group(1))


def edit_form(client, med_id, **extra):
    html = client.get(f"/medications/{med_id}/edit").text
    data = {
        "csrf_token": csrf(html),
        "name": re.search(r'id="name" name="name"[^>]*value="([^"]*)"', html, re.S).group(1),
        "dose": re.search(r'id="dose" name="dose"[^>]*value="([^"]*)"', html, re.S).group(1),
        "times": re.findall(r'name="times" type="time"[^>]*value="(\d\d:\d\d)"', html),
        "pills_per_dose": "1",
        "pills_remaining": "30",
    }
    data.update(extra)
    return data


def logout(client):
    client.post("/logout", data={"csrf_token": csrf(client.get("/dashboard").text)})


def stored_photo(med_id):
    with main.app.app_context():
        return main.get_db().execute("SELECT pill_photo, imprint FROM medications WHERE id = ?",
                                     (med_id,)).fetchone()


def test_upload_photo_and_imprint_shows_on_dashboard(client, photo_dir):
    login(client, "pat@example.com")
    med_id = first_med_id(client)
    r = client.post(f"/medications/{med_id}/edit", content_type="multipart/form-data",
                    data=edit_form(client, med_id, imprint="  m   20 ",
                                   pill_photo=(png_bytes(), "IMG_0001.png")),
                    follow_redirects=True)
    assert r.status_code == 200
    row = stored_photo(med_id)
    assert row["imprint"] == "M 20"
    assert re.fullmatch(r"[0-9a-f]{32}\.jpg", row["pill_photo"])

    # Saved as a smaller JPEG, not the original upload.
    with Image.open(photo_dir / row["pill_photo"]) as saved:
        assert saved.format == "JPEG"
        assert max(saved.size) == main.PHOTO_MAX_SIDE

    assert f"/medications/{med_id}/photo" in r.text
    assert "M 20" in r.text
    photo = client.get(f"/medications/{med_id}/photo")
    assert photo.status_code == 200
    assert photo.mimetype == "image/jpeg"
    assert "private" in photo.headers["Cache-Control"]


def test_photo_metadata_is_removed(client, photo_dir):
    login(client, "pat@example.com")
    med_id = first_med_id(client)
    client.post(f"/medications/{med_id}/edit", content_type="multipart/form-data",
                data=edit_form(client, med_id, pill_photo=(png_bytes(exif=True), "pill.jpg")))
    saved = (photo_dir / stored_photo(med_id)["pill_photo"]).read_bytes()
    assert b"SecretPhoneMaker" not in saved


def test_non_image_upload_is_rejected(client, photo_dir):
    login(client, "pat@example.com")
    med_id = first_med_id(client)
    r = client.post(f"/medications/{med_id}/edit", content_type="multipart/form-data",
                    data=edit_form(client, med_id, pill_photo=(BytesIO(b"<script>alert(1)</script>"), "x.png")))
    assert "isn&#39;t a photo" in r.text or "isn't a photo" in r.text
    assert stored_photo(med_id)["pill_photo"] is None
    assert not photo_dir.exists() or not os.listdir(photo_dir)


def test_replace_and_remove_photo_deletes_old_file(client, photo_dir):
    login(client, "pat@example.com")
    med_id = first_med_id(client)
    client.post(f"/medications/{med_id}/edit", content_type="multipart/form-data",
                data=edit_form(client, med_id, pill_photo=(png_bytes(), "a.png")))
    first = stored_photo(med_id)["pill_photo"]
    client.post(f"/medications/{med_id}/edit", content_type="multipart/form-data",
                data=edit_form(client, med_id, pill_photo=(png_bytes(color=(0, 0, 200)), "b.png")))
    second = stored_photo(med_id)["pill_photo"]
    assert second != first
    assert os.listdir(photo_dir) == [second]

    client.post(f"/medications/{med_id}/edit", data=edit_form(client, med_id, remove_photo="1"))
    assert stored_photo(med_id)["pill_photo"] is None
    assert os.listdir(photo_dir) == []
    assert client.get(f"/medications/{med_id}/photo").status_code == 404


def test_add_medication_with_photo(client, photo_dir):
    _, token = login(client, "pat@example.com")
    r = client.post("/medications/new", content_type="multipart/form-data", follow_redirects=True, data={
        "csrf_token": token, "name": "Demo Med", "dose": "5 mg", "times": ["09:00"],
        "pills_per_dose": "1", "pills_remaining": "10", "imprint": "ab 1",
        "pill_photo": (png_bytes(size=(300, 300)), "p.png"),
    })
    assert "Demo Med was added" in r.text
    assert "AB 1" in r.text
    assert len(os.listdir(photo_dir)) == 1


def test_imprint_too_long(client, photo_dir):
    login(client, "pat@example.com")
    med_id = first_med_id(client)
    r = client.post(f"/medications/{med_id}/edit", data=edit_form(client, med_id, imprint="X" * 41))
    assert "at most 40 characters" in r.text


def test_who_can_see_a_photo(client, photo_dir):
    login(client, "pat@example.com")
    med_id = first_med_id(client)
    client.post(f"/medications/{med_id}/edit", content_type="multipart/form-data",
                data=edit_form(client, med_id, pill_photo=(png_bytes(), "a.png")))
    logout(client)
    assert client.get(f"/medications/{med_id}/photo").status_code == 302   # not signed in

    # Linked caregiver: can see it, also on the read-only patient page.
    r, _ = login(client, "care@example.com")
    assert client.get(f"/medications/{med_id}/photo").status_code == 200
    logout(client)

    # A caregiver who isn't linked to Pat can't.
    with main.app.app_context():
        db = main.get_db()
        db.execute("INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'caregiver')",
                   ("Other Carer", "other@example.com", main.generate_password_hash(seed.PASSWORD)))
        db.commit()
    login(client, "other@example.com")
    assert client.get(f"/medications/{med_id}/photo").status_code == 404
    logout(client)

    # Linked doctor can.
    token = csrf(client.get("/doctor/login").text)
    client.post("/doctor/login", data={"email": "doctor@example.com", "password": seed.PASSWORD,
                                       "csrf_token": token})
    assert client.get(f"/medications/{med_id}/photo").status_code == 200


def test_check_page_shows_reference_photo(client, photo_dir):
    login(client, "pat@example.com")
    med_id = first_med_id(client)
    client.post(f"/medications/{med_id}/edit", content_type="multipart/form-data",
                data=edit_form(client, med_id, imprint="M 20", pill_photo=(png_bytes(), "a.png")))
    html = client.get(f"/check?med_id={med_id}").text
    assert "pill should look like this" in html
    assert f"/medications/{med_id}/photo" in html


def test_old_database_gets_new_columns(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE medications (id INTEGER PRIMARY KEY, user_id INTEGER, name TEXT,
                    dose TEXT, pills_per_dose INTEGER, pills_remaining INTEGER, instructions TEXT,
                    active INTEGER, created_at TEXT)""")
    conn.execute("INSERT INTO medications (name, dose) VALUES ('Old Med', '1 mg')")
    conn.commit()

    assert database.add_missing_columns(conn) == ["medications.pill_photo", "medications.imprint"]
    assert database.add_missing_columns(conn) == []          # safe to run again
    row = conn.execute("SELECT name, pill_photo, imprint FROM medications").fetchone()
    assert (row["name"], row["pill_photo"], row["imprint"]) == ("Old Med", None, "")


def test_missing_table_is_skipped(tmp_path):
    conn = sqlite3.connect(tmp_path / "empty.db")
    conn.row_factory = sqlite3.Row
    assert database.add_missing_columns(conn) == []
