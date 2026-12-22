"""D8 — Demo/test məlumatları ilə bazanı doldurur.

Qaydalar:
- Yalnız BOŞ cədvəlləri doldurur; dolu cədvəllərə toxunmur.
- Təkrar işə salındıqda dublikat yaratmır (boş olmayan cədvəllər ötürülür).
- Bütün adlar uydurmadır və yalnız bu fayldadır.
- Test hesablarının login/şifrələri skriptin sonunda çap olunur.

İşə salma:
    python seed_demo.py
"""

import calendar
import random
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from database import engine
from models import (
    Clinic,
    Doctor,
    Medicine,
    MedicinePrice,
    MonthlyReport,
    MonthlyReportRow,
    Point,
    Prescription,
    Region,
    Setting,
    StockMovement,
    User,
    UserRegion,
)
from security import parol_hashle

BAKI = timezone(timedelta(hours=4))
DEMO_PAROL = "DemoParol-2026!"
DEMO_PREFIX = "demo_"
SEED = 20261205
rng = random.Random(SEED)


def bu_gun() -> date:
    return datetime.now(BAKI).date()


def ay_sonu(ay: date) -> date:
    return date(ay.year, ay.month, calendar.monthrange(ay.year, ay.month)[1])


def ay_cix(d: date, n: int) -> date:
    """d ayından n ay əvvəlki ayın birinci günü."""
    toplam = d.year * 12 + (d.month - 1) - n
    return date(toplam // 12, toplam % 12 + 1, 1)


def say(session: Session, model) -> int:
    return len(session.exec(select(model)).all())


def bosdur(session: Session, model) -> bool:
    return say(session, model) == 0


# ---------------- Demo məlumatların siyahıları (yalnız burada) ----------------

REGIONLAR = ["Gəncə", "Naxçıvan", "Quba", "Lənkəran", "Şəki"]

POINTLER = [
    ("Günəş Apteki", "aptek", "Gəncə", "Nizami küç. 12"),
    ("Naxçıvan Mərkəzi Aptek", "aptek", "Naxçıvan", "Heydər Əliyev pr. 4"),
    ("Quba Dağ Apteki", "aptek", "Quba", "Qırmızı Qəsəbə yolu 7"),
    ("Lənkəran Sahil Apteki", "aptek", "Lənkəran", "Dənizkənarı küç. 21"),
    ("Şəki İpək Apteki", "aptek", "Şəki", "M. Füzuli küç. 9"),
    ("Gəncə Mərkəzi Depo", "depo", "Gəncə", "Sənaye zonası, bina 3"),
    ("Naxçıvan Təchizat Deposu", "depo", "Naxçıvan", "Şərq qapısı küç. 15"),
    ("Quba Regional Depo", "depo", "Quba", "Səttarxan küç. 2"),
]

KLINIKALAR = [
    ("Gəncə Sağlamlıq Klinikası", "Gəncə", "Cavadxan küç. 18"),
    ("Naxçıvan Tibb Mərkəzi", "Naxçıvan", "İstiqlal küç. 5"),
    ("Quba Ailə Klinikası", "Quba", "Q. Əliyev küç. 11"),
    ("Lənkəran Şəfa Klinikası", "Lənkəran", "S. Vurğun küç. 30"),
    ("Şəki Vətən Klinikası", "Şəki", "20 Yanvar küç. 6"),
    ("Gəncə Uşaq Klinikası", "Gəncə", "Kəpəz küç. 27"),
]

HEKIMLER = [
    ("Dr. Aysel Məmmədova", "Kardioloq", "Gəncə Sağlamlıq Klinikası", True),
    ("Dr. Rəşad Əliyev", "Terapevt", "Gəncə Sağlamlıq Klinikası", True),
    ("Dr. Nigar Hüseynova", "Pediatr", "Naxçıvan Tibb Mərkəzi", True),
    ("Dr. Elçin Quliyev", "Nevroloq", "Naxçıvan Tibb Mərkəzi", True),
    ("Dr. Sevinc Rəhimova", "Endokrinoloq", "Quba Ailə Klinikası", True),
    ("Dr. Orxan İsmayılov", "Terapevt", "Lənkəran Şəfa Klinikası", True),
    ("Dr. Günel Kərimova", "Ginekoloq", "Lənkəran Şəfa Klinikası", True),
    ("Dr. Kamran Süleymanov", "Cərrah", "Gəncə Uşaq Klinikası", True),
    ("Dr. Vüqar Abbasov", "Terapevt", "Şəki Vətən Klinikası", False),
]

DERMANLAR = [
    ("Parasetamol 500 mq", "tablet", True, "4.50"),
    ("İbuprofen 400 mq", "tablet", True, "6.20"),
    ("Amoksisillin 500 mq", "kapsul", True, "9.80"),
    ("Vitamin C 1000 mq", "effektiv tablet", True, "7.40"),
    ("Maqnezium B6", "tablet", True, "11.30"),
    ("Omeprazol 20 mq", "kapsul", True, "8.90"),
    ("Loratadin 10 mq", "tablet", True, "5.60"),
    ("Sink məlhəmi", "məlhəm", False, "3.20"),
]

MENECERLER = [
    ("demo_manager_1", "Demo Menecer Aysu Qasımova", ["Gəncə", "Naxçıvan", "Quba"]),
    ("demo_manager_2", "Demo Menecer Ramil Şükürov", ["Lənkəran", "Şəki"]),
]

NUMAYENDELER = [
    ("demo_rep_1", "Demo Nümayəndə Leyla Vəliyeva", 0, ["Gəncə", "Naxçıvan"]),
    ("demo_rep_2", "Demo Nümayəndə Tural Nəsirov", 0, ["Quba"]),
    ("demo_rep_3", "Demo Nümayəndə Aynur Səfərova", 0, ["Gəncə"]),
    ("demo_rep_4", "Demo Nümayəndə Cavid Əhmədli", 1, ["Lənkəran"]),
    ("demo_rep_5", "Demo Nümayəndə Nərmin Bağırova", 1, ["Şəki"]),
]


def seed_regions(s: Session) -> list[Region]:
    movcud = s.exec(select(Region).order_by(Region.id)).all()
    if movcud:
        print(f"regions: {len(movcud)} sətir var — ötürüldü")
        return list(movcud)
    yaradilan = []
    for ad in REGIONLAR:
        r = Region(ad=ad, active=True)
        s.add(r)
        yaradilan.append(r)
    s.flush()
    print(f"regions: {len(yaradilan)} sətir əlavə olundu")
    return yaradilan


def seed_users(s: Session) -> dict[str, User]:
    movcud = s.exec(select(User)).all()
    if movcud:
        print(f"users: {len(movcud)} sətir var — ötürüldü")
        return {u.login: u for u in movcud}
    hash_ = parol_hashle(DEMO_PAROL)
    admin = User(login="demo_admin", ad="Demo Admin", rol="admin", parol_hash=hash_, active=True)
    s.add(admin)
    menecerler = []
    for login, ad, _ in MENECERLER:
        m = User(login=login, ad=ad, rol="manager", parol_hash=hash_, active=True)
        s.add(m)
        menecerler.append(m)
    s.flush()
    for login, ad, mgr_idx, _ in NUMAYENDELER:
        s.add(
            User(
                login=login,
                ad=ad,
                rol="representative",
                parol_hash=hash_,
                manager_id=menecerler[mgr_idx].id,
                active=True,
            )
        )
    s.flush()
    print(f"users: {1 + len(MENECERLER) + len(NUMAYENDELER)} sətir əlavə olundu")
    return {u.login: u for u in s.exec(select(User)).all()}


def seed_user_regions(s: Session, users: dict[str, User], regions: list[Region]) -> None:
    if not bosdur(s, UserRegion):
        print(f"user_regions: {say(s, UserRegion)} sətir var — ötürüldü")
        return
    reg_by_name = {r.ad: r for r in regions}
    yaradilan = 0

    def elave(user: User | None, ad: str) -> None:
        nonlocal yaradilan
        r = reg_by_name.get(ad)
        if user is None or r is None:
            return
        s.add(UserRegion(user_id=user.id, region_id=r.id))
        yaradilan += 1

    if any(login.startswith(DEMO_PREFIX) for login in users):
        for login, _, adlar in MENECERLER:
            for ad in adlar:
                elave(users.get(login), ad)
        for login, _, _, adlar in NUMAYENDELER:
            for ad in adlar:
                elave(users.get(login), ad)
    else:
        # Mövcud istifadəçilər varsa: menecerlərə ilk 3 region, nümayəndələrə müdirinin regionu
        menecerlər = [u for u in users.values() if u.rol == "manager" and u.active]
        for i, m in enumerate(menecerlər):
            for r in regions[i * 2 : i * 2 + 2] or regions[:1]:
                elave(m, r.ad)
        for u in users.values():
            if u.rol != "representative" or not u.active:
                continue
            mudur = users.get(next((k for k, v in users.items() if v.id == u.manager_id), ""))
            ud = set(
                ad
                for login, _, _, adlar in NUMAYENDELER
                if users.get(login) is not None and users[login].id == u.id
                for ad in adlar
            )
            if not ud:
                mudur_reg = [
                    ur.region_id
                    for ur in s.exec(select(UserRegion).where(UserRegion.user_id == (mudur.id if mudur else -1))).all()
                ]
                ud = {r.ad for r in regions if r.id in mudur_reg} or {regions[0].ad}
            for ad in ud:
                elave(u, ad)
    s.flush()
    print(f"user_regions: {yaradilan} sətir əlavə olundu")


def seed_points(s: Session, regions: list[Region]) -> list[Point]:
    if not bosdur(s, Point):
        print(f"points: {say(s, Point)} sətir var — ötürüldü")
        return list(s.exec(select(Point).order_by(Point.id)).all())
    reg_by_name = {r.ad: r for r in regions}
    for ad, novu, reg_ad, unvan in POINTLER:
        r = reg_by_name.get(reg_ad) or regions[0]
        s.add(Point(ad=ad, novu=novu, region_id=r.id, unvan=unvan, active=True))
    s.flush()
    print(f"points: {len(POINTLER)} sətir əlavə olundu")
    return list(s.exec(select(Point).order_by(Point.id)).all())


def seed_clinics(s: Session, regions: list[Region]) -> list[Clinic]:
    if not bosdur(s, Clinic):
        print(f"clinics: {say(s, Clinic)} sətir var — ötürüldü")
        return list(s.exec(select(Clinic).order_by(Clinic.id)).all())
    reg_by_name = {r.ad: r for r in regions}
    for ad, reg_ad, unvan in KLINIKALAR:
        r = reg_by_name.get(reg_ad) or regions[0]
        s.add(Clinic(ad=ad, region_id=r.id, unvan=unvan, active=True))
    s.flush()
    print(f"clinics: {len(KLINIKALAR)} sətir əlavə olundu")
    return list(s.exec(select(Clinic).order_by(Clinic.id)).all())


def seed_doctors(s: Session, clinics: list[Clinic]) -> list[Doctor]:
    if not bosdur(s, Doctor):
        print(f"doctors: {say(s, Doctor)} sətir var — ötürüldü")
        return list(s.exec(select(Doctor).order_by(Doctor.id)).all())
    clinic_by_name = {c.ad: c for c in clinics}
    yaradilan = 0
    for ad, ixtisas, clinic_ad, active in HEKIMLER:
        c = clinic_by_name.get(clinic_ad) or clinics[0]
        s.add(
            Doctor(
                ad=ad,
                ixtisas=ixtisas,
                clinic_id=c.id,
                telefon="+994 50 000 00 %02d" % (yaradilan + 1),
                active=active,
            )
        )
        yaradilan += 1
    s.flush()
    print(f"doctors: {yaradilan} sətir əlavə olundu (1 deaktiv)")
    return list(s.exec(select(Doctor).order_by(Doctor.id)).all())


def seed_medicines(s: Session) -> list[Medicine]:
    if not bosdur(s, Medicine):
        print(f"medicines: {say(s, Medicine)} sətir var — ötürüldü")
        return list(s.exec(select(Medicine).order_by(Medicine.id)).all())
    for ad, forma, active, _ in DERMANLAR:
        s.add(Medicine(ad=ad, forma=forma, active=active))
    s.flush()
    print(f"medicines: {len(DERMANLAR)} sətir əlavə olundu (1 deaktiv)")
    return list(s.exec(select(Medicine).order_by(Medicine.id)).all())


def seed_prices(s: Session, medicines: list[Medicine], users: dict[str, User]) -> None:
    if not bosdur(s, MedicinePrice):
        print(f"medicine_prices: {say(s, MedicinePrice)} sətir var — ötürüldü")
        return
    admin = users.get("demo_admin") or next(iter(users.values()), None)
    setirler = 0
    for ad, _, active, qiymet in DERMANLAR:
        if not active:
            continue
        d = next((m for m in medicines if m.ad == ad), None)
        if not d:
            continue
        s.add(
            MedicinePrice(
                medicine_id=d.id,
                qiymet=qiymet,
                baslama_tarixi=ay_cix(bu_gun(), 2),
                created_by=admin.id if admin else None,
            )
        )
        setirler += 1
    # İki dərman üçün qiymət dəyişikliyi tarixçəsi
    for ad, yeni in (("Parasetamol 500 mq", "4.90"), ("Omeprazol 20 mq", "9.60")):
        d = next((m for m in medicines if m.ad == ad), None)
        if d:
            s.add(
                MedicinePrice(
                    medicine_id=d.id,
                    qiymet=yeni,
                    baslama_tarixi=ay_cix(bu_gun(), 1),
                    created_by=admin.id if admin else None,
                )
            )
            setirler += 1
    s.flush()
    print(f"medicine_prices: {setirler} sətir əlavə olundu")


def _reg_uzre_numayende(s: Session, users: dict[str, User]) -> dict[int, list[User]]:
    """Region id → həmin regionda işləyən demo nümayəndələr (yoxdursa mövcud nümayəndələr)."""
    netice: dict[int, list[User]] = {}
    rep_ler = [
        u for u in users.values() if u.rol == "representative" and u.active
    ]
    demo_rep = [u for u in rep_ler if u.login.startswith("demo_rep_")]
    esas = demo_rep or rep_ler
    for u in esas:
        for ur in s.exec(select(UserRegion).where(UserRegion.user_id == u.id)).all():
            netice.setdefault(ur.region_id, []).append(u)
    if not netice and esas:
        ilk = s.exec(select(Region).order_by(Region.id)).first()
        if ilk:
            netice[ilk.id] = esas
    return netice


def _tarix_arasi(bas: date, son: date) -> date:
    if son <= bas:
        return bas
    return bas + timedelta(days=rng.randint(0, (son - bas).days))


def seed_movements(s: Session, users: dict[str, User], points: list[Point], medicines: list[Medicine]) -> None:
    if not bosdur(s, StockMovement):
        print(f"stock_movements: {say(s, StockMovement)} sətir var — ötürüldü")
        return
    bugun = bu_gun()
    admin = users.get("demo_admin") or next((u for u in users.values() if u.rol == "admin"), None)
    rep_by_reg = _reg_uzre_numayende(s, users)
    if not admin or not rep_by_reg:
        print("stock_movements: admin və ya nümayəndə yoxdur — ötürüldü")
        return
    aktif_noqteler = [p for p in points if p.active]
    aktif_dermanlar = [d for d in medicines if d.active]
    aylar = [ay_cix(bugun, 2), ay_cix(bugun, 1), ay_cix(bugun, 0)]
    setirler = 0
    ilk_daxilolma = aylar[0]
    ilk_satis_qeyd: StockMovement | None = None

    for p in aktif_noqteler:
        reps = rep_by_reg.get(p.region_id) or next(iter(rep_by_reg.values()))
        for d in aktif_dermanlar:
            giris = rng.randint(150, 260)
            s.add(
                StockMovement(
                    point_id=p.id,
                    medicine_id=d.id,
                    user_id=admin.id,
                    novu="daxilolma",
                    say=giris,
                    tarix=ilk_daxilolma,
                    sebeb="İlkin daxilolma",
                    created_by=admin.id,
                )
            )
            setirler += 1
            for idx, ay in enumerate(aylar):
                m_bas = ay
                m_son = min(ay_sonu(ay), bugun)
                satis_bas = max(m_bas, ilk_daxilolma + timedelta(days=1))
                if satis_bas > m_son:
                    continue
                rep = rng.choice(reps)
                satis_say = rng.randint(4, 18)
                satis_tarix = _tarix_arasi(satis_bas, m_son)
                satis = StockMovement(
                    point_id=p.id,
                    medicine_id=d.id,
                    user_id=rep.id,
                    novu="satis",
                    say=satis_say,
                    tarix=satis_tarix,
                    created_by=rep.id,
                )
                s.add(satis)
                setirler += 1
                if ilk_satis_qeyd is None and idx == 1:
                    ilk_satis_qeyd = satis
                # Bəzi satışlara geri qaytarma
                if rng.random() < 0.35:
                    q = rng.randint(1, min(3, satis_say))
                    s.add(
                        StockMovement(
                            point_id=p.id,
                            medicine_id=d.id,
                            user_id=rep.id,
                            novu="geri_qaytarma",
                            say=q,
                            tarix=_tarix_arasi(satis_tarix, m_son),
                            sebeb=rng.choice(["Qüsurlu qablaşma", "Müddəti bitmiş", "Səhv sifariş"]),
                            created_by=rep.id,
                        )
                    )
                    setirler += 1

    # D5 nümunəsi: bir satış əks qeydlə ləğv edilir (ilk qeyd dəyişmir)
    if ilk_satis_qeyd is not None and ilk_satis_qeyd.tarix < bugun:
        s.flush()
        s.add(
            StockMovement(
                point_id=ilk_satis_qeyd.point_id,
                medicine_id=ilk_satis_qeyd.medicine_id,
                user_id=admin.id,
                novu=ilk_satis_qeyd.novu,
                say=ilk_satis_qeyd.say,
                tarix=bugun,
                sebeb="Səhvən yazılmış satış — əks qeyd",
                esas_id=ilk_satis_qeyd.id,
                created_by=admin.id,
            )
        )
        setirler += 1
    s.flush()
    print(f"stock_movements: {setirler} sətir əlavə olundu (son 3 ay)")


def seed_prescriptions(
    s: Session,
    users: dict[str, User],
    points: list[Point],
    doctors: list[Doctor],
    medicines: list[Medicine],
    clinics: list[Clinic],
) -> None:
    if not bosdur(s, Prescription):
        print(f"prescriptions: {say(s, Prescription)} sətir var — ötürüldü")
        return
    bugun = bu_gun()
    rep_by_reg = _reg_uzre_numayende(s, users)
    clinic_by_id = {c.id: c for c in clinics}
    aktif_dermanlar = [d for d in medicines if d.active]
    aylar = [ay_cix(bugun, 2), ay_cix(bugun, 1), ay_cix(bugun, 0)]
    setirler = 0
    ilk_resept: Prescription | None = None
    for ay in aylar:
        m_bas = ay
        m_son = min(ay_sonu(ay), bugun)
        if m_bas > m_son:
            continue
        for h in [x for x in doctors if x.active]:
            c = clinic_by_id.get(h.clinic_id)
            if not c:
                continue
            reps = rep_by_reg.get(c.region_id)
            if not reps:
                continue
            noqteler = [p for p in points if p.active and p.region_id == c.region_id]
            if not noqteler or not aktif_dermanlar:
                continue
            for _ in range(2):
                rep = rng.choice(reps)
                p = rng.choice(noqteler)
                d = rng.choice(aktif_dermanlar)
                r = Prescription(
                    point_id=p.id,
                    medicine_id=d.id,
                    doctor_id=h.id,
                    say=rng.randint(2, 12),
                    tarix=_tarix_arasi(m_bas, m_son),
                    created_by=rep.id,
                )
                s.add(r)
                setirler += 1
                if ilk_resept is None:
                    ilk_resept = r
    if ilk_resept is not None:
        s.flush()
        # Bir resept əks qeydlə ləğv edilir
        if ilk_resept.tarix < bugun:
            s.add(
                Prescription(
                    point_id=ilk_resept.point_id,
                    medicine_id=ilk_resept.medicine_id,
                    doctor_id=ilk_resept.doctor_id,
                    say=ilk_resept.say,
                    tarix=bugun,
                    sebeb="Səhvən yazılmış resept — əks qeyd",
                    esas_id=ilk_resept.id,
                    created_by=ilk_resept.created_by,
                )
            )
            setirler += 1
    s.flush()
    print(f"prescriptions: {setirler} sətir əlavə olundu (son 3 ay)")


def seed_reports(
    s: Session,
    users: dict[str, User],
    doctors: list[Doctor],
    clinics: list[Clinic],
    medicines: list[Medicine],
) -> None:
    bugun = bu_gun()
    cari_ay = bugun.replace(day=1)
    ay1 = ay_cix(bugun, 1)
    ay2 = ay_cix(bugun, 2)
    rep = {login: users.get(login) for login, _, _, _ in NUMAYENDELER}
    mgr1 = users.get("demo_manager_1")
    # Demo istifadəçilər yoxdursa mövcud nümayəndələrdən istifadə et
    rep_list = [u for u in rep.values() if u is not None]
    if not rep_list:
        rep_list = [u for u in users.values() if u.rol == "representative" and u.active]
    if not rep_list:
        print("monthly_reports: nümayəndə yoxdur — ötürüldü")
        return

    def r(i: int) -> User:
        return rep_list[i % len(rep_list)]

    plan = [
        (r(0), cari_ay, "qaralama", None),
        (r(1), cari_ay, "gonderildi", None),
        (r(2), cari_ay, "qaralama", None),
        (r(0), ay1, "tesdiqlendi", None),
        (r(1), ay1, "geri_qaytarildi", "Həkim sətirlərini yoxlayın və yenidən göndərin."),
        (r(3), ay1, "gonderildi", None),
        (r(2), ay2, "tesdiqlendi", None),
    ]
    yaradilan: list[MonthlyReport] = []
    if bosdur(s, MonthlyReport):
        for sahib, ay, status, serh in plan:
            # eyni istifadəçi+ay təkrarı olmasın
            movcud = next((h for h in yaradilan if h.user_id == sahib.id and h.ay == ay), None)
            if movcud:
                continue
            h = MonthlyReport(
                user_id=sahib.id,
                ay=ay,
                status=status,
                menecer_serhi=serh,
                created_by=sahib.id,
            )
            s.add(h)
            yaradilan.append(h)
        s.flush()
        print(f"monthly_reports: {len(yaradilan)} sətir əlavə olundu (4 status)")
    else:
        print(f"monthly_reports: {say(s, MonthlyReport)} sətir var — ötürüldü")
        yaradilan = list(s.exec(select(MonthlyReport).order_by(MonthlyReport.id)).all())

    if not bosdur(s, MonthlyReportRow):
        print(f"monthly_report_rows: {say(s, MonthlyReportRow)} sətir var — ötürüldü")
        return
    if not clinics or not doctors or not medicines:
        print("monthly_report_rows: klinika/həkim/dərman yoxdur — ötürüldü")
        return
    clinic_by_id = {c.id: c for c in clinics}
    aktif_hekimler = [h for h in doctors if h.active]
    aktif_dermanlar = [m for m in medicines if m.active]
    if not aktif_hekimler or not aktif_dermanlar:
        print("monthly_report_rows: aktiv həkim/dərman yoxdur — ötürüldü")
        return
    setir = 0
    for h in yaradilan:
        reg_ids = {
            ur.region_id
            for ur in s.exec(select(UserRegion).where(UserRegion.user_id == h.user_id)).all()
        }
        uygun = [
            d
            for d in aktif_hekimler
            if clinic_by_id.get(d.clinic_id) and clinic_by_id[d.clinic_id].region_id in reg_ids
        ]
        if not uygun:
            uygun = aktif_hekimler[:2]
        secilmis = rng.sample(uygun, min(len(uygun), rng.randint(2, 3)))
        for d in secilmis:
            for m in rng.sample(aktif_dermanlar, min(len(aktif_dermanlar), 2)):
                s.add(
                    MonthlyReportRow(
                        report_id=h.id,
                        doctor_id=d.id,
                        medicine_id=m.id,
                        say=rng.randint(3, 18),
                        created_by=h.user_id,
                    )
                )
                setir += 1
    s.flush()
    print(f"monthly_report_rows: {setir} sətir əlavə olundu")


def seed_settings(s: Session) -> None:
    if not bosdur(s, Setting):
        print(f"settings: {say(s, Setting)} sətir var — ötürüldü")
        return
    for acar, deyer in (
        ("asagi_qaliq_hedd", "20"),
        ("sistem_adi", "MedStock"),
        ("bildiris_sayi_limiti", "30"),
    ):
        if not s.get(Setting, acar):
            s.add(Setting(acar=acar, deyer=deyer))
    s.commit()
    print("settings: 3 sətir əlavə olundu")


def main() -> None:
    with Session(engine) as s:
        regions = seed_regions(s)
        users = seed_users(s)
        s.commit()
        seed_user_regions(s, users, regions)
        points = seed_points(s, regions)
        s.commit()
        clinics = seed_clinics(s, regions)
        s.commit()
        doctors = seed_doctors(s, clinics)
        medicines = seed_medicines(s)
        s.commit()
        seed_prices(s, medicines, users)
        s.commit()
        seed_movements(s, users, points, medicines)
        s.commit()
        seed_prescriptions(s, users, points, doctors, medicines, clinics)
        s.commit()
        seed_reports(s, users, doctors, clinics, medicines)
        s.commit()
        seed_settings(s)

        print("\n=== Cədvəllərdə sətir sayı ===")
        for model in (
            Region, Point, Clinic, Doctor, Medicine, MedicinePrice, User,
            UserRegion, StockMovement, Prescription, MonthlyReport,
            MonthlyReportRow, Setting,
        ):
            print(f"  {model.__tablename__}: {say(s, model)}")

        demo_users = s.exec(select(User).where(User.login.like("demo_%")).order_by(User.id)).all()
        if demo_users:
            print("\n=== Demo test hesabları (yalnız test üçün) ===")
            for u in demo_users:
                print(f"  {u.login} / {DEMO_PAROL}  ({u.rol})")


if __name__ == "__main__":
    main()
