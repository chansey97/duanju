from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import duse
import keke
from duanju import cli
from duanju.config import SiteConfig
from duanju.pages import parse_detail
from tests.test_core import DETAIL


class CommandTests(unittest.TestCase):
    def test_duse_identity(self):
        self.assertEqual(duse.CONFIG.command, "duse")
        self.assertEqual(duse.CONFIG.url_env, "DUSE_BASE_URL")
        self.assertIn("毒舌电影", cli.parser(duse.CONFIG).format_help())

    def test_default_site_and_output(self):
        with patch.dict(os.environ, {"DUSE_BASE_URL": "", "KEKE_BASE_URL": ""}):
            for config, url, folder in [
                (duse.CONFIG, "https://www.duse1.com:51111", "downloads/duse"),
                (keke.CONFIG, "https://www.keke3.app", "downloads/keke"),
            ]:
                with self.subTest(config=config.command):
                    args = cli.parser(config).parse_args(["download", "123", "-l", "41"])
                    self.assertEqual(args.base_url, url)
                    self.assertEqual(args.output, Path(folder))

    def test_unregistered_site_needs_no_core_changes(self):
        config = SiteConfig("sample", "测试", "https://sample.test")
        with patch.dict(os.environ, {"SAMPLE_BASE_URL": "", "DUSE_BASE_URL": "https://other.test"}):
            args = cli.parser(config).parse_args(["download", "123", "-l", "41"])
        self.assertEqual(args.prog, "sample")
        self.assertEqual(args.base_url, config.base_url)
        self.assertEqual(args.output, Path("downloads/sample"))
        self.assertEqual(config.url_env, "SAMPLE_BASE_URL")

    def test_isolated_overrides(self):
        env = {"DUSE_BASE_URL": "https://one.test", "KEKE_BASE_URL": "https://two.test"}
        with patch.dict(os.environ, env):
            for config, expected in [(duse.CONFIG, "https://one.test"), (keke.CONFIG, "https://two.test")]:
                with self.subTest(config=config.command):
                    parser = cli.parser(config)
                    self.assertEqual(parser.parse_args(["info", "123"]).base_url, expected)
                    args = parser.parse_args(["download", "123", "-l", "41", "-o", "custom",
                                              "--base-url", "https://override.test"])
                    self.assertEqual(args.output, Path("custom"))
                    self.assertEqual(args.base_url, "https://override.test")

    def test_info_uses_own_entry_point(self):
        with patch.dict(os.environ, {"DUSE_BASE_URL": "", "KEKE_BASE_URL": ""}), \
                patch("duanju.site.open_site") as open_site:
            site = open_site.return_value.__enter__.return_value
            site.detail.return_value = parse_detail(DETAIL, "123")
            for entry in (duse, keke):
                with self.subTest(command=entry.__name__), redirect_stdout(StringIO()) as output:
                    self.assertEqual(entry.main(["info", "123"]), 0)
                    self.assertEqual(open_site.call_args.args[0], entry.CONFIG.base_url)
                    self.assertIn(f"{entry.__name__} download 123 -l 41", output.getvalue())
