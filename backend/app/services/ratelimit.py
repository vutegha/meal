"""Limitation des tentatives de connexion.

Compteur d'échecs par fenêtre fixe, partagé entre les processus de l'API par Redis. Les tests
et le développement sans Redis utilisent un compteur en mémoire (LOGIN_RATE_LIMIT_STORAGE).
"""

import contextlib
import logging
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger(__name__)

PREFIX = "wemeal:login-fail:"

_memory: dict[str, tuple[int, float]] = {}
_redis: Redis | None = None


def _client() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(get_settings().redis_dsn)
    return _redis


async def ping() -> None:
    await _client().ping()


def _use_memory() -> bool:
    return get_settings().login_rate_limit_storage == "memory"


async def failures(key: str) -> int:
    if not _use_memory():
        try:
            value = await _client().get(PREFIX + key)
            return int(value or 0)
        except RedisError:
            logger.warning("Redis indisponible : limitation des connexions en mémoire")
    count, until = _memory.get(key, (0, 0.0))
    return count if until > time.monotonic() else 0


async def add_failure(key: str, window_seconds: int | None = None) -> None:
    window = window_seconds or get_settings().login_window_minutes * 60
    if not _use_memory():
        try:
            async with _client().pipeline(transaction=True) as pipe:
                pipe.incr(PREFIX + key)
                pipe.expire(PREFIX + key, window, nx=True)
                await pipe.execute()
            return
        except RedisError:
            logger.warning("Redis indisponible : limitation des connexions en mémoire")
    count = await failures(key)
    _, until = _memory.get(key, (0, 0.0))
    if count == 0:
        until = time.monotonic() + window
    _memory[key] = (count + 1, until)


async def reset(key: str) -> None:
    _memory.pop(key, None)
    if not _use_memory():
        with contextlib.suppress(RedisError):
            await _client().delete(PREFIX + key)


def clear_memory() -> None:
    _memory.clear()
    _values.clear()


# --- Valeurs éphémères (défis des clés d'accès) ----------------------------------------------
# Même stockage que les compteurs : Redis, ou la mémoire pour les tests et le développement.

VALUE_PREFIX = "wemeal:ephemeral:"
_values: dict[str, tuple[str, float]] = {}


async def put_value(key: str, value: str, ttl_seconds: int) -> None:
    if not _use_memory():
        try:
            await _client().set(VALUE_PREFIX + key, value, ex=ttl_seconds)
            return
        except RedisError:
            logger.warning("Redis indisponible : valeurs éphémères en mémoire")
    _values[key] = (value, time.monotonic() + ttl_seconds)


async def pop_value(key: str) -> str | None:
    """Lit et efface la valeur : elle ne sert qu'une fois."""
    if not _use_memory():
        try:
            raw = await _client().getdel(VALUE_PREFIX + key)
            if raw is not None:
                return raw.decode() if isinstance(raw, bytes) else str(raw)
        except RedisError:
            logger.warning("Redis indisponible : valeurs éphémères en mémoire")
    value, until = _values.pop(key, ("", 0.0))
    return value if until > time.monotonic() else None
