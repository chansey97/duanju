from dataclasses import dataclass
import re


class DuanjuError(Exception):
    """可直接展示给命令行用户的错误。"""


class NoStream(DuanjuError):
    """播放页未提供可用的视频地址。"""


@dataclass(frozen=True)
class SearchResult:
    id: str
    title: str
    year: str
    category: str


@dataclass(frozen=True)
class Episode:
    number: int
    label: str
    path: str


@dataclass(frozen=True)
class Line:
    id: str
    name: str
    quality: str
    episodes: tuple[Episode, ...]
    total: int

    def select(self, spec: str | None) -> list[Episode]:
        if spec is None:
            if self.total != len(self.episodes):
                raise DuanjuError(
                    f"{self.name} 标有 {self.total} 个视频，网页只提供 {len(self.episodes)} 个链接。"
                    "请换线路，或用 --episodes 明确指定可用的序号。"
                )
            return list(self.episodes)
        numbers = set()
        for part in spec.split(","):
            match = re.fullmatch(r"(\d{1,6})(?:-(\d{1,6}))?", part.strip())
            if not match:
                raise DuanjuError("选集格式有误，例如 --episodes 1,3-5")
            start = int(match[1])
            end = int(match[2] or start)
            if not 1 <= start <= end <= self.total:
                raise DuanjuError(f"无效序号 {part}，本线路可选范围为 1-{self.total}")
            numbers.update(range(start, end + 1))
        selected = [e for e in self.episodes if e.number in numbers]
        if len(selected) != len(numbers):
            raise DuanjuError("所选序号中有网页未提供播放链接的视频，请查看 info 或换线路。")
        return selected


@dataclass(frozen=True)
class Drama:
    id: str
    title: str
    lines: tuple[Line, ...]

    def line(self, value: str) -> Line:
        key = value.strip().casefold().removesuffix("线路")
        matches = [
            line for line in self.lines
            if line.id == value.strip() or line.name.casefold().removesuffix("线路") == key
        ]
        if len(matches) == 1:
            return matches[0]
        choices = "、".join(f"{line.name} ({line.id})" for line in self.lines)
        raise DuanjuError(f"无法确定线路“{value}”，请指定线路 ID。可选 {choices}")
