import logging
import os

from opentelemetry import metrics, trace
from opentelemetry._logs import get_logger_provider, set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.django import DjangoInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def telemetry_enabled():
    return os.getenv("OTEL_ENABLED", "false").lower() in {"true", "1", "yes"}


def configure_telemetry():
    if not telemetry_enabled():
        return

    resource = Resource.create(
        {
            "service.name": os.getenv("OTEL_SERVICE_NAME", "wuda"),
            "service.version": os.getenv("OTEL_SERVICE_VERSION", "unknown"),
            "deployment.environment": os.getenv("OTEL_ENVIRONMENT", "development"),
        }
    )

    # Distributed traces
    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(tracer_provider)

    # Application and HTTP metrics (custom metrics are defined in polls.telemetry)
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(),
        export_interval_millis=15000,
    )
    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[metric_reader],
    )
    metrics.set_meter_provider(meter_provider)

    # Application logs (exported by the "otlp" handler from LOGGING in settings.py)
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    set_logger_provider(logger_provider)

    # Add trace context (otelTraceID, otelSpanID) to every log record. Log format
    # and handlers are configured by LOGGING in settings.py.
    LoggingInstrumentor().instrument(
        inject_trace_context=True,
        enable_log_auto_instrumentation=False,
    )

    # Automatic Django and PostgreSQL instrumentation
    DjangoInstrumentor().instrument()
    PsycopgInstrumentor().instrument()


# Logging helpers referenced from LOGGING in settings.py


class TraceContextDefaultsFilter(logging.Filter):
    """
    Fill in the trace context fields when LoggingInstrumentor is not active
    (OTEL_ENABLED=false, management commands), so the log format never fails.
    """

    def filter(self, record):
        if not hasattr(record, "otelTraceID"):
            record.otelTraceID = "0"
            record.otelSpanID = "0"
        return True


class StringifyRequestFilter(logging.Filter):
    """
    django.request passes the HttpRequest object in ``extra``. OTLP log
    attributes accept only primitive values, so its description is sent instead.
    """

    def filter(self, record):
        request = getattr(record, "request", None)
        if request is not None and not isinstance(request, str):
            record.request = str(request)
        return True


def otlp_log_handler():
    """Handler exporting log records over OTLP, or a no-op one when disabled."""
    if not telemetry_enabled():
        return logging.NullHandler()
    return LoggingHandler(logger_provider=get_logger_provider())
