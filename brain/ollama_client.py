import threading
import json
import time
import urllib.request
from .profile_manager import ProfileManager


class OllamaClient:
    """NASA 3.0 local Ollama API client with task profiles."""

    def __init__(
        self,
        model="nasa-qwen-core:1.0",
        host="127.0.0.1",
        port=11434,
        timeout=120,
        num_ctx=2048,
        num_predict=512
    ):
        self.model = model
        self.base_url = f"http://{host}:{port}"
        self.timeout = timeout
        self.num_ctx = num_ctx
        self.num_predict = num_predict

        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({})
        )

        self.profile_manager = ProfileManager()
        # Isolate diagnostics between concurrent request threads.
        self._request_state = threading.local()
        self.last_elapsed = 0.0
        self.last_error = None

    @property
    def last_elapsed(self):
        return getattr(self._request_state, "last_elapsed", 0.0)

    @last_elapsed.setter
    def last_elapsed(self, value):
        self._request_state.last_elapsed = value

    @property
    def last_error(self):
        return getattr(self._request_state, "last_error", None)

    @last_error.setter
    def last_error(self, value):
        self._request_state.last_error = value

    def _request(self, endpoint, payload=None):
        url = self.base_url + endpoint

        if payload is None:
            request = urllib.request.Request(url, method="GET")
        else:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            request = urllib.request.Request(
                url,
                data=data,
                headers={"Content-Type": "application/json; charset=utf-8"},
                method="POST"
            )

        with self.opener.open(request, timeout=self.timeout) as response:
            raw = response.read().decode("utf-8")

        return json.loads(raw)

    def status(self):
        try:
            result = self._request("/api/tags")

            models = [
                item.get("name")
                for item in result.get("models", [])
            ]

            return {
                "online": True,
                "model": self.model,
                "model_available": self.model in models,
                "models": models
            }

        except Exception as exc:
            return {
                "online": False,
                "model": self.model,
                "error": str(exc)
            }

    def chat(
        self,
        message,
        system=None,
        history=None,
        profile="CODING"
    ):
        if not isinstance(message, str) or not message.strip():
            raise ValueError("Message must be a non-empty string.")

        profile_config = self.profile_manager.get_profile(profile)

        effective_system = self.profile_manager.build_system_prompt(
            profile,
            context=system
        )

        messages = [{
            "role": "system",
            "content": effective_system
        }]

        if history:
            for item in history:
                if (
                    isinstance(item, dict)
                    and item.get("role") in ("user", "assistant")
                    and isinstance(item.get("content"), str)
                    and item["content"].strip()
                ):
                    messages.append({
                        "role": item["role"],
                        "content": item["content"]
                    })

        messages.append({
            "role": "user",
            "content": message
        })

        temperature = profile_config.get("temperature", 0.1)
        configured_predict = profile_config.get("num_predict")

        num_predict = (
            configured_predict
            if isinstance(configured_predict, int)
            and not isinstance(configured_predict, bool)
            and configured_predict > 0
            else self.num_predict
        )

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {
                "num_ctx": self.num_ctx,
                "num_predict": num_predict,
                "temperature": temperature
            }
        }

        started = time.monotonic()
        self.last_error = None

        try:
            result = self._request("/api/chat", payload)

            self.last_elapsed = round(
                time.monotonic() - started, 2
            )

            response = result.get("message", {}).get("content", "")

            if not isinstance(response, str) or not response.strip():
                raise RuntimeError("Ollama returned an empty response.")

            return {
                "success": True,
                "model": self.model,
                "profile": profile.upper(),
                "response": response,
                "elapsed_seconds": self.last_elapsed,
                "prompt_tokens": result.get("prompt_eval_count"),
                "response_tokens": result.get("eval_count")
            }

        except Exception as exc:
            self.last_elapsed = round(
                time.monotonic() - started, 2
            )
            self.last_error = str(exc)

            return {
                "success": False,
                "model": self.model,
                "profile": profile.upper(),
                "error": self.last_error,
                "elapsed_seconds": self.last_elapsed
            }


if __name__ == "__main__":
    client = OllamaClient()

    print("NASA 3.0 OLLAMA CLIENT")
    print("=" * 40)

    status = client.status()
    print("API ONLINE:", status["online"])
    print("MODEL AVAILABLE:", status.get("model_available", False))

    if not status["online"] or not status.get("model_available"):
        print("Connection check failed:", status)
        raise SystemExit(1)

    result = client.chat(
        "Reply with exactly: NASA CORE CONNECTED"
    )

    print(json.dumps(result, indent=2, ensure_ascii=False))

    if not result["success"]:
        raise SystemExit(2)

    print("\nCLIENT TEST: PASS")