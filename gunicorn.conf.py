import os

bind = "0.0.0.0:8000"
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
worker_class = "gthread"
threads = 4
control_socket_disable = True


def post_fork(server, worker):
    # Gunicorn creates workers with fork(). OpenTelemetry exporter threads
    # do not survive fork(), so telemetry is initialized in every worker,
    # before the Django application is loaded.
    # DJANGO_SETTINGS_MODULE must be set first: without it DjangoInstrumentor
    # falls back to settings.configure() with empty settings.
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mysite.settings")

    from mysite.observability import configure_telemetry

    configure_telemetry()
