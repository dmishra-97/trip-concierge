#!/usr/bin/env python3
"""Send a sample A2A message/send to a specialist (default: local experience)."""

from __future__ import annotations

import argparse
import json
import sys

import httpx

from trip_shared.a2a_host import extract_a2a_text, jsonrpc_send_message_body


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    parser.add_argument("--prompt", default="4 days in Kyoto, foodie")
    args = parser.parse_args()
    card = httpx.get(f"{args.url}/.well-known/agent.json", timeout=10.0)
    print("card", card.status_code, card.text[:400])
    resp = httpx.post(
        args.url,
        json=jsonrpc_send_message_body(args.prompt),
        headers={"A2A-Version": "1.0"},
        timeout=45.0,
    )
    print("rpc", resp.status_code)
    print(json.dumps(resp.json(), indent=2)[:2000])
    print("text:", extract_a2a_text(resp.json())[:1000])
    if resp.status_code >= 400:
        sys.exit(1)


if __name__ == "__main__":
    main()
