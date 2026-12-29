import io
import json
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from auth import rol_teleb_et
from database import engine
from models import (
    Doctor,
    Medicine,
    MedicinePrice,
    Point,
    Prescription,
    RecordAudit,
    StockMovement,
    User,
)
from routes_reference import istifadeci_regionlari
from routes_reports import ay_oxu
from routes_stock import nokte_qaliqi
from sales import ay_araligi, ay_son_gunu, bu_gun, satis_cemleri

router = APIRouter()
OXUYAN = rol_teleb_et("representative", "manager")
QEYD_ETMEK = rol_teleb_et("representative", "manager", "admin")

M = StockMovement
LIMIT = 500

NOVLAR = {
    "satis": "Satış",
    "geri_qaytarma": "Geri qaytarma",
    "daxilolma": "Daxilolma",
    "resept": "Resept",
}


def region_yoxla(session: Session, region: int, user: User) -> str:
    regionlar = istifadeci_regionlari(session, user)
    if region not in regionlar:
        raise HTTPException(status_code=403, detail="Bu region sənə təyin olunmayıb")
    return regionlar[region]


def hereket_kart(m: M, d: Medicine, p: Point, yaradan: User | None) -> dict:
    return {
        "entity": "movement",
        "id": m.id,
        "point_id": p.id,
        "region_id": p.region_id,
        "novu": m.novu,
        "derman": d.ad,
        "point_ad": p.ad,
        "say": m.say,
        "tarix": m.tarix.isoformat(),
        "sebeb": m.sebeb,
        "esas_id": m.esas_id,
        "user_ad": yaradan.ad if yaradan else None,
        "created_by": m.created_by,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def resept_kart(
    r: Prescription, d: Medicine, p: Point, h: Doctor | None, yaradan: User | None
) -> dict:
    return {
        "entity": "prescription",
        "id": r.id,
        "point_id": p.id,
        "region_id": p.region_id,
        "novu": "resept",
        "derman": d.ad,
        "point_ad": p.ad,
        "say": r.say,
        "tarix": r.tarix.isoformat(),
        "hekim": h.ad if h else None,
        "sebeb": r.sebeb,
        "esas_id": r.esas_id,
        "user_ad": yaradan.ad if yaradan else None,
        "created_by": r.created_by,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def tarixce_sorgula(
    session: Session, region: int, point_id: int | None, ay: date | None
) -> list[dict]:
    bas = ay or date(2000, 1, 1)
    son = ay_son_gunu(ay) if ay else bu_gun()

    hereket_sorgu = (
        select(M, Medicine, Point, User)
        .join(Medicine, M.medicine_id == Medicine.id)
        .join(Point, M.point_id == Point.id)
        .outerjoin(User, M.created_by == User.id)
        .where(
            Point.region_id == region,
            Point.active == True,  # noqa: E712
            M.tarix >= bas,
            M.tarix <= son,
        )
    )
    if point_id is not None:
        hereket_sorgu = hereket_sorgu.where(M.point_id == point_id)

    resept_sorgu = (
        select(Prescription, Medicine, Point, Doctor, User)
        .join(Medicine, Prescription.medicine_id == Medicine.id)
        .join(Point, Prescription.point_id == Point.id)
        .outerjoin(Doctor, Prescription.doctor_id == Doctor.id)
        .outerjoin(User, Prescription.created_by == User.id)
        .where(
            Point.region_id == region,
            Point.active == True,  # noqa: E712
            Prescription.tarix >= bas,
            Prescription.tarix <= son,
        )
    )
    if point_id is not None:
        resept_sorgu = resept_sorgu.where(Prescription.point_id == point_id)

    kartlar = [
        hereket_kart(m, d, p, u)
        for m, d, p, u in session.exec(hereket_sorgu).all()
    ] + [
        resept_kart(r, d, p, h, u)
        for r, d, p, h, u in session.exec(resept_sorgu).all()
    ]
    kartlar.sort(key=lambda k: (k["tarix"], k["created_at"] or ""), reverse=True)
    return kartlar


def tarixce_gorunur(session: Session, user: User, k: dict) -> bool:
    """Tarixçədə qeydin cari istifadəçiyə görünüb-görünməməsi.

    - admin: bütün qeydlər;
    - nümayəndə: yalnız öz yaratdığı qeydlər və daxilolmalar (regionunda olsa
      belə digər nümayəndənin qeydi, adı və fəaliyyəti görünmür);
    - menecer: özü, manager_id-si özü olan işçilər və daxilolmalar (başqa
      menecerin işçilərinin qeydləri görünmür).
    """
    if user.rol == "admin":
        return True
    yaradan_id = k.get("created_by")
    if yaradan_id == user.id:
        return True
    yaradan = session.get(User, yaradan_id) if yaradan_id else None
    if k["novu"] == "daxilolma":
        if yaradan is None or yaradan.rol == "admin":
            return True
        if user.rol == "representative":
            manager_id = user.manager_id
            if yaradan.rol != "manager" or yaradan.id != manager_id:
                return False
            # Menecer öz işçisinin stok tələbini təsdiqləyəndə yaranan daxilolma
            return True
        return False
    if user.rol == "manager" and yaradan is not None:
        return yaradan.manager_id == user.id
    return False


@router.get("/history")
def tarixce(
    region: int = Query(..., description="Region id"),
    point_id: int | None = Query(default=None),
    month: str | None = Query(default=None, description="YYYY-AA; boşdursa bütün tarixçə"),
    novu: str | None = Query(
        default=None, description="satis, geri_qaytarma, daxilolma, resept"
    ),
    user: User = Depends(OXUYAN),
):
    if novu is not None and novu not in NOVLAR:
        raise HTTPException(status_code=422, detail="Növ düzgün deyil")
    ay = ay_oxu(month) if month else None
    with Session(engine) as session:
        region_yoxla(session, region, user)
        kartlar = tarixce_sorgula(session, region, point_id, ay)
        if novu is not None:
            kartlar = [k for k in kartlar if k["novu"] == novu]
        # Nümayəndə başqa nümayəndənin qeydlərini (və adını) görməməlidir
        kartlar = [k for k in kartlar if tarixce_gorunur(session, user, k)]
        mov_esas = set(
            session.exec(
                select(M.esas_id).where(M.esas_id.is_not(None))
            ).all()
        )
        resept_esas = set(
            session.exec(
                select(Prescription.esas_id).where(Prescription.esas_id.is_not(None))
            ).all()
        )
        for k in kartlar:
            artiq_esas = k["id"] in (
                mov_esas if k["entity"] == "movement" else resept_esas
            )
            k["esas_verilib"] = artiq_esas
            k["eks_edile_biler"] = (
                k["esas_id"] is None
                and not artiq_esas
                and reverse_icazesi_var(
                    session,
                    user,
                    k["created_by"],
                    k["region_id"],
                    daxilolma=(k["novu"] == "daxilolma"),
                )
            )
        return kartlar[:LIMIT]


@router.get("/history/export")
def tarixce_ixrac(
    region: int = Query(..., description="Region id"),
    month: str | None = Query(default=None, description="YYYY-AA; boşdursa bütün satışlar"),
    user: User = Depends(OXUYAN),
):
    ay = ay_oxu(month) if month else None
    bugun = bu_gun()
    if ay and ay > bugun.replace(day=1):
        raise HTTPException(status_code=400, detail="Gələcək ay üçün məlumat yoxdur")
    bas = ay or date(2000, 1, 1)
    son = ay_araligi(ay, bugun)[1] if ay else bugun
    with Session(engine) as session:
        region_ad = region_yoxla(session, region, user)
        noqteler = session.exec(
            select(Point)
            .where(Point.region_id == region, Point.active == True)  # noqa: E712
            .order_by(Point.novu, Point.ad, Point.id)
        ).all()
        dermanlar = session.exec(
            select(Medicine)
            .where(Medicine.active == True)  # noqa: E712
            .order_by(Medicine.id)
        ).all()
        # N5: satışlar bütün region üzrə, bütün istifadəçilərin hərəkətlərindən,
        # /stock "satilib" və /reports/summary ilə eyni qaydada hesablanır.
        satislar = satis_cemleri(
            session,
            bas=bas,
            son=son,
            point_idleri=[p.id for p in noqteler],
            medicine_idleri=[d.id for d in dermanlar],
            sutunlar=(M.point_id, M.medicine_id),
        )
        derman_idleri = [d.id for d in dermanlar]
        qiymetler = {}
        for qiymet in session.exec(
            select(MedicinePrice)
            .where(
                MedicinePrice.medicine_id.in_(derman_idleri),
                MedicinePrice.baslama_tarixi <= son,
            )
            .order_by(MedicinePrice.baslama_tarixi.desc(), MedicinePrice.id.desc())
        ).all():
            qiymetler.setdefault(qiymet.medicine_id, qiymet.qiymet)

        kitab = Workbook()
        varag = kitab.active
        varag.title = "Satış"
        varag.sheet_view.rightToLeft = False
        varag.sheet_view.showGridLines = False
        say_sutunu = len(noqteler) + 2
        qiymet_sutunu = say_sutunu + 1
        cem_sutunu = say_sutunu + 2
        son_sutun = get_column_letter(cem_sutunu)
        varag.append(
            [region_ad, f"Dövr: {ay.strftime('%Y-%m') if ay else 'bütün tarix'}"]
        )
        basliq_sonu = len(noqteler) + 1 if noqteler else cem_sutunu
        if basliq_sonu > 2:
            varag.merge_cells(start_row=1, start_column=2, end_row=1, end_column=basliq_sonu)
        varag.append(["Dərman adı", *[p.ad for p in noqteler], "Say", "Qiymət", "Cəm"])
        cemi_say = 0
        cemi_pul = Decimal("0")
        qiymet_catismir = False
        for derman in dermanlar:
            saylar = [satislar.get((p.id, derman.id), 0) for p in noqteler]
            say = sum(saylar)
            qiymet = qiymetler.get(derman.id)
            cem = (qiymet * say).quantize(Decimal("0.01")) if qiymet is not None else None
            if say and qiymet is None:
                qiymet_catismir = True
            cemi_say += say
            cemi_pul += cem or Decimal("0")
            varag.append([
                derman.ad,
                *[s if s else None for s in saylar],
                say,
                float(qiymet) if qiymet is not None else None,
                float(cem) if cem is not None else (None if say else 0),
            ])
        son_derman_setri = varag.max_row
        varag.append(["Cəmi mal", *[None for _ in noqteler], cemi_say, None, None])
        varag.append(["Cəmi pul", *[None for _ in noqteler], None, None,
                      None if qiymet_catismir else float(cemi_pul)])
        ince = Side(style="thin", color="D5E3E7")
        serhed = Border(left=ince, right=ince, top=ince, bottom=ince)
        for setir in varag.iter_rows():
            for hucre in setir:
                if isinstance(hucre.value, str):
                    hucre.data_type = "s"
                hucre.font = Font(name="Calibri", size=10)
                hucre.border = serhed
                hucre.alignment = Alignment(
                    vertical="center", wrap_text=True,
                    horizontal="left" if hucre.column == 1 else "right",
                )
                if hucre.column in (qiymet_sutunu, cem_sutunu) and hucre.row > 2:
                    hucre.number_format = '#,##0.00'
        for setir in (1, 2):
            for hucre in varag[setir]:
                hucre.fill = PatternFill("solid", fgColor="0E7490")
                hucre.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
                hucre.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            varag.row_dimensions[setir].height = 32
        for setir in (son_derman_setri + 1, son_derman_setri + 2):
            for hucre in varag[setir]:
                hucre.fill = PatternFill("solid", fgColor="E2EFF0")
                hucre.font = Font(name="Calibri", size=11, bold=True, color="16313C")
        varag.column_dimensions["A"].width = 28
        for sutun in range(2, say_sutunu):
            varag.column_dimensions[get_column_letter(sutun)].width = 15
        for sutun, en in ((say_sutunu, 9), (qiymet_sutunu, 12), (cem_sutunu, 15)):
            varag.column_dimensions[get_column_letter(sutun)].width = en
        varag.freeze_panes = "B3"
        varag.auto_filter.ref = f"A2:{son_sutun}{son_derman_setri}"
        varag.sheet_properties.pageSetUpPr.fitToPage = True
        varag.page_setup.orientation = "landscape"
        varag.page_setup.paperSize = varag.PAPERSIZE_A4
        varag.page_setup.fitToWidth = 1
        varag.page_setup.fitToHeight = 0
        varag.print_title_rows = "1:2"
        varag.print_options.horizontalCentered = True
        varag.print_area = f"A1:{son_sutun}{varag.max_row}"

        bufer = io.BytesIO()
        kitab.save(bufer)
        kitab.close()
        bufer.seek(0)
        ay_hissesi = ay.strftime("%Y-%m") if ay else "butun"
        return StreamingResponse(
            bufer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="medstock-satis-{region}-{ay_hissesi}.xlsx"'
            },
        )


# ---------- Əks qeydlər (audit ilə) ----------


def audit_yaz(
    session: Session,
    entity: str,
    entity_id: int,
    action: str,
    user: User,
    evvelki: dict | None,
    sonraki: dict | None,
):
    session.add(
        RecordAudit(
            entity=entity,
            entity_id=entity_id,
            action=action,
            evvelki=json.dumps(evvelki, ensure_ascii=False) if evvelki else None,
            sonraki=json.dumps(sonraki, ensure_ascii=False) if sonraki else None,
            user_id=user.id,
        )
    )


def hereket_tap(session: Session, mid: int) -> M:
    hereket = session.get(M, mid)
    if not hereket:
        raise HTTPException(status_code=404, detail="Qeyd tapılmadı")
    return hereket


def resept_tap(session: Session, pid: int) -> Prescription:
    resept = session.get(Prescription, pid)
    if not resept:
        raise HTTPException(status_code=404, detail="Qeyd tapılmadı")
    return resept


def reverse_icazesi_var(
    session: Session,
    user: User,
    created_by: int | None,
    region_id: int,
    *,
    daxilolma: bool,
) -> bool:
    """Əks qeyd icazəsi (D5).

    - daxilolmanı yalnız admin əks etdirə bilər;
    - nümayəndə yalnız öz qeydini öz regionlarında;
    - menecer yalnız öz işçilərinin (və özünün) qeydlərini öz regionlarında;
    - admin hər şeyi.
    """
    if user.rol == "admin":
        return True
    if daxilolma:
        return False
    if region_id not in istifadeci_regionlari(session, user):
        return False
    if created_by is None:
        return False
    if created_by == user.id:
        return True
    if user.rol == "manager":
        sahib = session.get(User, created_by)
        return bool(sahib and sahib.manager_id == user.id)
    return False


class EksGiris(BaseModel):
    sebeb: str = Field(min_length=1, max_length=300)


def _sebeb_yoxla(sebeb: str) -> str:
    temiz = sebeb.strip()
    if not temiz:
        raise HTTPException(status_code=422, detail="Səbəb məcburidir")
    return temiz


def _artiq_eks_var(session: Session, model, esas_id: int) -> bool:
    return (
        session.exec(select(model.id).where(model.esas_id == esas_id).limit(1)).first()
        is not None
    )


@router.post("/movements/{mid}/reverse")
def hereket_eks_et(mid: int, data: EksGiris, user: User = Depends(QEYD_ETMEK)):
    """İlk stok hərəkətini dəyişmədən əks qeyd yaradır."""
    sebeb = _sebeb_yoxla(data.sebeb)
    with Session(engine) as session:
        hereket = hereket_tap(session, mid)
        if hereket.esas_id is not None:
            raise HTTPException(
                status_code=409, detail="Əks qeydi yenidən əks etdirmək olmaz"
            )
        nokte = session.get(Point, hereket.point_id)
        if not nokte:
            raise HTTPException(status_code=404, detail="Aptek/depo tapılmadı")
        yaradan = hereket.created_by or hereket.user_id
        if not reverse_icazesi_var(
            session,
            user,
            yaradan,
            nokte.region_id,
            daxilolma=hereket.novu == "daxilolma",
        ):
            raise HTTPException(
                status_code=403,
                detail="Bu qeydi əks etdirmək üçün icazən yoxdur",
            )
        if _artiq_eks_var(session, M, hereket.id):
            raise HTTPException(status_code=409, detail="Bu qeyd artıq əks etdirilib")

        evvelki = {
            "novu": hereket.novu,
            "say": hereket.say,
            "tarix": hereket.tarix.isoformat(),
            "sebeb": hereket.sebeb,
        }
        yeni = M(
            point_id=hereket.point_id,
            medicine_id=hereket.medicine_id,
            user_id=user.id,
            novu=hereket.novu,
            say=hereket.say,
            tarix=bu_gun(),
            sebeb=sebeb,
            esas_id=hereket.id,
            created_by=user.id,
        )
        session.add(yeni)
        session.flush()
        audit_yaz(
            session,
            "movement",
            hereket.id,
            "reverse",
            user,
            evvelki,
            {
                "novu": yeni.novu,
                "say": yeni.say,
                "tarix": yeni.tarix.isoformat(),
                "sebeb": yeni.sebeb,
                "esas_id": yeni.esas_id,
                "eks_qeyd_id": yeni.id,
            },
        )
        session.commit()
        session.refresh(yeni)
        return {
            "id": yeni.id,
            "esas_id": hereket.id,
            "novu": yeni.novu,
            "say": -yeni.say,
            "tarix": yeni.tarix.isoformat(),
            "sebeb": yeni.sebeb,
            "qaliq": nokte_qaliqi(session, yeni.point_id, yeni.medicine_id),
        }


@router.post("/prescriptions/{pid}/reverse")
def resept_eks_et(pid: int, data: EksGiris, user: User = Depends(QEYD_ETMEK)):
    """İlk resept qeydini dəyişmədən əks qeyd yaradır."""
    sebeb = _sebeb_yoxla(data.sebeb)
    with Session(engine) as session:
        resept = resept_tap(session, pid)
        if resept.esas_id is not None:
            raise HTTPException(
                status_code=409, detail="Əks qeydi yenidən əks etdirmək olmaz"
            )
        nokte = session.get(Point, resept.point_id)
        if not nokte:
            raise HTTPException(status_code=404, detail="Aptek/depo tapılmadı")
        if not reverse_icazesi_var(
            session,
            user,
            resept.created_by,
            nokte.region_id,
            daxilolma=False,
        ):
            raise HTTPException(
                status_code=403,
                detail="Bu qeydi əks etdirmək üçün icazən yoxdur",
            )
        if _artiq_eks_var(session, Prescription, resept.id):
            raise HTTPException(status_code=409, detail="Bu qeyd artıq əks etdirilib")

        evvelki = {"say": resept.say, "tarix": resept.tarix.isoformat()}
        yeni = Prescription(
            point_id=resept.point_id,
            medicine_id=resept.medicine_id,
            doctor_id=resept.doctor_id,
            say=resept.say,
            tarix=bu_gun(),
            sebeb=sebeb,
            esas_id=resept.id,
            created_by=user.id,
        )
        session.add(yeni)
        session.flush()
        audit_yaz(
            session,
            "prescription",
            resept.id,
            "reverse",
            user,
            evvelki,
            {
                "say": yeni.say,
                "tarix": yeni.tarix.isoformat(),
                "sebeb": yeni.sebeb,
                "esas_id": resept.id,
                "eks_qeyd_id": yeni.id,
            },
        )
        session.commit()
        session.refresh(yeni)
        return {
            "id": yeni.id,
            "esas_id": resept.id,
            "say": -yeni.say,
            "tarix": yeni.tarix.isoformat(),
            "sebeb": yeni.sebeb,
        }


@router.get("/history/audit")
def audit_tarixce(
    entity: str = Query(..., description="movement və ya prescription"),
    entity_id: int = Query(...),
    user: User = Depends(QEYD_ETMEK),
):
    if entity not in ("movement", "prescription"):
        raise HTTPException(status_code=422, detail="Qeyd növü düzgün deyil")
    with Session(engine) as session:
        if entity == "movement":
            qeyd = session.get(M, entity_id)
            if not qeyd:
                raise HTTPException(status_code=404, detail="Qeyd tapılmadı")
            point_id = qeyd.point_id
            sahib_id = qeyd.created_by or qeyd.user_id
        else:
            qeyd = session.get(Prescription, entity_id)
            if not qeyd:
                raise HTTPException(status_code=404, detail="Qeyd tapılmadı")
            point_id = qeyd.point_id
            sahib_id = qeyd.created_by
        nokte = session.get(Point, point_id)
        if not nokte:
            raise HTTPException(status_code=404, detail="Qeyd tapılmadı")

        # D6: əvvəlcə region, sonra sahiblik yoxlanılır:
        # nümayəndə yalnız öz qeydinə, menecer yalnız öz işçilərinin qeydlərinə baxır.
        if user.rol != "admin":
            if nokte.region_id not in istifadeci_regionlari(session, user):
                raise HTTPException(
                    status_code=403, detail="Bu region sənə təyin olunmayıb"
                )
            if user.rol == "manager":
                sahib = session.get(User, sahib_id) if sahib_id else None
                if not sahib or sahib.manager_id != user.id:
                    raise HTTPException(
                        status_code=403,
                        detail="Yalnız öz işçilərinin qeydlərinə baxa bilərsən",
                    )
            elif sahib_id != user.id:
                raise HTTPException(
                    status_code=403,
                    detail="Yalnız öz qeydlərinin tarixçəsinə baxa bilərsən",
                )

        setirler = session.exec(
            select(RecordAudit, User)
            .outerjoin(User, RecordAudit.user_id == User.id)
            .where(RecordAudit.entity == entity, RecordAudit.entity_id == entity_id)
            .order_by(RecordAudit.created_at.desc(), RecordAudit.id.desc())
        ).all()
        return [
            {
                "id": a.id,
                "action": a.action,
                "evvelki": json.loads(a.evvelki) if a.evvelki else None,
                "sonraki": json.loads(a.sonraki) if a.sonraki else None,
                "user_ad": u.ad if u else None,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a, u in setirler
        ]
