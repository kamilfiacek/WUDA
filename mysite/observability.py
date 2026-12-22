import os

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.django import DjangoInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

questions_counter = None


def get_questions_counter():
    return questions_counter


def configure_telemetry():
    enabled = os.getenv("OTEL_ENABLED", "false").lower() in {
        "true",
        "1",
        "yes",
    }

    if not enabled:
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

    # Application and HTTP metrics
    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(),
        export_interval_millis=15000,
    )
    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[metric_reader],
    )
    metrics.set_meter_provider(meter_provider)

    meter = metrics.get_meter("wuda.polls")

    global questions_counter

    questions_counter = meter.create_counter(
        name="wuda_poll_questions_created_total",
        description="Total number of created poll questions",
        unit="{question}",
    )

    # Application logs
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    set_logger_provider(logger_provider)

    LoggingInstrumentor().instrument(
        set_logging_format=True,
    )

    # Automatic Django and PostgreSQL instrumentation
    DjangoInstrumentor().instrument()
    PsycopgInstrumentor().instrument()
