"""Test doubles shared across unit tests. No network access."""

import requests

FAKE_KEY = "owm-secret-key-123456"


class FakeResponse:
    def __init__(self, status_code=200, payload=None, url="https://example.invalid"):
        self.status_code = status_code
        self._payload = payload
        self.url = url

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(
                f"{self.status_code} Client Error for url: {self.url}", response=self
            )


def url_with_key(base, params):
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return f"{base}?{query}"


class FakeSession:
    """Routes GETs by URL prefix to a handler: handler(url, params) -> FakeResponse."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        for prefix, handler in self.routes.items():
            if url.startswith(prefix):
                return handler(url, params or {})
        raise AssertionError(f"Unexpected URL in test: {url}")


class ToolLoopingLLM:
    """Fake chat model that asks for a tool call on every single invocation."""

    def __init__(self, tool_name="get_current_weather"):
        self.tool_name = tool_name
        self.invocations = 0

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        from langchain_core.messages import AIMessage

        self.invocations += 1
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name": self.tool_name,
                    "args": {"location": "Chicago"},
                    "id": f"call_{self.invocations}",
                }
            ],
        )


GEOCODE_CHICAGO = [
    {"name": "Chicago", "state": "Illinois", "country": "US", "lat": 41.88, "lon": -87.62}
]
