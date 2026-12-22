"""
Custom OpenTelemetry metrics and tracer of the polls application.

Instruments are created through the global OpenTelemetry API: they are no-ops
when telemetry is disabled (OTEL_ENABLED=false) and are bound to the providers
configured by ``mysite.observability.configure_telemetry()`` otherwise.
"""

import logging

from django.db import DatabaseError, connection
from opentelemetry import metrics, trace
from opentelemetry.instrumentation.utils import suppress_instrumentation
from opentelemetry.metrics import CallbackOptions, Observation

from .models import Question

logger = logging.getLogger(__name__)

meter = metrics.get_meter("wuda.polls")
tracer = trace.get_tracer("wuda.polls")

# Handling a vote takes milliseconds. The SDK default buckets are meant for
# milliseconds (0, 5, 10, ... 10000) and would put every vote into one bucket.
VOTE_DURATION_BUCKETS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.075,
    0.1,
    0.25,
    0.5,
    0.75,
    1.0,
    2.5,
    5.0,
)

votes_counter = meter.create_counter(
    name="polls.votes",
    unit="{vote}",
    description="Number of successfully submitted votes",
)

vote_errors_counter = meter.create_counter(
    name="polls.vote.errors",
    unit="{error}",
    description="Number of rejected votes (no choice or a non-existent choice)",
)

vote_duration_histogram = meter.create_histogram(
    name="polls.vote.duration",
    unit="s",
    description="Time spent handling a vote request",
    explicit_bucket_boundaries_advisory=VOTE_DURATION_BUCKETS,
)

questions_created_counter = meter.create_counter(
    name="polls.questions.created",
    unit="{question}",
    description="Number of created poll questions",
)
# Export the series from 0. Otherwise it first appears with the value 1 and
# increase() in Prometheus misses the first question created by each process.
questions_created_counter.add(0)


def observe_questions(options: CallbackOptions):
    """Report the number of poll questions stored in the database."""
    try:
        # Without suppression every collection would produce a database span,
        # i.e. a separate trace every export interval.
        with suppress_instrumentation():
            count = Question.objects.count()
    except DatabaseError:
        logger.warning("Could not count poll questions for the polls.questions metric")
        return []
    finally:
        # The callback runs in the metric exporter thread, which Django does
        # not manage, so its database connection has to be closed explicitly.
        connection.close()
    return [Observation(count)]


meter.create_observable_gauge(
    name="polls.questions",
    callbacks=[observe_questions],
    unit="{question}",
    description="Number of poll questions stored in the database",
)
