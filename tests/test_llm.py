import numpy as np
import pytest
from unittest import mock

from src import llm


class FakeResponse:
    def __init__(self, status, data=None):
        self.status_code = status
        self._data = data or {}
        self.text = str(self._data)

    def json(self):
        return self._data


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("EMBED_MODEL", "models/embed-test")
    monkeypatch.setenv("LLM_MODEL", "text-test")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)


def embedding_reply(n, value):
    return FakeResponse(200, {"embeddings": [{"values": [value, 0.0, 4.0]} for _ in range(n)]})


def test_vectors_are_unit_length():
    with mock.patch("requests.post", return_value=embedding_reply(1, 3.0)):
        v = llm.embed_texts(["hello"])
    assert v.shape == (1, 3)
    assert np.isclose(np.linalg.norm(v[0]), 1.0)


def test_texts_are_sent_in_batches_and_model_prefix_is_handled():
    def fake_post(url, json, headers, timeout):
        assert url.endswith("models/embed-test:batchEmbedContents")      # "models/" not doubled
        assert headers["x-goog-api-key"] == "fake-key"
        return embedding_reply(len(json["requests"]), 1.0)

    with mock.patch("requests.post", side_effect=fake_post) as post:
        v = llm.embed_texts(["text"] * 120)
    assert post.call_count == 3          # 50 + 50 + 20
    assert len(v) == 120


def test_it_waits_and_retries_after_a_429():
    replies = [FakeResponse(429, {"error": {"message": "slow down"}}), embedding_reply(1, 1.0)]
    with mock.patch("requests.post", side_effect=replies) as post:
        llm.embed_texts(["hello"])
    assert post.call_count == 2


def test_a_refused_key_gives_a_readable_error():
    with mock.patch("requests.post", return_value=FakeResponse(403, {"error": {"message": "nope"}})):
        with pytest.raises(llm.ApiError) as e:
            llm.generate("hi")
    assert "403" in str(e.value) and "GEMINI_API_KEY" in str(e.value)


def test_generate_skips_thought_parts():
    reply = FakeResponse(200, {"candidates": [{"content": {"parts": [
        {"text": "thinking about it", "thought": True}, {"text": "A branch is a pointer."}]}}]})
    with mock.patch("requests.post", return_value=reply):
        assert llm.generate("what is a branch?") == "A branch is a pointer."


def test_empty_setting_is_explained(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "")
    with pytest.raises(llm.ApiError) as e:
        llm.generate("hi")
    assert "LLM_MODEL" in str(e.value)