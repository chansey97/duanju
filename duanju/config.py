"""从站点标识派生独立的下载目录和环境变量。"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SiteConfig:
    command: str
    name: str
    base_url: str

    @property
    def output(self) -> Path:
        return Path("downloads") / self.command

    @property
    def url_env(self) -> str:
        return f"{self.command.upper()}_BASE_URL"
