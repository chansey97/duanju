"""毒蛇短剧命令入口。"""

from duanju.cli import main as run_cli
from duanju.config import SiteConfig

CONFIG = SiteConfig("dushe", "毒蛇", "https://www.duse1.com:51111")


def main(argv=None) -> int:
    return run_cli(CONFIG, argv)


if __name__ == "__main__":
    raise SystemExit(main())
