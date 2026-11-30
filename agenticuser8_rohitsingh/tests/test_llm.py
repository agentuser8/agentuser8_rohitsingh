import json
from types import SimpleNamespace

import pytest

from legal_review.llm import AzureChat


def clear_azure_environment(monkeypatch):
    for name in (
        "AZURE_AI_ENDPOINT", "AZURE_AI_KEY", "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT",
    ):
        monkeypatch.delenv(name, raising=False)


def test_from_env_returns_none_when_endpoint_or_key_missing(monkeypatch):
    clear_azure_environment(monkeypatch)
    assert AzureChat.from_env() is None
    monkeypatch.setenv("AZURE_AI_ENDPOINT", "https://example.invalid")
    assert AzureChat.from_env() is None


def test_from_env_rejects_placeholder_key(monkeypatch):
    clear_azure_environment(monkeypatch)
    monkeypatch.setenv("AZURE_AI_ENDPOINT", "https://example.invalid")
    monkeypatch.setenv("AZURE_AI_KEY", "<replace-me>")
    assert AzureChat.from_env() is None


def test_from_env_prefers_openai_variables_and_builds_client(monkeypatch):
    captured = {}
    fake_client = object()

    def fake_openai(**kwargs):
        captured.update(kwargs)
        return fake_client

    monkeypatch.setattr("openai.OpenAI", fake_openai)
    monkeypatch.setenv("AZURE_AI_ENDPOINT", "https://fallback.example/")
    monkeypatch.setenv("AZURE_AI_KEY", "fallback-key")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://preferred.example/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "preferred-key")
    monkeypatch.delenv("AZURE_OPENAI_DEPLOYMENT", raising=False)

    chat = AzureChat.from_env()

    assert chat is not None
    assert chat.client is fake_client
    assert chat.deployment == "gpt-4.1-mini"
    assert captured == {
        "base_url": "https://preferred.example/openai/v1/",
        "api_key": "preferred-key",
        "max_retries": 2,
    }


def test_from_env_uses_ai_alias_and_deployment(monkeypatch):
    monkeypatch.setattr("openai.OpenAI", lambda **kwargs: kwargs)
    monkeypatch.setenv("AZURE_AI_ENDPOINT", "https://resource.example")
    monkeypatch.setenv("AZURE_AI_KEY", "test-key")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "custom-deployment")
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)

    chat = AzureChat.from_env()

    assert chat.deployment == "custom-deployment"
    assert chat.client["base_url"] == "https://resource.example/openai/v1/"


def test_ask_json_parses_object_and_sends_expected_request():
    request = {}
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"ready": true}'))]
    )
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **kwargs: request.update(kwargs) or completion)
        )
    )
    chat = object.__new__(AzureChat)
    chat.client = client
    chat.deployment = "test-deployment"

    assert chat.ask_json("system", "user") == {"ready": True}
    assert request["model"] == "test-deployment"
    assert request["response_format"] == {"type": "json_object"}
    assert request["messages"] == [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "user"},
    ]


@pytest.mark.parametrize("content", [None, ""])
def test_ask_json_treats_empty_content_as_empty_object(content):
    completion = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
    chat = object.__new__(AzureChat)
    chat.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: completion)))
    chat.deployment = "test"
    assert chat.ask_json("system", "user") == {}


def test_ask_json_rejects_invalid_json_and_non_object_json():
    chat = object.__new__(AzureChat)
    chat.deployment = "test"
    for content, exception in [("not-json", json.JSONDecodeError), ("[]", ValueError)]:
        completion = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
        chat.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: completion)))
        with pytest.raises(exception):
            chat.ask_json("system", "user")