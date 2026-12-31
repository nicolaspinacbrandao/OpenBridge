"""NVIDIA Nemotron client using the OpenAI-compatible API."""
from __future__ import annotations

from collections.abc import AsyncIterator

from .config import Settings

try:
    from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI, RateLimitError
except ImportError:  # Allows health checks and static tooling before dependencies are installed.
    class _MissingOpenAIError(Exception):
        pass

    APIConnectionError = APIStatusError = APITimeoutError = RateLimitError = _MissingOpenAIError
    AsyncOpenAI = None  # type: ignore[assignment,misc]


class NemotronConfigurationError(Exception):
    pass


class NemotronService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._client: AsyncOpenAI | None = None

    def _get_client(self) -> AsyncOpenAI:
        if AsyncOpenAI is None:
            raise NemotronConfigurationError("Dependência openai ausente. Instale requirements.txt.")
        if not self.settings.nvidia_api_key:
            raise NemotronConfigurationError(
                "NVIDIA_API_KEY não configurada. Adicione sua chave nas variáveis de ambiente do servidor."
            )
        if self._client is None:
            self._client = AsyncOpenAI(
                base_url=self.settings.nvidia_base_url,
                api_key=self.settings.nvidia_api_key,
                timeout=180.0,
                max_retries=2,
            )
        return self._client

    async def stream_response(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        client = self._get_client()
        extra_body = {
            "chat_template_kwargs": {
                "enable_thinking": self.settings.nvidia_enable_thinking,
                "force_nonempty_content": True,
            }
        }
        try:
            stream = await client.chat.completions.create(
                model=self.settings.nvidia_model,
                messages=messages,  # type: ignore[arg-type]
                temperature=min(max(self.settings.nvidia_temperature, 0.0), 1.0),
                max_tokens=min(max(self.settings.nvidia_max_tokens, 256), 32768),
                extra_body=extra_body,
                stream=True,
            )
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                # Only user-facing answer text is streamed. Private reasoning_content is not exposed.
                content = getattr(delta, "content", None)
                if content:
                    yield content
        except RateLimitError as exc:
            raise RuntimeError("A NVIDIA limitou temporariamente as requisições. Confira sua cota e tente novamente.") from exc
        except APITimeoutError as exc:
            raise RuntimeError("A NVIDIA demorou demais para responder. Tente novamente.") from exc
        except APIConnectionError as exc:
            raise RuntimeError("Não foi possível conectar à API da NVIDIA. Verifique a disponibilidade do serviço.") from exc
        except APIStatusError as exc:
            status = getattr(exc, "status_code", "desconhecido")
            raise RuntimeError(f"A API da NVIDIA retornou HTTP {status}. Confira a chave, a cota e o modelo configurado.") from exc

    async def generate_fix_plan(self, messages: list[dict[str, str]]) -> dict:
        """Generate a machine-readable change proposal; never applies it directly."""
        import json
        import re

        client = self._get_client()
        try:
            response = await client.chat.completions.create(
                model=self.settings.nvidia_model,
                messages=messages,  # type: ignore[arg-type]
                temperature=0.2,
                max_tokens=min(max(self.settings.nvidia_max_tokens, 2048), 16384),
                extra_body={
                    "chat_template_kwargs": {
                        "enable_thinking": self.settings.nvidia_enable_thinking,
                        "force_nonempty_content": True,
                    }
                },
                stream=False,
            )
            if not response.choices:
                raise RuntimeError("O Nemotron não retornou uma proposta de correção.")
            content = response.choices[0].message.content or ""
            content = content.strip()
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.IGNORECASE)
            try:
                payload = json.loads(content)
            except json.JSONDecodeError as exc:
                raise RuntimeError("O Nemotron retornou um plano em formato inválido. Tente simplificar a solicitação.") from exc
            if not isinstance(payload, dict):
                raise RuntimeError("O Nemotron retornou um plano incompatível.")
            return payload
        except RateLimitError as exc:
            raise RuntimeError("A NVIDIA limitou temporariamente as requisições. Confira sua cota e tente novamente.") from exc
        except APITimeoutError as exc:
            raise RuntimeError("A NVIDIA demorou demais para preparar a correção. Tente novamente.") from exc
        except APIConnectionError as exc:
            raise RuntimeError("Não foi possível conectar à API da NVIDIA.") from exc
        except APIStatusError as exc:
            status = getattr(exc, "status_code", "desconhecido")
            raise RuntimeError(f"A API da NVIDIA retornou HTTP {status}. Confira a chave, a cota e o modelo.") from exc
