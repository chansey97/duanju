# 毒蛇短剧下载器

从 [91 毒舌电影](https://www.duse1.com:51111/) 的搜索结果中筛选短剧，按短剧 ID 和播放线路将网页提供的视频保存为 MP4。只用于你有权下载的内容。

## 快速使用

在项目目录打开 PowerShell。本工作区已配置虚拟环境，直接运行以下命令即可。若是新解压的源码，请先完成下方的安装步骤。

```powershell
.\dushe.cmd search "重生"
.\dushe.cmd info 431920 --check
.\dushe.cmd download 431920 -l 41 --dry-run
.\dushe.cmd download 431920 -l 41
```

1. `search` 输出短剧 ID、年份和剧名。使用 `-p 2` 查看下一页。站点先对所有类型分页，某一页可能只有电影或连续剧。
2. `info` 列出该剧的线路 ID、名称、画质和分集链接数。`--check` 额外查看每条线路的首个播放页是否提供地址，不能保证全部分集下载成功。
3. `download` 的 `-l` 接受站点线路 ID 或名称。例如 `-l 41` 和 `-l "超清2"` 在示例短剧中指向同一条线路。线路 ID 和排列顺序无关，请以当前的 `info` 输出为准。
4. `--dry-run` 仅列出下载计划。去掉它会逐集保存所选线路的全部视频。若网页只有“合全集”，将得到一个 MP4。

示例中的 ID 和线路来自开发时的站点页面，片源可能变动。程序只处理所选线路，不会中途自动换线。

### 指定目录和集数

```powershell
.\dushe.cmd download 431920 -l "超清2" -o "D:\短剧" -e "1,3-5"
.\dushe.cmd download 431920 -l 41 -e 3 --overwrite
```

默认根目录为当前目录下的 `downloads`。每部剧、每条线路单独建目录，例如

```text
downloads/
  重生后我抱着老公大腿不撒手 [431920]/
    超清2 [41]/
      001 第1集.mp4
      002 第2集.mp4
```

集数参数 `-e` 对应网页列表中的序号。若网页只提供部分链接，整部下载会提示换线，可通过 `info --json` 查看具体的 `episodes[].number`，用 `-e` 指定已有链接。

每集开始时重新获取播放地址，FFmpeg 直接封装音视频。下载写入同目录临时文件，FFprobe 检查视频流和时长后才替换成品。某集失败会继续处理后续集，最后列出失败序号。中断后重新执行原命令会跳过通过检查的已有视频，未完成的一集从头下载。已有文件损坏时可用 `-e` 配合 `--overwrite` 指定重下。

## 安装

需要 Python 3.10 或以上版本、Chrome 或 Edge，以及 PATH 中的 FFmpeg 和 FFprobe。开发环境使用 FFmpeg 7.1，建议使用 7.1 或更高版本以支持 HLS 分片重试。

从源码在 Windows 上安装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ffmpeg -version
ffprobe -version
.\dushe.cmd --help
```

也可以在已激活的 Python 环境运行 `python -m pip install .`，然后从任意目录使用 `dushe search "关键词"`。在项目目录也可以直接用已安装依赖的 Python 运行 `python -m dushe`。

程序使用 Playwright 启动独立的无头浏览器，默认依次尝试 Chrome、Edge、Playwright Chromium。没有 Chrome 或 Edge 时可在同一环境执行 `python -m playwright install chromium`，在命令后加 `--browser chromium`。使用 Windows 项目虚拟环境时将这里的 `python` 换为 `.\.venv\Scripts\python.exe`。

## 网络和脚本调用

各命令的选项均写在子命令之后。

| 选项 | 用途 |
| --- | --- |
| `--base-url URL` | 指定同一站点的有效首页地址，也可用环境变量 `DUSHE_BASE_URL` |
| `--browser auto/chrome/msedge/chromium` | 指定浏览器，默认自动选择 |
| `--timeout 30` | 设置页面请求与媒体读写超时秒数，默认 20 |
| `--retries 2` | 额外重试次数，范围 0 至 5。播放页明确没有地址时直接记录失败 |
| `--proxy http://127.0.0.1:8080` | 为浏览器和 FFmpeg 显式指定 HTTP 代理，请替换为自己的代理地址 |
| `--json` | 供 `search` 和 `info` 输出 UTF-8 JSON |

退出码 0 表示成功，1 表示请求、解析或下载失败，2 表示参数有误，130 表示用户中断。空搜索结果视为正常返回。

若站点访问超时，请先在本机浏览器中确认首页能打开，并检查代理或增加 `--timeout`。仅支持网页直接提供的 HTTP(S) 视频源，包括 HLS 和 MP4。仅限客户端、需要登录或网页未提供播放地址的线路请改选其他可用线路。程序不读取个人浏览器资料，不处理 DRM。

## 测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:DUSHE_E2E = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

第二次运行包含本机端到端测试，需要可用浏览器和支持 libx264 的 FFmpeg。测试会启动临时回环 HTTP 服务，生成 HLS 和 MP4 样片，验证搜索、查线路、预览、下载、解码和跳过已完成文件。测试不依赖真实站点。
