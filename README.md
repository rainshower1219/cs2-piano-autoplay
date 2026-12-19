# CS2 Piano Autoplay / Recorder

用 ESP32-S3（USB HID 键鼠）在 CS2 的钢琴地图里自动演奏 MIDI，并由 Python 控制端、OBS 与 ffmpeg 录制 / 对齐 / 合成多宫格视频。

这是一个**单机整理版**：原来的 WinRM 分体控制已改成同一台 Windows 电脑上的本地调用，并加入了稀疏逐轨录制、起音互相关对齐、紧凑宫格合成和节奏校验。

## 功能

- **MIDI → 演奏脚本**：按音区与时间间隔把音符拆成互不冲突的轨道；每音一个 Lua 片段通过 HTTP POST 发给 ESP32。
- **ESP32-S3 固件**：ESP-IDF + TinyUSB HID + Lua + mDNS（`remote-hid.local`），提供 88 键角度表与绝对瞄准。
- **逐轨录制**：`tools/record-abs3.py` 用 OBS WebSocket 录制每条轨道，自动重试、检查板子回复与片段时长，并保存 `meta.json`。
- **对齐 / 合成 / 校验**：`align-sparse.py` 用起音互相关算延迟；`render_sparse_window.py` 把片段对齐并补黑到统一窗口；`composite-compact.py` 合成紧凑宫格；`full-track-timing.py` / `verify_sparse_window.py` 对照谱面报告命中率与漂移。
- **修复 MIDI tempo 坑**：`tools/fix-midi-tempo.py` 把非 0 轨上的 `set_tempo` 收拢到 track 0，避免 pretty_midi 回退 120 BPM。

## 目录结构

```text
cs2-piano-autoplay/
├─ control/                 # Python 控制端
│  ├─ app.py                # 四叉树主流程
│  ├─ main.py               # 早期简化流程
│  ├─ config.py             # 环境变量配置
│  ├─ MidiMusicPlayer.py    # MIDI 解析与轨道拆分
│  ├─ obs_controller.py     # OBS WebSocket 5.x 封装
│  ├─ Clipper.py            # 本地 ffmpeg 裁剪 / 合成调用
│  └─ Tree.py               # 四叉树
├─ desktop/                 # 桌面端辅助脚本（不在录制目录里）
│  ├─ Clipper.py            # 模板匹配切片头
│  ├─ video_grid.py         # 四宫格合成（--cpu 可不用 NVENC）
│  └─ feature.png           # 模板（需要按你的分辨率重截）
├─ firmware/                # ESP-IDF 工程（ESP32-S3）
│  ├─ CMakeLists.txt
│  ├─ sdkconfig.defaults
│  ├─ dependencies.lock
│  └─ main/{tusb_hid_example_main.c,mouse_and_keyboard.c,mylua.c,piano.c,...}
├─ tools/                   # 录制 / 对齐 / 合成 / 验证脚本
├─ midi/                    # 放自己的 .mid（git 忽略）
├─ docs/UPSTREAM.md         # 上游与致谢
├─ run.py / run.cmd
├─ requirements.txt
└─ .gitignore
```

## 环境

- Windows 10/11，Python 3.10+，OBS Studio 28+（开启 WebSocket 服务器，默认端口 4455）
- ffmpeg / ffprobe 8.x 在 PATH，或设 `CS2_FFMPEG` / `CS2_FFPROBE`
- ESP-IDF 5.x 用于编译固件；有支持 USB-OTG 的 ESP32-S3 开发板
- CS2 的 GRAND PIANO 社区地图（工坊 id `3197874501`）和可用的练枪/控制台环境

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 快速开始

### 1. 编译 / 烧录固件

编辑 `firmware/main/tusb_hid_example_main.c` 中的占位符（已移除真实热点信息，**不要提交自己的 Wi-Fi 密码**）：

```c
.ssid = "YOUR_WIFI_SSID",
.password = "YOUR_WIFI_PASSWORD",
```

```powershell
idf.py -C firmware set-target esp32s3
idf.py -C firmware -p COMx build flash monitor
```

设备连上 Wi-Fi 后以 `remote-hid.local` 提供 mDNS 名称，`POST /run` 接收 Lua。mDNS 首次解析约 3 秒，计时敏感场景建议在路由器里固定 DHCP 地址并设置 `CS2_ESP32_URL=http://<board-ip>/run`。

> 固件 HTTP 服务没有鉴权，只应在可信的局域网使用，不要把端口暴露到公网。

### 2. 生成 CS2 绑定配置

先查看 `tools/key-table-88.json` 的站位 / 角度是否适用于你的地图和分辨率，再生成：

```powershell
python tools\make-setup-cfg.py "<CS2 install>\game\csgo\cfg"
```

会写入 `page0..page7.cfg`、`piano.cfg`、`setup.cfg`。把 `setup.cfg` 放进 CS2 `cfg` 目录，进游戏控制台执行一次 `exec setup.cfg`；之后录制脚本开头会自动重新 `exec setup.cfg` 清空键盘输入缓冲。

**OBS 热键坑**：默认 `F8` 是 OBS 停止录制、`F9` 是开始录制，因此最高八度页绑到 **F12**；改键位时保留这一点，否则含 MIDI 105+ 的曲子会被 OBS 截断。

### 3. OBS 设置

- 画布等于显示器分辨率，输出 30 或 60 fps；显示器采集源缩放 1.0、位置 `(0,0)`。
- 录制格式 `mkv`、文件名前缀 `tmp`、目录指向 `records`（`config.py` 会通过 WebSocket 尝试设置）。
- 开启 WebSocket（`http://127.0.0.1:4455`）。`config.py` 默认从本机 OBS profile 读取端口/密码；也可用环境变量覆盖。

### 4. 放 MIDI 并录制

把 `.mid` 放在 `midi/`（该目录中的 MIDI 文件默认被 git 忽略）。视角相关参数 `threshold` 决定同轨最小音符间隔：400 ms 适合快速验证，密集曲目可能要用 800 ms 才能恢复后坐力。

```powershell
# 用法: record_abs3.py <midi> <start_ms> <end_ms> <thresh> [budget_min] [tracks_csv] [--full]
python tools\record-abs3.py midi\song.mid 60000 120000 400 55
```

输出默认在 `records\output\full_<start>_<end>_t<thresh>_sparse\`（`--full` 时为 `fullsong_...`），含 `segN.mkv` + `meta.json`。路径都是仓库相对路径，可用 `CS2_WORK_DIR` 改变根目录；`record-abs3.py` 会读取 `tools/key-table-88.json` 过滤无效音符。

四叉树模式也可用：

```powershell
python run.py song
```

它要求 `control/app.py` 中配置的站位 / 武器与 `records` 目录下 `Clipper.py` 旧式布局兼容。

### 5. 对齐、渲染、合成、验证

```powershell
$d = "records\output\full_60000_120000_t400_sparse"

# 起音互相关：更新 meta.json 的 lag_ms / in_point_ms
python tools\align-sparse.py $d midi\song.mid 400

# 对齐并补黑到每个 cell 的统一时长：<dir> <dur_s> <cell_w> <cell_h> <start_ms> <jobs>
python tools\render_sparse_window.py $d 60 256 144 60000 4

# 合成 5x5 紧凑宫格：<dir> <cols> <rows> <dur_s>
python tools\composite-compact.py $d 5 5 60

# 可选：验证对齐/合成后的命中率
python tools\verify_sparse_window.py $d midi\song.mid 60000 120000 400
python tools\full-track-timing.py "$d\grid_c5x5.mp4" midi\song.mid 30 400 60000 120000 5 5
```

若 MIDI 的 tempo map 不在 track 0，先运行 `python tools\fix-midi-tempo.py in.mid out.mid`，否则 pretty_midi 会用 120 BPM，时间轴被拉长。

## 配置（环境变量）

| 变量 | 默认 | 说明 |
|---|---|---|
| `CS2_ESP32_URL` | `http://remote-hid.local/run` | 板子 HTTP 接口 |
| `CS2_OBS_IP` / `CS2_OBS_PORT` / `CS2_OBS_PASSWORD` | `127.0.0.1` / OBS 配置 / OBS 配置 | OBS WebSocket |
| `CS2_WORK_DIR` | `records` | OBS 录制与输出目录（保持 ASCII 路径） |
| `CS2_MIDI_DIR` | `midi` | MIDI 目录 |
| `CS2_CFG_DIR` | 无 | `make-setup-cfg.py` 的输出目录 |
| `CS2_FFMPEG` / `CS2_FFPROBE` | PATH | ffmpeg / ffprobe 可执行文件 |
| `CS2_PYTHON` | 当前解释器 | 桌面端脚本用 Python |

## 已知限制

- GP 钢琴地图有单回合约 60 分钟上限；长曲需要按乐句拆批。
- 游戏内采样衰减很快，长音只能表现为一次击键；枪声与钢琴同刻，后期可用 UVR5/Demucs 分离。
- 视角、分辨率或显示器缩放改变后，`feature.png` 与 88 键角度表需要重新校准；仓库里的表来自作者自己的配置。
- `desktop/Clipper.py` 的模板搜索区域对应 1920×1080，其他布局需调整坐标。

## 上游与致谢

本仓库整理自 [`akil0625/cs2_piano_player`](https://github.com/akil0625/cs2_piano_player) 及后续本地修改。详见 [docs/UPSTREAM.md](docs/UPSTREAM.md)。

## 隐私

仓库不含真实 Wi-Fi 密码、OBS 密码、本机用户名 / 路径、局域网 IP、MIDI 乐谱或录屏文件；这些都在运行时通过本机配置或环境变量提供，并被 `.gitignore` 排除。
