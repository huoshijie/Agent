# pilot002：空难前奏，原生音画版

替换旧25秒试片。六个连续段落默认剪辑49秒，采用各镜头不同长度；生成约50.83秒，留少量尾部余量。内容是“飞往北京途中，颠簸从普通变得让人不安”，不是完整空难，也不是完整第一集。十分钟剧本仍需后续拍摄与剪辑。

## 参数与剧情

| 镜头 | 内容 | 生成帧数／时长 | 默认剪入 | 原生声音重点 |
| --- | --- | --- | --- | --- |
| p01 | 颠簸打断阅读：身体晃动、纸滑、按住、抬头 | 226／9.42秒 | 9秒 | 引擎、结构闷响、桌板响、纸摩擦 |
| p02 | 扶住晃动水杯，放进独立杯托 | 209／8.71秒 | 8.5秒 | 水声、杯底轻撞、杯托接触声 |
| p03 | 邻座抬眼、与男主对视、看向前方 | 226／9.42秒 | 9秒 | 座椅响、吸气、远处短促惊呼 |
| p04 | 把文件夹送入包里，收好并坐直 | 175／7.29秒 | 7秒 | 资料和布料摩擦、机舱零星振动 |
| p05 | 收起空桌板并扣好锁扣，手移回扶手 | 158／6.58秒 | 6.5秒 | 铰链、锁扣咔哒、低沉振动 |
| p06 | 更强一次晃动，紧抓扶手、呼吸急促 | 226／9.42秒 | 9秒 | 更强结构声、座椅响、乘客惊呼、呼吸 |

全部1344×768、24FPS、FastH3四步。最长226帧是下一轮测试目标，不保证本机成功，不把9.42秒当作模型能力上限。没有更改mmh3矩阵元素保护，也没有盲目增加FastH3步数。

英文音画提示词采用首帧指令、integrated_multimodal_description、overall_soundscape和non_diegetic_music字段，描述动作的开始、发展、反应及同步声音。英文描述不要求英文发音：本轮只生成非语言反应、环境和动作音效，不要求可辨识对白或模型旁白；中文画外音后期加入。模型仍可能不服从，需试听审核。

五张首帧复用同一角色和机舱的既有资产，结尾p06用imagegen基于机舱主图新编辑，能看见脸和双手；桌板已关、杯子在独立杯托。first-frames.html可一次预览。原始用户照片未新增到仓库；图像来源和哈希见image-generation.json，实际图像提示词在各镜头目录，视频输出尺寸由shots.json控制。

## 在Mac mini执行

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
# 开发Mac提交推送后，再同步；本机有改动先检查git status
git pull
source .venv/bin/activate
bash scripts/pilot.sh plan
bash scripts/pilot.sh generate p01
```

用原来安装requirements.txt的环境即可，没有增加依赖。先听p01原声：动作需要有发展，声音需与画面对应，不能仅是静止图加噪声。切勿用播放器静音状态判断模型没生成声音。

批量与成片：

合并为一个shell文件的后台入口：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
nohup bash scripts/pilot-all.sh > pilot-nohup.log 2>&1 < /dev/null &
tail -f pilot-nohup.log
```

自动选择当前虚拟环境或仓库.venv，依次执行下列全部步骤；自动保持唤醒，失败即停。按Ctrl+C退出tail不会停止后台流程。重开终端后仍可用同一路径查看日志；完整日志和status.txt位于本版输出根的workflows/日期时间-PID/。不要重复启动同一任务。断开远程连接通常不影响nohup进程，电脑关机或重启会中止运行。

只需重做后期时加--skip-generation；可加--rate 170或--voice "完整声音名"。脚本不自动git pull或安装依赖，首次前须准备好requirements.txt和本机普通话声音。--dry-run只显示命令，不生成、不创建输出目录。依次手动执行的等价命令如下：

```bash
bash scripts/pilot.sh generate-all
bash scripts/pilot.sh collect
bash scripts/pilot.sh assemble
bash scripts/pilot.sh finish --no-narration
bash scripts/pilot.sh finish
```

generate-all从p01开始，失败即停。可以只generate剩下的镜头避免重复；重生成一个镜头后再collect、assemble、finish。collect仅选择当前图片哈希、提示词和参数完全一致的最新成功版本，不代表审核通过。也可单独收集／预览p01：

```bash
bash scripts/pilot.sh collect --shots p01
bash scripts/pilot.sh assemble --shots p01
```

部分预览不能直接进入全集finish；finish要求当前六镜头完整报告。人工指定选片及按帧截取：

```bash
# 占位路径需换成终端实际打印的原片路径
bash scripts/pilot.sh select p02 "/实际目录/p02_1344x768_209f_4steps.mp4" --start 0.1 --duration 8.5
```

## 声音和字幕

assemble按画面起点和长度提取H3原生立体声音轨，接缝15毫秒淡化避免爆音。音轨缺失、长度明显不足、全静音都会报错。原生音轨听着不合格就重新生成；脚本无法自动从错误英文中分离出干净环境声。

finish默认保留H3原声、加六句中文画外旁白和可见字幕，额外低音量合成底噪只负责跨镜头连续性。说旁白时原声降到55%，说完恢复；不会把所有原声删除。--no-narration关闭say配音，只加字幕和轻底噪，可以对比H3本来的声音。

sound/timeline.json使用shot、offset、until表达“本镜头内第几秒说什么”；合成时读取edit-report.json中实际帧数自动计算全片时长和字幕绝对位置。如果改短某镜头导致旁白放不下，会提示调整该句。改变选片起点可能改变动作发生时刻，仍需人工同步旁白内容，不能仅凭字幕存在判断叙事正确。

默认系统语速160，自动最多提速25%，不截断句子。查看或指定本机已有普通话声音：

```bash
bash scripts/pilot.sh finish --plan
bash scripts/pilot.sh finish --list-voices
bash scripts/pilot.sh finish --rate 170
# 仅在列表确实有该名称时指定
bash scripts/pilot.sh finish --voice "Eddy (中文（中国大陆）)"
```

系统声音情绪表现有限，仅作旁白节奏版本；不克隆用户声音，不调用云端语音API。两台Mac的同名声音读速可能不同，普通话资源缺失时在Mac mini系统设置下载。字幕为按句显示，使用系统黑体以避免部分Mac默认字体无法读取；不是逐字高亮。字幕已烧录，不要再叠加外部SRT。

## 实际目录和排查

- 开发Mac代码：`/Users/huoshijie/Documents/git/Agent`
- Mac mini代码：`/Users/apple/Documents/qinchaohuangdi/Agent`
- Mac mini模型：`/Users/apple/Documents/git/mmh3`
- 原片：`/Users/apple/Documents/qinchaohuangdi/video/qing-…/`
- 本版输出根：`/Users/apple/Documents/qinchaohuangdi/video/穿越清朝当皇帝/ep001-pilot002/`
- 选片：输出根的selected.local.json。
- 粗剪：edit-…/rough-cut.mp4（有原声）、native.wav、edit-report.json。
- 成片：sound-…/sample.mp4、native.wav、narration.wav、mix.wav、subtitles.srt、subtitles.ass、speech/、timeline.used.json、finish-report.json、finish.log。

finish可用--input指定粗剪完整路径，旁边须有当前版本的edit-report.json；无法套用旧25秒粗剪。部分片段、过期配置或错误顺序会被拒绝。

原片、粗剪和历次成片均不覆盖。旧pilot001仓库目录已删除，旧输出留在磁盘但新版不会自动使用。测试使用合成片和模拟数据，不代替Mac mini实际H3验证。

生成错误看qing批次的request.json、events.jsonl与mmh3 server.log；配音、混音和字幕错误看终端打印的finish.log；拼接缺原声时终端会打印源文件和FFmpeg解码错误。完整目录说明见仓库根的目录与排查.md。
