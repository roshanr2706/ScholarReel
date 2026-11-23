"""Test fixture only. Run inside the container for a full worker smoke test without an API key.

Start container with DEEPSEEK_API_KEY=smoke-test and
DEEPSEEK_BASE_URL=http://127.0.0.1:8765/v1, then run this server via docker exec.
Only the script response is mocked; voice, rendering, muxing and queue are real.
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path

SPEC = json.loads((Path(__file__).resolve().parents[1] / "examples/memory.spec.json").read_text())


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert request["response_format"] == {"type": "json_object"}
        user = json.loads(request["messages"][1]["content"])
        spec = {**SPEC, "hookStyle": user["hookStyle"]}
        data = json.dumps({"id": "smoke", "object": "chat.completion", "created": 1, "model": "fixture",
                           "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(spec)}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
