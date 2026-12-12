"""逐集读取短时有效的播放地址，并用 FFmpeg 无损封装到 MP4。"""

from collections import deque
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import getproxies, proxy_bypass

from .models import Drama, DuanjuError, Episode, Line, NoStream


def safe_name(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    if re.match(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", value, re.I):
        value = "_" + value
    return value[:72].rstrip(". ") or "_"


def directory(root: Path, drama: Drama, line: Line) -> Path:
    return root / f"{safe_name(drama.title)} [{drama.id}]" / f"{safe_name(line.name)} [{line.id}]"


def filename(episode: Episode) -> str:
    return f"{episode.number:03d} {safe_name(episode.label)}.mp4"


def _http_proxy(url: str, proxy: str | None) -> str | None:
    if proxy:
        return proxy
    parts = urlsplit(url)
    if proxy_bypass(parts.hostname):
        return None
    configured = getproxies().get(parts.scheme, "")
    return configured if configured.startswith("http://") else None


def _verify(path: Path, expected: float = 0) -> None:
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
             "-select_streams", "v:0", "-show_entries", "stream=codec_type:format=duration",
             "-of", "json", str(path.absolute())],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30, check=True,
        )
        info = json.loads(probe.stdout)
        duration = float(info["format"]["duration"])
        if not info["streams"] or not duration > 0:
            raise ValueError
    except (subprocess.SubprocessError, KeyError, ValueError, TypeError) as exc:
        raise DuanjuError(f"{path.name} 未通过视频流和时长校验") from exc
    if expected and duration + max(0.8, expected * 0.002) < expected:
        raise DuanjuError(f"视频不完整，实际 {duration:.1f} 秒，预期 {expected:.1f} 秒")


def _remux(url: str, target: Path, timeout: int, proxy: str | None) -> None:
    args = [
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-y", "-xerror",
        "-protocol_whitelist", "http,https,tcp,tls,crypto,httpproxy",
        "-rw_timeout", str(timeout * 1_000_000),
    ]
    server = _http_proxy(url, proxy)
    if server:
        args.extend(["-http_proxy", server])
    if urlsplit(url).path.lower().endswith(".m3u8"):
        args.extend(["-seg_max_retry", "2"])
    args.extend([
        "-i", url, "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy",
        "-movflags", "+faststart", "-progress", "pipe:1", "-f", "mp4", str(target),
    ])
    tail = deque(maxlen=4)
    expected = 0.0
    skipped = False
    last_update = time.monotonic()
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8", errors="replace") as proc:
        try:
            for message in proc.stdout:
                match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", message)
                if match and not expected:
                    expected = int(match[1]) * 3600 + int(match[2]) * 60 + float(match[3])
                if "skipping" in message.lower() and "segment" in message.lower():
                    skipped = True
                if message.startswith("out_time=") and time.monotonic() - last_update >= 8:
                    print(f"  已写入 {message[9:17]}，{target.stat().st_size / 2**20:.1f} MiB",
                          file=sys.stderr, flush=True)
                    last_update = time.monotonic()
                if re.search(r"error|failed|invalid|timed out|not found|unrecognized", message, re.I):
                    tail.append(re.sub(r"https?://\S+", "<URL>", message.strip())[:260])
            status = proc.wait()
        except BaseException:
            proc.kill()
            raise
    if status:
        reason = " / ".join(tail) or f"退出码 {status}"
        raise DuanjuError(f"FFmpeg 下载失败，{reason}")
    if skipped:
        raise DuanjuError("FFmpeg 跳过了丢失的视频分片")
    _verify(target, expected)


@dataclass
class Downloader:
    timeout: int
    retries: int
    proxy: str | None
    overwrite: bool

    def _save(self, url: str, output: Path):
        # 临时文件与成品在同一磁盘，成功后才替换目标文件。
        fd, name = tempfile.mkstemp(dir=output.parent, suffix=".part")
        os.close(fd)
        temporary = Path(name)
        try:
            _remux(url, temporary, self.timeout, self.proxy)
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)

    def run(self, site, folder: Path, episodes: list[Episode]) -> int:
        for command in ("ffmpeg", "ffprobe"):
            if not shutil.which(command):
                raise DuanjuError(f"找不到 {command}，请安装 FFmpeg 并将 bin 目录加入 PATH。")
        folder.mkdir(parents=True, exist_ok=True)
        failures = []
        skipped = 0
        for index, episode in enumerate(episodes, 1):
            output = folder / filename(episode)
            print(f"[{index}/{len(episodes)}] {output.name}", flush=True)
            if output.exists() and not self.overwrite:
                try:
                    _verify(output)
                except DuanjuError as exc:
                    print(f"  {exc}，请用 --overwrite 重新下载。", file=sys.stderr)
                    failures.append(episode.number)
                else:
                    print("  已存在，跳过")
                    skipped += 1
                continue
            for attempt in range(self.retries + 1):
                try:
                    # 重试时重新读取该集，避免复用已过期的媒体链接。
                    self._save(site.stream(episode), output)
                except DuanjuError as exc:
                    if attempt == self.retries or isinstance(exc, NoStream):
                        print(f"  失败，{exc}", file=sys.stderr, flush=True)
                        failures.append(episode.number)
                        break
                    else:
                        print(f"  {exc}，准备重试 ({attempt + 1}/{self.retries})",
                              file=sys.stderr, flush=True)
                        time.sleep(min(2 ** attempt, 5))
                else:
                    print(f"  完成 {output.stat().st_size / 2**20:.1f} MiB", flush=True)
                    break
        done = len(episodes) - skipped - len(failures)
        print(f"下载 {done}，跳过 {skipped}，失败 {len(failures)}")
        if failures:
            print("失败集可单独重试，追加 --episodes " + ",".join(map(str, failures)),
                  file=sys.stderr)
            return 1
        return 0
