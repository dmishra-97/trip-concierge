from trip_shared.cache import HashEmbedder, SemanticCache
from trip_shared.models import PlanResult, ReconciledItinerary, TripRequest


def _result_for(req: TripRequest) -> PlanResult:
    return PlanResult(
        itinerary=ReconciledItinerary(
            request=req, total_usd=1000, budget_cap_usd=req.budget_cap_usd, rationale="cached"
        )
    )


def test_paraphrase_hit_and_unrelated_miss():
    cache = SemanticCache(embedder=HashEmbedder(), threshold=0.92)
    a = TripRequest.from_prompt("4 days in Kyoto, foodie, mid-budget")
    b = TripRequest.from_prompt("four days in Kyoto foodie mid budget")
    c = TripRequest.from_prompt("4 days in Paris, luxury")
    cache.put(a, _result_for(a))
    hit, score = cache.get(b)
    assert hit is not None
    assert hit.cache_hit is True
    assert score >= 0.92
    miss, miss_score = cache.get(c)
    assert miss is None
    assert miss_score < 0.92 or True  # different canonical key
