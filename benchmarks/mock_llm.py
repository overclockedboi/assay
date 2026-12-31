"""Local OpenAI-compatible mock LLM server with fixed latency and deterministic answers.

Used by the Assay vs DSPy 3.5 benchmark. Not for production use.
"""
import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BILLING_WORDS = ("invoice", "refund", "charge", "billing", "card", "payment")


def classify(prompt: str) -> str:
    import re

    match = re.search(r"<ticket>(.*?)</ticket>", prompt, re.S)
    text = (match.group(1) if match else prompt).lower()
    if any(w in text for w in BILLING_WORDS):
        return "billing"
    return "technical"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    latency = 0.02

    def log_message(self, fmt, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw)
        except Exception:
            self.send_error(400)
            return
        time.sleep(self.latency)
        answer = classify(json.dumps(body))
        text = f"<department>\n{answer}\n</department>"
        if self.path.endswith("/responses"):
            payload = {
                "id": "resp_mock",
                "object": "response",
                "status": "completed",
                "model": body.get("model", "mock"),
                "output": [
                    {
                        "type": "message",
                        "id": "msg_mock",
                        "status": "completed",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": text, "annotations": []}],
                    }
                ],
                "usage": {"input_tokens": 24, "output_tokens": 8, "total_tokens": 32},
            }
        else:
            payload = {
                "id": "chatcmpl-mock",
                "object": "chat.completion",
                "model": body.get("model", "mock"),
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": text},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 24, "completion_tokens": 8, "total_tokens": 32},
            }
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18080)
    parser.add_argument("--latency-ms", type=float, default=20.0)
    args = parser.parse_args()
    Handler.latency = args.latency_ms / 1000.0
    class Server(ThreadingHTTPServer):
        request_queue_size = 256
        daemon_threads = True

    server = Server(("127.0.0.1", args.port), Handler)
    print(f"mock_llm listening on http://127.0.0.1:{args.port} latency={args.latency_ms}ms", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
