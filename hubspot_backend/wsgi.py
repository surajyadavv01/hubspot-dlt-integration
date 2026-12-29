"""WSGI entry point (gunicorn / any WSGI server)."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hubspot_backend.settings")

application = get_wsgi_application()
