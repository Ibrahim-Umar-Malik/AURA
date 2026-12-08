"""Admin authentication: auth/jwt_handler.py, routers/auth.py, routers/users.py"""
import time
import pytest
from tc import anonymous, case
from app.auth.jwt_handler import create_access_token, decode_token, hash_password, verify_password

M = "Authentication"


@case("TC-AUT-01", M, "Passwords are stored hashed (pbkdf2_sha256) and verified", input='"admin123"',
      expected="hash != password; correct password verifies, wrong one doesn't")
def test_hash(actual):
    h = hash_password("admin123")
    actual(f"hash prefix={h[:15]}..., right={verify_password('admin123', h)}, wrong={verify_password('nope', h)}")
    assert h != "admin123" and h.startswith("$pbkdf2-sha256$")
    assert verify_password("admin123", h) and not verify_password("nope", h)


@case("TC-AUT-02", M, "JWT access token round-trips with subject, role, type and expiry",
      expected="decoded sub=admin, role=Admin, type=access, expiry = ACCESS_TOKEN_EXPIRE_MINUTES (8 h)")
def test_token(actual):
    p = decode_token(create_access_token({"sub": "admin", "role": "Admin"}))
    actual(p)
    assert p["sub"] == "admin" and p["role"] == "Admin" and p["type"] == "access"
    from app.config import settings
    ttl = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert ttl - 300 < p["exp"] - time.time() <= ttl


@case("TC-AUT-03", M, "Tampered / garbage tokens are rejected", expected="ValueError")
@pytest.mark.parametrize("token", ["not-a-token", create_access_token({"sub": "admin"})[:-4] + "abcd"])
def test_bad_token(token, actual):
    with pytest.raises(ValueError) as e:
        decode_token(token)
    actual(str(e.value)[:60])


@case("TC-AUT-04", M, "Default admin account is seeded on first start", input="POST /api/auth/login admin/admin123",
      expected="200 with bearer token, role Admin", type="Integration")
def test_login_ok(client, actual):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    actual(f"{r.status_code} role={r.json().get('role')} token_type={r.json().get('token_type')}")
    assert r.status_code == 200 and r.json()["role"] == "Admin" and r.json()["access_token"]


@case("TC-AUT-05", M, "Login with wrong password or unknown user is refused", expected="401 Invalid credentials",
      type="Integration")
@pytest.mark.parametrize("username,password", [("admin", "wrong"), ("ghost", "admin123")])
def test_login_bad(username, password, client, actual):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    actual(f"{r.status_code} {r.json()}")
    assert r.status_code == 401


@case("TC-AUT-06", M, "New admin/agent account can be created and log in", input="POST /api/users/ agent1 (Agent)",
      expected="200 user created; login returns role Agent", type="Integration")
def test_create_user(client, actual):
    r = client.post("/api/users/", json={"username": "agent1", "password": "pw123456", "role": "Agent"})
    login = client.post("/api/auth/login", json={"username": "agent1", "password": "pw123456"})
    actual(f"create={r.status_code} {r.json()}, login={login.status_code} role={login.json().get('role')}")
    assert r.status_code == 200 and r.json()["isActive"] and login.json()["role"] == "Agent"
    assert "passwordHash" not in r.json()


@case("TC-AUT-07", M, "Duplicate username is rejected", input="create agent1 again", expected="400 Username already exists",
      type="Integration")
def test_duplicate_user(client, actual):
    client.post("/api/users/", json={"username": "dupe", "password": "x", "role": "Agent"})
    r = client.post("/api/users/", json={"username": "dupe", "password": "x", "role": "Agent"})
    actual(f"{r.status_code} {r.json()}")
    assert r.status_code == 400


@case("TC-AUT-08", M, "Invalid role value is rejected by validation", input='role "superuser"',
      expected="422 validation error", type="Integration")
def test_bad_role(client, actual):
    r = client.post("/api/users/", json={"username": "x1", "password": "x", "role": "superuser"})
    actual(r.status_code)
    assert r.status_code == 422


@case("TC-AUT-09", M, "Disabled account cannot log in", input="isActive=False", expected="403 Account disabled",
      type="Integration")
def test_disabled(client, run_db, actual):
    from sqlalchemy import update
    from app.database import AsyncSessionLocal
    from app.models.user import Admin
    client.post("/api/users/", json={"username": "gone", "password": "pw", "role": "Agent"})

    async def disable():
        async with AsyncSessionLocal() as db:
            await db.execute(update(Admin).where(Admin.username == "gone").values(isActive=False))
            await db.commit()
    run_db(disable)
    r = client.post("/api/auth/login", json={"username": "gone", "password": "pw"})
    actual(f"{r.status_code} {r.json()}")
    assert r.status_code == 403


@case("TC-AUT-10", M, "Only signed-in admins can create accounts", input="POST /api/users/ with no token / with an Agent token",
      expected="401 without a token; 403 for an Agent", type="Integration")
def test_create_user_requires_admin(client, actual):
    with anonymous(client):
        no_token = client.post("/api/users/", json={"username": "anon-admin", "password": "pw123456", "role": "Admin"})
    agent_token = create_access_token({"sub": "agent1", "role": "Agent"})
    as_agent = client.post("/api/users/", json={"username": "agent-made", "password": "pw123456", "role": "Admin"},
                           headers={"Authorization": f"Bearer {agent_token}"})
    actual(f"no token -> {no_token.status_code}, agent -> {as_agent.status_code}")
    assert no_token.status_code == 401 and as_agent.status_code == 403


@case("TC-AUT-11", M, "Admin tokens for unknown or disabled users are refused", input="valid JWT for user 'ghost'",
      expected="401", type="Integration")
def test_token_for_unknown_user(client, actual):
    r = client.get("/api/analytics/", headers={"Authorization": f"Bearer {create_access_token({'sub': 'ghost'})}"})
    actual(r.status_code)
    assert r.status_code == 401
