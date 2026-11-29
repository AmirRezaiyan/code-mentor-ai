import atexit
import os


_database_config = None


def initialize_django():
    global _database_config
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("DEBUG", "true")
    os.environ.setdefault("SECRET_KEY", "unit-test-only-secret")

    import django
    django.setup()

    if _database_config is None:
        from django.conf import settings
        from django.test.utils import setup_databases, teardown_databases

        settings.DATABASES["default"]["NAME"] = ":memory:"
        _database_config = setup_databases(verbosity=0, interactive=False)
        atexit.register(teardown_databases, _database_config, verbosity=0)


initialize_django()
