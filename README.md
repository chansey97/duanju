# Multi-Site Short Drama Downloader

**English** | [简体中文](./README.zh-CN.md)

## Installation

On Windows, install Python 3.10 or later, Chrome or Edge, and FFmpeg (7.1 or later recommended). Make sure you can run `python`, `ffmpeg`, and `ffprobe` in PowerShell.

Open PowerShell in the project directory and run these commands once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Usage

| Site | Source URL | Command | Default download folder |
| --- | --- | --- | --- |
| Dushe | <https://www.duse1.com:51111/> | `.\dushe.cmd` | `downloads/dushe/` |
| Keke | <https://www.keke3.app/> | `.\keke.cmd` | `downloads/keke/` |

Run the commands from the project directory. The examples use Keke. For Dushe, replace `.\keke.cmd` with `.\dushe.cmd`. Use the drama ID and stream ID from your results in place of `431920` and `41`.

```powershell
# 1. Search by keyword to find the drama ID. “重生” means “rebirth”.
.\keke.cmd search "重生"

# 2. List stream IDs and check whether each stream has a URL for the first episode.
.\keke.cmd info 431920 --check

# 3. Download the full series from the selected stream.
.\keke.cmd download 431920 -l 41
```

Use `-e` to select episodes and `-o` to choose a download folder. This example downloads episode 1 and episodes 3 through 5.

```powershell
.\keke.cmd download 431920 -l 41 -e "1,3-5" -o "D:\短剧"
```

If a download stops, rerun the same command to skip completed episodes. Run `.\keke.cmd download --help` for more options.
