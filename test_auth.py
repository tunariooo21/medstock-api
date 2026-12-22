"""Auth smoke test (SQLite): login, /me, profil, şəkil və silinmiş endpointlər."""

import base64
import io
import os
import pathlib

os.environ["DATABASE_URL"] = "sqlite:///./smoke.db"
os.environ["JWT_SECRET"] = "smoke-test-secret"

import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from sqlmodel import SQLModel, Session  # noqa: E402

from database import engine  # noqa: E402
from main import app  # noqa: E402
from models import User  # noqa: E402
from security import parol_hashle  # noqa: E402

pathlib.Path("smoke.db").unlink(missing_ok=True)
SQLModel.metadata.create_all(engine)
with Session(engine) as s:
    s.add(
        User(
            id=1,
            login="elvin",
            ad="Elvin Hüseynov",
            email="elvin@example.com",
            rol="manager",
            parol_hash=parol_hashle("parol1234"),
            active=True,
        )
    )
    s.commit()

c = TestClient(app)


def yoxla(sert, mesaj):
    if not sert:
        raise SystemExit("FAIL: " + mesaj)
    print("ok:", mesaj)


# D3/D4: ictimai qeydiyyat və şifrə bərpası endpointləri yoxdur
for method, path in (
    ("POST", "/auth/register"),
    ("POST", "/auth/forgot-password"),
    ("POST", "/auth/verify-code"),
    ("POST", "/auth/reset-password"),
    ("PATCH", "/me/password"),
):
    r = c.request(method, path, json={})
    yoxla(r.status_code in (404, 405), f"{method} {path} silinib ({r.status_code})")

r = c.post("/auth/login", json={"login": "elvin", "parol": "yanlis"})
yoxla(r.status_code == 401, "yanlış şifrə 401")

r = c.post("/auth/login", json={"login": "elvin", "parol": "parol1234"})
yoxla(r.status_code == 200, f"login 200 ({r.status_code}: {r.text[:120]})")
token = r.json()["token"]
h = {"Authorization": "Bearer " + token}

me = c.get("/me", headers=h)
yoxla(me.status_code == 200 and me.json()["email"] == "elvin@example.com", "me email")

r = c.post("/auth/login", json={"login": "elvin@example.com", "parol": "parol1234"})
yoxla(r.status_code == 200, "login email ilə")

r = c.put("/me/profile", headers=h, json={"ad": "Elvin H.", "telefon": "+994 50 123 45 67"})
yoxla(r.status_code == 200 and r.json()["telefon"] == "+994 50 123 45 67", "profil yeniləndi")
r = c.put("/me/profile", headers=h, json={"ad": "Elvin H.", "telefon": "abc"})
yoxla(r.status_code == 400 and "format" in r.json()["detail"], "yanlış telefon 400 (AZ)")

img = io.BytesIO()
Image.new("RGB", (16, 16), "red").save(img, format="PNG")
data = "data:image/png;base64," + base64.b64encode(img.getvalue()).decode()
r = c.put("/me/photo", headers=h, json={"data": data})
yoxla(r.status_code == 200 and r.json()["photo"].startswith("data:image/jpeg"), "şəkil yükləndi")
r = c.delete("/me/photo", headers=h)
yoxla(r.status_code == 200 and r.json()["photo"] is None, "şəkil silindi")

r = c.get("/me")
yoxla(r.status_code == 401 and r.json()["detail"] == "Token tələb olunur", "tokensiz 401 (AZ)")

print("BÜTÜN AUTH YOXLAMALARI KEÇDİ")
