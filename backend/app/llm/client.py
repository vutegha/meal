"""Client IA. L'interface `LLMClient` permet de changer de fournisseur ou d'utiliser un faux
client dans les tests, sans toucher au code métier."""

import json
import time
from dataclasses import dataclass
from typing import Any, Generic, Literal, Protocol, TypeVar

import anthropic
from anthropic.types import TextBlockParam
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

T = TypeVar("T", bound=BaseModel)
Effort = Literal["low", "medium", "high", "xhigh", "max"]


class LLMError(Exception):
    """Échec d'un appel au modèle, avec un message présentable à l'utilisateur."""


class ModelRefusal(LLMError):
    """Le modèle a refusé de traiter le contenu. Pour une plainte, ce refus est lui-même un
    signal : le texte décrit probablement des violences ou des abus."""


@dataclass
class LLMResult(Generic[T]):
    output: T
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    duration_ms: int = 0
    request_id: str = ""


class LLMClient(Protocol):
    async def structured(
        self,
        *,
        model: str,
        system: str,
        content: list[dict[str, Any]],
        output_type: type[T],
        effort: Effort | None = "high",
        max_tokens: int = 64000,
    ) -> LLMResult[T]: ...


class AnthropicClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.has_key = bool(settings.anthropic_api_key)
        self.client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    async def structured(
        self,
        *,
        model: str,
        system: str,
        content: list[dict[str, Any]],
        output_type: type[T],
        effort: Effort | None = "high",
        max_tokens: int = 64000,
    ) -> LLMResult[T]:
        if not self.has_key:
            # Sans clé, le SDK lève une TypeError peu parlante au premier appel.
            raise LLMError(
                "Clé API Anthropic absente : renseignez ANTHROPIC_API_KEY dans le fichier .env "
                "du serveur, puis redémarrez l'API et le worker."
            )
        started = time.monotonic()
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": content}],
            # Sans effort, le modèle garde son réglage par défaut (certains modèles le refusent).
            "output_config": {"effort": effort} if effort else anthropic.omit,
        }
        cached_system: list[TextBlockParam] = [
            {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
        ]
        try:
            try:
                # Streaming : les générations longues ne heurtent pas les délais HTTP.
                async with self.client.messages.stream(
                    system=cached_system, output_format=output_type, **params
                ) as stream:
                    message = await stream.get_final_message()
                output = message.parsed_output
            except anthropic.BadRequestError as exc:
                if not _grammar_too_large(exc):
                    raise
                # Schéma trop riche pour les sorties structurées : on le donne en consigne
                # et on valide nous-mêmes le JSON renvoyé.
                fallback_system: list[TextBlockParam] = [
                    *cached_system,
                    {"type": "text", "text": _json_instructions(output_type)},
                ]
                async with self.client.messages.stream(system=fallback_system, **params) as stream:
                    message = await stream.get_final_message()
                output = None
                if message.stop_reason not in ("refusal", "max_tokens"):
                    text = "".join(b.text for b in message.content if b.type == "text")
                    output = parse_json_output(text, output_type)
        except anthropic.AuthenticationError as exc:
            raise LLMError("Clé API Anthropic absente ou invalide.") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("Limite de requêtes atteinte. Réessayez dans quelques minutes.") from exc
        except anthropic.BadRequestError as exc:
            raise LLMError(f"Requête refusée par l'API : {exc.message}") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(
                f"Erreur de l'assistant Trasséo ({exc.status_code}). Réessayez plus tard."
            ) from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("Assistant Trasséo injoignable. Vérifiez la connexion réseau.") from exc

        if message.stop_reason == "refusal":
            raise ModelRefusal("Le modèle a refusé de traiter ce document.")
        if message.stop_reason == "max_tokens":
            raise LLMError("La réponse du modèle a été tronquée : le document est trop volumineux.")
        if output is None:
            raise LLMError("Le modèle n'a pas renvoyé de réponse structurée exploitable.")
        usage = message.usage
        return LLMResult(
            output=output,
            model=message.model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read_tokens=usage.cache_read_input_tokens or 0,
            cache_write_tokens=usage.cache_creation_input_tokens or 0,
            duration_ms=int((time.monotonic() - started) * 1000),
            request_id=getattr(message, "_request_id", None) or "",
        )


def _grammar_too_large(exc: anthropic.BadRequestError) -> bool:
    return "grammar is too large" in str(exc.message)


def _json_instructions(output_type: type[BaseModel]) -> str:
    schema = json.dumps(output_type.model_json_schema(), ensure_ascii=False)
    return (
        "Réponds uniquement par un objet JSON valide conforme au schéma JSON ci-dessous, "
        "sans texte avant ni après et sans bloc de code. Tous les champs sont obligatoires "
        f"(utilise null quand une valeur est inconnue).\n\n{schema}"
    )


def parse_json_output(text: str, output_type: type[T]) -> T | None:
    """Valide le JSON renvoyé hors sorties structurées ; None s'il est inexploitable."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        return output_type.model_validate_json(text[start : end + 1])
    except ValidationError:
        return None


_client: LLMClient | None = None


def get_llm() -> LLMClient:
    global _client
    if _client is None:
        _client = AnthropicClient()
    return _client


def set_llm(client: LLMClient | None) -> None:
    """Remplace le client (tests, autre fournisseur)."""
    global _client
    _client = client
