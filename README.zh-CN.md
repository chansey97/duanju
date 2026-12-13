# 多站点短剧下载器

[English](./README.md) | **简体中文**

## 安装

在 Windows 上安装 Python 3.10+、Chrome 或 Edge，以及 FFmpeg（建议 7.1+）。确保在 PowerShell 中能运行 `python`、`ffmpeg` 和 `ffprobe`。

在项目目录打开 PowerShell，执行一次以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 使用

| 站点 | 源站地址 | 命令 | 默认保存目录 |
| --- | --- | --- | --- |
| 毒舌电影 | <https://www.duse1.com:51111/> | `.\duse.cmd` | `downloads/duse/` |
| 可可 | <https://www.keke3.app/> | `.\keke.cmd` | `downloads/keke/` |

在项目目录运行。以下以可可为例，使用毒舌电影时将 `.\keke.cmd` 换成 `.\duse.cmd`。请将示例中的短剧 ID `431920` 和线路 ID `41` 换成实际查询结果。

```powershell
# 1. 按关键词搜索，获取短剧 ID
.\keke.cmd search "重生"

# 2. 查看线路 ID，检查各线路首集是否有播放地址
.\keke.cmd info 431920 --check

# 3. 选择线路，下载整部短剧
.\keke.cmd download 431920 -l 41
```

用 `-e` 选集，用 `-o` 指定保存目录。以下命令只下载第 1 集和第 3 至 5 集。

```powershell
.\keke.cmd download 431920 -l 41 -e "1,3-5" -o "D:\短剧"
```

下载中断后，重新运行原命令即可跳过已完成的剧集。用 `.\keke.cmd download --help` 查看更多选项。
