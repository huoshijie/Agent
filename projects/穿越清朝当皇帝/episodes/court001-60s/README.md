# 朝堂惊变｜court001-60s

独立的架空历史试片：早朝索要满汉全席、赈灾奏报被拒、成年光绪起身斥责并用现代冲锋枪击倒慈禧，最后宣布亲政。8镜，剪辑60秒；人物依据用户提供的两张肖像生成，不是史实还原。原图和实际图像提示词一并保留。

## 代码和素材目录

开发Mac：`/Users/huoshijie/Documents/git/Agent`。

Mac mini：`/Users/apple/Documents/qinchaohuangdi/Agent`。

本版制作目录：`projects/穿越清朝当皇帝/episodes/court001-60s/`。

|内容|本版目录内路径|
|---|---|
|完整中文剧本、台词、动作和声音|[剧本与分镜.md](剧本与分镜.md)|
|8镜参数及剪辑时长|`shots.json`|
|原始肖像及使用角色|`references/`与`references/references.json`|
|首帧|`shots/q01/first-frame.png`至`shots/q08/first-frame.png`|
|实际发送给H3的提示词|`shots/qNN/video-prompt.en.txt`|
|实际用于生成/编辑图片的提示词|`shots/qNN/image-prompt.used.txt`|
|逐镜中文说明|`shots/qNN/导演稿.zh.md`|
|图片尺寸、来源、参考图、哈希|`image-generation.json`|
|声音角色与预期台词|`sound/plan.json`|
|本地首帧预览|[first-frames.html](first-frames.html)|

运行入口是仓库根目录下的`scripts/court60.sh`，复用现有`episode.py`、`h3_runner.py`及同一个8833端口的mmh3服务。原来的crash10、storm60和pilot入口保持各自用途。

## 在Mac mini一次生成并拼接

先在开发Mac把本次新文件提交推送，再在Mac mini同步。确保已经装过当前仓库的`requirements.txt`，并且没有另一批H3任务正在运行。

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
git pull
bash scripts/court60.sh check
bash scripts/court60.sh plan
```

检查通过后，在同一终端启动整个60秒流程：

```bash
mkdir -p /Users/apple/Documents/qinchaohuangdi/video
nohup bash scripts/court60.sh all > /Users/apple/Documents/qinchaohuangdi/video/court60-nohup.log 2>&1 < /dev/null &
tail -f /Users/apple/Documents/qinchaohuangdi/video/court60-nohup.log
```

`all`依次执行检查及输入快照、计划、生成8镜、收集当前匹配原片、原声拼接。不会只运行其中一场。某一步失败立即停止，不自动重抽；重新执行all会从q01开始重新生成。Ctrl+C退出tail只结束日志查看，不会结束后台生成。脚本运行期间用caffeinate防空闲睡眠，但关机仍会停止任务。

脚本优先使用现有虚拟环境或仓库`.venv`，也可通过`PILOT_PYTHON=/Python绝对路径`指定环境。没有增加Python依赖；不自动安装、拉取Git、终止已有任务或连接云端视频API。

## 单镜测试与已有原片拼接

```bash
# q06检查中文斥责和口型，q07检查短连发、慈禧倒下及群臣反应
bash scripts/court60.sh generate q06
bash scripts/court60.sh generate q07
# 已有当前参数的全部8镜，才可只收集和拼接
bash scripts/court60.sh all --skip-generation
# 只查看拟执行步骤，不进行检查、生成或拼接
bash scripts/court60.sh all --dry-run
```

补齐失败镜头时可逐个generate，再collect和assemble；collect选择当前图片/提示词/参数/种子匹配的最新成功版本，并不判断表演质量。它也会覆盖本版相应手工选片记录。想固定满意版本时用`select q06 /绝对路径/原片.mp4`，然后直接`assemble`。

## 输出和排查

默认输出根目录是`/Users/apple/Documents/qinchaohuangdi/video/`，可由本机`config.local.json`的output_root改变。

- 原片：`video/qing-日期时间-随机后缀/`，含请求、事件、结果和原始MP4。
- 本版：`video/穿越清朝当皇帝/court001-60s/`。
- 工作流：本版`workflows/时间-PID/workflow.log`、`status.txt`及`inputs/`快照。
- 原声粗剪：本版`edit-日期时间-随机后缀/rough-cut.mp4`；实际完整路径会打印在日志中。
- 选片：本版`selected.local.json`；实际剪辑帧数与来源见粗剪同目录的`edit-report.json`。

不要把原片、输出视频或nohup日志提交Git。上面示例日志直接写在video目录，避免混进代码仓库。输入快照用于排查，生成过程中不要修改提示词或图片。

## H3格式、声音及验收范围

逐镜采用官方[H3提示词技能](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/SKILL.md)与[基础模式指南](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/references/base-en.txt)的I2VA格式：0秒绑定首帧，接着是画面综合描述、环境音、非叙事音乐三个固定字段。主描述英文，台词用原中文和`<d>[Chinese] …</d>`标签，S1慈禧、S2成年光绪、S3奏事大臣保持一致。

首帧不是仅用于辨认人物的肖像。它必须对应每镜开场：q05还坐着且道具已在腿上，q06已经站起，q07未开火，q08已是枪击后的残局。原肖像经图像工具转为有环境的横版首帧，完整使用提示词和出处保存在本版。生成器不保证逐像素保留脸部，也不保证所有镜头中的枪和手完全一致，首帧及最终视频都要人工检查。

统一1344×768、24FPS、FastH3四步。8秒镜192帧，7秒镜175帧约7.292秒，剪辑保留前7秒，全部合计1440帧；最长192帧，未修改mmh3矩阵上限。结尾动作和台词均安排在保留范围内。

对白、气息、衣料、朝珠、椅脚、枪声、惊喘及殿内回声都请求H3原生生成。FFmpeg按同一时间段剪切并拼接，不替角色配音。TTS仍未接入，音乐设为N/A，不自动添加字幕；sound/plan.json中的台词是剧本预期，不是真实语音转录。不同镜头的音色、环境音衔接仍可能变化。

本地check验证的是文件、参数和字段，API成功也只表示产出了文件。需要实际看听：人物是否一致、q05是否确实站起、q06中文是否准确且没有枪声盖住、q07是否短促开火并产生人物反应、q08慈禧是否保持倒下状态。枪击用火光、声音和身体失去支撑表达，不出现创口、血液或伤口特写。

本制作包的H3视频需要由用户在Mac mini启动后生成；生成前的静态图和脚本检查不能替代实际效果验证。
