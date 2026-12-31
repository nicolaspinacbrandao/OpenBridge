import asyncio
from types import SimpleNamespace

import app.nemotron as nemotron_module
from app.nemotron import NemotronService


class FakeCompletions:
    async def create(self, **kwargs):
        assert kwargs["model"] == "nvidia/nemotron-3-ultra-550b-a55b"
        assert kwargs["stream"] is True
        assert kwargs["extra_body"]["chat_template_kwargs"]["enable_thinking"] is True

        async def chunks():
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(
                    reasoning_content="internal reasoning", content=None
                ))]
            )
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(
                    reasoning_content=None, content="OpenBridge online"
                ))]
            )
            yield SimpleNamespace(choices=[])
        return chunks()


class FakeAsyncOpenAI:
    def __init__(self, **kwargs):
        self.chat = SimpleNamespace(completions=FakeCompletions())


def test_nemotron_stream_outputs_only_visible_content(monkeypatch):
    monkeypatch.setattr(nemotron_module, "AsyncOpenAI", FakeAsyncOpenAI)
    settings = SimpleNamespace(
        nvidia_api_key="test-key",
        nvidia_base_url="https://integrate.api.nvidia.com/v1",
        nvidia_model="nvidia/nemotron-3-ultra-550b-a55b",
        nvidia_temperature=0.6,
        nvidia_max_tokens=1024,
        nvidia_enable_thinking=True,
    )
    service = NemotronService(settings)
    async def collect():
        return [chunk async for chunk in service.stream_response([{"role": "user", "content": "hi"}])]
    assert asyncio.run(collect()) == ["OpenBridge online"]


class FakeFixCompletions:
    async def create(self, **kwargs):
        assert kwargs["model"] == "nvidia/nemotron-3-ultra-550b-a55b"
        assert kwargs["stream"] is False
        assert "response_format" not in kwargs
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"summary":"A safe proposal was generated.","pull_request_title":"fix: safe proposal","pull_request_body":"This PR makes a small correction and keeps the existing behavior.","changes":[]}'))])


class FakeFixOpenAI:
    def __init__(self, **kwargs):
        self.chat = SimpleNamespace(completions=FakeFixCompletions())


def test_nemotron_generates_json_text_without_native_structured_output(monkeypatch):
    monkeypatch.setattr(nemotron_module, "AsyncOpenAI", FakeFixOpenAI)
    settings = SimpleNamespace(
        nvidia_api_key="test-key",
        nvidia_base_url="https://integrate.api.nvidia.com/v1",
        nvidia_model="nvidia/nemotron-3-ultra-550b-a55b",
        nvidia_temperature=0.6,
        nvidia_max_tokens=8192,
        nvidia_enable_thinking=True,
    )
    service = NemotronService(settings)
    async def run():
        return await service.generate_fix_plan([{"role": "user", "content": "Return JSON"}])
    result = asyncio.run(run())
    assert result["pull_request_title"] == "fix: safe proposal"
