"""D4 + D5 miqrasiyası: əks qeyd sahələri və password_resets cədvəlinin silinməsi.

İşə salma:  python migrate_reversals.py
Postgres üçündür (Render/Supabase). Təkrar işə salmaq təhlükəsizdir.
"""

from sqlalchemy import text

from database import engine

KOMUTLAR = [
    "ALTER TABLE stock_movements ADD COLUMN IF NOT EXISTS esas_id INTEGER REFERENCES stock_movements(id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_stock_movements_esas_id ON stock_movements (esas_id)",
    "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS sebeb VARCHAR(300)",
    "ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS esas_id INTEGER REFERENCES prescriptions(id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_prescriptions_esas_id ON prescriptions (esas_id)",
    "DROP TABLE IF EXISTS password_resets",
]


def main() -> None:
    with engine.begin() as baglanti:
        for komut in KOMUTLAR:
            baglanti.execute(text(komut))
            print("OK:", komut)
    print("Miqrasiya tamamlandı.")


if __name__ == "__main__":
    main()
