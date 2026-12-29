"""ASGI entry point (uvicorn / daphne)."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hubspot_backend.settings")

application = get_asgi_application()
