"""Test settings using SQLite to avoid PostgreSQL test DB creation issues."""
from .settings import *

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}
