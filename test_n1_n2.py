"""N1 + N2 yoxlama testləri (SQLite, təcrid olunmuş).

N1: eyni login ilə 3 dəqiqə ərzində 5 səhv paroldan sonra 429 (5-ci cəhdin özündən).
N2: admin şifrəni sıfırlayanda / istifadəçini deaktiv edəndə köhnə token 401.
"""

import os
import tempfile
import time
import unittest

_TEMP = tempfile.TemporaryDirectory(prefix="medstock-n1n2-")
os.environ["DATABASE_URL"] = "sqlite:///" + _TEMP.name.replace("\\", "/") + "/test.db"
os.environ["JWT_SECRET"] = "isolated-n1n2-test-secret-not-for-production"

import auth as auth_mod  # noqa: E402
from auth import giris_limitini_sifirla  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel, select  # noqa: E402

from database import engine  # noqa: E402
from main import app  # noqa: E402
from models import Region, User, UserRegion  # noqa: E402
from security import parol_hashle  # noqa: E402

PAROL = "DuzgunParol-2026!"
ADMIN_PAROL = "AdminParol-2026!"


def tearDownModule():
    engine.dispose()
    _TEMP.cleanup()


class N1N2Tests(unittest.TestCase):
    def setUp(self):
        assert engine.url.get_backend_name() == "sqlite"
        SQLModel.metadata.drop_all(engine)
        SQLModel.metadata.create_all(engine)
        giris_limitini_sifirla()
        with Session(engine) as s:
            s.add(User(id=1, login="admin", ad="Admin", rol="admin", parol_hash=parol_hashle(ADMIN_PAROL)))
            s.add(User(id=2, login="rep1", ad="Rep One", rol="representative", parol_hash=parol_hashle(PAROL)))
            s.add(User(id=3, login="rep2", ad="Rep Two", rol="manager", parol_hash=parol_hashle(PAROL)))
            s.add(Region(id=1, ad="Region One"))
            s.commit()
            s.add(UserRegion(user_id=2, region_id=1))
            s.commit()
        self.client = TestClient(app)

    # ---------- N1 ----------

    def test_n1_fifth_wrong_or_right_attempt_gets_429(self):
        for i in range(4):
            r = self.client.post("/auth/login", json={"login": "rep1", "parol": "yanlis-parol"})
            self.assertEqual(r.status_code, 401, f"{i + 1}-ci cəhd: {r.text}")
            self.assertIn("yanlışdır", r.json()["detail"])

        # 5-ci səhv cəhdin özündə blok başlayır və 3 dəqiqə gözləmə mesajı qayıdır
        besinci = self.client.post("/auth/login", json={"login": "rep1", "parol": "yanlis-parol"})
        self.assertEqual(besinci.status_code, 429, besinci.text)
        self.assertEqual(
            besinci.json()["detail"],
            "Çox giriş cəhdi, zəhmət olmasa 3 dəqiqə gözləyin",
        )
        self.assertIn("Retry-After", besinci.headers)
        self.assertLessEqual(int(besinci.headers["Retry-After"]), 180)
        self.assertGreater(int(besinci.headers["Retry-After"]), 0)

        altinci = self.client.post("/auth/login", json={"login": "rep1", "parol": "yanlis-parol"})
        self.assertEqual(altinci.status_code, 429, altinci.text)
        self.assertEqual(altinci.json()["detail"], besinci.json()["detail"])

        # Blok aktivkən düzgün parol da qəbul olunmur
        duzgun = self.client.post("/auth/login", json={"login": "rep1", "parol": PAROL})
        self.assertEqual(duzgun.status_code, 429, duzgun.text)

        # Başqa login blokdan təsirlənmir
        basqa = self.client.post("/auth/login", json={"login": "rep2", "parol": PAROL})
        self.assertEqual(basqa.status_code, 200, basqa.text)
        self.assertIn("token", basqa.json())

    def test_n1_limits_are_case_insensitive_and_reset_on_success(self):
        for _ in range(3):
            self.assertEqual(
                self.client.post("/auth/login", json={"login": "REP1", "parol": "yanlis"}).status_code,
                401,
            )
        self.assertEqual(
            self.client.post("/auth/login", json={"login": "rep1", "parol": PAROL}).status_code, 200
        )
        # Uğurlu giriş sayğacı sıfırladı: yenə 4 cəhd 401, 5-ci 429
        for _ in range(4):
            self.assertEqual(
                self.client.post("/auth/login", json={"login": "rep1", "parol": "yanlis"}).status_code,
                401,
            )
        self.assertEqual(
            self.client.post("/auth/login", json={"login": "rep1", "parol": "yanlis"}).status_code, 429
        )

    def test_n1_window_expires_after_3_minutes(self):
        for i in range(5):
            self.assertEqual(
                self.client.post("/auth/login", json={"login": "rep1", "parol": "yanlis"}).status_code,
                401 if i < 4 else 429,
            )
        self.assertEqual(
            self.client.post("/auth/login", json={"login": "rep1", "parol": PAROL}).status_code, 429
        )
        self.assertEqual(auth_mod.GIRIS_PENCERE_SANIYE, 180)
        self.assertEqual(auth_mod.GIRIS_BLOK_METNI, "Çox giriş cəhdi, zəhmət olmasa 3 dəqiqə gözləyin")
        # 3 dəqiqədən köhnə cəhdlər silinir
        kohne = time.monotonic() - auth_mod.GIRIS_PENCERE_SANIYE - 1
        with auth_mod._giris_kilidi:
            auth_mod._giris_cehdleri["rep1"] = [kohne] * 5
        self.assertEqual(
            self.client.post("/auth/login", json={"login": "rep1", "parol": PAROL}).status_code, 200
        )

    def test_cors_allows_github_pages_and_blocks_unknown_origin(self):
        def preflight(origin):
            return self.client.options(
                "/auth/login",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )

        ok = preflight("https://tunariooo21.github.io")
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.headers.get("access-control-allow-origin"), "https://tunariooo21.github.io")
        netlify = preflight("https://medstock-preview.netlify.app")
        self.assertEqual(netlify.headers.get("access-control-allow-origin"), "https://medstock-preview.netlify.app")
        local = preflight("http://127.0.0.1:8080")
        self.assertEqual(local.headers.get("access-control-allow-origin"), "http://127.0.0.1:8080")
        bad = preflight("https://evil.example")
        self.assertNotIn("access-control-allow-origin", bad.headers)

    # ---------- N2 ----------

    def _login(self, login, parol=PAROL):
        r = self.client.post("/auth/login", json={"login": login, "parol": parol})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["token"]

    def _me(self, token):
        return self.client.get("/me", headers={"Authorization": "Bearer " + token})

    def _admin_login(self):
        r = self.client.post(
            "/admin/login",
            data={"username": "admin", "password": ADMIN_PAROL},
            follow_redirects=False,
        )
        self.assertEqual(r.status_code, 302, r.text)

    def _admin_edit(self, uid, parol_hash="", active=True, ad="Rep"):
        data = {
            "login": f"rep{uid - 1}",
            "ad": ad,
            "email": "",
            "telefon": "",
            "whatsapp": "",
            "rol": "representative" if uid == 2 else "manager",
            "manager": "__None",
            "parol_hash": parol_hash,
            "save": "Yadda saxla",
        }
        if active:
            data["active"] = "y"
        return self.client.post(f"/admin/user/edit/{uid}", data=data, follow_redirects=False)

    def test_n2_edit_form_password_field_is_optional(self):
        self._admin_login()
        r = self.client.get("/admin/user/edit/2")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn('name="parol_hash"', r.text)
        # Şifrə sahəsi redaktədə məcburi deyil
        baslama = r.text.find('name="parol_hash"')
        etiket = r.text[max(0, baslama - 250): baslama + 120]
        self.assertNotIn("required", etiket)

    def test_n2_password_reset_invalidates_old_token(self):
        kohne_token = self._login("rep1")
        self.assertEqual(self._me(kohne_token).status_code, 200)

        self._admin_login()
        r = self._admin_edit(2, parol_hash="YeniParol-2026!", ad="Rep One")
        self.assertEqual(r.status_code, 302, r.text)

        with Session(engine) as s:
            u = s.get(User, 2)
            self.assertEqual(u.token_versiya, 1)
            self.assertTrue(u.active)

        kohne = self._me(kohne_token)
        self.assertEqual(kohne.status_code, 401, kohne.text)
        self.assertIn("etibarsız", kohne.json()["detail"])

        self.assertEqual(
            self.client.post("/auth/login", json={"login": "rep1", "parol": PAROL}).status_code, 401
        )
        yeni_token = self._login("rep1", "YeniParol-2026!")
        self.assertEqual(self._me(yeni_token).status_code, 200)

        # Şifrə sahəsi boş olan adi redaktə versiyanı artırmır və tokeni qoruyur
        r = self._admin_edit(2, parol_hash="", ad="Rep One Yeniləndi")
        self.assertEqual(r.status_code, 302, r.text)
        with Session(engine) as s:
            u = s.get(User, 2)
            self.assertEqual(u.token_versiya, 1)
            self.assertEqual(u.ad, "Rep One Yeniləndi")
        self.assertEqual(self._me(yeni_token).status_code, 200)

    def test_n2_deactivation_invalidates_old_token_and_blocks_login(self):
        token = self._login("rep2")
        self.assertEqual(self._me(token).status_code, 200)

        self._admin_login()
        r = self._admin_edit(3, parol_hash="", active=False, ad="Rep Two")
        self.assertEqual(r.status_code, 302, r.text)

        with Session(engine) as s:
            u = s.get(User, 3)
            self.assertFalse(u.active)
            self.assertEqual(u.token_versiya, 1)

        kohne = self._me(token)
        self.assertEqual(kohne.status_code, 401, kohne.text)

        self.assertEqual(
            self.client.post("/auth/login", json={"login": "rep2", "parol": PAROL}).status_code, 401
        )

        # Yenidən aktivləşdirmə versiyanı dəyişmir; köhnə token yenə etibarsızdır
        r = self._admin_edit(3, parol_hash="", active=True, ad="Rep Two")
        self.assertEqual(r.status_code, 302, r.text)
        with Session(engine) as s:
            u = s.get(User, 3)
            self.assertTrue(u.active)
            self.assertEqual(u.token_versiya, 1)
        self.assertEqual(self._me(token).status_code, 401)
        yeni_token = self._login("rep2")
        self.assertEqual(self._me(yeni_token).status_code, 200)

    def test_n2_admin_create_user_requires_password(self):
        self._admin_login()
        data = {
            "login": "yeni_rep",
            "ad": "Yeni Rep",
            "email": "",
            "telefon": "",
            "whatsapp": "",
            "rol": "representative",
            "manager": "__None",
            "parol_hash": "",
            "active": "y",
            "save": "Yadda saxla",
        }
        r = self.client.post("/admin/user/create", data=data, follow_redirects=False)
        self.assertEqual(r.status_code, 400, r.text)
        with Session(engine) as s:
            self.assertIsNone(s.exec(select(User).where(User.login == "yeni_rep")).first())

        data["parol_hash"] = "YeniRep-2026!"
        r = self.client.post("/admin/user/create", data=data, follow_redirects=False)
        self.assertEqual(r.status_code, 302, r.text)
        with Session(engine) as s:
            u = s.exec(select(User).where(User.login == "yeni_rep")).first()
            self.assertIsNotNone(u)
            self.assertEqual(u.token_versiya, 0)
            self.assertTrue(u.parol_hash.startswith("$2"))
        self.assertEqual(self._me(self._login("yeni_rep", "YeniRep-2026!")).status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
