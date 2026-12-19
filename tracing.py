"""Optional Future AGI tracing. Without keys or the package, everything still works."""
import os
from contextlib import contextmanager

ENDPOINT = "https://api.futureagi.com/tracer/v1/traces"
_tracer = None
_provider = None


class _Box:
    """Span wrapper: a tracing problem must never break a refund decision."""

    def __init__(self, span=None):
        self.span = span

    def set_attribute(self, key, value):
        try:
            if self.span is not None:
                self.span.set_attribute(key, value)
        except Exception:
            pass


def setup():
    global _tracer, _provider
    key, secret = os.environ.get("FI_API_KEY"), os.environ.get("FI_SECRET_KEY")
    if not (key and secret):
        return False
    try:
        from opentelemetry.exporter.otlp.proto.http import Compression
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        exporter = OTLPSpanExporter(
            endpoint=ENDPOINT,
            headers={"X-Api-Key": key, "X-Secret-Key": secret},
            compression=Compression.NoCompression)
        _provider = TracerProvider(resource=Resource.create(
            {"project_name": "ClaimGuard", "project_type": "observe"}))
        _provider.add_span_processor(BatchSpanProcessor(exporter))
        _tracer = _provider.get_tracer("claimguard")
        print("Future AGI tracing on")
        return True
    except Exception as e:
        print("Tracing off:", repr(e)[:150])
        return False


def flush():
    try:
        if _provider is not None:
            _provider.force_flush()
    except Exception:
        pass


@contextmanager
def span(name, attrs=None):
    try:
        cm = _tracer.start_as_current_span(name) if _tracer else None
        raw = cm.__enter__() if cm else None
    except Exception:
        cm = raw = None
    box = _Box(raw)
    for key, value in (attrs or {}).items():
        box.set_attribute(key, value)
    try:
        yield box
    finally:
        if cm:
            try:
                cm.__exit__(None, None, None)
            except Exception:
                pass
