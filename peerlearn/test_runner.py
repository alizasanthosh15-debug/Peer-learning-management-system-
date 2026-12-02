from pathlib import Path

from django.db import connections
from django.test.runner import DiscoverRunner


class SchemaTestRunner(DiscoverRunner):
    """Load peerlearn/schema.sql for unmanaged application tables in test databases."""

    def setup_databases(self, **kwargs):
        old_config = super().setup_databases(**kwargs)
        root = Path(__file__).resolve().parent.parent
        schema = (root / "schema.sql").read_text(encoding="utf-8")

        for alias in ("default",):
            connection = connections[alias]
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA foreign_keys=OFF")
                for table in (
                    "peerlearn_sessionmessage",
                    "peerlearn_review",
                    "peerlearn_userfile",
                    "peerlearn_sessionrequest",
                    "peerlearn_skilloffer",
                    "peerlearn_skill",
                    "peerlearn_category",
                ):
                    cursor.execute(f'DROP TABLE IF EXISTS "{table}"')
                cursor.execute("PRAGMA foreign_keys=ON")
            with connection.cursor() as cursor:
                cursor.execute("PRAGMA foreign_keys=ON")
            connection.connection.executescript(schema)

        return old_config
