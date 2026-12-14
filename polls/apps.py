from django.apps import AppConfig


class PollsConfig(AppConfig):
    def ready(self):
        pass

    name = "polls"
