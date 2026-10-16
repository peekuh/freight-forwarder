"""OpenInference LangChain traces exported to the local Phoenix collector."""

from contextlib import contextmanager
from threading import Lock

from django.conf import settings
from openinference.instrumentation.langchain import LangChainInstrumentor
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


_lock = Lock()
_tracer_provider = None
_instrumentor = None


def _initialize_tracing():
    global _tracer_provider, _instrumentor

    if not settings.PHOENIX_COLLECTOR_ENDPOINT:
        return None

    with _lock:
        if _tracer_provider is None:
            provider = TracerProvider(resource=Resource.create({
                "openinference.project.name": "freight-forwarder",
            }))
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
                endpoint=settings.PHOENIX_COLLECTOR_ENDPOINT,
            )))
            trace.set_tracer_provider(provider)
            instrumentor = LangChainInstrumentor()
            instrumentor.instrument(tracer_provider=provider)
            _tracer_provider = provider
            _instrumentor = instrumentor
    return _tracer_provider


@contextmanager
def trace_session(session):
    """Group each durable graph turn under the enquiry or allocator session."""
    provider = _initialize_tracing()
    if provider is None:
        yield
        return

    attributes = {
        "session.id": session.thread_id,
        "session.name": f"Freight {session.kind}" + (
            f" {session.inquiry_id}" if session.inquiry_id else ""
        ),
        "freight.run_id": str(session.run_id),
        "freight.agent_kind": session.kind,
    }
    if session.inquiry_id:
        attributes["freight.inquiry_id"] = session.inquiry_id

    tracer = provider.get_tracer("freight-forwarder")
    with tracer.start_as_current_span(
        f"Freight {session.kind} turn",
        attributes=attributes,
    ):
        yield


def shutdown_tracing():
    """Drain and stop exporters after the worker has finished active graph turns."""
    global _tracer_provider, _instrumentor

    with _lock:
        if _tracer_provider is not None:
            try:
                _instrumentor.uninstrument()
                _tracer_provider.force_flush(timeout_millis=10_000)
            finally:
                _tracer_provider.shutdown()
                _tracer_provider = None
                _instrumentor = None
