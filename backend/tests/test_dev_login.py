from app.auth import decode_token
from app.config import Settings, get_settings

SECRET = "dev-secret-dev-secret-dev-secret-xx"


def enable(client, on=True):
    client.app.dependency_overrides[get_settings] = lambda: Settings(dev_login=on, supabase_jwt_secret=SECRET)


def test_disabled_by_default(client):
    enable(client, on=False)
    r = client.post("/api/dev/login", json={"email": "rose@example.com", "password": "pillpal123"})
    assert r.status_code == 404


def test_demo_login_issues_valid_token(client):
    enable(client)
    r = client.post("/api/dev/login", json={"email": " Rose@Example.com ", "password": "pillpal123"})
    assert r.status_code == 200
    claims = decode_token(r.json()["access_token"], Settings(supabase_jwt_secret=SECRET))
    assert claims["sub"] == "demo-user"


def test_wrong_password_rejected(client):
    enable(client)
    r = client.post("/api/dev/login", json={"email": "rose@example.com", "password": "nope"})
    assert r.status_code == 401
