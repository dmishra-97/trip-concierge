from __future__ import annotations

import argparse
import json

from local_experience.graph import plan_from_prompt
from trip_shared.llm import LLMClient
from trip_shared.models import TripRequest


def main() -> None:
    parser = argparse.ArgumentParser(description="Local experience planner (LangGraph + MCP tools)")
    parser.add_argument("--city", default="Kyoto")
    parser.add_argument("--days", type=int, default=4)
    parser.add_argument("--vibe", default="foodie")
    parser.add_argument("--prompt", default="")
    args = parser.parse_args()
    prompt = args.prompt or f"{args.days} days in {args.city}, {args.vibe}, mid-budget"
    llm = LLMClient(stub=lambda _: f"Heuristic {args.vibe} walk around {args.city}.")
    proposal = plan_from_prompt(prompt, llm=llm)
    print(json.dumps(proposal.model_dump(), indent=2))


if __name__ == "__main__":
    main()
