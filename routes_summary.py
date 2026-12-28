from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func
from sqlmodel import Session, select

from auth import rol_teleb_et
from database import engine
from models import Doctor, Medicine, Point, Prescription, StockMovement, User
from routes_reference import istifadeci_regionlari
from routes_reports import ay_oxu, bu_ay
from sales import ay_araligi, bu_gun, satis_cemleri, satis_sahibi

router = APIRouter()
OXUYAN = rol_teleb_et("representative", "manager")


def ay_cix(d: date, n: int) -> date:
    """d ayından n ay əvvəlki ayın birinci günü."""
    toplam = d.year * 12 + (d.month - 1) - n
    return date(toplam // 12, toplam % 12 + 1, 1)


def resept_cemleri(
    session: Session, *, bas: date, son: date, region_idleri: list[int]
) -> dict[tuple[int, int], int]:
    """[bas, son] aralığında həkim × dərman üzrə net resept sayı.

    Satış cəmləri ilə eyni süzgəc: aktiv aptek/depo və aktiv dərmanlar;
    əks qeyd (esas_id dolu) resepti azaldır. Həkimin aktivliyinə baxılmır ki,
    sonradan deaktiv edilmiş həkimin köhnə reseptləri qrafikdə qalsın (N3).
    """
    esas = Prescription.esas_id.is_(None)
    net = func.coalesce(
        func.sum(case((esas, Prescription.say), else_=-Prescription.say)), 0
    )
    sorgu = (
        select(Prescription.doctor_id, Prescription.medicine_id, net.label("cemi"))
        .join(Medicine, Prescription.medicine_id == Medicine.id)
        .join(Point, Prescription.point_id == Point.id)
        .where(
            Medicine.active == True,  # noqa: E712
            Point.active == True,  # noqa: E712
            Point.region_id.in_(region_idleri),
            Prescription.tarix >= bas,
            Prescription.tarix <= son,
        )
        .group_by(Prescription.doctor_id, Prescription.medicine_id)
    )
    return {
        (hid, mid): int(say)
        for hid, mid, say in session.exec(sorgu).all()
        if say
    }


@router.get("/reports/summary")
def xulase(
    month: str | None = Query(default=None, description="YYYY-AA; boşdursa cari ay"),
    region: int | None = Query(default=None, description="Region id; boşdursa hamısı"),
    user: User = Depends(OXUYAN),
):
    ay = ay_oxu(month) if month else bu_ay()
    bugun = bu_gun()
    if ay > bu_ay():
        raise HTTPException(status_code=400, detail="Gələcək ay üçün məlumat yoxdur")
    evvelki = ay_cix(ay, 1)
    bas, son = ay_araligi(ay, bugun)
    evvel_bas, evvel_son = ay_araligi(evvelki, bugun)

    with Session(engine) as session:
        icazeli = istifadeci_regionlari(session, user)
        if region is not None and region not in icazeli:
            raise HTTPException(status_code=403, detail="Bu region sənə təyin olunmayıb")
        region_idleri = [region] if region is not None else list(icazeli)

        # Bütün rəqəmlər N5 üzrə vahid satış mənbəyindən (sales.satis_cemleri):
        # eyni düstur /stock "satilib" və /history/export Excel cəmlərində də işlədilir.

        # 1) Son 6 ayın ümumi cəmi
        son_6_ay = []
        for i in range(5, -1, -1):
            a = ay_cix(ay, i)
            a_bas, a_son = ay_araligi(a, bugun)
            cemi = satis_cemleri(
                session, bas=a_bas, son=a_son, region_idleri=region_idleri
            ).get((), 0)
            son_6_ay.append({"ay": a.strftime("%Y-%m"), "cemi": cemi})

        # 2) Dərman üzrə: bu ay və keçən ay (aktiv dərmanlar, /stock ilə eyni sıra)
        cari_derman = {
            mid: say
            for (mid,), say in satis_cemleri(
                session,
                bas=bas,
                son=son,
                region_idleri=region_idleri,
                sutunlar=(StockMovement.medicine_id,),
            ).items()
        }
        evvel_derman = {
            mid: say
            for (mid,), say in satis_cemleri(
                session,
                bas=evvel_bas,
                son=evvel_son,
                region_idleri=region_idleri,
                sutunlar=(StockMovement.medicine_id,),
            ).items()
        }

        butun_dermanlar = session.exec(select(Medicine).order_by(Medicine.id)).all()
        dermanlar = []
        for sira, d in enumerate(butun_dermanlar):  # sira /medicines ilə eynidir
            if not d.active:
                continue
            cemi = cari_derman.get(d.id, 0)
            evvel = evvel_derman.get(d.id, 0)
            faiz = round((cemi - evvel) / evvel * 100, 1) if evvel > 0 else None
            dermanlar.append(
                {
                    "id": d.id,
                    "ad": d.ad,
                    "sira": sira,
                    "cemi": cemi,
                    "evvelki_ay": evvel,
                    "ferq_faiz": faiz,
                }
            )

        # 3) Həkimlər üzrə (bu ay): net reseptlər, dərmanlara bölünmüş
        hekim_net = resept_cemleri(
            session, bas=bas, son=son, region_idleri=region_idleri
        )
        hekim_cemleri: dict[int, dict[int, int]] = {}
        for (hekim_id, derman_id), say in hekim_net.items():
            hekim_cemleri.setdefault(hekim_id, {})[derman_id] = say
        hekim_adlari = {}
        if hekim_cemleri:
            hekim_adlari = dict(
                session.exec(
                    select(Doctor.id, Doctor.ad).where(Doctor.id.in_(list(hekim_cemleri)))
                ).all()
            )
        hekimler = sorted(
            (
                {
                    "id": hid,
                    "ad": hekim_adlari.get(hid, "?"),
                    "cemi": sum(dm.values()),
                    "dermanlar": [
                        {"medicine_id": m, "say": s} for m, s in sorted(dm.items())
                    ],
                }
                for hid, dm in hekim_cemleri.items()
            ),
            key=lambda x: (-x["cemi"], x["ad"]),
        )

        cavab = {
            "ay": ay.strftime("%Y-%m"),
            "region_id": region,
            "cemi": sum(d["cemi"] for d in dermanlar),
            "evvelki_cemi": sum(evvel_derman.values()),
            "dermanlar": dermanlar,
            "hekimler": hekimler,
            "son_6_ay": son_6_ay,
        }

        # 4) Menecer üçün əlavə: işçilər və regionlar üzrə (eyni satış mənbəyi)
        if user.rol == "manager":
            isci_neticesi = {
                uid: say
                for (uid,), say in satis_cemleri(
                    session,
                    bas=bas,
                    son=son,
                    region_idleri=region_idleri,
                    sutunlar=(satis_sahibi(),),
                ).items()
            }
            isci_adlari = {}
            if isci_neticesi:
                isci_adlari = dict(
                    session.exec(
                        select(User.id, User.ad).where(User.id.in_(list(isci_neticesi)))
                    ).all()
                )
            region_neticesi = {
                rid: say
                for (rid,), say in satis_cemleri(
                    session,
                    bas=bas,
                    son=son,
                    region_idleri=region_idleri,
                    sutunlar=(Point.region_id,),
                ).items()
            }
            cavab["iscilar"] = sorted(
                (
                    {"id": uid, "ad": isci_adlari.get(uid, "?"), "cemi": int(c)}
                    for uid, c in isci_neticesi.items()
                    if c
                ),
                key=lambda x: -x["cemi"],
            )
            cavab["regionlar"] = sorted(
                (
                    {"id": rid, "ad": icazeli.get(rid, "?"), "cemi": int(c)}
                    for rid, c in region_neticesi.items()
                    if c
                ),
                key=lambda x: -x["cemi"],
            )

        return cavab
