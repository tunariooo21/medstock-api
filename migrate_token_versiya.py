"""N2 miqrasiyası: users.token_versiya sahəsi.

Admin şifrəni sıfırlayanda və ya istifadəçini deaktiv edəndə köhnə JWT-lərin
etibarsız olması üçün istifadə olunur.

İşə salma:  python migrate_token_versiya.py
Postgres üçündür (Render/Supabase). Təkrar işə salmaq təhlükəsizdir.
"""

from sqlalchemy import text

from database import engine

KOMUTLAR = [
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS token_versiya INTEGER NOT NULL DEFAULT 0",
]


def main() -> None:
    with engine.begin() as baglanti:
        for komut in KOMUTLAR:
            baglanti.execute(text(komut))
            print("OK:", komut)
    print("Miqrasiya tamamlandı.")


if __name__ == "__main__":
    main()
