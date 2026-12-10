from django.apps import AppConfig


class SistemaConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "sistema"
    verbose_name = "Vertinimo sistema"

    def ready(self):
        from . import signals  # noqa: F401  (užregistruoja signalus)
