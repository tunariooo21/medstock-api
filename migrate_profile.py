"""Bir dəfəlik miqrasiya: profil və şifrə bərpası sahələri.

İşə salma:  python migrate_profile.py
Postgres üçündür (Render). Təkrar işə salmaq təhlükəsizdir.
"""

from sqlalchemy import text

from database import engine

KOMUTLAR = [
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS telefon VARCHAR",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS whatsapp VARCHAR",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users (email)",
    # D4: password_resets cədvəli artıq istifadə olunmur (migrate_reversals.py onu silir)
    "DROP TABLE IF EXISTS password_resets",
]


def main() -> None:
    with engine.begin() as baglanti:
        for komut in KOMUTLAR:
            baglanti.execute(text(komut))
            print("OK:", komut.splitlines()[0].strip())
    print("Miqrasiya tamamlandı.")


if __name__ == "__main__":
    main()
