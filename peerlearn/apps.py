from django.apps import AppConfig


class PeerlearnConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "peerlearn"

    def ready(self):
        from . import signals
