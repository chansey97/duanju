# 多站点短剧下载器

选择站点入口搜索短剧、查看线路，按短剧 ID 和线路逐集保存 MP4。所有入口使用相同的参数。只用于你有权下载的内容。

| Windows 入口 | 默认站点 | 默认保存根目录 | 站点地址环境变量 |
| --- | --- | --- | --- |
| `dushe.cmd` | [91 毒舌电影](https://www.duse1.com:51111/) | `downloads/dushe/` | `DUSHE_BASE_URL` |
| `keke.cmd` | [可可影视](https://www.keke3.app/) | `downloads/keke/` | `KEKE_BASE_URL` |

## 快速使用

在项目目录打开 PowerShell，选择一个站点运行下面的命令。若是新解压的源码，请先完成下方的安装步骤。

### 可可

```powershell
.\keke.cmd search "重生"
.\keke.cmd info 431920 --check
.\keke.cmd download 431920 -l 41 --dry-run
.\keke.cmd download 431920 -l 41
```

### 毒蛇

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

默认保存在当前工作目录下的 `downloads/<站点命令名>/`。使用 `-o` 可以直接指定保存根目录。若两个入口指定相同目录，同名同 ID 剧集的已有文件可能会被跳过。

从 0.2 及更早版本升级时，已有文件会保留在原位。要继续此前直接保存在 `downloads/` 下的毒蛇下载任务，可在原命令末尾加 `-o downloads`。

```text
downloads/
  dushe/
    重生后我抱着老公大腿不撒手 [431920]/
      超清2 [41]/
        001 第1集.mp4
  keke/
    重生后我抱着老公大腿不撒手 [431920]/
      超清2 [41]/
        001 第1集.mp4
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
.\keke.cmd --help
```

也可以在已激活的 Python 环境运行 `python -m pip install .`，一次安装 `dushe` 和 `keke` 两个命令。安装后可从任意目录使用 `dushe search "关键词"` 或 `keke search "关键词"`。两个入口也支持 `python -m dushe` 和 `python -m keke`。

从 0.3 开始，安装包名为 `duanju-cli`。若环境中装有旧版 `dushe-cli`，升级时先执行 `python -m pip uninstall dushe-cli` 再安装新版，以免新旧包共用命令和模块路径。

程序使用 Playwright 启动独立的无头浏览器，默认依次尝试 Chrome、Edge、Playwright Chromium。没有 Chrome 或 Edge 时可在同一环境执行 `python -m playwright install chromium`，在命令后加 `--browser chromium`。使用 Windows 项目虚拟环境时将这里的 `python` 换为 `.\.venv\Scripts\python.exe`。

## 网络和脚本调用

各命令的选项均写在子命令之后。

| 选项 | 用途 |
| --- | --- |
| `--base-url URL` | 指定有效首页地址，优先于对应命令的环境变量和默认地址 |
| `--browser auto/chrome/msedge/chromium` | 指定浏览器，默认自动选择 |
| `--timeout 30` | 设置页面请求与媒体读写超时秒数，默认 20 |
| `--retries 2` | 额外重试次数，范围 0 至 5。播放页明确没有地址时直接记录失败 |
| `--proxy http://127.0.0.1:8080` | 为浏览器和 FFmpeg 显式指定 HTTP 代理，请替换为自己的代理地址 |
| `--json` | 供 `search` 和 `info` 输出 UTF-8 JSON |

退出码 0 表示成功，1 表示请求、解析或下载失败，2 表示参数有误，130 表示用户中断。空搜索结果视为正常返回。

若站点访问超时，请先在本机浏览器中确认首页能打开，并检查代理或增加 `--timeout`。仅支持网页直接提供的 HTTP(S) 视频源，包括 HLS 和 MP4。仅限客户端、需要登录或网页未提供播放地址的线路请改选其他可用线路。程序不读取个人浏览器资料，不处理 DRM。

## 代码结构

`duanju/` 包含共享的命令行、网页访问、解析和下载逻辑。每个站点都由独立的入口模块提供 `SiteConfig`，包含命令名、显示名称和首页地址。共享核心按命令名生成默认目录和环境变量名，没有内置默认站点。

若新增站点沿用相同的网页结构，可仿照 `dushe.py` 或 `keke.py` 添加入口模块和同名的 `.cmd` 文件，并在 `pyproject.toml` 中注册 Python 模块和命令。网页结构不同的站点还需要适配解析逻辑。

## 测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:DUANJU_E2E = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

第二次运行包含两个入口的本机端到端测试，需要可用浏览器和支持 libx264 的 FFmpeg。测试会启动临时回环 HTTP 服务，生成 HLS 和 MP4 样片，验证搜索、查线路、预览、默认保存目录、下载、解码和跳过已完成文件。测试不依赖真实站点。
