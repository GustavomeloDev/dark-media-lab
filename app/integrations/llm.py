"""Provedor de IA (Claude API). Opcional: sem ele, o sistema opera em modo template/manual.

Credencial: `ant auth login` ou ANTHROPIC_API_KEY (resolvidas pelo SDK). Nunca no banco.
"""
import json
import logging

from app.integrations.base import IntegrationError

log = logging.getLogger(__name__)


class LLMUnavailable(IntegrationError):
    pass


class LLMProvider:
    name = "none"

    def generate_json(self, system: str, prompt: str, schema: dict) -> dict:  # pragma: no cover - interface
        raise LLMUnavailable("Geração com IA desativada (DML_LLM_PROVIDER=none). Use o modo manual.")


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, model: str, effort: str = "high", client=None):
        self.model = model
        self.effort = effort
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic()
        return self._client

    def generate_json(self, system: str, prompt: str, schema: dict) -> dict:
        import anthropic
        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=64000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                thinking={"type": "adaptive"},
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
                # Em caso de recusa por classificador de segurança, a API tenta um modelo alternativo.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.AuthenticationError as e:
            raise LLMUnavailable("Credencial do Claude inválida ou ausente (rode `ant auth login` "
                                 "ou defina ANTHROPIC_API_KEY).") from e
        except anthropic.RateLimitError as e:
            raise IntegrationError("Limite de requisições do Claude atingido. Tente mais tarde.") from e
        except anthropic.APIStatusError as e:
            raise IntegrationError(f"Erro da API do Claude ({e.status_code}): {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise IntegrationError("Falha de conexão com a API do Claude.") from e

        log.info("claude request_id=%s stop=%s usage=%s", getattr(msg, "_request_id", "?"), msg.stop_reason, msg.usage)
        if msg.stop_reason == "refusal":
            raise IntegrationError("O modelo recusou a solicitação. Revise o tema/ângulo da pauta.")
        if msg.stop_reason == "max_tokens":
            raise IntegrationError("Resposta truncada (limite de tokens). Tente uma duração menor.")
        text = next((b.text for b in msg.content if getattr(b, "type", "") == "text"), "")
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise IntegrationError("A resposta da IA não é um JSON válido.") from e


def get_provider(settings) -> LLMProvider:
    if settings.llm_enabled:
        return AnthropicProvider(settings.llm_model, settings.llm_effort)
    return LLMProvider()
