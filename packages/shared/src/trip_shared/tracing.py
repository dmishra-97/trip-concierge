from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

from trip_shared.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class Tracer:
    """Langfuse when configured; otherwise a no-op that still logs spans."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = None
        if self.settings.langfuse_host and self.settings.langfuse_public_key:
            try:
                from langfuse import Langfuse

                self._client = Langfuse(
                    host=self.settings.langfuse_host,
                    public_key=self.settings.langfuse_public_key,
                    secret_key=self.settings.langfuse_secret_key,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("langfuse init failed, using no-op: %s", exc)

    @contextmanager
    def span(self, name: str, **attrs: Any) -> Iterator[dict[str, Any]]:
        payload = {"name": name, **attrs}
        logger.info("span.start %s %s", name, attrs)
        try:
            yield payload
        finally:
            logger.info("span.end %s", name)
            if self._client is not None:
                try:
                    self._client.trace(name=name, metadata=payload)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("langfuse emit failed: %s", exc)


_tracer: Tracer | None = None


def get_tracer() -> Tracer:
    global _tracer
    if _tracer is None:
        _tracer = Tracer()
    return _tracer
