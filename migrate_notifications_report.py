"""Hesabatın geri qaytarılması bildirişi üçün notifications cədvəlinin genişləndirilməsi.

Menecer hesabatı geri qaytaranda şərh nümayəndənin bildirişlərinə düşür:
`kind = 'hesabat_geri'`, `report_id`, `message`; stok bildirişlərində olduğu kimi
`request_id` boş ola bilər.

İşə salma:  python migrate_notifications_report.py
Postgres üçündür (Render/Supabase). Təkrar işə salmaq təhlükəsizdir.
"""

from sqlalchemy import text

from database import engine

KOMUTLAR = [
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS report_id INTEGER REFERENCES monthly_reports(id)",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS message TEXT",
    "ALTER TABLE notifications ALTER COLUMN request_id DROP NOT NULL",
    "ALTER TABLE notifications DROP CONSTRAINT IF EXISTS ck_notification_kind",
    "ALTER TABLE notifications ADD CONSTRAINT ck_notification_kind CHECK (kind IN ('submitted', 'gozleyir', 'tesdiqlendi', 'hesabat_geri'))",
    "CREATE INDEX IF NOT EXISTS ix_notifications_report_id ON notifications (report_id)",
]


def main() -> None:
    with engine.begin() as baglanti:
        for komut in KOMUTLAR:
            baglanti.execute(text(komut))
            print("OK:", komut)
    print("Miqrasiya tamamlandı.")


if __name__ == "__main__":
    main()
