"""D1-D9 düzəlişləri üçün yoxlama testləri (SQLite, təcrid olunmuş)."""

import os
import tempfile
import unittest
from datetime import timedelta

_TEMP = tempfile.TemporaryDirectory(prefix="medstock-fixes-")
os.environ["DATABASE_URL"] = "sqlite:///" + _TEMP.name.replace("\\", "/") + "/test.db"
os.environ["JWT_SECRET"] = "isolated-fixes-test-secret-not-for-production"

from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel, select  # noqa: E402

from auth import token_yarat  # noqa: E402
from database import engine  # noqa: E402
from main import app  # noqa: E402
from models import (  # noqa: E402
    Clinic,
    Doctor,
    Medicine,
    MonthlyReport,
    MonthlyReportRow,
    Point,
    Prescription,
    RecordAudit,
    Region,
    StockMovement,
    User,
    UserRegion,
)
from routes_reports import bu_ay  # noqa: E402
from routes_stock import bu_gun  # noqa: E402


def tearDownModule():
    engine.dispose()
    _TEMP.cleanup()


class FixesTests(unittest.TestCase):
    def setUp(self):
        assert engine.url.get_backend_name() == "sqlite"
        SQLModel.metadata.drop_all(engine)
        SQLModel.metadata.create_all(engine)
        self.client = TestClient(app)
        with Session(engine) as s:
            for u in (
                User(id=1, login="manager1", ad="Manager One", rol="manager", parol_hash="x"),
                User(id=2, login="manager2", ad="Manager Two", rol="manager", parol_hash="x"),
                User(id=3, login="rep1", ad="Rep One", rol="representative", manager_id=1, parol_hash="x"),
                User(id=4, login="rep2", ad="Rep Two", rol="representative", manager_id=2, parol_hash="x"),
                User(id=5, login="rep3", ad="Rep Three", rol="representative", manager_id=1, parol_hash="x"),
                User(id=6, login="admin", ad="Admin", rol="admin", parol_hash="x"),
            ):
                s.add(u)
            s.add(Region(id=1, ad="Region One"))
            s.add(Region(id=2, ad="Region Two"))
            s.commit()
            for uid, rid in ((1, 1), (2, 2), (3, 1), (4, 2), (5, 1)):
                s.add(UserRegion(user_id=uid, region_id=rid))
            s.add(Point(id=1, ad="Aptek 1", novu="aptek", region_id=1))
            s.add(Point(id=2, ad="Aptek 2", novu="aptek", region_id=2))
            s.add(Medicine(id=1, ad="Dərman 1"))
            s.add(Clinic(id=1, ad="Klinika 1", region_id=1))
            s.add(Clinic(id=2, ad="Klinika 2", region_id=2))
            s.commit()
            s.add(Doctor(id=1, ad="Həkim 1", clinic_id=1))
            s.add(Doctor(id=2, ad="Həkim 2", clinic_id=2))
            s.commit()
            self.headers = {
                u.id: {"Authorization": "Bearer " + token_yarat(u)}
                for u in s.exec(select(User)).all()
            }

    def call(self, method, path, uid=3, body=None):
        return self.client.request(method, path, headers=self.headers[uid], json=body)

    def hereket(self, uid, novu, say, tarix=None, point_id=1, created_by=None):
        with Session(engine) as s:
            m = StockMovement(
                point_id=point_id,
                medicine_id=1,
                user_id=uid,
                novu=novu,
                say=say,
                tarix=tarix or bu_gun(),
                created_by=created_by or uid,
            )
            s.add(m)
            s.commit()
            s.refresh(m)
            return m.id

    # ---------- D1 / D3 / D4 ----------

    def test_d1_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["status"], "ok")

    def test_d3_d4_removed_endpoints(self):
        self.assertIn(self.client.post("/auth/register", json={}).status_code, (404, 405))
        for path, body in (
            ("/auth/forgot-password", {"email": "a@b.c"}),
            ("/auth/verify-code", {"email": "a@b.c", "kod": "123456"}),
            ("/auth/reset-password", {"reset_token": "x", "yeni_parol": "12345678"}),
        ):
            self.assertIn(self.client.post(path, json=body).status_code, (404, 405), path)
        self.assertIn(self.call("PATCH", "/me/password", 3, {"kohne_parol": "a", "yeni_parol": "bbbbbbbb"}).status_code, (404, 405))

    def test_d9_validation_message_azerbaijani(self):
        r = self.call("POST", "/movements", 3, {"point_id": 1, "medicine_id": 1, "novu": "satis", "say": -5})
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIsInstance(r.json()["detail"], str)
        self.assertIn("böyük olmalıdır", r.json()["detail"])
        r2 = self.call("POST", "/movements", 3, {"point_id": 1})
        self.assertEqual(r2.status_code, 422)
        self.assertIn("məcburi sahədir", r2.json()["detail"])
        r3 = self.client.get("/yoxdur")
        self.assertEqual(r3.status_code, 404)
        self.assertIn("tapılmadı", r3.json()["detail"])

    # ---------- D5 ----------

    def test_d5_reverse_sale_permissions_and_effect(self):
        bugun = bu_gun()
        daxil = self.hereket(6, "daxilolma", 100, bugun - timedelta(days=10))
        satis = self.hereket(3, "satis", 10)
        satis_baska = self.hereket(4, "satis", 7, point_id=2)

        # səbəb məcburidir
        self.assertEqual(self.call("POST", f"/movements/{satis}/reverse", 3, {"sebeb": "   "}).status_code, 422)
        self.assertEqual(self.call("POST", f"/movements/{satis}/reverse", 3, {}).status_code, 422)

        # nümayəndə yalnız öz qeydini
        self.assertEqual(self.call("POST", f"/movements/{satis}/reverse", 5, {"sebeb": "yox"}).status_code, 403)
        self.assertEqual(self.call("POST", f"/movements/{satis}/reverse", 4, {"sebeb": "yox"}).status_code, 403)
        self.assertEqual(self.call("POST", f"/movements/{satis_baska}/reverse", 3, {"sebeb": "yox"}).status_code, 403)
        # daxilolmanı yalnız admin
        self.assertEqual(self.call("POST", f"/movements/{daxil}/reverse", 3, {"sebeb": "yox"}).status_code, 403)
        self.assertEqual(self.call("POST", f"/movements/{daxil}/reverse", 1, {"sebeb": "yox"}).status_code, 403)

        r = self.call("POST", f"/movements/{satis}/reverse", 3, {"sebeb": "Səhv satış"})
        self.assertEqual(r.status_code, 200, r.text)
        eks = r.json()
        self.assertEqual(eks["esas_id"], satis)
        self.assertEqual(eks["say"], -10)
        self.assertEqual(eks["qaliq"], 100)

        with Session(engine) as s:
            esas = s.get(StockMovement, satis)
            yeni = s.get(StockMovement, eks["id"])
            self.assertIsNone(esas.esas_id)
            self.assertEqual(esas.say, 10)
            self.assertEqual(yeni.esas_id, satis)
            self.assertEqual(yeni.sebeb, "Səhv satış")
            aud = s.exec(
                select(RecordAudit).where(
                    RecordAudit.entity == "movement",
                    RecordAudit.entity_id == satis,
                    RecordAudit.action == "reverse",
                )
            ).all()
            self.assertEqual(len(aud), 1)

        # hər qeyd yalnız bir dəfə əks etdirilir; əks qeydin özü də əks etdirilmir
        self.assertEqual(self.call("POST", f"/movements/{satis}/reverse", 3, {"sebeb": "təkrar"}).status_code, 409)
        self.assertEqual(self.call("POST", f"/movements/{eks['id']}/reverse", 3, {"sebeb": "təkrar"}).status_code, 409)
        self.assertEqual(self.call("POST", "/movements/99999/reverse", 3, {"sebeb": "yox"}).status_code, 404)

        # stokda təsir sıfırlanıb
        stock = self.call("GET", "/stock?region=1", 3).json()
        derman = stock["noqteler"][0]["dermanlar"][0]
        self.assertEqual((derman["qaliq"], derman["satilib"]), (100, 0))

        # menecer öz işçisinin, admin isə daxilolmanı əks etdirə bilər
        satis3 = self.hereket(5, "satis", 4)
        r_m = self.call("POST", f"/movements/{satis3}/reverse", 1, {"sebeb": "Menecer qərarı"})
        self.assertEqual(r_m.status_code, 200, r_m.text)
        r_a = self.call("POST", f"/movements/{daxil}/reverse", 6, {"sebeb": "Yanlış daxilolma"})
        self.assertEqual(r_a.status_code, 200, r_a.text)
        stock = self.call("GET", "/stock?region=1", 3).json()
        self.assertEqual(stock["noqteler"][0]["dermanlar"][0]["qaliq"], 0)

    def test_d5_history_flags_and_prescription_reverse(self):
        bugun = bu_gun()
        self.hereket(3, "satis", 5)
        with Session(engine) as s:
            p = Prescription(point_id=1, medicine_id=1, doctor_id=1, say=6, tarix=bugun, created_by=3)
            s.add(p)
            s.commit()
            s.refresh(p)
            pid = p.id

        r = self.call("POST", f"/prescriptions/{pid}/reverse", 3, {"sebeb": "Səhv resept"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["say"], -6)
        self.assertEqual(self.call("POST", f"/prescriptions/{pid}/reverse", 3, {"sebeb": "təkrar"}).status_code, 409)
        self.assertEqual(self.call("POST", f"/prescriptions/{pid}/reverse", 1, {"sebeb": "başqa"}).status_code, 409)

        kartlar = self.call("GET", "/history?region=1", 3).json()
        esas = next(k for k in kartlar if k["entity"] == "prescription" and k["id"] == pid)
        eks = next(k for k in kartlar if k["entity"] == "prescription" and k["esas_id"] == pid)
        self.assertTrue(esas["esas_verilib"])
        self.assertFalse(esas["eks_edile_biler"])
        self.assertFalse(eks["eks_edile_biler"])
        self.assertEqual(eks["sebeb"], "Səhv resept")

        satis_k = next(k for k in kartlar if k["entity"] == "movement")
        # daxilolma olmayan öz satışı əks etdirilə bilər
        self.assertTrue(satis_k["eks_edile_biler"])

        # stokda resept sıfırlanıb
        stock = self.call("GET", "/stock?region=1", 3).json()
        self.assertEqual(stock["noqteler"][0]["dermanlar"][0]["resept"], 0)
        # /stock tarix aralığında əks qeyd də nəzərə alınır
        self.assertEqual(stock["noqteler"][0]["dermanlar"][0]["satilib"], 5)

    # ---------- D6 ----------

    def test_d6_audit_permissions(self):
        self.hereket(3, "satis", 5)
        self.hereket(4, "satis", 5, point_id=2)
        self.hereket(5, "satis", 5)  # eyni regionda, eyni menecerin digər nümayəndəsi
        with Session(engine) as s:
            m1 = s.exec(select(StockMovement).where(StockMovement.created_by == 3)).first()
            m2 = s.exec(select(StockMovement).where(StockMovement.created_by == 4)).first()
            m5 = s.exec(select(StockMovement).where(StockMovement.created_by == 5)).first()
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m1.id}", 3).status_code, 200)
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m1.id}", 1).status_code, 200)
        # nümayəndə yalnız öz qeydinin auditinə baxır (eyni region və eyni menecer olsa da)
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m1.id}", 5).status_code, 403)
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m5.id}", 3).status_code, 403)
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m5.id}", 5).status_code, 200)
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m5.id}", 1).status_code, 200)
        # başqa region
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m2.id}", 3).status_code, 403)
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m2.id}", 1).status_code, 403)
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m2.id}", 2).status_code, 200)
        # menecer öz regionunda olsa da başqa menecerin işçisinin qeydinə baxa bilməz
        with Session(engine) as s:
            s.add(UserRegion(user_id=2, region_id=1))
            s.commit()
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m2.id}", 1).status_code, 403)
        self.assertEqual(self.call("GET", f"/history/audit?entity=movement&entity_id={m1.id}", 6).status_code, 200)
        self.assertEqual(self.call("GET", "/history/audit?entity=movement&entity_id=99999", 3).status_code, 404)
        self.assertEqual(self.call("GET", f"/history/audit?entity=x&entity_id={m1.id}", 3).status_code, 422)

    # ---------- D7 ----------

    def test_d7_stock_from_to(self):
        bugun = bu_gun()
        d1 = bugun - timedelta(days=40)
        d2 = bugun - timedelta(days=30)
        d3 = bugun - timedelta(days=5)
        self.hereket(6, "daxilolma", 100, d1)
        self.hereket(3, "satis", 10, d2)
        self.hereket(3, "satis", 5, d3)

        def kart(q):
            r = self.call("GET", f"/stock?region=1&{q}", 3)
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()["noqteler"][0]["dermanlar"][0]

        # yalnız aralıqdakı satışlar, qalıq `to` tarixinə qədər
        k = kart(f"from={d2.isoformat()}&to={bugun.isoformat()}")
        self.assertEqual((k["satilib"], k["qaliq"]), (15, 85))
        k = kart(f"from={(bugun - timedelta(days=40)).isoformat()}&to={(bugun - timedelta(days=20)).isoformat()}")
        self.assertEqual((k["satilib"], k["qaliq"]), (10, 90))
        k = kart(f"from={bugun.isoformat()}&to={bugun.isoformat()}")
        self.assertEqual((k["satilib"], k["qaliq"]), (0, 85))
        # köhnə month parametri işləməyə davam edir
        r = self.call("GET", "/stock?region=1", 3)
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(r.json()["ay"])

        # səhv tarixlər → 422
        for q in (
            f"from={bugun.isoformat()}&to={(bugun - timedelta(days=1)).isoformat()}",
            f"from={(bugun + timedelta(days=1)).isoformat()}&to={(bugun + timedelta(days=2)).isoformat()}",
            f"to={bugun.isoformat()}",
            f"from={bugun.isoformat()}",
            f"month=2026-01&from={bugun.isoformat()}&to={bugun.isoformat()}",
            "from=abc&to=def",
        ):
            r = self.call("GET", f"/stock?region=1&{q}", 3)
            self.assertEqual(r.status_code, 422, f"{q}: {r.text}")
            self.assertIsInstance(r.json()["detail"], str)


    # ---------- Nümayəndə təcridi və dərman rəngləri ----------

    def test_history_never_shows_other_representative_in_same_region(self):
        bugun = bu_gun()
        m3 = self.hereket(3, "satis", 4)  # Rep One (manager 1)
        m5 = self.hereket(5, "satis", 6)  # Rep Three (manager 1, eyni region)
        m_admin = self.hereket(6, "daxilolma", 100, bugun - timedelta(days=2))
        with Session(engine) as s:
            p5 = Prescription(
                point_id=1, medicine_id=1, doctor_id=1, say=7, tarix=bugun, created_by=5
            )
            s.add(p5)
            s.commit()
            s.refresh(p5)
            p5_id = p5.id

        kart3 = self.call("GET", "/history?region=1", 3).json()
        ids3 = {(k["entity"], k["id"]) for k in kart3}
        self.assertIn(("movement", m3), ids3)
        self.assertIn(("movement", m_admin), ids3)
        self.assertNotIn(("movement", m5), ids3)
        self.assertNotIn(("prescription", p5_id), ids3)
        self.assertNotIn("Rep Three", {k["user_ad"] for k in kart3})

        kart5 = self.call("GET", "/history?region=1", 5).json()
        ids5 = {(k["entity"], k["id"]) for k in kart5}
        self.assertIn(("movement", m5), ids5)
        self.assertIn(("prescription", p5_id), ids5)
        self.assertNotIn(("movement", m3), ids5)
        self.assertNotIn("Rep One", {k["user_ad"] for k in kart5})

        # menecer öz işçilərinin qeydlərini görür
        kart1 = self.call("GET", "/history?region=1", 1).json()
        ids1 = {(k["entity"], k["id"]) for k in kart1}
        self.assertTrue({("movement", m3), ("movement", m5), ("prescription", p5_id)} <= ids1)

    def test_medicine_color_index_is_sequential_for_active_medicines(self):
        with Session(engine) as s:
            s.add(Medicine(id=2, ad="Inactive med", active=False))
            s.add(Medicine(id=3, ad="Active med 2"))
            s.add(Medicine(id=4, ad="Active med 3"))
            s.commit()
        # aktivlər id sırası ilə 0,1,2; deaktivlər onlardan sonra
        expected = {1: 0, 3: 1, 4: 2}
        meds = self.call("GET", "/medicines", 3).json()
        self.assertEqual([(m["id"], m["sira"]) for m in meds], [(1, 0), (3, 1), (4, 2)])

        stock = self.call("GET", "/stock?region=1", 3).json()
        self.assertEqual({d["medicine_id"]: d["sira"] for d in stock["cemi"]}, expected)
        for p in stock["noqteler"]:
            for d in p["dermanlar"]:
                self.assertEqual(d["sira"], expected[d["medicine_id"]])

        summary = self.call("GET", "/reports/summary?region=1", 3).json()
        self.assertEqual({d["id"]: d["sira"] for d in summary["dermanlar"]}, expected)

        opts = self.call("GET", "/stock-requests/options", 3).json()
        self.assertEqual({m["id"]: m["sira"] for m in opts["medicines"]}, expected)
        for item in opts["items"]:
            self.assertEqual(item["sira"], expected[item["medicine_id"]])

        # menecer hesabat detalları da eyni indeksi işlədir
        with Session(engine) as s:
            h = MonthlyReport(user_id=5, ay=bu_ay(), status="gonderildi", created_by=5)
            s.add(h)
            s.flush()
            s.add(MonthlyReportRow(report_id=h.id, doctor_id=1, medicine_id=3, say=5))
            s.add(MonthlyReportRow(report_id=h.id, doctor_id=1, medicine_id=4, say=7))
            s.commit()
            hid = h.id
        detail = self.call("GET", f"/manager/reports/{hid}", 1)
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(
            {d["medicine_id"]: d["sira"] for d in detail.json()["dermanlar"]},
            {3: 1, 4: 2},
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
