"""Client for a local Ollama server (ASSIST-01).

Configuration (environment):
  OLLAMA_URL         default http://localhost:11434
  OLLAMA_MODEL       default llama3.2:3b
  OLLAMA_TIMEOUT_S   default 60 (a local model on a laptop can take tens of seconds)

Every failure (server down, model not pulled, timeout, bad answer) raises LLMUnavailable, which
the assistant treats as a signal to answer from retrieval only.
"""

from __future__ import annotations

import os
import time

import httpx

DEFAULT_URL = "http://localhost:11434"
DEFAULT_MODEL = "llama3.2:3b"
STATUS_TTL_SECONDS = 30


class LLMUnavailable(Exception):
    pass


class OllamaClient:
    def __init__(self, url: str | None = None, model: str | None = None, timeout: float | None = None,
                 transport: httpx.BaseTransport | None = None):
        self.url = (url or os.environ.get("OLLAMA_URL") or DEFAULT_URL).rstrip("/")
        self.model = model or os.environ.get("OLLAMA_MODEL") or DEFAULT_MODEL
        self.timeout = timeout or float(os.environ.get("OLLAMA_TIMEOUT_S") or 60)
        self._transport = transport
        self._status: tuple[float, bool] | None = None

    def _client(self, timeout: float) -> httpx.Client:
        return httpx.Client(base_url=self.url, timeout=timeout, transport=self._transport)

    def chat(self, messages: list[dict], *, temperature: float = 0.2, max_tokens: int = 400) -> str:
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": 4096, "seed": 7},
        }
        try:
            with self._client(self.timeout) as client:
                response = client.post("/api/chat", json=body)
        except httpx.HTTPError as error:
            self._status = (time.monotonic(), False)
            raise LLMUnavailable(f"Ollama could not be reached at {self.url}.") from error
        if response.status_code != 200:
            raise LLMUnavailable(f"Ollama answered {response.status_code}: {response.text[:200]}")
        try:
            content = response.json()["message"]["content"].strip()
        except (ValueError, KeyError, TypeError) as error:
            raise LLMUnavailable("Ollama returned an unexpected answer.") from error
        if not content:
            raise LLMUnavailable("Ollama returned an empty answer.")
        self._status = (time.monotonic(), True)
        return content

    def available(self) -> bool:
        """Whether the server is up and the model is pulled; cached for 30 s, 1 s timeout."""
        now = time.monotonic()
        if self._status and now - self._status[0] < STATUS_TTL_SECONDS:
            return self._status[1]
        try:
            with self._client(1.0) as client:
                tags = client.get("/api/tags").json().get("models", [])
            names = {tag.get("name") for tag in tags} | {tag.get("model") for tag in tags}
            up = self.model in names or f"{self.model}:latest" in names
        except (httpx.HTTPError, ValueError, AttributeError):
            up = False
        self._status = (now, up)
        return up
