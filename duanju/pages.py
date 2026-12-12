"""解析站点返回的原始 HTML，不执行播放器脚本。"""

import json
import re
from urllib.parse import urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup

from .models import Drama, DuanjuError, Episode, Line, NoStream, SearchResult


def search_path(source: str, keyword: str, page: int) -> str:
    doc = BeautifulSoup(source, "html.parser")
    form = doc.select_one('form[action="/search"]')
    if not form or not form.select_one('input[name="k"]'):
        raise DuanjuError("未找到搜索表单，请确认站点地址和页面是否正常。")
    params = {field["name"]: field.get("value", "")
              for field in form.select('input[type="hidden"][name]')}
    params["k"] = keyword
    if page > 1:
        params["page"] = str(page)
    return "/search?" + urlencode(params)


def parse_results(source: str) -> tuple[list[SearchResult], bool]:
    doc = BeautifulSoup(source, "html.parser")
    items = doc.select("a.search-result-item")
    if not items and not doc.select_one(".search-result-info, .search-result-list"):
        raise DuanjuError("无法识别搜索结果页，请检查站点是否限制访问或已改版。")
    results = {}
    for item in items:
        match = re.fullmatch(r"/detail/([0-9]+)\.html", urlsplit(item.get("href", "")).path)
        title = item.select_one(".title")
        category = item.select_one(".search-result-item-header")
        year = item.select_one(".tags span")
        if not match or not title or not category:
            raise DuanjuError("搜索结果缺少 ID、片名或类型，无法准确筛选短剧。")
        result = SearchResult(match[1], title.get_text(strip=True),
                              year.get_text(strip=True) if year else "",
                              category.get_text(strip=True))
        if "短剧" in result.category:
            results[result.id] = result
    return list(results.values()), bool(doc.select_one("a.page-item-next[href]"))


def parse_detail(source: str, drama_id: str) -> Drama:
    doc = BeautifulSoup(source, "html.parser")
    # 页面中部分 strong 元素隐藏了与片名无关的文字，优先取海报的 alt。
    poster = doc.select_one(".detail-pic img[alt]")
    title = poster["alt"].strip() if poster else ""
    if not title and doc.title:
        title = doc.title.get_text(strip=True).split("-高清免费")[0]
    box = doc.select_one(".detail-play-box")
    if not title or not box:
        raise DuanjuError(f"无法识别短剧 {drama_id} 的详情页，请核对 ID。")
    labels = box.select(".source-list-box-main .source-item")
    groups = box.select(".episode-list-box-main .episode-list")
    if not labels and not groups:
        raise DuanjuError(f"《{title}》当前没有网页播放线路。")
    if len(labels) != len(groups):
        raise DuanjuError("线路与分集列表数量不匹配，无法确认剧集归属。")

    lines = []
    for label, group in zip(labels, groups):
        name = label.select_one(".source-item-label")
        quality = label.select_one(".source-item-sublabel")
        count = label.select_one(".source-item-num")
        line_id = None
        episodes = {}
        paths = set()
        links = group.select(".episode-item, .episode-item-custom")
        for position, link in enumerate(links, 1):
            path = urlsplit(link.get("href", "")).path
            match = re.fullmatch(r"/play/([0-9]+)-([0-9]+)-([0-9]+)\.html", path)
            if not match:
                continue
            if match[1] != drama_id or line_id not in (None, match[2]):
                raise DuanjuError("播放链接中的短剧 ID 或线路 ID 与列表不一致。")
            line_id = match[2]
            raw = link.get("data-index", "")
            number = int(raw) if re.fullmatch("[1-9][0-9]{0,5}", raw) else position
            if number in episodes or path in paths:
                raise DuanjuError(f"线路 {line_id} 含有重复的序号或播放链接。")
            paths.add(path)
            episodes[number] = Episode(number, link.get_text(strip=True) or f"第{number}集", path)
        if not episodes:
            continue
        advertised = re.search(r"\d+", count.get_text()) if count else None
        total = max(int(advertised[0]) if advertised else 0, len(links), max(episodes))
        lines.append(Line(line_id, name.get_text(strip=True) if name else line_id,
                          quality.get_text(strip=True) if quality else "",
                          tuple(episodes[n] for n in sorted(episodes)), total))
    if not lines:
        raise DuanjuError(f"《{title}》没有可识别的网页分集链接。")
    return Drama(drama_id, title, tuple(lines))


_PLAYER = re.compile(
    r"""\bplaySource\s*=\s*\{[^{}]*?["']?src["']?\s*:\s*("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')"""
)


def parse_stream(source: str, page_url: str) -> str:
    # 只接受当前播放器的 src，避免取到注释里的演示 MP4 或其他推荐片。
    match = _PLAYER.search(source)
    if not match:
        raise NoStream("没有找到网页播放器的播放地址，请检查该集是否可播放。")
    raw = match[1]
    try:
        src = json.loads(raw if raw.startswith('"') else '"' + raw[1:-1] + '"')
    except ValueError as exc:
        raise NoStream("播放地址格式无法识别。") from exc
    if not isinstance(src, str) or not src.strip():
        raise NoStream("本站未提供此集的网页播放地址，请换一条可播放的线路。")
    url = urljoin(page_url, src.strip().replace("&amp;", "&"))
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username is not None or any(ord(c) < 32 for c in url)):
        raise NoStream("播放器返回了无效的 HTTP(S) 地址。")
    return url
