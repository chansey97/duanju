import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from . import __version__
from .download import Downloader, directory, filename
from .models import DusheError, NoStream


def _positive(value: str) -> int:
    if not value.isdecimal() or int(value) < 1:
        raise argparse.ArgumentTypeError("请填写正整数")
    return int(value)


def _drama_id(value: str) -> str:
    if not re.fullmatch("[1-9][0-9]{0,15}", value):
        raise argparse.ArgumentTypeError("短剧 ID 应为正整数")
    return value


def _nonempty(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("请提供非空的参数")
    return value.strip()


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="dushe", description="毒蛇短剧下载器 · 搜索、查看线路、逐集保存 MP4",
        epilog="示例：dushe search 重生  /  dushe info 431920  /  dushe download 431920 -l 41",
    )
    cli.add_argument("-V", "--version", action="version", version=f"dushe {__version__}")
    sub = cli.add_subparsers(dest="command", required=True, title="命令")
    shared = argparse.ArgumentParser(add_help=False)
    network = shared.add_argument_group("网络设置")
    network.add_argument("--base-url", default=os.getenv("DUSHE_BASE_URL"),
                         help="站点首页，默认 https://www.duse1.com:51111")
    network.add_argument("--browser", choices=["auto", "chrome", "msedge", "chromium"],
                         default="auto", help="默认按 Chrome、Edge、Chromium 顺序尝试")
    network.add_argument("--proxy", help="指定 HTTP 代理，例如 http://127.0.0.1:8080")
    network.add_argument("--timeout", type=_positive, default=20, help="单次网络超时秒数，默认 20")
    network.add_argument("--retries", type=int, choices=range(6), default=2,
                         help="额外重试次数，默认 2")
    search = sub.add_parser("search", help="按关键词查找短剧 ID", parents=[shared])
    search.add_argument("keyword", type=_nonempty, help="搜索关键词")
    search.add_argument("-p", "--page", type=_positive, default=1, help="页码，默认 1")
    info = sub.add_parser("info", help="查看线路 ID、名称和视频数", parents=[shared])
    info.add_argument("--check", action="store_true", help="检查每条线路首个播放页是否给出地址，不下载视频")
    for command in (search, info):
        command.add_argument("--json", action="store_true", help="输出 JSON")
    download = sub.add_parser("download", help="下载所选线路的全部视频", parents=[shared])
    for command in (info, download):
        command.add_argument("id", type=_drama_id, help="短剧 ID")
    download.add_argument("-l", "--line", type=_nonempty, required=True,
                          help="info 列出的线路 ID 或名称，例如 41 或 超清2")
    download.add_argument("-o", "--output", type=Path, default=Path("downloads"),
                          help="保存根目录，默认 ./downloads")
    download.add_argument("-e", "--episodes", help="仅下载指定序号，例如 1,3-5。默认全部")
    download.add_argument("--overwrite", action="store_true", help="重新下载并替换已有文件")
    download.add_argument("--dry-run", action="store_true", help="只列下载计划，不请求视频")
    return cli


def _show_info(site, drama, args):
    data = asdict(drama)
    if args.check:
        for line, row in zip(drama.lines, data["lines"]):
            try:
                site.stream(line.episodes[0], retry=True)
            except NoStream:
                row["first_source"] = "未提供地址"
            except DusheError:
                row["first_source"] = "检查失败"
            else:
                row["first_source"] = "有地址"
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
        return
    print(f"《{drama.title}》  ID {drama.id}")
    print("线路 ID\t线路名称\t画质\t分集链接数/标注数" + ("\t首个播放页" if args.check else ""))
    for line, row in zip(drama.lines, data["lines"]):
        note = f"（{line.episodes[0].label}）" if len(line.episodes) == 1 else ""
        check = f"\t{row['first_source']}" if args.check else ""
        print(f"{line.id}\t{line.name}\t{line.quality or '-'}\t"
              f"{len(line.episodes)}/{line.total}{note}{check}")
    for row in data["lines"]:
        if row.get("first_source", "有地址") == "有地址" and len(row["episodes"]) == row["total"]:
            print(f"下载示例  dushe download {drama.id} -l {row['id']}")
            break


def _run(args) -> int:
    try:
        from .site import DEFAULT_SITE, open_site
    except ModuleNotFoundError as exc:
        raise DusheError("缺少依赖，请运行 python -m pip install -r requirements.txt") from exc
    if args.proxy:
        parsed = urlsplit(args.proxy)
        if parsed.scheme != "http" or not parsed.hostname or parsed.username is not None:
            raise DusheError("--proxy 仅支持不含账号信息的 HTTP 代理地址。")
    with open_site(args.base_url or DEFAULT_SITE, args.browser, args.timeout, args.retries,
                   args.proxy) as site:
        if args.command == "search":
            rows, more = site.search(args.keyword, args.page)
            if args.json:
                print(json.dumps({"page": args.page, "has_next": more,
                                  "results": [asdict(r) for r in rows]}, ensure_ascii=False))
            else:
                if rows:
                    print("短剧 ID\t年份\t剧名")
                    for row in rows:
                        print(f"{row.id}\t{row.year or '-'}\t{row.title}")
                else:
                    print("本页未找到匹配的短剧。")
                if more:
                    print(f"还有下一页，追加 --page {args.page + 1} 查看。")
            return 0
        drama = site.detail(args.id)
        if args.command == "info":
            _show_info(site, drama, args)
            return 0

        line = drama.line(args.line)
        selected = line.select(args.episodes)
        folder = directory(args.output.expanduser(), drama, line).absolute()
        print(f"《{drama.title}》 {line.name} (ID {line.id})，共 {len(selected)} 个视频")
        print(f"保存目录  {folder}")
        if args.dry_run:
            for episode in selected:
                print(filename(episode))
            return 0
        downloader = Downloader(args.timeout, args.retries, args.proxy, args.overwrite)
        return downloader.run(site, folder, selected)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        return _run(args)
    except (DusheError, OSError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已中断，重新运行可跳过已完成的视频。", file=sys.stderr)
        return 130
