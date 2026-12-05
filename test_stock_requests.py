import base64
import io
import os
import tempfile
import unittest
from datetime import timedelta
from decimal import Decimal

_TEMP = tempfile.TemporaryDirectory(prefix="medstock-requests-")
os.environ["DATABASE_URL"] = "sqlite:///" + _TEMP.name.replace("\\", "/") + "/test.db"
os.environ["JWT_SECRET"] = "isolated-stock-request-test-secret-not-for-production"

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import SQLModel, Session, select
from sqlalchemy import func

from admin_panel import admin_qur
from auth import router as auth_router, token_yarat
from database import engine
from models import Clinic, Doctor, Medicine, MedicinePrice, MonthlyReport, MonthlyReportRow, Notification, Point, Region, StockMovement, User, UserRegion
from routes_stock import bu_gun, nokte_qaliqi, router as stock_router
from routes_stock_requests import router
from routes_history import router as history_router
from routes_reference import router as reference_router
from routes_reports import router as reports_router, bu_ay
from routes_summary import router as summary_router, ay_cix
from routes_manager import router as manager_router
from security import parol_hashle

app = FastAPI()
app.include_router(auth_router)
app.include_router(router)
app.include_router(history_router)
app.include_router(reference_router)
app.include_router(reports_router)
app.include_router(summary_router)
app.include_router(manager_router)
app.include_router(stock_router)
admin_qur(app)


def tearDownModule():
    engine.dispose()
    _TEMP.cleanup()


class StockRequestTests(unittest.TestCase):
    def setUp(self):
        assert engine.url.get_backend_name() == "sqlite" and _TEMP.name.replace("\\", "/") in engine.url.database
        SQLModel.metadata.drop_all(engine)
        SQLModel.metadata.create_all(engine)
        self.client = TestClient(app)
        with Session(engine) as s:
            users = [User(id=1, login="manager1", ad="Manager One", rol="manager", parol_hash="unused"),
                     User(id=2, login="manager2", ad="Manager Two", rol="manager", parol_hash="unused"),
                     User(id=3, login="rep1", ad="Rep One", rol="representative", manager_id=1, parol_hash="unused"),
                     User(id=4, login="rep2", ad="Rep Two", rol="representative", manager_id=2, parol_hash="unused"),
                     User(id=5, login="lone", ad="Lone Rep", rol="representative", parol_hash="unused"),
                     User(id=6, login="admin", ad="Admin", rol="admin", parol_hash="unused")]
            for u in users:
                s.add(u)
            s.add(Region(id=1, ad="Region One")); s.add(Region(id=2, ad="Region Two"))
            s.commit()
            for uid, rid in [(3, 1), (4, 2), (5, 1)]:
                s.add(UserRegion(user_id=uid, region_id=rid))
            for p in [Point(id=1, ad="Pharmacy One", novu="aptek", region_id=1), Point(id=2, ad="Pharmacy Two", novu="aptek", region_id=1), Point(id=3, ad="Depot", novu="depo", region_id=1), Point(id=4, ad="Other Pharmacy", novu="aptek", region_id=2), Point(id=5, ad="Inactive", novu="aptek", region_id=1, active=False)]:
                s.add(p)
            for d in [Medicine(id=1, ad="Low Medicine"), Medicine(id=2, ad="Normal Medicine"), Medicine(id=3, ad="Inactive Medicine", active=False)]:
                s.add(d)
            s.commit()
            for pid in (1, 2, 3):
                s.add(StockMovement(point_id=pid, medicine_id=2, user_id=3, novu="daxilolma", say=100, tarix=bu_gun()))
            s.add(StockMovement(point_id=1, medicine_id=1, user_id=3, novu="daxilolma", say=5, tarix=bu_gun()))
            s.commit()
            self.headers = {u.id: {"Authorization": "Bearer " + token_yarat(u)} for u in users}

    def call(self, method, path, uid=3, body=None):
        return self.client.request(method, path, headers=self.headers[uid], json=body)

    def create(self, rows=None, uid=3):
        rows = [{"point_id": 1, "medicine_id": 1, "say": 30}] if rows is None else rows
        r = self.call("POST", "/stock-requests", uid, {"setirler": rows})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["id"]

    def submit(self, rid):
        r = self.call("POST", f"/stock-requests/{rid}/submit")
        self.assertEqual(r.status_code, 200, r.text)

    def acceptance_fixture(self, clinics=True):
        hashed = parol_hashle("IsolatedAcceptance2026")
        with Session(engine) as s:
            for uid in (1, 2, 3, 4, 6):
                user = s.get(User, uid)
                user.parol_hash = hashed
                s.add(user)
            for uid, rid in ((1, 1), (2, 2)):
                s.add(UserRegion(user_id=uid, region_id=rid))
            if clinics:
                s.add(Clinic(id=1, ad="Clinic One", region_id=1))
                s.add(Clinic(id=2, ad="Clinic Two", region_id=2))
                s.commit()
                for did, cid in ((1, 1), (2, 1), (3, 2), (4, 2)):
                    s.add(Doctor(id=did, ad=f"Doctor {did}", clinic_id=cid))
            s.commit()

    def test_acceptance_login_roles_and_anonymous_access(self):
        self.acceptance_fixture()
        for login, role in (("rep1", "representative"), ("manager1", "manager")):
            response = self.client.post("/auth/login", json={"login": login, "parol": "IsolatedAcceptance2026"})
            self.assertEqual(response.status_code, 200, response.text)
            me = self.client.get("/me", headers={"Authorization": "Bearer " + response.json()["token"]})
            self.assertEqual((me.status_code, me.json()["rol"]), (200, role))
        self.assertEqual(self.client.post("/auth/login", json={"login": "rep1", "parol": "wrong"}).status_code, 401)
        for path in ("/me", "/regions", "/doctors", "/stock?region=1", "/reports/monthly", "/reports/summary", "/manager/reports"):
            self.assertEqual(self.client.get(path).status_code, 401, path)
        self.assertEqual(self.call("GET", "/manager/reports", 3).status_code, 403)
        self.assertEqual(self.call("GET", "/reports/monthly", 1).status_code, 403)
        self.assertEqual(self.client.get("/docs").status_code, 200)

    def test_acceptance_admin_creation_and_inactive_doctor(self):
        self.acceptance_fixture(clinics=False)
        for login in ("rep1", "manager1"):
            denied = TestClient(app)
            denied.post("/admin/login", data={"username": login, "password": "IsolatedAcceptance2026"})
            response = denied.get("/admin/region/list", follow_redirects=False)
            self.assertEqual(response.status_code, 302)
            self.assertIn("/admin/login", response.headers["location"])
            denied.close()
        response = self.client.post("/admin/login", data={"username": "admin", "password": "IsolatedAcceptance2026"}, follow_redirects=False)
        self.assertEqual(response.status_code, 302)

        def create(model, identity, name, **fields):
            data = {"ad": name, "active": "y", "save": "Save", **fields}
            response = self.client.post(f"/admin/{identity}/create", data=data, follow_redirects=False)
            self.assertEqual(response.status_code, 302, response.text[:500])
            with Session(engine) as s:
                row = s.exec(select(model).where(model.ad == name)).one()
                self.assertEqual(row.created_by, 6)
                return row.id

        regions = [create(Region, "region", f"Acceptance region {i}") for i in range(3)]
        medicines = [create(Medicine, "medicine", f"Acceptance medicine {i}") for i in range(3)]
        clinics = [create(Clinic, "clinic", f"Acceptance clinic {i}", region=str(regions[0])) for i in range(2)]
        doctors = [create(Doctor, "doctor", f"Acceptance doctor {i}", clinic=str(clinics[i % 2])) for i in range(4)]
        points = [create(Point, "point", f"Acceptance point {i}", region=str(regions[0]), novu="depo" if i == 2 else "aptek") for i in range(3)]
        with Session(engine) as s:
            for rid in regions:
                s.add(UserRegion(user_id=3, region_id=rid))
            s.commit()
        self.assertTrue(set(regions).issubset({r["id"] for r in self.call("GET", "/regions").json()}))
        self.assertTrue(set(medicines).issubset({r["id"] for r in self.call("GET", "/medicines").json()}))
        self.assertEqual({r["id"] for r in self.call("GET", f"/doctors?region={regions[0]}").json()}, set(doctors))
        self.assertEqual({r["id"] for r in self.call("GET", f"/stock?region={regions[0]}").json()["noqteler"]}, set(points))
        response = self.client.post(f"/admin/doctor/edit/{doctors[0]}", data={"ad": "Deactivated doctor", "clinic": str(clinics[0]), "save": "Save"}, follow_redirects=False)
        self.assertEqual(response.status_code, 302, response.text[:500])
        self.assertNotIn(doctors[0], {r["id"] for r in self.call("GET", "/doctors").json()})
        report = self.call("GET", "/reports/monthly").json()
        rejected = self.call("PUT", f"/reports/monthly/{report['id']}", body={"setirler": [{"doctor_id": doctors[0], "medicine_id": medicines[0], "say": 7}]})
        self.assertEqual(rejected.status_code, 422)

    def test_acceptance_monthly_submit_totals_and_locked_edit(self):
        self.acceptance_fixture()
        report = self.call("GET", "/reports/monthly").json()
        rid = report["id"]
        body = {"setirler": [{"doctor_id": 1, "medicine_id": 1, "say": 7}, {"doctor_id": 2, "medicine_id": 2, "say": 4}]}
        self.assertEqual(self.call("PUT", f"/reports/monthly/{rid}", body=body).status_code, 200)
        self.assertEqual(self.call("GET", "/reports/monthly").json()["setirler"], body["setirler"])
        self.assertIsNone(self.call("GET", "/manager/reports", 1).json()["iscilar"][0]["hesabat_id"])
        sent = self.call("POST", f"/reports/monthly/{rid}/submit")
        self.assertEqual(sent.status_code, 200)
        self.assertFalse(sent.json()["redakte_oluna_biler"])
        self.assertEqual(self.call("PUT", f"/reports/monthly/{rid}", body=body).status_code, 409)
        self.assertEqual(self.call("POST", f"/reports/monthly/{rid}/submit").status_code, 409)
        listed = self.call("GET", "/manager/reports", 1).json()["iscilar"][0]
        self.assertEqual((listed["hesabat_id"], listed["cemi"], listed["status"]), (rid, 11, "gonderildi"))
        detail = self.call("GET", f"/manager/reports/{rid}", 1).json()
        self.assertEqual(detail["cemi"], 11)
        for uid in (1, 3):
            summary = self.call("GET", "/reports/summary?region=1", uid).json()
            self.assertEqual(summary["cemi"], 11)
            self.assertEqual({d["id"]: d["cemi"] for d in summary["dermanlar"]}, {1: 7, 2: 4})
            self.assertEqual(sum(d["cemi"] for d in summary["hekimler"]), 11)
            self.assertEqual(summary["son_6_ay"][-1]["cemi"], 11)
        self.assertEqual(self.call("POST", f"/manager/reports/{rid}/approve", 1).status_code, 200)
        self.assertEqual(self.call("GET", "/reports/monthly").json()["status"], "tesdiqlendi")
        self.assertEqual(self.call("PUT", f"/reports/monthly/{rid}", body=body).status_code, 409)

    def test_acceptance_manager_return_comment_and_resubmit(self):
        self.acceptance_fixture()
        rid = self.call("GET", "/reports/monthly").json()["id"]
        body = {"setirler": [{"doctor_id": 1, "medicine_id": 1, "say": 7}]}
        self.call("PUT", f"/reports/monthly/{rid}", body=body)
        self.call("POST", f"/reports/monthly/{rid}/submit")
        for comment in ("", "   "):
            self.assertEqual(self.call("POST", f"/manager/reports/{rid}/return", 1, {"serh": comment}).status_code, 422)
        self.assertEqual(self.call("POST", f"/manager/reports/{rid}/return", 1, {"serh": "Please verify quantity"}).status_code, 200)
        returned = self.call("GET", "/reports/monthly").json()
        self.assertTrue(returned["redakte_oluna_biler"])
        self.assertEqual(returned["menecer_serhi"], "Please verify quantity")
        self.assertEqual(self.call("GET", "/reports/summary", 1).json()["cemi"], 0)
        body["setirler"][0]["say"] = 9
        self.assertEqual(self.call("PUT", f"/reports/monthly/{rid}", body=body).status_code, 200)
        self.assertEqual(self.call("POST", f"/reports/monthly/{rid}/submit").status_code, 200)
        self.assertEqual(self.call("GET", "/reports/summary", 1).json()["cemi"], 9)
        self.assertEqual(self.call("POST", f"/manager/reports/{rid}/approve", 1).status_code, 200)
        self.assertEqual(self.call("POST", f"/manager/reports/{rid}/return", 1, {"serh": "Again"}).status_code, 409)

    def test_acceptance_other_manager_cannot_read_or_decide(self):
        self.acceptance_fixture()
        rid = self.call("GET", "/reports/monthly").json()["id"]
        self.call("PUT", f"/reports/monthly/{rid}", body={"setirler": [{"doctor_id": 1, "medicine_id": 1, "say": 7}]})
        self.call("POST", f"/reports/monthly/{rid}/submit")
        self.assertEqual(self.call("GET", f"/manager/reports/{rid}", 2).status_code, 403)
        self.assertEqual(self.call("POST", f"/manager/reports/{rid}/approve", 2).status_code, 403)
        self.assertEqual(self.call("POST", f"/manager/reports/{rid}/return", 2, {"serh": "Unauthorized"}).status_code, 403)
        self.assertNotIn(3, {r["user_id"] for r in self.call("GET", "/manager/reports", 2).json()["iscilar"]})
        self.assertEqual(self.call("GET", "/reports/summary", 2).json()["cemi"], 0)
        self.assertEqual(self.call("GET", "/reports/monthly").json()["status"], "gonderildi")

    def test_acceptance_stock_formula_sale_return_and_prescription(self):
        self.acceptance_fixture()
        today = bu_gun()
        with Session(engine) as s:
            for kind, quantity, day in (("daxilolma", 20, today), ("satis", 6, today), ("geri_qaytarma", 2, today), ("daxilolma", 99, today + timedelta(days=1))):
                s.add(StockMovement(point_id=1, medicine_id=1, user_id=3, novu=kind, say=quantity, tarix=day))
            s.commit()

        def card():
            stock = self.call("GET", "/stock?region=1").json()
            point = next(p for p in stock["noqteler"] if p["id"] == 1)
            return next(d for d in point["dermanlar"] if d["medicine_id"] == 1)

        self.assertEqual((card()["qaliq"], card()["satilib"]), (21, 6))
        body = {"point_id": 1, "medicine_id": 1, "novu": "satis", "say": 3, "tarix": today.isoformat()}
        sale = self.call("POST", "/movements", body=body)
        self.assertEqual((sale.status_code, sale.json()["qaliq"]), (200, 18))
        self.assertEqual((card()["qaliq"], card()["satilib"]), (18, 9))
        body.update(novu="geri_qaytarma", say=1)
        self.assertEqual(self.call("POST", "/movements", body=body).json()["qaliq"], 19)
        prescription = self.call("POST", "/prescriptions", body={"point_id": 1, "medicine_id": 1, "doctor_id": 1, "say": 4, "tarix": today.isoformat()})
        self.assertEqual(prescription.status_code, 200, prescription.text)
        self.assertEqual((card()["qaliq"], card()["resept"]), (19, 4))
        for quantity in (0, -1):
            self.assertEqual(self.call("POST", "/movements", body={**body, "say": quantity}).status_code, 422)
        self.assertEqual(self.call("POST", "/movements", body={**body, "point_id": 4}).status_code, 403)

    def test_acceptance_summary_matches_database_by_month_and_owner(self):
        self.acceptance_fixture()
        current = bu_ay()
        with Session(engine) as s:
            for uid, doctor, month, status, quantity in ((3, 1, current, "gonderildi", 7), (3, 2, ay_cix(current, 1), "tesdiqlendi", 4), (3, 1, ay_cix(current, 5), "tesdiqlendi", 2), (3, 1, ay_cix(current, 6), "tesdiqlendi", 50), (4, 3, current, "gonderildi", 99), (5, 2, current, "qaralama", 100)):
                report = MonthlyReport(user_id=uid, ay=month, status=status)
                s.add(report)
                s.flush()
                s.add(MonthlyReportRow(report_id=report.id, doctor_id=doctor, medicine_id=1, say=quantity))
            s.commit()
            expected = s.exec(select(func.sum(MonthlyReportRow.say)).join(MonthlyReport, MonthlyReportRow.report_id == MonthlyReport.id).where(MonthlyReport.user_id == 3, MonthlyReport.ay == current)).one()
        for uid in (1, 3):
            summary = self.call("GET", "/reports/summary?region=1", uid).json()
            self.assertEqual(summary["cemi"], expected)
            self.assertEqual(summary["evvelki_cemi"], 4)
            self.assertEqual([r["cemi"] for r in summary["son_6_ay"]], [2, 0, 0, 0, 4, 7])
        manager = self.call("GET", "/reports/summary", 1).json()
        self.assertEqual(manager["iscilar"], [{"id": 3, "ad": "Rep One", "cemi": 7}])
        self.assertEqual(manager["regionlar"], [{"id": 1, "ad": "Region One", "cemi": 7}])
        self.assertEqual(self.call("GET", "/reports/summary?region=2", 1).status_code, 403)

    def test_draft_saved_private_and_reload(self):
        rid = self.create()
        self.assertEqual(self.call("GET", "/stock-requests", 1).json(), [])
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}", 1).status_code, 403)
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}", 4).status_code, 403)
        self.assertEqual(self.call("GET", "/notifications", 1).json()["unread"], 0)
        r = self.call("PUT", f"/stock-requests/{rid}", body={"setirler": [{"point_id": 2, "medicine_id": 1, "say": 42}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}").json()["setirler"][0]["say"], 42)
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}").json()["setirler"][0]["point_id"], 2)

    def test_submit_hold_approve_notifications_and_incoming_stock(self):
        rid = self.create()
        self.submit(rid)
        self.assertEqual(self.call("POST", f"/stock-requests/{rid}/submit").status_code, 409)
        self.assertEqual(self.call("PUT", f"/stock-requests/{rid}", body={"setirler": []}).status_code, 409)
        self.assertEqual(len(self.call("GET", "/stock-requests", 1).json()), 1)
        self.assertEqual(self.call("GET", "/stock-requests", 2).json(), [])
        self.assertEqual(self.call("POST", f"/stock-requests/{rid}/decision", 2, {"status": "tesdiqlendi"}).status_code, 403)
        self.assertEqual(self.call("POST", f"/stock-requests/{rid}/decision", 3, {"status": "tesdiqlendi"}).status_code, 403)
        b = self.call("GET", "/notifications", 1).json()
        self.assertEqual(b["unread"], 1)
        nid = b["items"][0]["id"]
        self.assertEqual(self.call("POST", f"/notifications/{nid}/read", 2).status_code, 404)
        for status in ("gozleyir", "tesdiqlendi"):
            r = self.call("POST", f"/stock-requests/{rid}/decision", 1, {"status": status, "serh": "Shipment planned"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(self.call("GET", "/notifications", 1).json()["unread"], 0)
            self.assertEqual(self.call("POST", f"/stock-requests/{rid}/decision", 1, {"status": status}).status_code, 409)
            with Session(engine) as s:
                self.assertEqual(len(s.exec(select(StockMovement)).all()), 4 if status == "gozleyir" else 5)
                self.assertEqual(nokte_qaliqi(s, 1, 1), 5 if status == "gozleyir" else 35)
        self.assertEqual(self.call("POST", f"/notifications/{nid}/read", 1).status_code, 200)
        self.assertEqual(self.call("GET", "/notifications", 3).json()["unread"], 2)
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}").json()["status"], "tesdiqlendi")
        self.assertEqual(self.call("POST", f"/stock-requests/{rid}/decision", 1, {"status": "gozleyir"}).status_code, 409)
        with Session(engine) as s:
            movements = s.exec(select(StockMovement).order_by(StockMovement.id)).all()
            self.assertEqual(len(movements), 5)
            incoming = movements[-1]
            self.assertEqual((incoming.point_id, incoming.medicine_id, incoming.say, incoming.novu), (1, 1, 30, "daxilolma"))
            self.assertEqual((incoming.user_id, incoming.created_by, incoming.tarix, incoming.sebeb), (1, 1, bu_gun(), f"Stok tələbi #{rid}"))
            self.assertEqual(len(s.exec(select(Notification)).all()), 3)

    def test_direct_approval_adds_each_pharmacy_once(self):
        rid = self.create([{"point_id": 1, "medicine_id": 1, "say": 25}, {"point_id": 2, "medicine_id": 1, "say": 50}])
        self.submit(rid)
        r = self.call("POST", f"/stock-requests/{rid}/decision", 1, {"status": "tesdiqlendi"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.call("POST", f"/stock-requests/{rid}/decision", 1, {"status": "tesdiqlendi"}).status_code, 409)
        with Session(engine) as s:
            self.assertEqual(len(s.exec(select(StockMovement)).all()), 6)
            self.assertEqual(nokte_qaliqi(s, 1, 1), 30)
            self.assertEqual(nokte_qaliqi(s, 2, 1), 50)
            self.assertEqual(nokte_qaliqi(s, 3, 1), 0)
        self.assertEqual({i["point_id"] for i in self.call("GET", "/stock-requests/options").json()["items"]}, {3})
        self.assertEqual(self.call("GET", "/notifications", 3).json()["unread"], 1)

    def test_invalid_approval_target_rolls_back_all_rows(self):
        rid = self.create([{"point_id": 1, "medicine_id": 1, "say": 25}, {"point_id": 2, "medicine_id": 1, "say": 50}])
        self.submit(rid)
        with Session(engine) as s:
            point = s.get(Point, 2)
            point.active = False
            s.add(point)
            s.commit()
        r = self.call("POST", f"/stock-requests/{rid}/decision", 1, {"status": "tesdiqlendi"})
        self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}").json()["status"], "gonderildi")
        self.assertEqual(self.call("GET", "/notifications", 1).json()["unread"], 1)
        self.assertEqual(self.call("GET", "/notifications", 3).json()["unread"], 0)
        with Session(engine) as s:
            self.assertEqual(len(s.exec(select(StockMovement)).all()), 4)
            self.assertEqual(nokte_qaliqi(s, 1, 1), 5)
            self.assertEqual(len(s.exec(select(Notification)).all()), 1)

    def test_submitted_request_can_be_approved_after_stock_recovers(self):
        rid = self.create()
        self.submit(rid)
        with Session(engine) as s:
            for pid in (1, 2, 3):
                s.add(StockMovement(point_id=pid, medicine_id=1, user_id=3, novu="daxilolma", say=100, tarix=bu_gun()))
            s.commit()
        r = self.call("POST", f"/stock-requests/{rid}/decision", 1, {"status": "tesdiqlendi"})
        self.assertEqual(r.status_code, 200, r.text)
        with Session(engine) as s:
            self.assertEqual(nokte_qaliqi(s, 1, 1), 135)

    def test_input_scope_and_eligibility(self):
        for quantity in (0, -1, 100001, 1.5, "2", True):
            self.assertEqual(self.call("POST", "/stock-requests", body={"setirler": [{"point_id": 1, "medicine_id": 1, "say": quantity}]}).status_code, 422)
        row = {"point_id": 1, "medicine_id": 1, "say": 5}
        self.assertEqual(self.call("POST", "/stock-requests", body={"setirler": [row, row]}).status_code, 422)
        for pid, mid, expected in [(4, 1, 403), (3, 1, 422), (5, 1, 404), (1, 3, 404), (1, 2, 409)]:
            self.assertEqual(self.call("POST", "/stock-requests", body={"setirler": [{"point_id": pid, "medicine_id": mid, "say": 10}]}).status_code, expected)
        self.assertEqual(self.call("POST", "/stock-requests", 1, {"setirler": [row]}).status_code, 403)
        self.assertEqual(self.call("POST", "/stock-requests", 6, {"setirler": [row]}).status_code, 403)
        self.assertEqual(self.client.get("/stock-requests").status_code, 401)
        options = self.call("GET", "/stock-requests/options").json()
        self.assertEqual(len(options["items"]), 3)
        self.assertEqual(len(options["pharmacies"]), 2)
        self.assertEqual({i["medicine_id"] for i in options["items"]}, {1})
        self.assertEqual(options["manager_ad"], "Manager One")

    def test_empty_no_manager_and_recovered_stock(self):
        empty = self.create([])
        self.assertEqual(self.call("POST", f"/stock-requests/{empty}/submit").status_code, 422)
        lone = self.create(uid=5)
        self.assertEqual(self.call("POST", f"/stock-requests/{lone}/submit", 5).status_code, 409)
        rid = self.create()
        with Session(engine) as s:
            for pid in (1, 2, 3):
                s.add(StockMovement(point_id=pid, medicine_id=1, user_id=3, novu="daxilolma", say=100, tarix=bu_gun()))
            s.commit()
        self.assertEqual(self.call("POST", f"/stock-requests/{rid}/submit").status_code, 409)
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}").json()["status"], "qaralama")

    def test_manager_reassignment_revokes_old_access(self):
        rid = self.create(); self.submit(rid)
        nid = self.call("GET", "/notifications", 1).json()["items"][0]["id"]
        with Session(engine) as s:
            u = s.get(User, 3); u.manager_id = 2; s.add(u); s.commit()
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}", 1).status_code, 403)
        self.assertEqual(self.call("GET", "/notifications", 1).json()["unread"], 0)
        self.assertEqual(self.call("POST", f"/notifications/{nid}/read", 1).status_code, 404)
        self.assertEqual(self.call("GET", f"/stock-requests/{rid}", 2).status_code, 200)

    def test_sales_excel_has_all_region_points_and_only_own_sales(self):
        from openpyxl import load_workbook

        today = bu_gun()
        with Session(engine) as s:
            s.add(MedicinePrice(medicine_id=1, qiymet=Decimal("1.25"), baslama_tarixi=today))
            s.add(MedicinePrice(medicine_id=2, qiymet=Decimal("3.40"), baslama_tarixi=today))
            for pid, mid, quantity, uid, kind in [
                (1, 1, 3, 3, "satis"), (2, 1, 4, 3, "satis"), (3, 1, 2, 3, "satis"),
                (1, 2, 2, 3, "satis"), (1, 1, 99, 4, "satis"), (4, 1, 99, 3, "satis"),
                (5, 1, 99, 3, "satis"), (1, 3, 99, 3, "satis"),
                (1, 1, 7, 3, "geri_qaytarma"),
            ]:
                s.add(StockMovement(point_id=pid, medicine_id=mid, user_id=uid, created_by=6,
                                    novu=kind, say=quantity, tarix=today))
            s.commit()
        r = self.call("GET", f"/history/export?region=1&month={today:%Y-%m}&point_id=1")
        self.assertEqual(r.status_code, 200)
        self.assertIn("medstock-satis-1-", r.headers["content-disposition"])
        book = load_workbook(io.BytesIO(r.content))
        sheet = book.active
        self.assertEqual(sheet.title, "Satış")
        self.assertEqual(sheet["A1"].value, "Region One")
        self.assertEqual(sheet["B1"].value, "Nümayəndə adı: Rep One")
        self.assertEqual([c.value for c in sheet[2]],
                         ["Dərman adı", "Pharmacy One", "Pharmacy Two", "Depot", "Say", "Qiymət", "Cəm"])
        self.assertEqual([c.value for c in sheet[3]], ["Low Medicine", 3, 4, 2, 9, 1.25, 11.25])
        self.assertEqual([c.value for c in sheet[4]], ["Normal Medicine", 2, None, None, 2, 3.4, 6.8])
        self.assertEqual((sheet["A5"].value, sheet["E5"].value), ("Cəmi mal", 11))
        self.assertEqual((sheet["A6"].value, sheet["G6"].value), ("Cəmi pul", 18.05))
        self.assertEqual((sheet.max_column, sheet.max_row), (7, 6))
        self.assertEqual(sheet.freeze_panes, "B3")
        self.assertEqual(sheet.auto_filter.ref, "A2:G4")
        self.assertEqual(sheet.page_setup.fitToWidth, 1)
        self.assertEqual(sheet.page_setup.orientation, "landscape")
        self.assertEqual(sheet["G3"].data_type, "n")
        for row in sheet:
            for cell in row:
                self.assertNotEqual(cell.data_type, "f")
        book.close()

    def test_sales_excel_month_and_effective_prices(self):
        from openpyxl import load_workbook

        today = bu_gun()
        previous = today.replace(day=1) - timedelta(days=1)
        with Session(engine) as s:
            for price, start in [("1.10", previous), ("1.25", today), ("9.00", today + timedelta(days=1))]:
                s.add(MedicinePrice(medicine_id=1, qiymet=Decimal(price), baslama_tarixi=start))
            for quantity, day in [(3, today), (11, previous)]:
                s.add(StockMovement(point_id=1, medicine_id=1, user_id=3,
                                    novu="satis", say=quantity, tarix=day))
            s.commit()
        for month, quantity, price, amount in [(f"&month={today:%Y-%m}", 3, 1.25, 3.75),
                                              (f"&month={previous:%Y-%m}", 11, 1.1, 12.1),
                                              ("", 14, 1.25, 17.5)]:
            r = self.call("GET", f"/history/export?region=1{month}")
            self.assertEqual(r.status_code, 200)
            book = load_workbook(io.BytesIO(r.content))
            sheet = book.active
            self.assertEqual([sheet[c].value for c in ("E3", "F3", "G3")], [quantity, price, amount])
            book.close()
        future = today.replace(day=28) + timedelta(days=4)
        self.assertEqual(self.call("GET", f"/history/export?region=1&month={future:%Y-%m}").status_code, 400)
        self.assertEqual(self.call("GET", "/history/export?region=1&month=invalid").status_code, 422)
        self.assertEqual(self.call("GET", "/history/export?region=2").status_code, 403)
        self.assertEqual(self.client.get("/history/export?region=1").status_code, 401)

    def test_sales_excel_names_stay_literal_text(self):
        from openpyxl import load_workbook

        text = '=HYPERLINK("https://example.invalid","name")'
        with Session(engine) as s:
            s.get(Region, 1).ad = text
            s.get(Point, 1).ad = text
            s.get(Medicine, 1).ad = text
            s.get(User, 3).ad = text
            s.commit()
        r = self.call("GET", "/history/export?region=1")
        self.assertEqual(r.status_code, 200)
        book = load_workbook(io.BytesIO(r.content))
        sheet = book.active
        for address in ("A1", "B2", "A3"):
            self.assertEqual(sheet[address].value, text)
            self.assertEqual(sheet[address].data_type, "s")
        self.assertEqual(sheet["B1"].value, "Nümayəndə adı: " + text)
        book.close()

    def test_sales_excel_missing_price_does_not_understate_total(self):
        from openpyxl import load_workbook

        with Session(engine) as s:
            s.add(StockMovement(point_id=1, medicine_id=1, user_id=3,
                                novu="satis", say=3, tarix=bu_gun()))
            s.commit()
        book = load_workbook(io.BytesIO(self.call("GET", "/history/export?region=1").content))
        sheet = book.active
        self.assertEqual(sheet["E3"].value, 3)
        self.assertIsNone(sheet["F3"].value)
        self.assertIsNone(sheet["G3"].value)
        self.assertEqual(sheet["E5"].value, 3)
        self.assertIsNone(sheet["G6"].value)
        book.close()

    def test_sales_excel_empty_region_is_valid(self):
        from openpyxl import load_workbook

        with Session(engine) as s:
            for pid in (1, 2, 3):
                s.get(Point, pid).active = False
            s.commit()
        r = self.call("GET", "/history/export?region=1")
        self.assertEqual(r.status_code, 200)
        book = load_workbook(io.BytesIO(r.content))
        sheet = book.active
        self.assertEqual([c.value for c in sheet[2]], ["Dərman adı", "Say", "Qiymət", "Cəm"])
        self.assertEqual(sheet["B5"].value, 0)
        self.assertEqual(sheet["D6"].value, 0)
        book.close()

    def test_photo_validation_persistence_and_removal(self):
        out = io.BytesIO(); Image.new("RGB", (80, 60), "red").save(out, "PNG")
        data = "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()
        r = self.call("PUT", "/me/photo", body={"data": data})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["photo"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(self.call("GET", "/me").json()["photo"], r.json()["photo"])
        self.assertIsNone(self.call("GET", "/me", 4).json()["photo"])
        for bad in ("data:image/svg+xml;base64,PHN2Zy8+", "data:image/png;base64,PHN2Zy8+", "data:image/png;base64,!bad", "https://example.invalid/avatar.png"):
            self.assertEqual(self.call("PUT", "/me/photo", body={"data": bad}).status_code, 422)
        out = io.BytesIO(); Image.new("RGB", (4097, 1)).save(out, "PNG")
        self.assertEqual(self.call("PUT", "/me/photo", body={"data": "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()}).status_code, 422)
        self.assertEqual(self.call("PUT", "/me/photo", body={"data": "data:image/png;base64," + "A" * 2800001}).status_code, 422)
        self.assertIsNone(self.call("DELETE", "/me/photo").json()["photo"])
        self.assertIsNone(self.call("GET", "/me").json()["photo"])


if __name__ == "__main__":
    unittest.main()
