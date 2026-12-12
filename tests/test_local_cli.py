"""使用本机临时 HTTP 服务和合成视频验证 CLI，测试不请求真实站点。"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

from tests.test_core import DETAIL, HOME, RESULTS


class LocalSite(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path)
        if path.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path.path == "/":
            page = HOME
        elif path.path == "/search":
            params = parse_qs(path.query)
            if params != {"k": ["测试"], "t": ["a+b/=="]}:
                self.send_error(400)
                return
            page = RESULTS
        elif path.path == "/detail/123.html":
            page = DETAIL
        elif path.path == "/play/123-41-903.html":
            page = '<script>const playSource = {src: "/index.m3u8?x=1"};</script>'
        elif path.path == "/play/123-41-912.html":
            page = '<script>const playSource = {src: "/sample.mp4"};</script>'
        elif path.path == "/play/123-42-904.html":
            page = '<script>const playSource = {src: ""};</script>'
        else:
            return super().do_GET()
        data = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@unittest.skipUnless(os.getenv("DUANJU_E2E") == "1", "设置 DUANJU_E2E=1 运行本机端到端测试")
class LocalCliTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(shutil.which("ffmpeg") and shutil.which("ffprobe"))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        video = self.root / "video"
        video.mkdir()
        ffmpeg = ["ffmpeg", "-v", "error", "-nostdin"]
        subprocess.run(ffmpeg + [
            "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=25",
            "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-g", "25",
            "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart", "sample.mp4",
        ], cwd=video, check=True)
        subprocess.run(ffmpeg + [
            "-i", "sample.mp4", "-c", "copy", "-hls_time", "1", "-hls_list_size", "0",
            "-f", "hls", "index.m3u8",
        ], cwd=video, check=True)
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(LocalSite, directory=str(video)))
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "-m", self.command, *args, "--base-url", self.url, "--retries", "0"],
            cwd=self.root, env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
            capture_output=True, encoding="utf-8", timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_dushe_download_and_skip(self):
        self.command = "dushe"
        self.check_full_download_and_skip()

    def test_keke_download_and_skip(self):
        self.command = "keke"
        self.check_full_download_and_skip()

    def check_full_download_and_skip(self):
        self.assertEqual(json.loads(self.cli("search", "测试", "--json"))["results"][0]["id"], "123")
        info = json.loads(self.cli("info", "123", "--json", "--check"))
        self.assertEqual([line["id"] for line in info["lines"]], ["41", "42"])
        self.assertEqual([line["first_source"] for line in info["lines"]], ["有地址", "未提供地址"])
        output = self.root / "downloads" / self.command
        args = ("download", "123", "--line", "超清2")
        self.assertIn("002 第2集.mp4", self.cli(*args, "--dry-run"))
        self.assertFalse(output.exists())
        self.assertIn("下载 2，跳过 0，失败 0", self.cli(*args))
        files = sorted(output.rglob("*.mp4"))
        self.assertEqual([p.name for p in files], ["001 第1集.mp4", "002 第2集.mp4"])
        for path in files:
            self.assertEqual(path.parent.name, "超清2 [41]")
            subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(path), "-map", "0:v",
                            "-map", "0:a", "-f", "null", "-"], check=True)
        self.assertFalse(list(output.rglob("*.part")))
        self.assertIn("下载 0，跳过 2，失败 0", self.cli(*args))
