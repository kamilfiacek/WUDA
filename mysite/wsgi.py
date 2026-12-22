"""
WSGI config for mysite project.

It exposes the WSGI callable as a module-level variable named ``application``.

OpenTelemetry is initialized per worker in the ``post_fork`` hook
(see ``gunicorn.conf.py``), before this module is imported.

For more information on this file, see
https://docs.djangoproject.com/en/2.0/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mysite.settings")

application = get_wsgi_application()
