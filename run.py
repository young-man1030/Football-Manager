"""내 컴퓨터에서 보기: python run.py
.env에 키가 있으면 실제 데이터를 받고, 없으면 예시 데이터로 연다. 설치할 패키지는 없다."""
import functools
import sys
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
import sample
import update

PORT = 8010


class Quiet(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


if update.read_key():
    print("실제 데이터를 받을게요. 호출 한도 때문에 1~2분 걸려요.")
    update.main()
else:
    print("API 키가 없어서 예시 데이터로 열게요.")
    sample.main()
try:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT / "site")))
except OSError:
    sys.exit(f"{PORT}번 포트를 이미 쓰고 있어요. 먼저 켠 창을 닫고 다시 해보세요.")
print(f"켜졌어요: http://localhost:{PORT}  (끄려면 Ctrl + C)")
threading.Timer(0.5, webbrowser.open, [f"http://localhost:{PORT}"]).start()
try:
    server.serve_forever()
except KeyboardInterrupt:
    print("\n껐어요.")
