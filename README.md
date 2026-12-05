# H3 Novel Video

在自己的Apple Silicon Mac上，用本地mmh3服务制作《穿越清朝当皇帝》视频素材。统一 **1344×768、24 FPS、FastH3四步**。视频生成仅使用Python标准库；视频拼接依赖通过requirements.txt统一安装。

## 当前制作入口：25秒机舱试片

完整路径与故障定位见 [目录与排查](目录与排查.md)。新版试片位于 `projects/穿越清朝当皇帝/episodes/ep001-pilot001/`，7段素材计划剪成25秒，角色使用用户照片衍生的自然美颜参考。旧的75秒方案保持独立。

```bash
# 以下在Mac mini上的实际目录运行；同步代码及图片后使用
cd /Users/apple/Documents/qinchaohuangdi/Agent
bash scripts/pilot.sh plan
bash scripts/pilot.sh generate p01
```

详见 [试片运行说明](projects/穿越清朝当皇帝/episodes/ep001-pilot001/README.md)。每镜头看完后用 `select` 指定视频，可通过 `--start` / `--duration` 选择实际使用范围，再 `assemble` 输出无声粗剪。首帧就绪不代表视频已生成或连续性已验证。

已有完整25秒粗剪后，新增本地中文旁白、字幕和合成机舱底噪入口：

```bash
# 在已经安装requirements.txt的Python环境中运行
bash scripts/pilot.sh finish
```

默认查找本试片最近一次完整25秒粗剪，也可用`finish --input "/完整路径/rough-cut.mp4"`指定。成片路径在终端打印，文件名为`sample.mp4`，旁白是画外音。使用macOS自带say，不增加Python依赖；缺中文声音时先在系统设置下载。具体时间轴、选声音方法、输出与日志见试片README。这是A07剧情片段的声音样片，并非第一集开场；底噪为程序合成占位，尚无真实拟音或人物口型对白。

## 长期按集制作（新）

系列目录：`projects/穿越清朝当皇帝/`，第一集在 `episodes/ep001/`。10个镜头约75秒，首帧已全部生成并放入对应镜头目录，待用户审核；四岁男童图只作为后续年龄参考。根目录旧的时长测试仍可运行。

每次先完成一个镜头：写/确认提示词 → 放入首帧 → 生成 → 看视频 → 选定版本 → 提交文本和首帧。Git提交不会触发生成，也不上传MP4。避免多台机器同时改同一镜头；开始前git pull，完成后git add明确的文件再commit/push。

```bash
# 1. 查看全集计划，无需模型和FFmpeg
python3 episode.py plan
# 2. 本集首帧已齐全，先只生成s001检查效果
python3 episode.py generate s001
# 3. 看完视频后，把选中的真实文件路径填入下方（示例路径不可原样执行）
python3 episode.py select s001 "/实际输出目录/选中的视频.mp4"
# 4. 只拼接已做好的前两个镜头，检查衔接（须先分别select）
python3 episode.py assemble --shots s001 s002
# 5. 全部10个镜头选好后拼整集，缺少选片会直接提示
python3 episode.py assemble
```

`generate`输出仍在原有`~/Documents/qinchaohuangdi/video/qing-…/`，服务继续复用，原有status/stop命令保持有效。`select`把文件路径和SHA256记录到本机输出目录的`穿越清朝当皇帝/ep001/selected.local.json`；视频被替换时须重新选片。选片记录不随Git传到另一台电脑。

首次使用建议在项目目录创建Python虚拟环境（Python 3.9或以上），统一安装依赖：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

以后每次重新打开终端，进入项目目录后执行 `source .venv/bin/activate`。再使用原有python3和bash命令即可。
`requirements.txt`固定了已验证的`imageio-ffmpeg==0.6.0`，兼容Mac自带的Python 3.9及Apple Silicon。它的平台wheel包含FFmpeg程序，代码会自动定位；不用Homebrew，不用单独安装ffprobe，也不必设置PATH。该依赖只在拼接时加载，H3模型及mmh3仍使用原来部署。参考：[依赖包及支持平台](https://pypi.org/project/imageio-ffmpeg/0.6.0/)。
拼接完成后通过包内FFmpeg读取首帧、校验尺寸/帧率并解码统计实际帧数和时长。程序不会伪造ffprobe命令。

拼接会统一各段到1344×768、24FPS、H.264，保留原素材，按顺序直切。`assemble`会重新编码画面，**输出无声粗剪，不保留生成音频**。当前新增的`pilot.sh finish`只为独立的25秒pilot001补旁白、字幕和底噪，旧版ep001尚未配置声音流程。
每次剪辑输出到本机输出目录的`穿越清朝当皇帝/ep001/edit-…/rough-cut.mp4`，同时保存来源记录，不覆盖之前版本。实际片长按选中视频的实际长度决定。

新增一集：复制ep001结构，更新分镜与shots.json，命令使用`python3 episode.py --episode "projects/穿越清朝当皇帝/episodes/ep002" plan`。镜头ID统一s001等；图片/提示词路径相对于该集目录。运行参数以shots.json为准，人物和剧情设定写在series.md。

## 现在直接运行

先把本仓库放到Mac mini上，终端进入仓库目录。已有的mmh3项目应位于 `~/Documents/git/mmh3`，已完成编译和模型下载。仓库自带男童首帧，无需再次复制之前的绝对路径图片。

先预览：

```bash
bash scripts/test-durations.sh --plan
```

开始时长测试：

```bash
bash scripts/test-durations.sh
```

| 测试 | 分辨率 | 帧数 | 预计时长 | 步数 |
| --- | --- | --- | --- | --- |
| T01 | 1344×768 | 124 | 5.17秒 | 4 |
| T02 | 1344×768 | 192 | 8秒 | 4 |
| T03 | 1344×768 | 243 | 10.13秒 | 4 |
| T04 | 1344×768 | 345 | 14.38秒 | 4 |

帧数符合mmh3的17n+5规则；H3官方单段约15秒范围并不保证32GB Mac能够完成最长片段。按由短到长依次生成；服务报告某段失败会记录原因并继续，连接丢失或服务崩溃时会停止后续提交。

## 查看结果

默认输出到 `~/Documents/qinchaohuangdi/video/qing-日期时间-随机后缀/`：

- `compare.html`：用Safari打开，播放对比各段视频。
- `summary.csv`：用Numbers打开，查看参数、服务耗时、端到端耗时及失败原因。
- `*.mp4`：生成的视频，名称标出尺寸、帧数和步数。
- `plan.json`、`*.request.json`、`*.events.jsonl`：本批次参数及任务日志。

预计时长按帧数÷24计算；实际时长、帧率、尺寸以视频文件为准，可在QuickTime中按Command+I查看。首段可能包含加载；内存不足导致后续重新加载时，也会影响耗时，不要把服务耗时等同于纯采样速度。

## 只生成开篇镜头S004

```bash
bash scripts/generate-shot004.sh
```

使用已有男童首帧，生成约5.17秒的“低头看手、缓慢抬头望向庭院”。分镜和旁白草稿见 [开篇试片](storyboards/episode001.md)。其余镜头的首帧还未制作，不能视为整集已完成。

## 本机配置

`config.example.json` 的默认项目路径与你目前的Mac mini目录对应。需要修改时：

```bash
cp config.example.json config.local.json
```

编辑 `config.local.json`。它被Git忽略，后续拉取更新不会覆盖。配置里的相对路径从本仓库根目录计算；`~`代表运行脚本的用户主目录。

想使用中文提示词时，把本机配置的 `prompt_file` 改为 `prompts/shot004.zh.txt`。默认沿用之前测试的英文版本，保持时长对比只有帧数变化。环境变量 `MMH3_DIR`、`IMAGE_PATH`、`OUTPUT_ROOT`、`MMH3_PORT` 也可覆盖对应路径或端口。

## 常驻服务

第一次运行会自动启动本机 `127.0.0.1:8833` 服务，后续批次复用；如已有旧脚本启动的服务，也可复用，但须确认它使用相同模型目录。32GB不能保证全部模型组件同时常驻，mmh3仍可能按需释放和重新加载。

```bash
bash scripts/status.sh
bash scripts/stop-server.sh
```

本脚本启动的服务会防止自动闲置睡眠，批次结束后仍保持运行。**不用时执行stop-server释放内存并恢复闲置睡眠**；停止服务也会中断当前生成。Control+C只停止客户端后续提交，已经提交的任务可能继续运行。

服务日志和原始任务在输出目录的 `.mmh3-server-8833/` 中。下载到批次目录的MP4是另一个副本，因此会占用额外空间。若旧服务没有本脚本可识别的进程记录，应回到原来启动服务的位置停止它。

## 代码共享

模型权重、编译产物、小说全文和生成视频不进入Git。mmh3作为外部依赖单独安装，不复制到本仓库。自带首帧为本项目生成的虚构角色参考图，并非真实历史人物肖像。

在另一台机器上通过Git克隆仓库，进入项目目录使用上述脚本。后续更新用 `git pull`，本机的 `config.local.json` 保留。尚未完成远端创建时，也可以使用ZIP传到Mac mini。

## 验证

```bash
python3 -m unittest discover -s tests -v
```

客户端有参数校验、模拟API任务失败及断连测试。实际模型推理只能在部署好的Mac mini上验证；此仓库不会把模拟测试当作视频生成成功。

## 参考

- [mmh3](https://github.com/mmh3-org/mmh3)
- [服务API和模型缓存](https://github.com/mmh3-org/mmh3/blob/master/docs/server.md)
- [帧数与分辨率参数](https://github.com/mmh3-org/mmh3/blob/master/docs/usage.md)
- [FastH3四步配置](https://github.com/mmh3-org/mmh3/blob/master/docs/fasth3.md)

本仓库代码采用MIT许可；外部模型、小说和相关素材按各自许可使用。
