"""Settings for the demo project.

This project exists only to give drf-performance-doctor something to measure.
Several endpoints are slow on purpose. Do not deploy it.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "demo-only-insecure-key-do-not-use-anywhere-real"
DEBUG = True
ALLOWED_HOSTS: list[str] = []

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "rest_framework",
    "library",
]

MIDDLEWARE: list[str] = []

ROOT_URLCONF = "config.urls"

# DEMO_DB_PATH lets tests and scripts point at a throwaway database file.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("DEMO_DB_PATH", str(BASE_DIR / "db.sqlite3")),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True

# No DEFAULT_PAGINATION_CLASS on purpose: each view decides for itself, which is
# what lets /api/reviews/ demonstrate an unpaginated list.
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
}
