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

## 位置与动作约束

以p01首帧为场景基准；不要仅凭“画面左/右”描述解剖方向。纸张侧的手压纸，水杯侧的手扶杯；杯子需移入座椅背面的独立固定杯托，才能收桌板。
p04为配角紧近景，不展示窗边全景，以免产生换座错觉。p05a与p05b拆开收纳与关桌动作。p06从放松手掌开始握住扶手，不能凭空变成拳头。
独立生成的首帧只提供视觉参考，不保证前一段末帧恰好等于下一张图；用反应镜头和剪辑点处理衔接。若需要严格连续续拍，须根据实际生成的末帧再更新下一首帧，不应在未看片时宣称已无缝连接。
