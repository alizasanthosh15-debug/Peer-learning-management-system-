from pathlib import Path
import sqlite3

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Creates PeerLearn application tables idempotently and migrates legacy rows."

    def handle(self, *args, **options):
        db_path = Path(settings.DATABASES["default"]["NAME"])
        schema_path = Path(settings.BASE_DIR) / "schema.sql"

        connection = sqlite3.connect(db_path)
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            columns = {
                row[1]: row
                for row in connection.execute("PRAGMA table_info(peerlearn_skilloffer)").fetchall()
            }

            if "student_name" in columns:
                connection.execute(
                    "ALTER TABLE peerlearn_skilloffer RENAME TO peerlearn_skilloffer_legacy_phase2"
                )
            if "student_name" in {
                row[1] for row in connection.execute(
                    "PRAGMA table_info(peerlearn_sessionrequest)"
                ).fetchall()
            }:
                connection.execute(
                    "ALTER TABLE peerlearn_sessionrequest RENAME TO peerlearn_sessionrequest_legacy_phase2"
                )

            userfile_columns = {
                row[1]: row
                for row in connection.execute("PRAGMA table_info(peerlearn_userfile)").fetchall()
            }
            if "session_request_id" not in userfile_columns:
                if "peerlearn_userfile" in {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }:
                    connection.execute(
                        "ALTER TABLE peerlearn_userfile RENAME TO peerlearn_userfile_legacy_phase2"
                    )

            connection.executescript(schema_path.read_text(encoding="utf-8"))

            legacy_offer = "peerlearn_skilloffer_legacy_phase2"
            legacy_request = "peerlearn_sessionrequest_legacy_phase2"

            staff = connection.execute(
                "SELECT id FROM auth_user WHERE is_staff=1 ORDER BY id LIMIT 1"
            ).fetchone()
            if staff is None:
                staff = connection.execute(
                    "SELECT id FROM auth_user ORDER BY id LIMIT 1"
                ).fetchone()
            fallback_teacher = staff[0] if staff else None

            if fallback_teacher is not None and connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (legacy_offer,),
            ).fetchone():
                offer_rows = connection.execute(
                    "SELECT id, student_name, skill_name, category, level, "
                    "duration_minutes, description, created_at, owner_id "
                    f"FROM {legacy_offer}"
                ).fetchall()

                for old in offer_rows:
                    old_id, student_name, skill_name, category_name, level, duration, description, created, owner_id = old
                    category = connection.execute(
                        "SELECT id FROM peerlearn_category WHERE name=?", (category_name,)
                    ).fetchone()
                    if category is None:
                        cursor = connection.execute(
                            "INSERT INTO peerlearn_category(name) VALUES (?)",
                            (category_name,),
                        )
                        category_id = cursor.lastrowid
                    else:
                        category_id = category[0]

                    skill = connection.execute(
                        "SELECT id FROM peerlearn_skill WHERE name=?", (skill_name,)
                    ).fetchone()
                    if skill is None:
                        cursor = connection.execute(
                            "INSERT INTO peerlearn_skill(name, category_id) VALUES (?, ?)",
                            (skill_name, category_id),
                        )
                        skill_id = cursor.lastrowid
                    else:
                        skill_id = skill[0]

                    teacher_id = owner_id or fallback_teacher
                    level = level if level in ("beginner", "intermediate", "advanced", "all") else "beginner"
                    duration = duration if duration in (30, 45, 60, 90) else 60
                    connection.execute(
                        "INSERT OR IGNORE INTO peerlearn_skilloffer "
                        "(teacher_id, skill_id, level, duration_minutes, description, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (teacher_id, skill_id, level, duration, description or "", created),
                    )

                if any(row[8] is None for row in offer_rows):
                    self.stdout.write(self.style.WARNING(
                        "Existing SkillOffer rows with NULL owner_id were assigned to staff user "
                        f"id={fallback_teacher}."
                    ))

            if connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (legacy_request,),
            ).fetchone():
                request_rows = connection.execute(
                    "SELECT id, user_id, skill, session_date, session_time, "
                    "mode_in_person, mode_online, message "
                    f"FROM {legacy_request}"
                ).fetchall()
                unmatched = []
                for old in request_rows:
                    old_id, learner_id, skill_name, session_date, session_time, mode_in_person, mode_online, message = old
                    offer = connection.execute(
                        "SELECT so.id FROM peerlearn_skilloffer so "
                        "JOIN peerlearn_skill s ON s.id=so.skill_id "
                        "WHERE s.name=? LIMIT 1",
                        (skill_name,),
                    ).fetchone()
                    if offer is None:
                        unmatched.append((old_id, skill_name))
                        continue
                    mode = "in_person" if mode_in_person and not mode_online else "online"
                    connection.execute(
                        "INSERT OR IGNORE INTO peerlearn_sessionrequest "
                        "(learner_id, offer_id, session_date, session_time, mode, status, message) "
                        "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
                        (learner_id, offer[0], session_date, session_time, mode, message or ""),
                    )
                if unmatched:
                    self.stdout.write(self.style.WARNING(
                        "Unmatched legacy SessionRequest rows were NOT guessed: "
                        + ", ".join(f"id={row[0]} skill={row[1]!r}" for row in unmatched)
                    ))

            legacy_userfile = "peerlearn_userfile_legacy_phase2"
            if connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (legacy_userfile,),
            ).fetchone():
                for owner_id, file_name, original_name, file_type, file_size, uploaded_at in connection.execute(
                    "SELECT owner_id, file, original_name, file_type, file_size, uploaded_at "
                    f"FROM {legacy_userfile}"
                ).fetchall():
                    file_type = str(file_type or "").upper()
                    if file_type not in ("PDF", "DOCX", "XLSX", "CSV", "JPG", "JPEG", "PNG"):
                        continue
                    if not 0 < file_size <= 5242880:
                        continue
                    connection.execute(
                        "INSERT INTO peerlearn_userfile "
                        "(owner_id, session_request_id, file, original_name, file_type, file_size, uploaded_at) "
                        "VALUES (?, NULL, ?, ?, ?, ?, ?)",
                        (owner_id, file_name, original_name or "unnamed", file_type, file_size, uploaded_at),
                    )

            connection.commit()
            self.stdout.write(self.style.SUCCESS(
                f"PeerLearn tables initialized in {db_path}. Legacy tables were retained."
            ))
        finally:
            connection.close()
