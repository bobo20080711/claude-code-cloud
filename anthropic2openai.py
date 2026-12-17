#!/usr/bin/env python3
"""
Minimal Anthropic Messages -> OpenAI Chat Completions bridge.
Lets Claude Code talk to any OpenAI-compatible endpoint (e.g. workbuddy2api
gateway) without third-party deps. Standard library only.

Usage:
  OPENAI_BASE_URL=https://your-tunnel/v1 OPENAI_API_KEY=sk-xxx \
  MODEL_BIG=cn:glm-5.4 MODEL_SMALL=cn:glm-5.4 \
  python3 anthropic2openai.py --port 8082

Then in Claude Code:
  ANTHROPIC_BASE_URL=http://127.0.0.1:8082 ANTHROPIC_API_KEY=unused claude
"""
import os, json, sys, uuid, argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.request, urllib.error

OPENAI_BASE = os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:7864/v1").rstrip("/")
OPENAI_KEY  = os.environ.get("OPENAI_API_KEY", "")
MODEL_BIG   = os.environ.get("MODEL_BIG", "cn:glm-5.4")
MODEL_SMALL = os.environ.get("MODEL_SMALL", "cn:glm-5.4")

# Claude model ids -> our backend model
def pick_model(anthropic_model):
    m = (anthropic_model or "").lower()
    if "haiku" in m:
        return MODEL_SMALL
    if "sonnet" in m or "opus" in m:
        return MODEL_BIG
    return MODEL_BIG

def normalize_content(content):
    """Anthropic content can be a string or a list of blocks."""
    if isinstance(content, str):
        return content
    parts = []
    if isinstance(content, list):
        for b in content:
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            if t == "text":
                parts.append(b.get("text", ""))
            elif t == "image":
                src = b.get("source", {})
                if src.get("type") == "base64":
                    parts.append({"type": "image_url",
                                  "image_url": {"url": "data:%s;base64,%s" % (src.get("media_type", "image/png"), src.get("data", ""))}})
    return "\n".join(p for p in parts if isinstance(p, str)) if all(isinstance(p, str) for p in parts) else parts

def to_openai(body):
    msgs = []
    system_text = ""
    for m in body.get("messages", []):
        role = m.get("role")
        c = m.get("content")
        if role == "system":
            if isinstance(c, str):
                system_text += c + "\n"
            elif isinstance(c, list):
                system_text += "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text") + "\n"
            continue
        txt = normalize_content(c)
        msgs.append({"role": role, "content": txt})
    out = {
        "model": pick_model(body.get("model")),
        "messages": msgs,
        "max_tokens": body.get("max_tokens", 8192),
        "stream": bool(body.get("stream", False)),
    }
    if system_text.strip():
        out["messages"].insert(0, {"role": "system", "content": system_text.strip()})
    tools = body.get("tools")
    if tools:
        oa_tools = []
        for t in tools:
            if t.get("type") == "tool" or "input_schema" in t:
                oa_tools.append({"type": "function", "function": {
                    "name": t.get("name"),
                    "description": t.get("description", ""),
                    "parameters": t.get("input_schema", {}),
                }})
        if oa_tools:
            out["tools"] = oa_tools
    return out

def call_openai(payload, stream=False):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        OPENAI_BASE + "/chat/completions",
        data=data,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + OPENAI_KEY},
        method="POST",
    )
    return urllib.request.urlopen(req, timeout=600)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("[bridge] " + (fmt % args) + "\n")

    def _send_json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _path(self):
        from urllib.parse import urlparse
        return urlparse(self.path).path

    def do_GET(self):
        p = self._path()
        if p.rstrip("/").endswith("/v1/models") or p.rstrip("/").endswith("/models"):
            # Claude Code 2.1.x 会用它认可的模型 id 做白名单校验，
            # 这里返回当前代的全部合法 id，实际后端由 pick_model() 映射。
            ids = [
                "claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8",
                "claude-opus-5", "claude-opus-5-5",
                "claude-sonnet-4-6", "claude-sonnet-5", "claude-sonnet-5-5",
                "claude-haiku-4-5", "claude-haiku-5-5",
                "claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022",
            ]
            self._send_json({"data": [
                {"id": i, "object": "model", "created": 0, "owned_by": "bridge"} for i in ids
            ]})
        else:
            self._send_json({"error": {"type": "not_found", "message": self.path}}, 404)

    def do_POST(self):
        if not self._path().rstrip("/").endswith("/v1/messages"):
            self._send_json({"error": {"type": "not_found", "message": self.path}}, 404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw)
        except Exception as e:
            self._send_json({"error": {"type": "invalid_request_error", "message": str(e)}}, 400)
            return
        stream = bool(body.get("stream", False))
        payload = to_openai(body)
        try:
            resp = call_openai(payload, stream)
            if stream:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                # Bridge OpenAI SSE -> Anthropic SSE (minimal text_delta passthrough)
                final_text = ""
                for line in resp:
                    line = line.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    chunk = line[5:].strip()
                    if chunk == "[DONE]":
                        break
                    try:
                        j = json.loads(chunk)
                        delta = j.get("choices", [{}])[0].get("delta", {})
                        piece = delta.get("content")
                        if piece:
                            final_text += piece
                            ev = {"type": "content_block_delta", "index": 0,
                                  "delta": {"type": "text_delta", "text": piece}}
                            self.wfile.write(("event: content_block_delta\ndata: " + json.dumps(ev, ensure_ascii=False) + "\n\n").encode())
                    except Exception:
                        pass
                stop = {"type": "message_stop"}
                self.wfile.write(("event: message_stop\ndata: " + json.dumps(stop) + "\n\n").encode())
                self.wfile.flush()
            else:
                j = json.loads(resp.read().decode("utf-8", "replace"))
                choice = (j.get("choices") or [{}])[0]
                msg = choice.get("message", {})
                content = msg.get("content") or ""
                if isinstance(content, list):
                    content = "".join(x.get("text", "") for x in content if isinstance(x, dict))
                result = {
                    "id": "msg_" + uuid.uuid4().hex[:24],
                    "type": "message",
                    "role": "assistant",
                    "model": body.get("model", "claude-3-5-sonnet-20241022"),
                    "content": [{"type": "text", "text": content}],
                    "stop_reason": "end_turn" if choice.get("finish_reason") in (None, "stop") else "max_tokens",
                    "stop_sequence": None,
                    "usage": {
                        "input_tokens": (j.get("usage") or {}).get("prompt_tokens", 0),
                        "output_tokens": (j.get("usage") or {}).get("completion_tokens", 0),
                    },
                }
                self._send_json(result)
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", "replace")
            self._send_json({"error": {"type": "api_error", "message": "Upstream %s: %s" % (e.code, err[:500])}}, 502)
        except Exception as e:
            self._send_json({"error": {"type": "api_error", "message": str(e)}}, 500)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8082)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    print("Bridge -> %s (key set: %s)" % (OPENAI_BASE, bool(OPENAI_KEY)), flush=True)
    print("Models: BIG=%s SMALL=%s" % (MODEL_BIG, MODEL_SMALL), flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
