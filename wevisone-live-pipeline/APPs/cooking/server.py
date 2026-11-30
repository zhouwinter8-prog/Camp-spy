"""Loopback cooking API. Native presentation and ASR are independently observable."""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import logging
import os
import re
import threading
import time
import uuid
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .engine import ConflictError, KitchenStore
from .agent import CookingAgent, InvalidPlan
from .profile import ProfileStore
from .speech import SpeechRecognizer
from .zion_bridge import ZionInterpreter

MAX_BODY = 1_400_000
LOG = logging.getLogger("cooking")


class KitchenHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, store, recognizer, runtime_dir, *, profile=None, interpreter=None):
        self.store = store
        self.recognizer = recognizer
        self.runtime_dir = Path(runtime_dir)
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        self.guard = threading.RLock()
        self.active_audio = set()
        self.overlay = None
        self.receipts = OrderedDict()
        self.native_ready_at = None
        self.profile = profile
        self.agent = CookingAgent(store, profile, interpreter, lock=self.guard, overlay=self.set_overlay) if profile else None
        super().__init__(address, KitchenHandler)

    def state(self):
        with self.guard:
            state = self.store.snapshot()
            configured = bool(self.agent and self.agent.interpreter)
            trace = self.agent.trace if self.agent else None
            state["capabilities"] = {"asr": self.recognizer.status(), "memory": "local-sqlite",
                "understanding": "zion-proposals-and-local-rules" if configured else "bounded-rules",
                "agent_configured": configured, "zion_connected": bool(trace and trace.get('provider') == 'zion')}
            if self.profile:
                state['profile'] = self.profile.snapshot()
            if trace and trace['revision'] == state['revision']:
                state['agent_trace'] = trace.copy()
            state["server_time"] = time.time()
            if self.overlay and self.overlay["revision"] == state["revision"]:
                state.update(status=self.overlay["status"], message=self.overlay["message"])
            return state

    def accept_command(self, text, source, revision, request_id, started, proposal_id=None):
        # The model runs outside the shared lock so state polling and newer input stay responsive.
        if self.agent:
            result = self.agent.process(text, source, revision, request_id, proposal_id)
        else:
            result = self.store.command(text, source=source, base_revision=revision, request_id=request_id)
        return self.finish_command(result, request_id, started)

    def finish_command(self, result, request_id, started):
        with self.guard:
            if request_id not in self.receipts:
                self.receipts[request_id] = {"revision": result["revision"], "started": started,
                    "applied_ms": round((time.perf_counter() - started) * 1000, 2), "recorded": False}
                while len(self.receipts) > 512:
                    self.receipts.popitem(last=False)
            if self.overlay and self.overlay['revision'] < result['revision']:
                self.overlay = None
            return self.state()

    def set_overlay(self, revision, status, message):
        with self.guard:
            if self.store.snapshot()["revision"] == revision:
                self.overlay = {"revision": revision, "status": status, "message": message}


class KitchenHandler(BaseHTTPRequestHandler):
    server: KitchenHTTPServer

    def log_message(self, fmt, *args):
        # Never log submitted speech, audio, headers or user text.
        if args and str(args[0]).startswith(("GET /state", "GET /health")):
            return
        LOG.info(fmt, *args)

    def respond(self, code, value, mime="application/json; charset=utf-8"):
        data = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/":
            self.respond(200, Path(__file__).with_name("console.html").read_bytes(), "text/html; charset=utf-8")
        elif match := re.fullmatch(r'/assets/(kitchen|tutorial|dock|navigation)/(manifest\.json|[A-Za-z0-9_-]+\.png)', path):
            root = (Path(__file__).parent / 'glasses/src/assets').resolve()
            asset = (root / match[1] / match[2]).resolve()
            if not asset.is_relative_to(root) or not asset.is_file():
                self.respond(404, {'error': '没有这个素材'})
                return
            self.respond(200, asset.read_bytes(), 'image/png' if asset.suffix == '.png' else 'application/json; charset=utf-8')
        elif path == "/state":
            self.respond(200, self.server.state())
        elif path == "/health":
            with self.server.guard:
                displayed_count = sum(x["recorded"] for x in self.server.receipts.values())
            self.respond(200, {"service": "cooking-copilot", "asr": self.server.recognizer.status(),
                               "runtime": "local", "native_display_receipts": displayed_count,
                               "native_ready_at": self.server.native_ready_at})
        else:
            self.respond(404, {"error": "没有这个接口"})

    def read_body(self):
        origin = self.headers.get("Origin")
        if origin:
            parsed = urlsplit(origin)
            if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.port != self.server.server_port:
                raise PermissionError("只接受本地控制台的请求")
        if self.headers.get_content_type() != "application/json":
            raise ValueError("需要 JSON 请求")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("请求长度无效") from None
        if length < 1 or length > MAX_BODY:
            raise ValueError("请求为空或超过长度限制")
        self.connection.settimeout(10)
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError("请求没有接收完整")
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError("请求必须是对象")
        return body

    @staticmethod
    def request_fields(body):
        revision = body.get("base_revision")
        if revision is not None and (type(revision) is not int or revision < 0):
            raise ValueError("任务版本无效")
        request_id = body.get("request_id") or uuid.uuid4().hex
        if not isinstance(request_id, str) or len(request_id) > 128:
            raise ValueError("请求编号无效")
        return revision, request_id

    def do_POST(self):
        started = time.perf_counter()
        try:
            body = self.read_body()
            path = urlsplit(self.path).path
            if path == "/command":
                revision, request_id = self.request_fields(body)
                text = body.get("text")
                if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > 4096:
                    raise ValueError("请输入 1–4096 字节的指令")
                source = body.get("source", "text")
                if source not in {"text", "voice"}:
                    raise ValueError("输入来源无效")
                result = self.server.accept_command(text.strip(), source, revision, request_id, started, body.get('proposal_id'))
                self.respond(200, result)
            elif path == '/proposal':
                revision, request_id = self.request_fields(body)
                if not self.server.agent:
                    raise ValueError('自然语言方案尚未配置')
                if not isinstance(body.get('proposal_id'), str) or revision is None:
                    raise ValueError('请提供方案编号和版本')
                source = body.get('source', 'text')
                if source not in ('text', 'voice'):
                    raise ValueError('输入来源无效')
                result = self.server.agent.decide(body['proposal_id'], body.get('decision'), revision, request_id, source)
                self.respond(200, self.server.finish_command(result, request_id, started))
            elif path == "/audio":
                self.audio(body, started)
            elif path == "/displayed":
                self.displayed(body)
            elif path == "/ready":
                if body.get("app_id") != "iris.personal.cookingcopilot" or type(body.get("revision")) is not int:
                    raise ValueError("原生应用就绪信息无效")
                with self.server.guard:
                    self.server.native_ready_at = time.time()
                self.respond(200, {"accepted": True})
            else:
                self.respond(404, {"error": "没有这个接口"})
        except PermissionError as error:
            self.respond(403, {"error": str(error)})
        except ConflictError as error:
            self.respond(409, {"error": str(error), "state": self.server.state()})
        except InvalidPlan as error:
            revision = body.get('base_revision')
            if revision is None: revision = self.server.store.snapshot()['revision']
            self.server.set_overlay(revision, 'confirm', str(error))
            self.respond(422, {'error': str(error), 'state':self.server.state()})
        except (ValueError, TypeError, binascii.Error) as error:
            self.respond(400, {"error": str(error)})
        except (TimeoutError, ConnectionError):
            self.respond(408, {"error": "请求传输超时，请重试"})
        except RuntimeError:
            revision = body.get('base_revision')
            if revision is None: revision = self.server.store.snapshot()['revision']
            message = '自然语言理解暂时不可用，输入已保留，请稍后重试。'
            self.server.set_overlay(revision, 'error', message)
            self.respond(503, {'error':message, 'state':self.server.state()})
        except Exception:
            LOG.exception("API request failed")
            self.respond(500, {"error": "服务处理失败，当前任务数据保留，请重试"})

    def audio(self, body, started):
        revision, request_id = self.request_fields(body)
        encoded = body.get("pcm_base64")
        if not isinstance(encoded, str) or body.get("sample_rate", 16000) != 16000:
            raise ValueError("语音需要 16 kHz 单声道 PCM")
        pcm = base64.b64decode(encoded, validate=True)
        if not 6400 <= len(pcm) <= 960000 or len(pcm) % 2:
            raise ValueError("语音应为 0.2–30 秒的 16-bit PCM")
        with self.server.guard:
            current = self.server.store.snapshot()["revision"]
            revision = current if revision is None else revision
            if revision != current:
                raise ConflictError("任务版本已变化，请重新说一次")
            if self.server.active_audio:
                self.respond(409, {"error": "上一段语音仍在识别，请稍候"})
                return
            if not self.server.recognizer.status().get("available"):
                self.server.set_overlay(revision, "error", "语音识别 ASR 未就绪，可以先使用文字")
                self.respond(503, {"error": "语音识别 ASR 未配置或模型不可用", "state": self.server.state()})
                return
            self.server.active_audio.add(request_id)
            self.server.set_overlay(revision, "processing", "正在听懂你的安排…")
        transcript = None
        try:
            transcript = self.server.recognizer.transcribe(pcm, sample_rate=16000)
            if not isinstance(transcript, str) or not transcript.strip():
                raise ValueError("没有听清楚，请重新说一次")
            transcript = transcript.strip()
            result = self.server.accept_command(transcript, "voice", revision, request_id, started, body.get('proposal_id'))
            result["transcript"] = transcript
            self.respond(200, result)
        except ConflictError as error:
            self.respond(409, {'error':str(error), 'transcript':transcript, 'state':self.server.state()})
        except ValueError as error:
            self.server.set_overlay(revision, "confirm", str(error))
            self.respond(422 if isinstance(error, InvalidPlan) else 400,
                         {'error':str(error), 'transcript':transcript, 'state':self.server.state()})
        except RuntimeError:
            message = ('语音已识别，理解服务暂时不可用；请编辑保留的文字后重试。' if transcript
                       else '语音识别暂时失败，请重试或使用文字。')
            self.server.set_overlay(revision, "error", message)
            self.respond(503, {"error":message, 'transcript':transcript, 'state':self.server.state()})
        except Exception:
            LOG.exception('Audio request processing failed')
            message = '语音处理失败；已识别的文字会保留，请稍后重试。'
            self.server.set_overlay(revision, 'error', message)
            self.respond(500, {'error':message, 'transcript':transcript, 'state':self.server.state()})
        finally:
            with self.server.guard:
                self.server.active_audio.discard(request_id)

    def displayed(self, body):
        with self.server.guard:
            state = self.server.store.snapshot()
            command = state.get("last_command") or {}
            request_id = body.get("request_id")
            if body.get("revision") != state["revision"] or request_id != command.get("request_id"):
                self.respond(409, {"error": "显示回执不属于当前任务版本"})
                return
            receipt = self.server.receipts.get(request_id)
            if not receipt or receipt["revision"] != state["revision"]:
                self.respond(409, {"error": "没有本次服务启动后的输入时间，不能测量延迟"})
                return
            latency = round((time.perf_counter() - receipt["started"]) * 1000, 2)
            if not receipt["recorded"]:
                entry = {"request_id": request_id, "revision": state["revision"],
                    "received_at": time.time(), "client_presented_at": body.get("presented_at"),
                    "latency_ms": latency, "applied_ms": receipt["applied_ms"],
                    "proof": "native-client-reported-Presented-fence"}
                with (self.server.runtime_dir / "presentations.jsonl").open("a", encoding="utf-8") as output:
                    output.write(json.dumps(entry, ensure_ascii=False) + "\n")
                receipt.update(recorded=True, latency_ms=latency)
            self.respond(200, {"accepted": True, "latency_ms": receipt["latency_ms"]})


def main():
    parser = argparse.ArgumentParser(description="Cooking Copilot local bridge")
    parser.add_argument("--port", type=int, default=18776)
    parser.add_argument("--runtime-dir", type=Path, default=Path(__file__).parent / ".runtime")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    args.runtime_dir.mkdir(parents=True, exist_ok=True)
    store = KitchenStore(args.runtime_dir / "meal.sqlite")
    profile = ProfileStore(args.runtime_dir / 'meal.sqlite')
    interpreter = ZionInterpreter() if os.environ.get('COOKING_AGENT_MODE', 'zion') == 'zion' else None
    server = KitchenHTTPServer(("127.0.0.1", args.port), store, SpeechRecognizer(), args.runtime_dir,
                               profile=profile, interpreter=interpreter)
    LOG.info("Cooking controller ready: http://127.0.0.1:%s/", server.server_port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        profile.close()
        store.close()


if __name__ == "__main__":
    main()
