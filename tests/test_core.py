from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from duanju.download import Downloader, filename, safe_name
from duanju.models import DuanjuError, NoStream
from duanju.pages import parse_detail, parse_results, parse_stream, search_path


HOME = """
<form action="/search"><input type="hidden" name="t" value="a+b/==">
<input name="k"></form>
"""
RESULTS = """
<div class="search-result-list">
  <a href="/detail/123.html" class="search-result-item">
    <div class="search-result-item-header"><div>短剧</div></div>
    <div class="title">测试小剧</div><div class="tags"><span>2026</span></div>
  </a>
  <a href="/detail/555.html" class="search-result-item">
    <div class="search-result-item-header"><div>电影</div></div>
    <div class="title">测试电影</div>
  </a>
</div>
<a href="/search?page=2" class="page-item-next">下一页</a>
"""
DETAIL = """
<div class="detail-pic"><img alt="测试小剧"></div>
<div class="detail-play-box">
  <div class="source-list-box-main">
    <a class="source-item"><span class="source-item-label">超清2</span>
      <i class="source-item-num">2</i></a>
    <a class="source-item"><span class="source-item-label">SLL线路</span>
      <span class="source-item-sublabel">高清</span><i class="source-item-num">1</i></a>
  </div>
  <div class="episode-list-box-main">
    <div class="episode-list">
      <a class="episode-item" href="/play/123-41-912.html" data-index="2">第2集</a>
      <a class="episode-item" href="/play/123-41-903.html" data-index="1">第1集</a>
    </div>
    <div class="episode-list">
      <a class="episode-item" href="/play/123-42-904.html" data-index="1">合全集</a>
    </div>
  </div>
</div>
<a href="/detail/999.html">其他推荐</a>
"""


class ParseTests(unittest.TestCase):
    def test_search(self):
        path = urlsplit(search_path(HOME, "中文 & test", 2))
        self.assertEqual(path.path, "/search")
        self.assertEqual(parse_qs(path.query), {"k": ["中文 & test"], "page": ["2"], "t": ["a+b/=="]})
        results, more = parse_results(RESULTS)
        self.assertTrue(more)
        self.assertEqual([(row.id, row.title) for row in results], [("123", "测试小剧")])

    def test_empty_page_and_invalid_page_are_different(self):
        self.assertEqual(parse_results('<div class="search-result-list"></div>'), ([], False))
        with self.assertRaises(DuanjuError):
            parse_results("<title>验证失败</title>")

    def test_lines_and_order(self):
        drama = parse_detail(DETAIL, "123")
        self.assertEqual(drama.title, "测试小剧")
        line = drama.line("超清2")
        self.assertEqual(line, drama.line("41"))
        self.assertEqual([e.number for e in line.select(None)], [1, 2])
        self.assertEqual(line.select("2,1-2,2"), list(line.episodes))
        self.assertEqual(drama.line("sll").select(None)[0].label, "合全集")
        self.assertEqual(drama.line("42").quality, "高清")
        with self.assertRaises(DuanjuError):
            drama.line("99")
        for bad in ("3", "0", "-1", "1-", "2-1", "1,,2"):
            with self.subTest(spec=bad), self.assertRaises(DuanjuError):
                line.select(bad)

    def test_partial_list(self):
        drama = parse_detail(DETAIL.replace("/play/123-41-912.html", "#"), "123")
        line = drama.line("41")
        self.assertEqual(line.select("1")[0].number, 1)
        for spec in (None, "2"):
            with self.assertRaises(DuanjuError):
                line.select(spec)

    def test_mixed_ids_fail(self):
        for wrong in ("111-41-912", "123-40-912", "123-41-903"):
            with self.subTest(wrong=wrong), self.assertRaises(DuanjuError):
                parse_detail(DETAIL.replace("123-41-912", wrong), "123")

    def test_player(self):
        page = "https://example.test/play/123-41-912.html"
        source = r'const playSource = {src: "https:\/\/cdn.test\/x.m3u8?t=1\u0026n=2",};'
        self.assertEqual(parse_stream(source, page), "https://cdn.test/x.m3u8?t=1&n=2")
        self.assertEqual(parse_stream("playSource={src:'/v.mp4'}", page), "https://example.test/v.mp4")
        for src in ("", "file:///c:/sample", "ftp://cdn.test/a.mp4", "javascript:alert(1)"):
            with self.subTest(src=src), self.assertRaises(DuanjuError):
                parse_stream('playSource={src:"' + src + '"}; // demo: "https://demo/x.mp4"', page)

    def test_filename(self):
        self.assertEqual(safe_name('..a:/b*?. '), "a__b__")
        self.assertEqual(safe_name("CON"), "_CON")
        self.assertEqual(safe_name(".."), "_")


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.episodes = parse_detail(DETAIL, "123").line("41").select(None)
        self.site = Mock()
        self.site.stream.side_effect = ["first", "second", "third"]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / filename(self.episodes[0])
        for context in (patch("duanju.download.shutil.which", return_value="tool"),
                        patch("duanju.download.time.sleep"), redirect_stdout(StringIO()),
                        redirect_stderr(StringIO())):
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)

    def test_retry_refreshes_and_commits(self):
        def copy(url, dest, *_):
            dest.write_text(url)
            if url == "first":
                raise DuanjuError("超时")

        with patch("duanju.download._remux", side_effect=copy):
            code = Downloader(10, 1, None, False).run(self.site, self.root, self.episodes)
        self.assertEqual(code, 0)
        self.assertEqual(self.out.read_text(), "second")
        self.assertEqual(self.site.stream.call_count, 3)
        self.assertFalse(list(self.root.glob("*.part")))

    def test_failure_preserves_old_file_and_continues(self):
        self.out.write_text("existing")
        with patch("duanju.download._remux", side_effect=[DuanjuError("测试错误"), None]):
            code = Downloader(10, 0, None, True).run(self.site, self.root, self.episodes)
        self.assertEqual(code, 1)
        self.assertEqual(self.out.read_text(), "existing")
        self.assertTrue((self.root / filename(self.episodes[1])).exists())
        self.assertFalse(list(self.root.glob("*.part")))

    def test_skip(self):
        self.out.write_text("existing")
        with patch("duanju.download._verify"):
            code = Downloader(10, 0, None, False).run(self.site, self.root, self.episodes[:1])
        self.assertEqual(code, 0)
        self.site.stream.assert_not_called()

    def test_empty_source_is_not_retried(self):
        self.site.stream.side_effect = NoStream("线路未提供地址")
        code = Downloader(10, 2, None, False).run(self.site, self.root, self.episodes)
        self.assertEqual(code, 1)
        self.assertEqual(self.site.stream.call_count, 2)
        self.assertEqual(list(self.root.iterdir()), [])
