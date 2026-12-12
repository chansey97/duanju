"""可可短剧命令入口。"""

from duanju.cli import main as run_cli
from duanju.config import SiteConfig

CONFIG = SiteConfig("keke", "可可", "https://www.keke3.app")


def main(argv=None) -> int:
    return run_cli(CONFIG, argv)


if __name__ == "__main__":
    raise SystemExit(main())
