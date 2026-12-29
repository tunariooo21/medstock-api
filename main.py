from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from admin_panel import admin_qur
from auth import router as auth_router
from database import engine
from routes_manager import router as manager_router
from routes_prices import router as prices_router
from routes_reference import router as reference_router
from routes_reports import router as reports_router
from routes_stock import router as stock_router
from routes_history import router as history_router
from routes_summary import router as summary_router
from routes_stock_requests import router as stock_requests_router

app = FastAPI(title="MedStock API")

app.add_middleware(
    CORSMiddleware,
    # GitHub Pages (web tətbiq) və Netlify preview + yerli inkişaf.
    allow_origin_regex=r"(http://(localhost|127\.0\.0\.1)(:\d+)?|https://[a-z0-9-]+\.netlify\.app|https://[a-z0-9-]+\.github\.io)",
    allow_methods=["*"],
    allow_headers=["*"],
)


def _validasiya_mesaji(xeta: dict) -> str:
    """Pydantic/FastAPI validasiya xətasını Azərbaycan dilinə çevirir."""
    nov = xeta.get("type", "")
    ctx = xeta.get("ctx") or {}
    sablonlar = {
        "missing": "məcburi sahədir",
        "string_too_short": "ən azı {min_length} simvol olmalıdır",
        "string_too_long": "ən çoxu {max_length} simvol olmalıdır",
        "string_type": "mətn olmalıdır",
        "string_pattern_mismatch": "formatı düzgün deyil",
        "int_parsing": "tam ədəd olmalıdır",
        "int_type": "tam ədəd olmalıdır",
        "int_from_float": "tam ədəd olmalıdır",
        "float_parsing": "ədəd olmalıdır",
        "float_type": "ədəd olmalıdır",
        "decimal_parsing": "ədəd olmalıdır",
        "decimal_type": "ədəd olmalıdır",
        "greater_than": "{gt} dəyərindən böyük olmalıdır",
        "greater_than_equal": "{ge} və ya daha böyük olmalıdır",
        "less_than": "{lt} dəyərindən kiçik olmalıdır",
        "less_than_equal": "{le} və ya daha kiçik olmalıdır",
        "bool_parsing": "true və ya false olmalıdır",
        "bool_type": "true və ya false olmalıdır",
        "literal_error": "icazə verilən dəyərlərdən biri olmalıdır: {expected}",
        "date_parsing": "tarix YYYY-AA-GG formatında olmalıdır",
        "date_from_datetime_parsing": "tarix YYYY-AA-GG formatında olmalıdır",
        "date_type": "tarix YYYY-AA-GG formatında olmalıdır",
        "list_type": "siyahı olmalıdır",
        "too_long": "ən çoxu {max_length} element ola bilər",
        "too_short": "ən azı {min_length} element olmalıdır",
        "json_invalid": "JSON formatı düzgün deyil",
        "value_error": "dəyər düzgün deyil",
    }
    sablon = sablonlar.get(nov)
    if sablon:
        try:
            return sablon.format(**ctx)
        except (KeyError, IndexError):
            return "dəyər düzgün deyil"
    return "dəyər düzgün deyil"


@app.exception_handler(RequestValidationError)
async def validasiya_xetasi(request: Request, exc: RequestValidationError):
    xetler = []
    for xeta in exc.errors():
        yer = " → ".join(
            str(hisse)
            for hisse in xeta.get("loc", [])
            if hisse not in ("body", "query", "path")
        )
        mesaj = _validasiya_mesaji(xeta)
        xetler.append(f"{yer}: {mesaj}" if yer else mesaj)
    return JSONResponse(
        status_code=422,
        content={"detail": "; ".join(xetler) or "Məlumatlar düzgün deyil"},
    )


_STANDART_XETALAR = {
    404: "Sorğu olunan səhifə və ya endpoint tapılmadı",
    405: "Bu sorğu metodu dəstəklənmir",
    401: "Giriş tələb olunur",
    403: "Bu əməliyyat üçün icazən yoxdur",
}


@app.exception_handler(StarletteHTTPException)
async def http_xetasi(request: Request, exc: StarletteHTTPException):
    detail = exc.detail
    if isinstance(detail, str) and detail in (
        "Not Found",
        "Method Not Allowed",
        "Unauthorized",
        "Forbidden",
    ):
        detail = _STANDART_XETALAR.get(exc.status_code, "Sorğu yerinə yetirilmədi")
    return JSONResponse(
        status_code=exc.status_code, content={"detail": detail}, headers=exc.headers
    )


app.include_router(auth_router)
app.include_router(summary_router)
app.include_router(stock_router)
admin_qur(app)
app.include_router(reference_router)
app.include_router(reports_router)
app.include_router(manager_router)
app.include_router(prices_router)
app.include_router(history_router)
app.include_router(stock_requests_router)


@app.get("/")
def kok():
    return {"mesaj": "MedStock API işləyir"}


@app.get("/health")
def health():
    """Baza bağlantısını yoxlayır: 200 və ya 503."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "xeta", "mesaj": "Baza əlçatan deyil"},
        )
    return {"status": "ok", "mesaj": "Baza işləyir"}
