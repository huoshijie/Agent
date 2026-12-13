# TXT纯文生视频

Shell入口：`scripts/text-to-video.sh`；实现：根目录`text_to_video.py`；示例：`examples/text-to-video.txt`。复用本机mmh3的8833常驻服务、FastH3四步补丁和requirements.txt里的imageio-ffmpeg，不增加依赖、不改旧分集入口。

在Mac mini同步新文件后，先预览3秒测试：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
bash scripts/text-to-video.sh --text-file examples/text-to-video.txt --seconds 3 --plan
```

实际生成：

```bash
bash scripts/text-to-video.sh --text-file /Users/apple/Documents/我的提示词.txt --seconds 3
```

默认`--resolution auto`读取`profiles/resolution-duration.json`，按用户确认的请求时长区间选档，文生与图生相同；完整规则见[统一配置说明](resolution-policy.md)。3秒仍会选择1920×1080。mmh3画布宽高须为32的倍数，所以请求1920×1088生成，再用FFmpeg上下各裁4像素；不从低分辨率放大。请求时长按17n+5补足生成帧，输出保留完整生成时长，不再截掉尾部。例如5秒请求输出124帧，约5.167秒。不会把8秒请求静默缩成3秒。较长或1080p任务可能触发旧mmh3矩阵上限、内存不足或很慢，先测3秒；脚本没有修复底层限制。

参数：

|参数|含义|
|---|---|
|`--text-file`|必填，UTF-8 TXT，支持中文、空格路径与UTF-8 BOM|
|`--seconds`|必填，请求时长3–15秒；输出保留补齐后的完整生成时长，范围内不代表硬件或当前mmh3一定能运行|
|`--resolution`|默认auto；可手动指定1080p、800p、768p、720p、640p、576p。手动模式保持原有行为，不按配置拒绝超范围测试|
|`--resolution-profile`|自动区间和手动尺寸共用；默认profiles/resolution-duration.json，相对路径以仓库为准|
|`--seed`|默认42|
|`--output-dir`|可选结果父目录，每次在其中建立独立子目录|
|`--config`|沿用h3_runner的本机配置，默认config.local.json或config.example.json|
|`--plan`|只显示实际请求提示词、生成尺寸/帧数和最终尺寸/时长，不调用服务或FFmpeg|

TXT和output-dir的相对路径以启动命令时的当前目录为准。Shell自动选当前虚拟环境、仓库.venv或PATH的python3，也支持PILOT_PYTHON指定解释器。

可以填写一段普通场景描述（中文或英文）；程序只加固定H3三字段包装，不调用额外语言模型、不翻译、不把小说自动拆镜。若TXT已经有完整三字段，原样发送其内容，时序需与seconds匹配。纯文生视频不上传图片，不能保留`<Picture 1>`等媒体引用。不要把整章故事当作3秒镜头，人物身份一致性也没有首帧约束。

默认普通文本不添加旁白或配乐。结构化TXT里可自行写中文台词及`<d>[Chinese] …</d>`，H3原生生成声音；脚本不做TTS、不烧录字幕，台词和音色仍需实际看听。

后台示例：

```bash
mkdir -p /Users/apple/Documents/qinchaohuangdi/video
nohup bash scripts/text-to-video.sh --text-file /Users/apple/Documents/我的提示词.txt --seconds 3 > /Users/apple/Documents/qinchaohuangdi/video/text-to-video-nohup.log 2>&1 < /dev/null &
tail -f /Users/apple/Documents/qinchaohuangdi/video/text-to-video-nohup.log
```

结果默认在本机output_root下的`text-to-video/日期时间-随机后缀/`：input.txt（输入快照）、prompt.used.txt（实际提示词）、request.json（参数）、events.jsonl（服务进度）、result.json（任务ID/状态/错误）、raw.mp4（原片）、ffmpeg.log（裁剪编码日志）、video.mp4（成功校验的最终文件）。终端打印完整目录。不会覆盖已有输出；失败保留原片与日志，不自动重试POST。断开连接或中止客户端后，已提交的任务可能仍在服务中执行。

FFmpeg依赖在提交任务前检查；服务忙碌时停止，不自动杀任务。首次服务未启动时沿用现有启动方式，mmh3目录来自本机配置。旧版mmh3需要实际测试接口兼容性；不能因最新上游支持就宣称你的旧二进制已验证。

依据：[mmh3服务接口](https://github.com/mmh3-org/mmh3/blob/master/docs/server.md)、[尺寸及帧数说明](https://github.com/mmh3-org/mmh3/blob/master/docs/usage.md)。

## 按时长自动选档

以下对应整数秒请求；小数秒会先按24FPS对齐，再按17n+5补足生成帧，因此真正判断依据是帧数：

|文生视频请求时长|自动输出|
|---|---|
|3–4秒|1080P，1920×1080|
|＞4–8秒|800P，1408×800|
|＞8–10秒|768P，1344×768|
|11–12秒|640P，1152×640|
|13–15秒|576P，1024×576|

上述为指定制作策略，不等同实测稳定性；旧实测证据保存于profiles/resolution-duration-evidence.json。800P八秒曾内存不足，768P十秒曾触发矩阵上限。

```bash
# 自动选择640P，保留294帧，输出约12.25秒
bash scripts/text-to-video.sh --text-file examples/text-to-video.txt --seconds 12
# 先看实际选择、生成帧数和输出尺寸，不提交任务
bash scripts/text-to-video.sh --text-file examples/text-to-video.txt --seconds 12 --plan
# 手动指定档位，保留用于边界实验
bash scripts/text-to-video.sh --text-file examples/text-to-video.txt --seconds 6 --resolution 1080p
```

不会为提高分辨率自动缩短你指定的时长。超出脚本3–15秒范围或没有符合配置的档位时直接报错，不盲目提交。显式固定分辨率的night-test/test-duration-limits调用仍保持原来的尺寸和时长，避免自动选档影响边界测试。

计划和request.json会保存resolution_requested（auto或手动值）、实际resolution、crop和resolution_selection。auto的选择记录包含配置路径、SHA256及选中档位快照，方便回查。画面裁边使用配置中的起点；不截断时长、不通过改帧率缩短视频，原片保留。requested_seconds/requested_frames记录请求，output_seconds/output_frames与生成时长/帧数一致。这个配置是实测参考，不保证不同文本、首帧或软件版本下都成功，也不保证动作、台词质量；结构化TXT中的时间段仍需你写成匹配目标时长。

本次验证覆盖分档、帧数边界、模式过滤、裁剪参数、手动覆盖及--plan无提交行为；没有在开发Mac执行真实H3推理或FFmpeg编码。

## 完整时长输出

画面裁边与时长裁切分开：仍可把1920×1088上下裁边为1920×1080、1280×736裁边为1280×720，但不会截掉生成片尾。FFmpeg命令不再设置-t、-to、-frames:v或-shortest，也不通过-r重设帧率。生成帧数或帧率与计划不一致时直接报错，保留原片，不自动截断或补帧。

|请求秒数|输出计划帧数|完整输出计划秒数|
|---|---|---|
|3|73|3.0417|
|4|107|4.4583|
|5|124|5.1667|
|10|243|10.1250|
|12|294|12.2500|
|15|362|15.0833|

本次修改只改变text-to-video入口；旧分集脚本仍按各自剪辑计划拼接。新的后处理测试使用模拟解码元数据和编码命令，未在开发Mac执行真实H3推理或FFmpeg编码。
