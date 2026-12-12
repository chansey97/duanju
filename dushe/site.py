"""在独立的浏览器会话中访问站点，复用会话但不读取用户浏览器资料。"""

from contextlib import contextmanager
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error, TimeoutError, sync_playwright

from .models import Drama, DusheError, Episode, SearchResult
from .pages import parse_detail, parse_results, parse_stream, search_path

DEFAULT_SITE = "https://www.duse1.com:51111"


class _ServerError(DusheError):
    """站点返回暂时性服务器错误。"""


@contextmanager
def open_site(base: str, browser: str, timeout: int, retries: int, proxy: str | None):
    parts = urlsplit(base)
    if (parts.scheme not in ("https", "http") or not parts.hostname or parts.username
            or parts.query or parts.fragment or parts.path.strip("/")):
        raise DusheError("--base-url 应为站点首页地址，例如 " + DEFAULT_SITE)
    channels = ["chrome", "msedge", "chromium"] if browser == "auto" else [browser]
    try:
        with sync_playwright() as pw:
            for channel in channels:
                try:
                    options = {"proxy": {"server": proxy}} if proxy else {}
                    engine = pw.chromium.launch(
                        channel=None if channel == "chromium" else channel, **options
                    )
                    break
                except Error:
                    continue
            else:
                raise DusheError(
                    "浏览器启动失败。请安装 Chrome、Edge，或运行 python -m playwright install chromium。"
                )
            try:
                context = engine.new_context(locale="zh-CN")
                yield Site(context, base.rstrip("/"), timeout, retries)
            finally:
                engine.close()
    except Error as exc:
        raise DusheError(f"浏览器运行异常，{str(exc).splitlines()[0]}") from exc


class Site:
    def __init__(self, context, base: str, timeout: int, retries: int):
        self.context = context
        self.base = base
        self.timeout = timeout * 1000
        self.retries = retries

    def _read(self, path: str) -> str:
        url = self.base + path
        page = self.context.new_page()
        page.set_default_timeout(self.timeout)
        try:
            # 首次访问可能先得到浏览器验证页，等待浏览器完成后返回同一路径的文档。
            with page.expect_response(
                lambda r: r.request.is_navigation_request()
                and r.request.frame == page.main_frame
                and r.url.split("?")[0] == url.split("?")[0]
                and r.status != 850 and not 300 <= r.status < 400
            ) as ready:
                page.goto(url, wait_until="commit")
            response = ready.value
            if not response.ok:
                error = _ServerError if 500 <= response.status < 600 else DusheError
                raise error(f"请求 {urlsplit(path).path} 失败，HTTP {response.status}")
            return response.text()
        finally:
            page.close()

    def read(self, path: str, *, retry: bool = True) -> str:
        retries = self.retries if retry else 0
        for attempt in range(retries + 1):
            try:
                return self._read(path)
            except _ServerError:
                if attempt == retries:
                    raise
            except TimeoutError:
                reason = "访问或等待浏览器验证超时"
            except Error as exc:
                reason = str(exc).splitlines()[0].split(" at http")[0]
            if attempt < retries:
                time.sleep(min(2 ** attempt, 5))
        raise DusheError(f"{self.base}{urlsplit(path).path} {reason}，请检查站点地址、网络或代理。")

    def search(self, keyword: str, page: int) -> tuple[list[SearchResult], bool]:
        form = self.read("/")
        return parse_results(self.read(search_path(form, keyword, page)))

    def detail(self, drama_id: str) -> Drama:
        return parse_detail(self.read(f"/detail/{drama_id}.html"), drama_id)

    def stream(self, episode: Episode, *, retry: bool = False) -> str:
        # 下载器已对“读取播放页 + 下载”整体重试，避免叠加两层重试。
        return parse_stream(self.read(episode.path, retry=retry), self.base + episode.path)
