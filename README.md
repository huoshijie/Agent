# H3 Novel Video

## 当前统一分辨率规则

生产自动入口统一读取[profiles/resolution-duration.json](profiles/resolution-duration.json)：请求≤4秒1080P、≤8秒800P、≤10秒768P、≤12秒640P、≤15秒576P。按请求时长选档，保留补帧后的完整时长；文生、q01/q02图生共用此配置。具体接口、裁边、手动测试和历史证据见[说明](docs/resolution-policy.md)。


用本地Mac mini上的mmh3制作《穿越清朝当皇帝》视频。当前制作 **crash001：夜航尽头，10分钟空难扩展版**；旧storm001与h3-lab001提示词测试保留。

## 当前制作：夜航尽头10分钟 / crash001

12场、81镜、600秒；逐镜H3提示词与29张独立首帧已就绪，包含男主、邻座、母子、乘务员的情绪阶段，结尾为撞山与大火。静态首帧已生成，H3视频需要在Mac mini实测。继续使用1344×768、24FPS、FastH3四步，保留H3原生音画；TTS仅预留，不自动烧录未核对字幕。

[剧本与分镜](projects/穿越清朝当皇帝/episodes/ep001-crash001/剧本与分镜.md) · [首帧库](projects/穿越清朝当皇帝/episodes/ep001-crash001/first-frames.html) · [运行与目录说明](projects/穿越清朝当皇帝/episodes/ep001-crash001/README.md)

开发Mac提交推送后，在Mac mini运行：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
git pull
bash scripts/crash10.sh check
bash scripts/crash10.sh plan
# 先看一场45秒；检查中文、口型、人物表演及环境声
nohup bash scripts/crash10.sh scene A01 > crash10-A01-nohup.log 2>&1 < /dev/null &
tail -f crash10-A01-nohup.log
```

A05可重点测试恐惧表演，A12测试撞山与大火：把scene后面的场次改为A05或A12。`scene`依次生成本场、收集、拼接；失败即停。`all`会重新生成全部81镜再拼接，`all --skip-generation`只收集已有匹配原片并拼接；完整命令见本版说明。各场共用本版选片记录，最终`assemble`可直接拼接已经选好的全片。旧入口保持原样，不用pilot.sh运行本版。

## 历史制作：雷雨夜航60秒 / storm001

新增独立8镜开场，首帧与中英文提示词已准备：雷雨夜航→近处闪电→通信干扰→乘客受惊→操纵异常→失控没入云中。成片60秒，1344×768、24FPS、四步，最长192帧，保留H3原声。TTS只预留配置位置，尚未接入；不自动叠加音乐或未经核对的字幕。h3-lab001 A/B/C和旧pilot002保持原样。

开发Mac提交推送后，在Mac mini运行：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
git pull
bash scripts/storm60.sh check
bash scripts/storm60.sh plan
nohup bash scripts/storm60.sh all > storm60-nohup.log 2>&1 < /dev/null &
tail -f storm60-nohup.log
```

先只测试第一镜可运行`bash scripts/storm60.sh generate s01`；all会重新生成全部8镜。已生成全部镜头时用`all --skip-generation`只收集和拼接。视频生成失败即停，不自动重抽。输出路径与每镜导演稿见[本版说明](projects/穿越清朝当皇帝/episodes/ep001-storm001/README.md)，[分镜总览](projects/穿越清朝当皇帝/episodes/ep001-storm001/分镜总览.md)，[8张首帧预览](projects/穿越清朝当皇帝/episodes/ep001-storm001/first-frames.html)。

## 提示词测试：同一首帧的三组8秒原生音画

按官方h3-prompt-writing的I2VA结构编写，参考awesome-seedance的时间段和角色约束。A只测颠簸动作与环境音，B增加中文广播，C再增加低弦配乐。同一首帧、种子42、1344×768、192帧、FastH3四步，原生音画保持不变，不加系统配音或后期音效。

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
# 开发Mac提交推送后先同步
git pull
bash scripts/test-prompts.sh --plan
nohup bash scripts/test-prompts.sh > prompt-test-nohup.log 2>&1 < /dev/null &
tail -f prompt-test-nohup.log
```

查看终端打印的compare.html，每组独立播放。三条是同一镜头的不同方案，不是连续剧情。也可以先用`--case A`只测试一条；A满意后用`--case B --case C`测余下两条。已经有三组结果时，用`--skip-generation`重新汇总对比页，不重复生成。

脚本自动选择现有Python环境、防止空闲睡眠、复用mmh3；不增加依赖、不需要系统say声音。不要同时运行两份生成任务。详细目录、提示词、写作依据与验收方式见 [新测试说明](projects/穿越清朝当皇帝/prompt-tests/h3-lab001/README.md)。生成成功与人工效果验收分开记录，模型实际是否遵循仍需测试。

## 之前的49秒试片

pilot002保留作历史比较；episode.py和pilot.sh的原入口仍指向它。当前crash001使用crash10.sh；test-prompts.sh只用于历史A/B/C对照实验。

旧25秒pilot001配置已删除，scripts/pilot.sh和episode.py默认入口均已切换到新版。Mac mini输出目录中的旧MP4不删除，新版使用独立目录，旧版选片和粗剪不会混入。

## 在Mac mini运行

代码目录：`/Users/apple/Documents/qinchaohuangdi/Agent`。模型项目：`/Users/apple/Documents/git/mmh3`。当前开发Mac的仓库为`/Users/huoshijie/Documents/git/Agent`，提交推送后再在Mac mini同步。

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
git pull
# 激活之前已安装requirements.txt的环境；使用.venv时如下
source .venv/bin/activate
bash scripts/pilot.sh plan
```

首次安装剪辑依赖时：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

依赖仍为imageio-ffmpeg==0.6.0，Python 3.9及以上。包内提供FFmpeg，支持字幕和混音，不需要Homebrew或ffprobe。H3和mmh3使用原部署。

### 先试听一个新版镜头

```bash
bash scripts/pilot.sh generate p01
```

输出约9.42秒原片。先打开终端打印的MP4，检查动作推进和原声：应有引擎、桌板振动、纸张摩擦和人物反应，不能只有固定画面或随机英文。生成结果不保证满足提示词，226帧是否稳定也需在实际Mac mini验证。已有243帧矩阵上限问题未修复。

### 一次生成全部，再合成

可以用合并脚本在后台完成全部步骤，无需手动激活环境：它优先使用当前虚拟环境或仓库.venv，也可通过PILOT_PYTHON指定Python完整路径。

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
nohup bash scripts/pilot-all.sh > pilot-nohup.log 2>&1 < /dev/null &
```

查看进度：`tail -f pilot-nohup.log`，按Ctrl+C只结束查看日志。脚本自动防止空闲睡眠，依次生成、收集、带原声拼接，并制作原声字幕版及中文旁白字幕版；两份sample.mp4路径都会写入日志。完整日志与状态另存于本版输出目录的`workflows/日期时间-PID/`，避免只依赖覆盖式nohup日志。任一步失败就停止，不自动重试或重复提交任务；已经提交给mmh3的任务可能继续运行。

依赖与中文声音会在生成前检查；脚本不自动安装软件或拉取Git。相同任务不要重复后台启动。只想使用已经生成的视频重做后期：`nohup bash scripts/pilot-all.sh --skip-generation > pilot-nohup.log 2>&1 < /dev/null &`。配音可加`--rate 170`或`--voice "完整声音名"`；`--dry-run`只显示命令。

下面是对应的逐步命令：

```bash
bash scripts/pilot.sh generate-all
bash scripts/pilot.sh collect
bash scripts/pilot.sh assemble
# 先看带字幕、保留H3音效的版本，听清模型实际生成了什么
bash scripts/pilot.sh finish --no-narration
# 再做中文画外旁白版本；默认语速160
bash scripts/pilot.sh finish
```

generate-all依次生成六段，失败即停止；只重跑失败镜头可用generate p03等。generate-all会重新生成p01，若已满意并想节省时间，可只逐个generate剩余p02至p06。

collect是你明确选择“最新成功版本”的命令：严格匹配当前镜头图片哈希、提示词、尺寸、帧数、步数和种子；不是自动质量审核。先预览粗剪，不满意的单镜头重新生成、collect、assemble即可。人工选指定版本仍可用select。

字幕、旁白按镜头相对时间配置，并根据实际粗剪各镜头长度重新计算总时间，不再固定25秒。修改select的duration会移动后续字幕；若把本镜头剪得比旁白时段还短，会报错要求改时间轴，不截断台词。多出的镜头空间留给音效和反应，不让旁白说满全片。

原声拼接保留立体声，按画面相同起点和时长截取，接缝15毫秒淡入淡出。缺失、过短或完全静音的原生音轨会报错，不能用合成噪声掩盖。finish仅额外铺很轻的连续底噪衔接，真正的杯子、纸张、桌板和乘客音效来自H3；中文旁白说话时原声降至55%，句间恢复。H3中的错误英文无法靠混音单独去掉，需选其他版本或重生成。

详细参数、原生声音验收与路径见 [试片说明](projects/穿越清朝当皇帝/episodes/ep001-pilot002/README.md)，全仓库职责与日志见 [目录与排查](目录与排查.md)。

## 文件与输出

- `episode.py`：计划、生成、收集、选片、带原声剪辑；默认pilot002。
- `finish_pilot.py`：基于当前剪辑时间轴添加可选中文旁白、字幕和轻底噪。
- `h3_runner.py`：本地mmh3 API调用、任务记录和图片哈希。
- `projects/穿越清朝当皇帝/episodes/ep001-pilot002/`：新版分镜、六张首帧、音画提示词和声音时间轴。
- `projects/穿越清朝当皇帝/episodes/ep001/drafts/空难篇_10分钟剧本_v1.md`：长篇剧情草稿；ep001其余内容是历史素材，不作为当前默认入口。
- `projects/穿越清朝当皇帝/穿越清朝当皇帝.txt`：UTF-8小说原文。

原片继续存到`/Users/apple/Documents/qinchaohuangdi/video/qing-日期时间-随机后缀/`；新版选片、粗剪、成片归到`/Users/apple/Documents/qinchaohuangdi/video/穿越清朝当皇帝/ep001-pilot002/`。终端会打印实际完整路径。

assemble输出`edit-…/rough-cut.mp4`（有H3原声），finish输出`sound-…/sample.mp4`（字幕已烧录，可选旁白）。原片和旧成片不覆盖，不提交Git。

## 服务、排查与验证

```bash
bash scripts/status.sh
bash scripts/stop-server.sh
python3 -m unittest discover -s tests -v
```

服务继续常驻本机8833端口，视频生成复用原模型。测试使用模拟数据和合成视频，不代表Mac mini真实H3推理已验证。声音资源需要在运行的Mac mini上安装；查看`bash scripts/pilot.sh finish --list-voices`。只听原生声音的--no-narration不需要系统配音声音。

旧的scripts/test-durations.sh和generate-shot004.sh仅为参数实验，不是新剧情入口。
