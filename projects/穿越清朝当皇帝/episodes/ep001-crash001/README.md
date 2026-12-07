# crash001：夜航尽头（10分钟空难扩展版）

本版是12场、81镜、600秒的制作包。剧本、逐镜H3提示词与首帧已制作；H3视频尚未在Mac mini上验证。它是小说开场的剧情扩写，结尾为撞山与大火。天气、无线电与操纵异常属于虚构安排，不是航空事故技术结论。

## 目录与入口

- 开发Mac代码：`/Users/huoshijie/Documents/git/Agent`
- Mac mini代码：`/Users/apple/Documents/qinchaohuangdi/Agent`
- Mac mini推理程序和模型：`/Users/apple/Documents/git/mmh3`
- 当前制作包：`projects/穿越清朝当皇帝/episodes/ep001-crash001/`
- 入口：仓库根目录的`crash10.py`，Shell包装为`scripts/crash10.sh`
- 剧情与逐镜动作：[剧本与分镜.md](剧本与分镜.md)；时间表：[场次总览.md](场次总览.md)
- [first-frames.html](first-frames.html)：本地打开查看所有独立首帧及其使用镜头。
- `assets/<素材ID>/first-frame.png`：共享开场素材；相邻景别和情绪阶段有独立图，同一素材可用于多个同开场镜头。
- `assets/<素材ID>/image-prompt.used.txt`：该图片实际使用的生成/编辑提示词。
- `shots/c001/`至`shots/c081/`：每镜独立的英文执行提示词与中文导演稿。
- `shots.json`：逐镜生成参数和剪辑时间；`scenes.json`：场次与镜头分组。
- `image-generation.json`：图片来源、尺寸、哈希、参考图来源。
- `sound/plan.json`：角色声音描述、预期台词和原生音效要求。

旧storm001、pilot002、h3-lab001不改动；`episode.py`原默认入口仍为pilot002。本版必须使用crash10入口，或显式指定本版`--episode`。

## 先检查与测试一场

开发Mac提交推送之后，在Mac mini同步。不要在已有任务运行时启动另一批：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
git pull
bash scripts/crash10.sh check
bash scripts/crash10.sh plan
# A01为45秒、6镜：普通夜航、女友语音与男主回应
nohup bash scripts/crash10.sh scene A01 > crash10-A01-nohup.log 2>&1 < /dev/null &
tail -f crash10-A01-nohup.log
```

`scene A01`会依次生成本场6镜、收集当前参数对应的最新原片，再保留H3原声拼接。失败立即停止。A05（50秒）集中检查男主和邻座的恐惧，A09（55秒）检查下坠与母子反应，A12（45秒）检查撞山、大火和结尾。如果直接测试后面一场，理解上需要参考前面的剧本，但不要求已生成前面视频。

```bash
bash scripts/crash10.sh scene A05 --dry-run
nohup bash scripts/crash10.sh scene A05 > crash10-A05-nohup.log 2>&1 < /dev/null &
```

全片需要81次H3推理，生成成功不等于表演或声音合格。建议先看一场，再决定是否整批运行。不估计未经实测的总耗时。

## 整片、续跑与人工选片

```bash
# 全部81镜：检查→逐镜生成→收集→拼接；会重新生成已有镜头
nohup bash scripts/crash10.sh all > crash10-all-nohup.log 2>&1 < /dev/null &
# 已有匹配原片：只收集并拼接整片
bash scripts/crash10.sh all --skip-generation
# 本场原片已齐全时，只重做本场拼接
bash scripts/crash10.sh scene A05 --skip-generation
# 只补某个失败/不满意镜头
bash scripts/crash10.sh generate c027
bash scripts/crash10.sh collect --shots c027
bash scripts/crash10.sh assemble --shots c026 c027 c028 c029 c030 c031 c032
```

脚本不自动断点重试。若一场在中间失败，已经成功的原片会保留，可逐镜`generate`补余下镜头，再用`scene Axx --skip-generation`。不要为续跑直接重启`all`，否则会从c001重新生成。

`collect`只代表选择“图片、提示词、参数和种子一致的最新成功结果”，不是质量判断。重复collect会覆盖该范围内的手工选片记录。若要人工指定版本：

```bash
bash scripts/crash10.sh select c027 /绝对路径/满意的原片.mp4
# 人工选片之后直接assemble；不要再用all/scene重做collect
bash scripts/crash10.sh assemble --shots c026 c027 c028 c029 c030 c031 c032
```

Shell沿用当前虚拟环境或仓库`.venv`，也支持`PILOT_PYTHON=/Python绝对路径`。依赖仍是`requirements.txt`中的imageio-ffmpeg，不增加包。脚本使用caffeinate防空闲睡眠，不自动安装软件、拉取Git或杀服务。后台任务不要重复启动。

## 输出与排查

默认原片仍存于`/Users/apple/Documents/qinchaohuangdi/video/qing-日期时间-随机后缀/`。

本版输出根目录：`/Users/apple/Documents/qinchaohuangdi/video/穿越清朝当皇帝/ep001-crash001/`，如果`config.local.json`修改过output_root则随之变化。

- `workflows/<时间-随机后缀>/workflow.log`：逐步骤日志。
- `workflows/.../status.json`：阶段、退出码和镜头列表。
- `workflows/.../inputs/`：启动时的镜头参数与本批图片/提示词快照，用于排查；运行期间请勿修改输入，实际请求记录也保存在原片目录。
- `selected.local.json`：本机选片，场次共用本版记录；按场拼接只取所选场次。
- `edit-.../rough-cut.mp4`：原声粗剪，终端打印完整路径。
- `edit-.../edit-report.json`：实际剪辑帧数、来源与哈希；日志和原片是检查实际结果的依据。

`all --dry-run`或`scene A05 --dry-run`只打印命令；`check`才实际检查图片、H3字段、600秒计划与FFmpeg。真实推理仍复用原8833服务，忙碌时按现有后端规则报错，不自动杀任务。

## 提示词与首帧规则

视频沿用官方[h3-prompt-writing](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/SKILL.md)和[英文基础说明](https://github.com/MiniMax-AI/MiniMax-H3/blob/main/skills/h3-prompt-writing/references/base-en.txt)中的I2VA形式：0秒引用`<Picture 1>`，然后依次使用`integrated_multimodal_description`、`overall_soundscape`、`non_diegetic_music`。主描述用英文，台词保留中文并用`<d>[Chinese] …</d>`标记；每镜只安排一个说话人。

图片是0秒开场，H3需从这个姿态继续动作；它不是“只参考长相”的素材。静态图片由本次图像工具生成/编辑，沿用已有图作为身份参考；静态图提示词描述可见状态，不套用视频专用三字段。先前storm001部分素材复用，其来源在image-generation.json中标明。复用一张图的多个镜头仍可能看起来重置，因此必须检查实际开头和剪辑衔接，必要时重做首帧。

人物表演分为放松、警觉、受惊、恐惧、失控与含泪等阶段。近景强调眼神、内眉、下颌、嘴唇、呼吸，邻座与母子有能看清脸的独立画面；后排只有头部露出的镜头，只要求可见头肩动作，不要求遮挡区出现表情或手势。

连续性：男主窗在画面右侧，邻座在左；男主看左、邻座看右。A06通过时间省略收好桌板资料，此后中景使用桌板已关闭的hero-braced。衣服和座位保持一致。撞山镜头首帧为接触前状态，后续大火使用已燃残骸开场；不把火灾图当作撞击前的画面。

统一1344×768、24FPS、FastH3四步；每镜5–8秒剪辑预算，按17n+5取足生成帧数，最长192帧，避开当前243帧的已知矩阵元素上限。全部保留段共14400帧。时长、动作、对白是生成目标；模型不保证逐字、逐帧遵从。

## 声音与字幕的实际范围

这一版环境声、非语言反应、对白和女友记忆声都请求H3原生生成。FFmpeg负责按同一时间段剪切、保留和拼接音轨，不创造角色声音。每个角色使用固定S1–S8描述，但不同推理间音色仍可能漂移。飞机外景强调风、雨、引擎，机舱强调封闭引擎底、呼吸、桌板/座椅声，驾驶舱强调雨、接收机杂音与非语言警告音，撞击后转为火、雨和远雷。

TTS只有`enabled: false`的预留配置，本期没有接入独立语音模型，也不调用旧finish_pilot.py。`non_diegetic_music: N/A`，不加配乐。`sound/subtitles.expected.srt`只是台词与预计位置草稿，没有根据实际音轨识别或对齐，不能当作真实转录；本入口不会自动烧录它。先听实际中文是否正确，再定字幕和是否补录。

先验收一场的脸部表现、动作推进、中文、口型、环境声、景别衔接，再扩大生成范围。若原生音频随机说英文，或画面动作偏离，需选其他take/重写该镜；不会用错误字幕掩盖问题。
