"""轻量 MJPEG 推流：跟随程序里也能同时出画面。"""
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = ("<!doctype html><html><head><meta charset=utf-8><title>PiperX 跟随</title>"
        "<style>body{margin:0;background:#111;color:#eee;font-family:sans-serif;text-align:center}"
        "img{max-width:100%;height:auto}h3{font-weight:400;margin:6px}#s{font-size:13px;color:#9cf;margin:4px}"
        "</style></head><body><h3>PiperX 镜像跟随</h3><div id=s>...</div><img src=/stream>"
        "<script>setInterval(async()=>{try{const r=await fetch('/stats');const j=await r.json();"
        "document.getElementById('s').textContent=j.msg}catch(e){}},700)</script></body></html>").encode()


class MJPEGServer:
    def __init__(self, port=8080, quality=70):
        self.port = port
        self.jpeg = b""
        self.msg = ""
        self.lock = threading.Lock()
        self.running = True
        self.srv = None

    def start(self):
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path in ("/", "/index.html"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(PAGE)))
                    self.end_headers()
                    self.wfile.write(PAGE)
                elif self.path == "/stream":
                    self.send_response(200)
                    self.send_header("Cache-Control", "no-cache, private")
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.end_headers()
                    try:
                        while outer.running:
                            with outer.lock:
                                d = outer.jpeg
                            if not d:
                                time.sleep(0.02)
                                continue
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n")
                            self.wfile.write(f"Content-Length: {len(d)}\r\n\r\n".encode())
                            self.wfile.write(d)
                            self.wfile.write(b"\r\n")
                            time.sleep(1 / 12)
                    except Exception:
                        pass
                elif self.path == "/snap":
                    with outer.lock:
                        d = outer.jpeg
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(d)))
                    self.end_headers()
                    self.wfile.write(d)
                elif self.path == "/stats":
                    import json
                    with outer.lock:
                        body = json.dumps({"msg": outer.msg}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_error(404)

        self.srv = ThreadingHTTPServer(("0.0.0.0", self.port), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        print(f"[stream] http://0.0.0.0:{self.port}/", flush=True)
        return self

    def push(self, jpeg_bytes, msg=""):
        with self.lock:
            self.jpeg = jpeg_bytes
            self.msg = msg

    def stop(self):
        self.running = False
        if self.srv:
            try:
                self.srv.shutdown()
            except Exception:
                pass
