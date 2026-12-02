"""WSGI entry point (used by production web servers)."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "peerlearn_site.settings")
application = get_wsgi_application()
