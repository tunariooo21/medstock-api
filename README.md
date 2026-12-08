# MedStock API

Tibbi nümayəndələrin stok, satış, resept və aylıq hesabat işini mobil tətbiqə köçürən
sistemin **FastAPI** serveri. Baza: Supabase (PostgreSQL). Admin panel: SQLAdmin (`/admin`).
Ətraflı tələblər üçün layihə kökündəki Texniki Tapşırığa (TT) və `../README.md` statusuna baxın.

## Tələblər

- Python 3.13 (venv ilə sınaqdan keçib: 3.13.14)
- Ulaşılan PostgreSQL bazası (Supabase pulsuz plan) — və ya testlər üçün SQLite (aşağıya bax)

## Qurulum

```powershell
cd medstock-api
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env
# .env faylını redaktə edin: DATABASE_URL və JWT_SECRET mütləqdir.
# Bunlardan biri yoxdursa server aydın xəta mesajı ilə işə düşmür.
```

Linux/macOS:

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Cədvəlləri yaratmaq və test məlumatı

```powershell
python create_tables.py   # 19 cədvəl + Supabase-də RLS-i açır
python seed.py            # 3 region, 3 dərman, 2 klinika, 4 həkim, 3 aptek/depo, test istifadəçiləri
python seed_settings.py   # asagi_qaliq_hedd = 20
```

`seed.py` admin parolunu interaktiv soruşur (ən azı 12 simvol). Test istifadəçiləri:

| Login | Parol (yalnız test üçündür!) | Rol |
|---|---|---|
| `menecer1` | `Test-Menecer-1` | manager |
| `numayende1` | `Test-Numayende-1` | representative |

> ⚠️ Təhvil verməzdən əvvəl test parollarını dəyişin (TT, bölmə 9).

## İşə salma

```powershell
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

- API sənədi (Swagger): http://127.0.0.1:8000/docs
- Admin panel: http://127.0.0.1:8000/admin — yalnız `rol = "admin"` istifadəçisi girə bilər
- Yoxlama: `GET /` → `{"mesaj": "MedStock API işləyir"}`

## Testlər

Testlər SQLite üzərində işləyir, real bazaya toxunmur:

```powershell
$env:PYTHONIOENCODING = "utf-8"   # Windows konsolunda "ə" çapı üçün vacibdir
python test_auth.py               # register/login/forgot/reset/profile axını
python test_stock_requests.py     # 21 unittest: stok tələbləri, tarixçə, Excel ixracı
```

`PYTHONIOENCODING` qurulmasa `test_auth.py` məntiq xətası ilə yox, konsolun
`cp1252` kodlaşdırmasında `UnicodeEncodeError` ilə yıxılır (2026-12-08-də təsdiqlənib).

## Fayl xəritəsi

| Fayl | Nədir |
|---|---|
| `main.py` | `FastAPI` tətbiqi, CORS, bütün router-lər, `/admin` quraşdırma |
| `models.py` | SQLModel cədvəlləri (19): users, regions, user_regions, points, clinics, doctors, medicines, medicine_prices, stock_movements, prescriptions, record_audits, monthly_reports(+rows), settings, stock_requests(+rows), notifications, user_photos, password_resets |
| `database.py` | `DATABASE_URL`-dən engine; `postgres://` → `postgresql+psycopg://` çevirməsi |
| `auth.py` | JWT (7 gün), `/auth/login`, `/auth/register`, `/auth/forgot-password`, `/auth/verify-code`, `/auth/reset-password`, `/me`, profil/şəkil, `/me/password`; `cari_user` + `rol_teleb_et` dependency-ləri |
| `security.py` | bcrypt parol hash/yoxlama |
| `admin_panel.py` | SQLAdmin `/admin`: istifadəçilər, regionlar, klinikalar, həkimlər, aptek/depo, dərmanlar, qiymətlər, stok daxilolmaları, ayarlar |
| `routes_stock.py` | `GET /stock`, `POST /movements`, `POST /prescriptions`, `GET /me/recent` |
| `routes_reports.py` | Nümayəndənin aylıq hesabatı: oxu / saxla (PUT) / göndər |
| `routes_summary.py` | `GET /reports/summary` — qrafiklər üçün hazır cəmlər (son 6 ay, dərman, həkim, işçi, region) |
| `routes_manager.py` | Menecer: işçilərin hesabatları, təsdiqlə/geri qaytar, geri qaytarmalar |
| `routes_prices.py` | `GET/POST /prices` (cari qiymət + tarixçə) |
| `routes_reference.py` | `/regions`, `/medicines`, `/doctors` (region icazəsi yoxlanılır) |
| `routes_stock_requests.py` | Stok tələbləri + bildirişlər (TT-dən əlavə funksiya) |
| `routes_history.py` | `/history`, Excel ixracı, qeyd düzəliş/silmə + audit (TT-dən əlavə) |
| `email_service.py` | SMTP ilə şifrə bərpa kodu; SMTP yoxdursa demo rejimi |

## Əsas qayda: qalıq

Qalıq heç vaxt əllə yazılmır:

```
Qalıq = daxilolmalar + geri qaytarmalar − satışlar   (seçilmiş tarixə qədər)
```

Hesablama SQL `SUM/GROUP BY` ilə aparılır. Qiymət dəyişəndə köhnə sətir silinmir,
yeni sətir əlavə olunur. Silmə əvəzinə `active = false`.

## Render-ə yerləşdirmə

1. Kod GitHub-a yüklənir; `.env` yüklənmir (`.gitignore`-da var).
2. Render → New Web Service → repo, region Frankfurt.
3. Build: `pip install -r requirements.txt`
   Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Environment variables: `DATABASE_URL`, `JWT_SECRET` (+ istəyə görə SMTP).
5. `git push`-dan sonra Render avtomatik yenidən qurur.

Hazırda canlı ünvan: https://medstock-api-crkz.onrender.com (`GET /` 200 qaytarır).

## Təhlükəsizlik qeydləri

- Parollar bcrypt hash ilə saxlanılır; sərt kodlu login yoxdur.
- Hər qorunan endpoint rolu serverdə yoxlayır (401 token yoxdur/vaxtı bitib, 403 rol icazəsiz).
- ⚠️ **SMTP qurulu deyilsə** (`SMTP_HOST/USER/PASS` boşdur) `/auth/forgot-password`
  demo rejimində təsdiq kodunu **API cavabında qaytarır**. Real istifadə üçün SMTP
  qurun və ya demo rejimini söndürün — bu, qərara ehtiyac duyulan məsələdir.
- Test istifadəçilərinin parollarını təhvil verməzdən əvvəl dəyişin.
