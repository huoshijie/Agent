# pilot001：25秒机舱连续性试片

本方案取自10分钟空难剧本A07，重点验证连续动作与人物一致性。7张首帧已经生成，真实H3视频尚未在Mac mini实测。先打开first-frames.html审核；现代男主使用用户照片衍生的自然美颜参考，原始照片未复制到仓库。

## 运行目录

- 开发Mac：`/Users/huoshijie/Documents/git/Agent`
- Mac mini：`/Users/apple/Documents/qinchaohuangdi/Agent`
- Mac mini模型项目：`/Users/apple/Documents/git/mmh3`
- 完整目录与日志说明见仓库根目录`目录与排查.md`。

## 第一步：只生成p01

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
bash scripts/pilot.sh plan
bash scripts/pilot.sh generate p01
```

每段统一1344×768、124帧（约5.17秒）、4步。默认最终使用时长依次5、4、4、4、3、2、3秒，共25秒，不超过当前已验证的短片段生成范围。

p01确认后逐个运行p02、p03、p04、p05a、p05b、p06。p03取杯放入杯托与p05b合桌板最容易出现手和物体变形，先重点检查，不能保证一次成功。

## 第二步：选片和截取

看完生成结果，把真实路径填入，不要原样执行示例占位路径：

```bash
bash scripts/pilot.sh select p01 "/真实输出目录/p01_1344x768_124f_4steps.mp4"
```

默认用shots.json中的edit.start和edit.duration。可在选片时覆盖，比如p02跳过开头0.5秒，使用4秒：

```bash
bash scripts/pilot.sh select p02 "/真实输出目录/p02视频.mp4" --start 0.5 --duration 4
```

时间会对齐到24FPS的最近帧；选片与覆盖参数只写到Mac mini输出目录的selected.local.json，不更改Git里的默认计划。一次重新select会替换该镜头之前的本机覆盖；未指定的值回到shots.json默认。
默认区间只是起点，必须以实际动作完成情况调整。尤其p01只留约0.17秒余量，若抬眼动作过慢，应重新生成或调整剧情时长，而非机械裁掉动作。

## 第三步：拼接

激活安装了requirements.txt的Python环境，然后：

```bash
# 先检查两个已选镜头的衔接
bash scripts/pilot.sh assemble --shots p01 p02

# 七段全部选好后拼全试片
bash scripts/pilot.sh assemble
```

拼接将按顺序截取、统一编码并校验实际帧数，不用额外安装ffprobe。默认全试片应为600帧，即25秒；覆盖使用时长后以实际结果为准。视频太短会报错，不会默默丢镜头或用定格补齐。
成片是无声粗剪；人物对白、引擎声、颠簸声与广播在后续声音阶段处理。跨段环境声要连续，不直接拼H3随机人声。

## 第四步：给25秒粗剪补中文旁白、字幕和底噪

此试片对应10分钟剧本的A07，表达颠簸逐渐加重，不是第一集开头。现在新增独立声音阶段，不必重新生成H3画面。先同步包含finish_pilot.py和sound目录的代码，再在Mac mini上运行：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
source .venv/bin/activate
# 如当前环境还没安装依赖：python3 -m pip install -r requirements.txt
bash scripts/pilot.sh finish
```

已有其他可用Python环境时激活原环境即可，无需新建.venv。该命令会从本试片输出目录中选择最近一次完整七镜头、600帧粗剪，并再次解码检查实际1344×768、24FPS、25秒。少镜头或改过长度的粗剪不会套用此时间轴。它不启动mmh3，不读取H3模型。

如果自动寻找不到，指定实际的粗剪完整路径；不要原样执行占位路径：

```bash
bash scripts/pilot.sh finish --input "/实际粗剪目录/rough-cut.mp4"
```

查看文字计划或选择声音：

```bash
bash scripts/pilot.sh finish --plan
bash scripts/pilot.sh finish --list-voices
# 只有本机列表中确实出现以下完整名称时才这样指定
bash scripts/pilot.sh finish --voice "Eddy (中文（中国大陆）)"
```

配音用macOS自带say，默认优先普通话Eddy，其次Reed、Tingting，再其次其他普通话声音；实际声音打印在终端。若没有普通话声音，需要在Mac mini系统设置的朗读/语音声音管理中下载中文声音，重新查看列表。两台Mac安装的声音可能不同。系统声音的情绪表现有限，第一版用于验证叙事和节奏。

中文旁白与字幕来自`sound/timeline.json`，各句独立配音、测量时长后放到预定位置。默认--rate 140，超长句最多再加速25%，仍超长则报错，避免截断句子；可以改短文字或用`finish --rate 160`。字幕按句显示，与旁白共用同一时间轴，句尾允许停顿。调整画面时长后必须同时调整时间轴，当前命令只接受25秒。

默认输出位置：

```text
/Users/apple/Documents/qinchaohuangdi/video/穿越清朝当皇帝/ep001-pilot001/sound-日期时间-随机后缀/
├── sample.mp4           25秒带中文旁白、烧录字幕和底噪的样片
├── subtitles.srt        可单独编辑的字幕
├── subtitles.ass        用于烧录的字幕样式与时间轴
├── narration.wav        仅旁白，便于试听
├── mix.wav              旁白加合成底噪
├── speech/              各句文字、系统原始语音和处理后的WAV
├── timeline.used.json   本次实际使用的时间轴
├── finish-report.json   来源哈希、声音名称、各句时长、提速比例和成片校验
└── finish.log           say、FFmpeg命令与完整处理日志
```

每次新建目录，原视频和粗剪不覆盖。底噪为低音量合成占位，22–24秒稍增强，尚无真实飞机录音、杯子纸张拟音、音乐或广播。旁白是男主画外叙述，不要求口型；H3随机英文音轨被排除。字幕在成片中直接可见，无需播放器另载SRT；不要同时再加载外部字幕造成重复。

失败先看终端打印的finish.log：缺声音时下载中文资源；缺依赖时在当前Python环境安装requirements.txt；配音超长时改文字或语速；字体缺字时检查中文字体。完整处理通过后才会产生sample.mp4，失败的sample.incomplete.mp4不能当成完成品。声音方案详细说明见`sound/旁白与声音说明.md`。

## 位置与动作约束

以p01首帧为场景基准；不要仅凭“画面左/右”描述解剖方向。纸张侧的手压纸，水杯侧的手扶杯；杯子需移入座椅背面的独立固定杯托，才能收桌板。
p04为配角紧近景，不展示窗边全景，以免产生换座错觉。p05a与p05b拆开收纳与关桌动作。p06从放松手掌开始握住扶手，不能凭空变成拳头。
独立生成的首帧只提供视觉参考，不保证前一段末帧恰好等于下一张图；用反应镜头和剪辑点处理衔接。若需要严格连续续拍，须根据实际生成的末帧再更新下一首帧，不应在未看片时宣称已无缝连接。
