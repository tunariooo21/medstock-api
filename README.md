# MedStock API

Tibbi nümayəndələrin stok, satış, resept və aylıq hesabat işini mobil tətbiqə köçürən
sistemin **FastAPI** serveri. Baza: Supabase (PostgreSQL). Admin panel: SQLAdmin (`/admin`).

Canlı API: https://medstock-api-crkz.onrender.com

## Versiya və uyğunluq

- Cari buraxılış: **API v1.1.2** (git tag `v1.1.2`)
- Uyğun tətbiq: **Flutter tətbiqi v1.1.2** (git tag `v1.1.2`) — <https://github.com/tunariooo21/medstock-app>
- **Tətbiq v1.1.2 ↔ API v1.1.2** birlikdə işləyir. Köhnə tətbiq v1.1.1 bu API ilə əsas funksiyalar üzrə işləyir, lakin 3 dəqiqəlik giriş bloku mesajı, işçilər qrafikində fərqli rənglər və digər v1.1.2 dəyişiklikləri üçün tətbiqi də v1.1.2-yə yeniləyin.
- Layihənin ümumi təsviri və hər iki repo linki: <https://github.com/tunariooo21/medstock> (orada yalnız README qalıb; kod bu repoda və `medstock-app`-dədir).
- Canlı tətbiq: <https://tunariooo21.github.io/medstock-app/> · APK: <https://github.com/tunariooo21/medstock-app/releases/latest/download/MedStock.apk>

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

## Cədvəlləri yaratmaq və demo məlumat (yeni baza / lokal sınaq)

```powershell
python create_tables.py        # bütün cədvəlləri cari sxemlə yarat (Postgres-də RLS-i açır)
python seed_demo.py            # D8: yalnız BOŞ cədvəlləri doldurur (təkrar təhlükəsizdir)
python seed_settings.py        # asagi_qaliq_hedd = 20 (boşdursa)
```

`create_tables.py` bütün cədvəlləri və sütunları (o cümlədən `users.token_versiya`)
cari modelə uyğun yaradır, ona görə yeni bazada əlavə miqrasiya lazım deyil.
Lokal SQLite ilə sınaq üçün `.env`-də `DATABASE_URL=sqlite:///./medstock.db` yazmaq kifayətdir.

`seed_demo.py` heç bir mövcud sətri dəyişmir; yalnız boş cədvəlləri doldurur və
təkrar işə salındıqda heç nə etmir. Bütün adlar uydurmadır və yalnız bu fayldadır.
Yaradılan demo hesabların loginləri/parolu skriptin sonunda çap olunur (test üçündür,
təhvil verməzdən əvvəl silin və ya deaktiv edin).

`seed.py` köhnə sadə test skriptidir (admin parolunu interaktiv soruşur).

### Mövcud bazanı yeniləmək (miqrasiyalar)

Köhnə bazada çatışmayan sütun/cədvəlləri əlavə etmək üçün skriptləri növbə ilə bir dəfə
işə salın (PostgreSQL üçündür, təkrar işə salmaq təhlükəsizdir):

```powershell
python migrate_profile.py        # users profil sahələri (email, telefon, whatsapp)
python migrate_history.py        # record_audits cədvəli
python migrate_stock_requests.py # stock_requests, notifications, user_photos
python migrate_reversals.py      # D4+D5: esas_id/sebeb sahələri, password_resets silinir
python migrate_token_versiya.py  # N2: users.token_versiya (köhnə tokenlərin ləğvi)
python migrate_notifications_report.py # v1.1.2: hesabat bildirişi (report_id, message, hesabat_geri)
```

SQLite bu miqrasiyaları dəstəkləmir (`ADD COLUMN IF NOT EXISTS` yoxdur); lokal SQLite
faylını yenidən yaratmaq üçün sadəcə `create_tables.py`-ı təmiz fayl üzərində işə salın.

## İşə salma

```powershell
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

- API sənədi (Swagger): http://127.0.0.1:8000/docs
- Admin panel: http://127.0.0.1:8000/admin — yalnız `rol = "admin"` istifadəçisi girə bilər
- Sağlamlıq yoxlaması: `GET /health` → baza işləyirsə `200 {"status":"ok",...}`,
  əks halda `503 {"status":"xeta",...}`
- Bütün API xətaları (`detail`) və validasiya (422) mesajları Azərbaycan dilindədir.

### Supabase-in oyanıq qalması (D1) və avtomatik yoxlamalar

Supabase pulsuz layihəsi hərəkətsizlikdən sonra fasiləyə düşür. `.github/workflows/health.yml`
hər gün saat 05:17 UTC-də (Bakı vaxtı 09:17) `GET /health` endpoint-inə zəng edir.
Workflow yalnız default branch-də işləyir; GitHub → Actions → "Gündəlik /health yoxlaması"
bölməsindən `Run workflow` ilə əl ilə də yoxlamaq olar. Alternativ olaraq hər hansı pulsuz
cron xidməti (məs. cron-job.org) eyni ünvana gündəlik GET sorğusu göndərə bilər.

`.github/workflows/tests.yml` hər `push` və `pull_request`-də bütün backend testlərini
(`test_fixes.py`, `test_stock_requests.py`, `test_n1_n2.py`, `test_auth.py`) Python 3.13
və SQLite ilə avtomatik işə salır. Testlər real bazaya toxunmur.

## Şifrə qaydası (D3, D4)

- İctimai qeydiyyat (`POST /auth/register`) və özünə xidmət şifrə bərpası
  (`/auth/forgot-password`, `/auth/verify-code`, `/auth/reset-password`, `/me/password`)
  **yoxdur**.
- İstifadəçini yalnız admin paneldən admin yaradır/deaktiv edir (`Aktiv` işarəsi).
- Şifrəni dəyişmək üçün admin paneldə istifadəçinin redaktə formasında `Şifrə` sahəsini
  doldurmaq kifayətdir (gizli sahə, ən azı 8 simvol, bcrypt ilə hash-lənir). Sahə boş
  buraxılarsa şifrə dəyişmir. Yeni istifadəçi yaradarkən şifrə məcburidir.
- `password_resets` cədvəli və e-poçt xidməti (`email_service.py`) silinib.

## Giriş limiti və tokenlərin ləğvi (N1, N2)

- **N1 — brute-force limiti:** `POST /auth/login` üçün eyni login ilə (böyük/kiçik hərf
  fərq etməz) 3 dəqiqə ərzində 5 səhv parol cəhdindən sonra **5-ci cəhdin özü** — parolu
  düzgün olsa belə sonrakı cəhdlər də — `429` qaytarır:
  `{"detail": "Çox giriş cəhdi, zəhmət olmasa 3 dəqiqə gözləyin"}` və `Retry-After`
  başlığı (saniyə). Uğurlu giriş sayğacı sıfırlayır; 3 dəqiqə keçəndə köhnə cəhdlər silinir.
  Sayğac proses yaddaşındadır (Render-də bir worker); server yenidən başlayanda sıfırlanır.
- **N2 — token versiyası:** JWT-də `tv` (token_versiya) sahəsi var və hər sorğuda
  `users.token_versiya` ilə müqayisə olunur. Admin paneldə istifadəçinin şifrəsi
  dəyişəndə və ya istifadəçi deaktiv ediləndə `token_versiya` 1 artır; köhnə tokenlər
  dərhal etibarsız olur (`GET /me` → `401 "Token etibarsızdır, yenidən daxil olun"`).
  Şifrəni dəyişmədən adi redaktə və ya yenidən aktivləşdirmə versiyanı artırmır.

## N3–N5 dəyişiklikləri (v1.1.0)

- **N3 — admin dəyişiklikləri dərhal əks olunur:** `GET /doctors`, `/medicines`, `/stock`
  yalnız aktiv həkim/dərman/aptek/region qaytarır. Deaktiv həkim yeni hesabata əlavə
  edilə bilməz (`422`), amma köhnə göndərilmiş hesabatlarda adı və sayları qalır.
  `/reports/summary`-də `hekimler` net resept saylarından qurulur və deaktiv həkimlərin
  adını köhnə dövrlər üçün saxlayır.
- **N5 — vahid satış mənbəyi:** bütün satış cəmləri `sales.py` modulundan
  (`satis_ifadesi`, `satis_sahibi`, `satis_cemleri`) hesablanır: net satış = satışlar −
  əks qeydlər; əks qeyd satışı edən istifadəçinin hesabından çıxır; yalnız aktiv
  aptek/dərmanlar nəzərə alınır. `/stock` (`satilib`), `/reports/summary` (`cemi`,
  `evvelki_cemi`, `son_6_ay`, menecer `iscilar`/`regionlar`) və `/history/export`
  (Excel, region üzrə bütün istifadəçilər, başlıq `Dövr: {YYYY-MM | bütün tarix}`)
  eyni düsturdan istifadə edir.

## v1.1.2 dəyişiklikləri: giriş bloku, bildiriş və CORS

- **Giriş bloku (N1):** 5 səhv paroldan sonra blok dərhal (5-ci cəhdin özündə) başlayır və
  **3 dəqiqə** davam edir. Cavab: `429`, `detail = "Çox giriş cəhdi, zəhmət olmasa 3 dəqiqə
  gözləyin"`, `Retry-After` başlığı. Tətbiq bu mesajı giriş ekranında göstərir.
- **Hesabatın geri qaytarılması bildirişi:** `POST /manager/reports/{id}/return` menecerin
  şərhini nümayəndə üçün `notifications` cədvəlinə `kind = "hesabat_geri"`, `report_id`,
  `message = şərh` ilə yazır. `GET /notifications` yalnız hesabat `geri_qaytarildi`
  statusunda olarkən bu bildirişi qaytarır (`request_id` boş, `ay` və `message` əlavə
  sahələrlə); nümayəndə hesabatı yenidən göndərəndə bildiriş avtomatik görünməz olur,
  təkrar geri qaytarma köhnəni əvəz edir. Stok bildirişlərinin qaydaları dəyişməyib.
- **CORS (GitHub Pages):** `allow_origin_regex`-ə `https://*.github.io` əlavə edildi
  (əvvəl yalnız localhost, 127.0.0.1 və `*.netlify.app` var idi). Bunsuz brauzerdə
  `https://tunariooo21.github.io`-dan gələn giriş sorğusu 400 ilə bloklanır və tətbiq
  səhvən "İnternet bağlantısı yoxdur" göstərirdi. İcazəsiz origin-lərə yenə
  `access-control-allow-origin` qaytarılmır.
- **Demo məlumatlara toxunulmayıb:** baza və hesabatlar v1.1.1-dəki vəziyyətdə qalır.

## v1.1.1 dəyişiklikləri: nümayəndə təcridi, rənglər və demo məlumatlar

- **Nümayəndə təcridi (`GET /history`):** nümayəndə yalnız öz yaratdığı qeydləri
  (satış, geri qaytarma, resept), özünün və adminin/menecerinin `daxilolma`larını görür.
  Eyni regionda işləyən başqa nümayəndənin qeydi, `user_ad`-ı və fəaliyyəti tarixçədə
  görünmür. Menecer özü, `manager_id`-si özü olan işçilər və admin `daxilolma`larını
  görür; başqa menecerin işçilərinin qeydləri görünmür. Admin hamısını görür.
- **Audit icazəsi (`GET /history/audit`):** nümayəndə yalnız **öz** qeydinin auditinə
  baxa bilir (başqa nümayəndənin qeydi → `403`, hətta eyni region və eyni menecer olsa
  belə); menecer yalnız öz işçilərinin qeydlərinə; admin hamısına.
- **Dərman rəngi (`sira`):** `sira` aktiv dərmanlar üzrə 0-dan ardıcıl indeksdir (id
  sırası ilə); deaktiv dərmanların `sira`-sı onlardan sonra gəlir. `/medicines`, `/stock`,
  `/reports/summary`, `/stock-requests/options`, stok tələbi cavabları və
  `/manager/reports/{id}` eyni `derman_sirasi()` funksiyasından istifadə edir. Beləliklə
  iki fərqli aktiv dərman heç vaxt eyni `sira`/rəng almır.
- **Canlı baza (2026-12-29):** yalnız 6 real istifadəçi saxlanıldı (`mg.elvin`,
  `rep.tunar`, `rep.rəsul`, `mg.tural`, `rep.ayxan`, `admin`); müvəqqəti test hesabları
  (14–16) və onların bütün asılı məlumatları silindi. Sentyabr–dekabr 2026 üzrə stok
  hərəkətləri (`daxilolma`, `satis`, `geri_qaytarma`) və reseptlər realistik yenidən
  quruldu; hər ay/nöqtə/dərman/nümayəndə xanasında resept sayı satışdan çoxdur.
  Bütün nümayəndələrin bütün aylar üzrə hesabatları **`qaralama`** statusundadır
  (heç biri göndərilməyib, menecer yalnız göndərilmiş/geri qaytarılmış/təsdiqlənmiş
  hesabatları görür). Noyabr 2026 hesabat sətirləri həkim × dərman üzrə realistik
  saylardır. Ehtiyat nüsxə: `backup_before_cleanup_20261229.json` (lokal, repo xaricində).

## Qeydlərin əks etdirilməsi (D5)

Stok hərəkətləri və reseptlər **dəyişdirilmir və silinmir**. Səhv qeyd üçün əks qeyd yaradılır:

- `POST /movements/{id}/reverse` və `POST /prescriptions/{id}/reverse`
- Bədən: `{"sebeb": "..."}` — səbəb məcburidir.
- Yeni qeyd `esas_id` ilə orijinala bağlanır, orijinal dəyişmir; bütün cəmlərdə (qalıq,
  satış, resept, hesabatlar) təsiri sıfırlayır.
- Hər qeyd yalnız bir dəfə əks etdirilə bilər (təkrar cəhd → `409`), əks qeydin özü də
  əks etdirilə bilməz.
- İcazə: admin hamısını; `daxilolma` yalnız admin; nümayəndə yalnız öz qeydini öz
  regionlarında; menecer yalnız öz işçilərinin (və özünün) qeydlərini öz regionlarında.
- Hər əks əməliyyat `record_audits` cədvəlinə `action="reverse"` ilə yazılır.
  `GET /history/audit?entity=movement|prescription&entity_id=...` yalnız aidiyyəti olan
  istifadəçilərə açıqdır (D6 + v1.1.1): region icazəsi, nümayəndə üçün yalnız öz qeydi,
  menecer üçün əlavə olaraq yalnız öz işçiləri.

## Stok tarix aralığı (D7)

`GET /stock` parametrləri:

- `region` (məcburi), `medicine` (istəyə görə)
- `month=YYYY-MM` — köhnə üsul, cari ay susmaya görə
- `from=YYYY-MM-DD&to=YYYY-MM-DD` — satış və reseptlər bu aralıq üzrə, qalıq `to`
  tarixinə qədər hesablanır. `from`/`to` birlikdə verilməlidir, `month` ilə birlikdə
  verilməz, `from > to` və gələcək tarix → `422`.

## Testlər

Testlər SQLite üzərində işləyir, real bazaya toxunmur:

```powershell
$env:PYTHONIOENCODING = "utf-8"   # Windows konsolunda "ə" çapı üçün vacibdir
python test_fixes.py              # 9 test: D1, D3–D7, D9 + nümayəndə təcridi (/history, /history/audit) + dərman rəngi (sira) unikallığı
python test_stock_requests.py     # 23 unittest: stok tələbləri, tarixçə, Excel ixracı, N3 (deaktiv həkim/dərman/aptek), N5 (summary = stock = Excel)
python test_auth.py               # auth smoke: login, /me, profil, şəkil, silinmiş endpointlər
python test_n1_n2.py              # N1: 5 səhv cəhddən sonra 429; N2: şifrə sıfırlama/deaktivasiya köhnə tokeni ləğv edir
```

Bu testlər `.github/workflows/tests.yml` vasitəsilə hər push/PR-də avtomatik də işləyir.

## Fayl xəritəsi

| Fayl | Nədir |
|---|---|
| `main.py` | `FastAPI` tətbiqi, CORS, `/health`, Azərbaycanca xəta handler-ləri, bütün router-lər, `/admin` |
| `models.py` | SQLModel cədvəlləri: users, regions, user_regions, points, clinics, doctors, medicines, medicine_prices, stock_movements, prescriptions, record_audits, monthly_reports(+rows), settings, stock_requests(+rows), notifications, user_photos |
| `database.py` | `DATABASE_URL`-dən engine |
| `auth.py` | JWT (7 gün), `/auth/login`, `/me`, profil/şəkil |
| `security.py` | bcrypt parol hash/yoxlama |
| `admin_panel.py` | SQLAdmin `/admin` (Azərbaycan dilində): istifadəçilər, regionlar, klinikalar, həkimlər, aptek/depo, dərmanlar, qiymətlər, stok hərəkətləri, ayarlar |
| `routes_stock.py` | `GET /stock` (month və ya from/to), `POST /movements`, `POST /prescriptions`, `GET /me/recent` |
| `routes_reports.py` | Nümayəndənin aylıq hesabatı: oxu / saxla (PUT) / göndər |
| `routes_summary.py` | `GET /reports/summary` — qrafiklər üçün hazır cəmlər |
| `routes_manager.py` | Menecer: işçilərin hesabatları, təsdiqlə/geri qaytar, geri qaytarmalar |
| `routes_prices.py` | `GET/POST /prices` (cari qiymət + tarixçə) |
| `routes_reference.py` | `/regions`, `/medicines`, `/doctors` (yalnız aktivlər) |
| `routes_stock_requests.py` | Stok tələbləri + bildirişlər |
| `routes_history.py` | `/history` (nümayəndə yalnız öz qeydlərini, menecer öz işçilərini görür), Excel ixracı (region üzrə bütün istifadəçilər, ad göstərilmir), əks qeydlər (`.../reverse`), `/history/audit` (nümayəndə yalnız öz qeydi) |
| `sales.py` | Vahid net satış mənbəyi (N5): `satis_ifadesi`, `satis_sahibi`, `satis_cemleri` — `/stock`, `/reports/summary`, `/history/export` üçün |
| `seed_demo.py` | D8 demo məlumat skripti (yalnız boş cədvəllər) |
| `migrate_*.py` | Miqrasiya skriptləri (təkrar işə salma təhlükəsizdir) |

## Əsas qayda: qalıq

Qalıq heç vaxt əllə yazılmır:

```
Qalıq = daxilolmalar + geri qaytarmalar − satışlar   (əks qeydlərlə birlikdə, seçilmiş tarixə qədər)
```

Hesablama SQL `SUM/GROUP BY` ilə aparılır. Qiymət dəyişəndə köhnə sətir silinmir,
yeni sətir əlavə olunur. Silmə əvəzinə `active = false`.

## Render-ə yerləşdirmə

1. Kod GitHub-a yüklənir; `.env` yüklənmir (`.gitignore`-da var).
2. Render → Web Service → repo, region Frankfurt.
3. Build: `pip install -r requirements.txt`
   Start: `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Environment variables: `DATABASE_URL`, `JWT_SECRET`.
5. `git push`-dan sonra Render avtomatik yenidən qurur.
6. Yeni miqrasiyalar (`migrate_*.py`) deploy-dan əvvəl bir dəfə işə salınmalıdır.

## Təhlükəsizlik qeydləri

- Parollar bcrypt hash ilə saxlanılır; sərt kodlu login yoxdur.
- Hər qorunan endpoint rolu serverdə yoxlayır (401 token yoxdur/vaxtı bitib, 403 rol icazəsiz).
- Admin panel susmaya görə Azərbaycan dilindədir (`sqladmin` `I18nConfig`, `babel` tələb olunur).
