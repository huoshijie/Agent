# storm001：雷雨夜航60秒

当前版本storm001-v1。新增独立项目，不改h3-lab001 A/B/C、旧pilot002、episode.py默认入口或现有模型。

## 文件与机器

开发Mac：`/Users/huoshijie/Documents/git/Agent`。本版目录：`projects/穿越清朝当皇帝/episodes/ep001-storm001`。

Mac mini代码目录：`/Users/apple/Documents/qinchaohuangdi/Agent`。mmh3：`/Users/apple/Documents/git/mmh3`。

本版素材已包含8张首帧及完整图片提示词；一张飞机外景、一张驾驶舱为新生成，其余以已看过的相应图片为参考生成。客舱男主参考h3-lab001，改为夜间。参见image-generation.json；图片由内置imagegen生成，Mac mini只负责运行H3视频。未部署文生图模型。

## 内容

参见分镜总览.md与各shots/sXX/导演稿.zh.md。原生音画共8镜，生成约61.17秒，裁剪拼接60秒（1440帧），1344×768、24FPS、FastH3四步、seed42。最长192帧；沿用原INT8模型，不触及已知243帧上限。

夜航→近处闪电→通信中断→客舱受惊→操纵异常→外景侧倾→更重颠簸→飞机消失于雷雨云中。虚构故障链；不在本分钟内坠毁。

## 同步后先检查与试生成第一镜

开发Mac提交推送以后，在Mac mini执行：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
git pull
bash scripts/storm60.sh check
bash scripts/storm60.sh plan
nohup bash scripts/storm60.sh generate s01 > storm60-nohup.log 2>&1 < /dev/null &
tail -f storm60-nohup.log
```

check检查八张图片及其哈希、提示词、60秒计划和FFmpeg，不下载、不启动H3。已有requirements.txt依赖即可，不需要say声音或新的TTS依赖。先确认s01飞机在动、雷光短暂、夜景可见、没有随机人声。

## 全部生成并自动拼接

确认服务没有其他任务后执行一条命令：

```bash
nohup bash scripts/storm60.sh all > storm60-nohup.log 2>&1 < /dev/null &
tail -f storm60-nohup.log
```

all会从s01开始重新生成全部8镜，检查→计划→顺序生成→显式收集最新匹配原片→60秒原声拼接，失败即停，不自动重抽或杀任务。不叠加系统旁白、后期音乐、音效或未核对字幕。

已有合格s01、不想重生成它时，可按顺序生成其余镜头：

```bash
nohup bash -c 'set -e; for shot in s02 s03 s04 s05 s06 s07 s08; do bash scripts/storm60.sh generate "$shot"; done; bash scripts/storm60.sh all --skip-generation' > storm60-nohup.log 2>&1 < /dev/null &
```

已有本版全部匹配原片、只重做收集与拼接：

```bash
bash scripts/storm60.sh all --skip-generation
```

也可单独使用generate s03、collect、select s03 /绝对路径/take.mp4、assemble。collect会显式选取“当前图片/提示词/参数匹配的最新成功原片”，不是选取画面质量最高的片；手动select以后只运行assemble，避免collect再次覆盖选择。

## 输出与排查

- 每条原片和请求日志：`/Users/apple/Documents/qinchaohuangdi/video/qing-日期时间-随机后缀/`。
- 本版选片与成片：`/Users/apple/Documents/qinchaohuangdi/video/穿越清朝当皇帝/ep001-storm001/`。
- 一键流程日志和阶段状态：上述本版目录的`workflows/日期时间-PID/workflow.log`、`status.txt`及输入快照。
- 合成结果：`edit-日期时间-随机后缀/rough-cut.mp4`，保留H3原声，60秒；同目录native.wav和edit-report.json记录来源、哈希及剪辑帧数。
- 常驻服务：`video/.mmh3-server-8833/server.log`；status.sh、stop-server.sh仍管理原8833服务。
- Ctrl+C退出tail不会停止后台生成；生成客户端停止后服务任务也可能继续。不要同时启动两份生成。

片段音色、天气和空间需人工看听；将观察写入review.md。若无线电变随机英文、飞机变形或背景不动，先修单镜，不靠旁白盖掉。原声拼接接缝只有15毫秒防爆音淡入淡出，还没有跨镜连续环境音或复杂混音。

## 后续接口

sound/plan.json预留post_tts配置位置，当前enabled=false、backend=null，没有接入TTS引擎。只记录三句预期对白及时间窗，不冒充实际识别结果，不自动烧字幕。后续增加独立配音、混音和已校对字幕时可沿用本版镜头编号与相对时间。
