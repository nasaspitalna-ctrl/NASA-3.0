import json
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from brain.ollama_client import OllamaClient
from memory.memory_engine import MemoryEngine
from execution.execution_integration import ExecutionIntegration
from execution.http_status_mapper import HTTPStatusMapper

HOST = "127.0.0.1"
PORT = 8766
MAX_BODY = 16 * 1024
HISTORY_LIMIT = 20

client = OllamaClient(
    model="nasa-qwen-core:1.0",
    timeout=600,
    num_ctx=2048,
    num_predict=512
)

memory = MemoryEngine(
    database_path=ROOT / "database" / "nasa_memory.db"
)

execution_integration = ExecutionIntegration()


class NASAHandler(BaseHTTPRequestHandler):

    server_version = "NASA-Core/3.0"

    def send_json(self, status, data):
        body = json.dumps(
            data,
            ensure_ascii=False
        ).encode("utf-8")

        self.send_response(status)
        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            status = client.status()

            self.send_json(200, {
                "name": "NASA Core",
                "version": "3.0.0-dev",
                "status": "ONLINE",
                "mode": "LOCAL_AI",
                "ollama_online": status.get("online", False),
                "model": client.model,
                "model_available": status.get(
                    "model_available", False
                ),
                "memory_enabled": True,
                "application_execution": False,
                "external_access": False
            })
            return

        if self.path == "/memory/stats":
            self.send_json(200, {
                "success": True,
                "memory": memory.stats()
            })
            return

        self.send_json(404, {
            "success": False,
            "error": "Endpoint not found"
        })

    def handle_execute(self):
        try:
            content_length = int(
                self.headers.get("Content-Length", "0")
            )
        except ValueError:
            self.send_json(400, {
                "success": False,
                "error": "Invalid Content-Length"
            })
            return

        if content_length <= 0:
            self.send_json(400, {
                "success": False,
                "error": "Empty request body"
            })
            return

        if content_length > 2048:
            self.send_json(413, {
                "success": False,
                "error": "Request body too large"
            })
            return

        try:
            raw = self.rfile.read(content_length)
            data = json.loads(raw.decode("utf-8"))

            if not isinstance(data, dict):
                raise ValueError("JSON root must be an object")

            if set(data.keys()) != {"command"}:
                raise ValueError(
                    "Only the 'command' field is accepted"
                )

            command = data["command"]

            if not isinstance(command, str) or len(command) > 64:
                raise ValueError("Invalid command")

            result = execution_integration.execute(command)

            status = result.get("status")
            http_status = HTTPStatusMapper.get_status_code(status)

            self.send_json(http_status, result)

        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self.send_json(400, {
                "success": False,
                "error": str(exc)
            })

        except Exception as exc:
            print("[NASA EXECUTION ERROR]", repr(exc))
            self.send_json(500, {
                "success": False,
                "error": "Internal execution integration error"
            })

    def do_POST(self):
        if self.path == "/execute":
            self.handle_execute()
            return

        if self.path != "/chat":
            self.send_json(404, {
                "success": False,
                "error": "Endpoint not found"
            })
            return

        try:
            content_length = int(
                self.headers.get("Content-Length", "0")
            )
        except ValueError:
            self.send_json(400, {
                "success": False,
                "error": "Invalid Content-Length"
            })
            return

        if content_length <= 0:
            self.send_json(400, {
                "success": False,
                "error": "Empty request body"
            })
            return

        if content_length > MAX_BODY:
            self.send_json(413, {
                "success": False,
                "error": "Request body too large"
            })
            return

        try:
            raw = self.rfile.read(content_length)
            data = json.loads(raw.decode("utf-8"))

            if not isinstance(data, dict):
                raise ValueError("JSON root must be an object")

            message = data.get("message")

            if not isinstance(message, str) or not message.strip():
                raise ValueError("Field 'message' is required")

            if len(message) > 8000:
                raise ValueError("Message is too long")

            system = data.get("system")

            if system is not None:
                if not isinstance(system, str) or len(system) > 4000:
                    raise ValueError("Invalid system message")

            profile = data.get("profile", "CODING")

            if not isinstance(profile, str):
                raise ValueError("profile must be a string")

            profile = profile.strip().upper()

            allowed_profiles = {
                "CODING",
                "ARCHITECTURE",
                "DEBUGGING",
                "SECURITY_ANALYSIS"
            }

            if profile not in allowed_profiles:
                raise ValueError("Unknown profile")

            session_id = data.get("session_id")

            if session_id is not None:
                if (
                    isinstance(session_id, bool)
                    or not isinstance(session_id, int)
                    or session_id <= 0
                ):
                    raise ValueError(
                        "session_id must be a positive integer"
                    )

                with memory.connect() as db:
                    existing = db.execute(
                        "SELECT 1 FROM sessions WHERE id = ?",
                        (session_id,)
                    ).fetchone()

                if existing is None:
                    self.send_json(404, {
                        "success": False,
                        "error": "Session not found"
                    })
                    return
            else:
                session_id = memory.create_session(
                    title=message[:80]
                )

            stored_messages = memory.get_messages(
                session_id,
                limit=1000
            )

            history = [
                {
                    "role": item["role"],
                    "content": item["content"]
                }
                for item in stored_messages
                if item["role"] in ("user", "assistant")
            ][-HISTORY_LIMIT:]

            result = client.chat(
                message=message,
                system=system,
                profile=profile,
                history=history
            )

            if not result.get("success"):
                self.send_json(502, {
                    **result,
                    "session_id": session_id
                })
                return

            memory.add_message(
                session_id,
                "user",
                message
            )

            response_text = result.get("response")

            if not isinstance(response_text, str) or not response_text.strip():
                self.send_json(502, {
                    "success": False,
                    "error": "Model returned an empty response",
                    "session_id": session_id
                })
                return

            memory.add_message(
                session_id,
                "assistant",
                response_text
            )

            self.send_json(200, {
                **result,
                "session_id": session_id,
                "memory_enabled": True,
                "history_messages": len(history)
            })

        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self.send_json(400, {
                "success": False,
                "error": str(exc)
            })

        except Exception as exc:
            print("[NASA MEMORY ERROR]", repr(exc))
            self.send_json(500, {
                "success": False,
                "error": "Internal Core or Memory error"
            })

    def log_message(self, format, *args):
        print("[NASA CORE]", format % args)


def main():
    server = ThreadingHTTPServer((HOST, PORT), NASAHandler)
    server.daemon_threads = True

    print("=" * 48)
    print("NASA CORE 3.0")
    print("=" * 48)
    print(f"Listening: http://{HOST}:{PORT}")
    print("Brain: Ollama")
    print(f"Model: {client.model}")
    print("Persistent memory: ENABLED")
    print("Application execution: DISABLED")
    print('PowerShell execution: READ-ONLY ALLOWLIST')
    print("External access: DISABLED")
    print("Available: GET /health, GET /memory/stats, POST /chat, POST /execute")
    print("=" * 48)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nNASA Core shutdown requested.")
    finally:
        server.server_close()
        print("NASA Core stopped.")


if __name__ == "__main__":
    main()
