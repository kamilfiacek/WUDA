from django.apps import AppConfig


class PollsConfig(AppConfig):
    def ready(self):
        from . import signals

    name = "polls"
