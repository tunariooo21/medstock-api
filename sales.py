"""Satış cəmləri üçün vahid mənbə (N5).

Stok kartlarındaki "satilib" (/stock), Excel ixracı (/history/export) və
qrafiklər (/reports/summary) eyni StockMovement sətirlərindən, eyni
şərtlərlə hesablanır:
- yalnız aktiv aptek/depolar və aktiv dərmanlar;
- yalnız "satis" hərəkətləri; əks qeyd (esas_id dolu) satışı azaldır;
- tarix aralığı [bas, son] (hər iki sərhəd daxil).
"""

import calendar
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, case, func
from sqlalchemy.orm import aliased
from sqlmodel import Session, select

from models import Medicine, Point, StockMovement

M = StockMovement
ESAS = aliased(StockMovement)  # əks qeydin bağlandığı orijinal satış
BAKI = timezone(timedelta(hours=4))


def bu_gun() -> date:
    return datetime.now(BAKI).date()


def ay_son_gunu(ay: date) -> date:
    return date(ay.year, ay.month, calendar.monthrange(ay.year, ay.month)[1])


def ay_araligi(ay: date, bugun: date | None = None) -> tuple[date, date]:
    """Ay üçün satış aralığı: ayın 1-i → ayın sonu; cari ayda bu günə qədər."""
    bugun = bugun or bu_gun()
    return ay.replace(day=1), min(ay_son_gunu(ay), bugun)


def satis_ifadesi(bas: date | None = None, son: date | None = None):
    """Net satış ifadəsi: orijinal satış +say, əks qeyd −say, digərləri 0.

    `bas`/`son` verilərsə yalnız həmin tarix aralığındaki satışlar sayılır.
    """

    def _sert(esasli: bool):
        sertler = [M.novu == "satis", M.esas_id.is_not(None) if esasli else M.esas_id.is_(None)]
        if bas is not None:
            sertler.append(M.tarix >= bas)
        if son is not None:
            sertler.append(M.tarix <= son)
        return and_(*sertler)

    return func.coalesce(
        func.sum(
            case(
                (_sert(False), M.say),
                (_sert(True), -M.say),
                else_=0,
            )
        ),
        0,
    )


def satis_sahibi():
    """Satışın sahibi (`user_id`): əks qeyd orijinal satışın sahibinə yazılır.

    Menecer başqasının satışını əks etdirəndə əks qeyd menecerin yox, satışı
    edən işçinin net satışını azaldır. `satis_cemleri` sorğusundaki ESAS
    birləşməsi ilə birlikdə işlədilir.
    """
    return func.coalesce(ESAS.user_id, M.user_id)


def satis_cemleri(
    session: Session,
    *,
    bas: date,
    son: date,
    region_idleri: list[int] | None = None,
    point_idleri: list[int] | None = None,
    medicine_idleri: list[int] | None = None,
    sutunlar: tuple = (),
) -> dict[tuple, int]:
    """[bas, son] aralığında net satış cəmləri.

    `sutunlar` — qruplaşdırma sütunları (məs. `(M.point_id, M.medicine_id)`).
    Qaytarır: {sütun dəyərlərinin tuple-ı: net say}; `sutunlar` boşdursa {(): cəmi}.
    Bütün hesablamalarda eyni süzgəc: aktiv aptek/depo və dərman, yalnız
    "satis", əks qeydlər çıxılır. `region_idleri=None` bütün regionlar deməkdir.
    """
    if sutunlar:
        sorgu = select(*sutunlar, satis_ifadesi(bas, son).label("cemi")).select_from(M)
    else:
        sorgu = select(satis_ifadesi(bas, son).label("cemi")).select_from(M)
    sorgu = (
        sorgu.outerjoin(ESAS, M.esas_id == ESAS.id)
        .join(Medicine, M.medicine_id == Medicine.id)
        .join(Point, M.point_id == Point.id)
        .where(
            Medicine.active == True,  # noqa: E712
            Point.active == True,  # noqa: E712
            M.novu == "satis",
            M.tarix >= bas,
            M.tarix <= son,
        )
    )
    if region_idleri is not None:
        sorgu = sorgu.where(Point.region_id.in_(region_idleri))
    if point_idleri is not None:
        sorgu = sorgu.where(M.point_id.in_(point_idleri))
    if medicine_idleri is not None:
        sorgu = sorgu.where(M.medicine_id.in_(medicine_idleri))
    if sutunlar:
        sorgu = sorgu.group_by(*sutunlar)

    netice: dict[tuple, int] = {}
    for setir in session.exec(sorgu).all():
        if sutunlar:
            *acarlar, cemi = setir
            netice[tuple(acarlar)] = int(cemi or 0)
        else:  # tək sütunlu nəticəni SQLModel skalyar qaytarır
            netice[()] = int(setir or 0)
    return netice
