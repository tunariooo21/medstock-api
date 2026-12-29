import base64
import binascii
import io
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from database import engine
from models import Region, User, UserPhoto, UserRegion
from PIL import Image, ImageOps, UnidentifiedImageError
from security import parol_yoxla

# database.py import edildikdə .env oxunur. Açar yoxdursa server işə düşmür.
GIZLI_ACAR = os.environ.get("JWT_SECRET")
if not GIZLI_ACAR:
    raise RuntimeError(
        "JWT_SECRET mühit dəyişəni yoxdur. "
        ".env.example-ı kopyalayıb .env yaradın (ən azı 32 simvolluq təsadüfi açar)."
    )
ALQORITM = "HS256"
TOKEN_MUDDETI = timedelta(days=7)

# N1: eyni login üçün 3 dəqiqə ərzində 5 səhv şifrə cəhdindən sonra 429 (5-ci cəhdin
# özündən etibarən blok işləyir və ekranda 3 dəqiqə gözləmək təklif olunur)
GIRIS_MAX_CEHD = 5
GIRIS_PENCERE_SANIYE = 3 * 60
GIRIS_BLOK_METNI = "Çox giriş cəhdi, zəhmət olmasa 3 dəqiqə gözləyin"
_giris_cehdleri: dict[str, list[float]] = {}
_giris_kilidi = threading.Lock()

TELEFON_RE = re.compile(r"^\+?[0-9][0-9\s\-()]{6,19}$")

bearer = HTTPBearer(auto_error=False)
router = APIRouter()


class LoginData(BaseModel):
    login: str
    parol: str


class ProfilData(BaseModel):
    ad: str = Field(min_length=2, max_length=80)
    telefon: str | None = None
    whatsapp: str | None = None


class PhotoData(BaseModel):
    data: str = Field(max_length=2800000)


def token_yarat(user: User) -> str:
    bitme = datetime.now(timezone.utc) + TOKEN_MUDDETI
    return jwt.encode(
        {
            "sub": str(user.id),
            "rol": user.rol,
            "tv": user.token_versiya or 0,
            "exp": bitme,
        },
        GIZLI_ACAR,
        algorithm=ALQORITM,
    )


def _vaxti_temizle(vaxtlar: list[float], indi: float) -> list[float]:
    return [v for v in vaxtlar if indi - v < GIRIS_PENCERE_SANIYE]


def _giris_limiti_yoxla(acar: str) -> None:
    """Həmin login üçün son 3 dəqiqədə 5 səhv cəhd olubsa 429 qaytarır."""
    indi = time.monotonic()
    with _giris_kilidi:
        vaxtlar = _vaxti_temizle(_giris_cehdleri.get(acar, []), indi)
        if vaxtlar:
            _giris_cehdleri[acar] = vaxtlar
        else:
            _giris_cehdleri.pop(acar, None)
        if len(vaxtlar) >= GIRIS_MAX_CEHD:
            qalan = max(1, int(GIRIS_PENCERE_SANIYE - (indi - vaxtlar[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail=GIRIS_BLOK_METNI,
                headers={"Retry-After": str(qalan)},
            )


def _giris_ugursuz(acar: str) -> None:
    indi = time.monotonic()
    with _giris_kilidi:
        vaxtlar = _vaxti_temizle(_giris_cehdleri.get(acar, []), indi)
        vaxtlar.append(indi)
        _giris_cehdleri[acar] = vaxtlar
        # Yaddaşın şişməməsi üçün köhnəlmiş açarları təmizlə
        if len(_giris_cehdleri) > 1000:
            for k in list(_giris_cehdleri):
                temiz = _vaxti_temizle(_giris_cehdleri[k], indi)
                if temiz:
                    _giris_cehdleri[k] = temiz
                else:
                    del _giris_cehdleri[k]


def _giris_ugurlu(acar: str) -> None:
    with _giris_kilidi:
        _giris_cehdleri.pop(acar, None)


def giris_limitini_sifirla() -> None:
    """Testlər üçün: giriş cəhdi sayğaclarını sıfırlayır."""
    with _giris_kilidi:
        _giris_cehdleri.clear()


def cari_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    """Tokeni yoxlayır və istifadəçini qaytarır. Token yoxdursa 401."""
    if creds is None:
        raise HTTPException(status_code=401, detail="Token tələb olunur")
    try:
        mezmun = jwt.decode(creds.credentials, GIZLI_ACAR, algorithms=[ALQORITM])
        user_id = int(mezmun["sub"])
        token_versiya = int(mezmun.get("tv", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Token yanlışdır və ya vaxtı bitib")
    with Session(engine) as session:
        user = session.get(User, user_id)
        if not user or not user.active:
            raise HTTPException(status_code=401, detail="Hesab tapılmadı və ya deaktivdir")
        if token_versiya != (user.token_versiya or 0):
            raise HTTPException(
                status_code=401,
                detail="Token etibarsızdır, yenidən daxil olun",
            )
        return user


def rol_teleb_et(*roller: str):
    """Rolu yoxlayan dependency: icazəsi yoxdursa 403."""

    def yoxla(user: User = Depends(cari_user)) -> User:
        if user.rol not in roller:
            raise HTTPException(status_code=403, detail="Bu əməliyyat üçün icazən yoxdur")
        return user

    return yoxla


def _me_data(user: User) -> dict:
    with Session(engine) as session:
        regionlar = session.exec(
            select(Region.ad)
            .join(UserRegion, UserRegion.region_id == Region.id)
            .where(UserRegion.user_id == user.id, Region.active == True)  # noqa: E712
            .order_by(Region.ad)
        ).all()
        photo = session.get(UserPhoto, user.id)
    return {
        "photo": photo.data if photo else None,
        "id": user.id,
        "ad": user.ad,
        "login": user.login,
        "email": user.email,
        "telefon": user.telefon,
        "whatsapp": user.whatsapp,
        "rol": user.rol,
        "regionlar": list(regionlar),
    }


def _telefon_temizle(deyer: str | None, sahe: str) -> str | None:
    if deyer is None:
        return None
    temiz = deyer.strip()
    if not temiz:
        return None
    if not TELEFON_RE.fullmatch(temiz):
        raise HTTPException(status_code=400, detail=f"{sahe} düzgün formatda deyil")
    return temiz


@router.post("/auth/login")
def login(data: LoginData):
    kimlik = data.login.strip()
    acar = kimlik.lower()
    _giris_limiti_yoxla(acar)
    with Session(engine) as session:
        user = session.exec(
            select(User).where(
                (User.login == kimlik) | (User.email == kimlik.lower())
            )
        ).first()
        if not user or not user.active or not parol_yoxla(data.parol, user.parol_hash):
            _giris_ugursuz(acar)
            # 5-ci səhv cəhdin özündə blok başlayır: istifadəçi dərhal 429 və
            # "3 dəqiqə gözləyin" mesajını görür.
            _giris_limiti_yoxla(acar)
            raise HTTPException(status_code=401, detail="Login və ya şifrə yanlışdır")
        _giris_ugurlu(acar)
        return {"token": token_yarat(user)}


@router.get("/me")
def me(user: User = Depends(cari_user)):
    return _me_data(user)


@router.put("/me/profile")
def profil_yenile(data: ProfilData, user: User = Depends(cari_user)):
    with Session(engine) as session:
        db_user = session.get(User, user.id)
        db_user.ad = data.ad.strip()
        db_user.telefon = _telefon_temizle(data.telefon, "Əlaqə nömrəsi")
        db_user.whatsapp = _telefon_temizle(data.whatsapp, "WhatsApp nömrəsi")
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
        return _me_data(db_user)


@router.put("/me/photo")
def photo_yenile(data: PhotoData, user: User = Depends(cari_user)):
    try:
        prefiks, kod = data.data.split(",", 1)
        if prefiks not in ("data:image/png;base64", "data:image/jpeg;base64"):
            raise ValueError
        baytlar = base64.b64decode(kod, validate=True)
        if len(baytlar) > 2 * 1024 * 1024:
            raise ValueError
        with Image.open(io.BytesIO(baytlar)) as sekil:
            if sekil.format not in ("PNG", "JPEG") or max(sekil.size) > 4096 or sekil.width * sekil.height > 16000000:
                raise ValueError
            sekil.load()
            sekil = ImageOps.exif_transpose(sekil).convert("RGB")
            sekil.thumbnail((512, 512))
            fayl = io.BytesIO()
            sekil.save(fayl, format="JPEG", quality=85)
    except (ValueError, binascii.Error, OSError, UnidentifiedImageError, Image.DecompressionBombError):
        raise HTTPException(422, "Şəkil PNG/JPEG olmalı, 2 MB və 4096 pikseli keçməməlidir")
    with Session(engine) as session:
        photo = session.get(UserPhoto, user.id) or UserPhoto(user_id=user.id, data="")
        photo.data = "data:image/jpeg;base64," + base64.b64encode(fayl.getvalue()).decode("ascii")
        session.add(photo)
        session.commit()
    return _me_data(user)


@router.delete("/me/photo")
def photo_sil(user: User = Depends(cari_user)):
    with Session(engine) as session:
        photo = session.get(UserPhoto, user.id)
        if photo:
            session.delete(photo)
            session.commit()
    return _me_data(user)
