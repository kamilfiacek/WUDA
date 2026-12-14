from django.apps import AppConfig


class PollsConfig(AppConfig):
    def ready(self):
        from . import signals  # noqa: F401

    name = "polls"
