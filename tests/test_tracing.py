from trip_shared.tracing import Tracer
from trip_shared.settings import Settings


def test_tracer_noop_without_host():
    tracer = Tracer(settings=Settings(langfuse_host=""))
    assert tracer._client is None
    with tracer.span("concierge.plan", destination="Kyoto") as payload:
        assert payload["name"] == "concierge.plan"
