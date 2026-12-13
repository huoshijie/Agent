# q01 正面首帧 + Remotion 上朝测试

当前流程：新首帧和H3提示词 → 本机mmh3生成raw.mp4 → Remotion合成人物名牌和对白 → MP4。不再调用手写FFmpeg合成命令，不需要此流程安装Python的imageio-ffmpeg；Remotion内部管理自己的浏览器和编码组件。其他集数的旧FFmpeg流程未修改。

目录名entry-10s沿用原路径，当前实际是800P（1408×800）、192帧/24FPS、8秒、FastH3四步。此前800P/8秒出现GPU内存不足，切换Remotion不会减少H3推理内存；可先看静态包装预览或给已有原片做后期。

## 文件职责

- `first-frame-identity-v4.png`：当前选用首帧，慈禧、成年光绪正面，两侧脸颊和双眼可见。原来的first-frame.png仍保留供比较，不再传给H3。
- `image-generation.json`、`image-prompt-frontal-v3.en.txt`：新图参考来源、实际生成提示词、尺寸、SHA256。
- `video-prompt.en.txt`：H3 I2VA提示词，固定机位；两位主角端坐、不转头；只让官员落位、跪拜、先后请安。强化生成画面全程无字，不能保证模型完全遵守。
- `spec.json`：生成尺寸、帧数、字幕时间、固定名牌位置。调样式和坐标不需重新生成视频。
- `run.py`：复用仓库mmh3客户端，提交一次、保存原片、调用Remotion，记录任务与渲染日志。
- 根目录 `video-renderer/src/index.tsx`：React画面模板，竖排名牌、对白、淡入淡出。
- 根目录 `video-renderer/render.mjs`：Remotion本地渲染入口、输入输出元数据检查，单并发减少后期内存。
- 根目录 `video-renderer/package.json` 和 `package-lock.json`：锁定Node依赖；不上传node_modules。
- 根目录 `scripts/q01-entry.sh`：统一Shell入口。

## Mac mini首次安装

先同步代码和新图片，再安装Node.js 22或更新版本（包含npm）。检查：

```bash
node --version
npm --version
cd /Users/apple/Documents/qinchaohuangdi/Agent
bash scripts/q01-entry.sh --setup
```

setup通过npm ci安装锁定依赖，并下载Remotion渲染浏览器。首次安装需要联网；之后本地渲染不调用云端视频或配音API。Shell依次选择PILOT_PYTHON、当前Python虚拟环境、仓库.venv或PATH中的python3。配置沿用config.local.json、MMH3_DIR、OUTPUT_ROOT、MMH3_PORT。

## 先看Remotion包装（不跑H3）

```bash
bash scripts/q01-entry.sh --preview
```

生成8秒 `preview-static-remotion.mp4` 和 `overlay-preview.png`，底图为新首帧，有明显“静态底图、无H3声音”标注。此项只验证包装，不表示上朝动作已经生成。

## 完整生成

```bash
bash scripts/q01-entry.sh --plan
nohup bash scripts/q01-entry.sh > q01-remotion-nohup.log 2>&1 < /dev/null &
tail -f q01-remotion-nohup.log
```

默认按计划叠人物名牌和对白。输出路径在日志中打印，默认位于OUTPUT_ROOT/穿越清朝当皇帝/court001-q01-entry/时间戳-随机值。服务忙则不提交，不自动重试POST，不会自动停止任务。停止服务可用仓库scripts/restart-mmh3.sh，但重启会中断现有生成。

## 给已有原片叠字

原片必须是1408×800、24FPS、8秒，包含H3音轨。不需要再次推理：

```bash
bash scripts/q01-entry.sh --finish '/绝对路径/已有目录/raw.mp4'
```

如果H3已经生成画面对白字幕，只叠人物名牌，避免重复：

```bash
bash scripts/q01-entry.sh --names-only --finish '/绝对路径/已有目录/raw.mp4'
```

必须输入raw.mp4，不能输入已经叠字的sample，否则会重复名牌。--names-only不能删除原片已经画进去的字。旧原片构图可能不同，需调整spec.json名牌坐标；新默认坐标针对宽景v3/v4首帧，固定屏幕位置，不追踪头部。对白的起止仍按剧本预设，未经ASR校时；已有原片应先试听再调字幕时间。

## 成片样式和声音

人物名牌为24px标准宋体浅金色竖排“慈禧皇太后”“光绪皇帝”，脸部屏幕左侧，无底板、无边框、无装饰线，淡入淡出。对白底部居中白字黑描边。字体使用macOS的PingFang SC/Heiti SC；原片无字幕时默认后期统一制作。

群臣请安、宫殿环境声、低鼓点与稀疏钟磬全部请求H3原生生成，Remotion仅播放原片一次，不叠旁白、TTS或第二份音轨；导出时重新编码音频，非逐字节复制。静态预览无音轨。音乐的无人声要求只约束配乐，不抑制群臣呼号。

## 输出与排查

- `raw.mp4`：完整H3原片。
- `sample-800p-remotion.mp4`：Remotion正式成片，8秒，含原片声音。
- `preview-static-remotion.mp4`：仅--preview生成，静态底图无声音。
- `overlay-preview.png`：第6秒的叠字截图。
- `spec.json`、`remotion-props.json`、输入首图、prompt、哈希：复现本次渲染；captions使用Caption JSON字段，但当前不是语音识别转写。
- `submitted.json`、`events.jsonl`：H3任务ID、状态与错误。
- `finish.log`、`render-command.json`、`remotion-result.json`、`result.json`：渲染日志、命令、成片元数据及整体状态。
- `source-metadata.json`：正式原片的尺寸、FPS、时长、音轨检查结果。

渲染失败会保留原片和日志，不自动回退到FFmpeg合成。内部临时Web素材和bundle仅在成功后清理。元数据校验检查尺寸、FPS和时长，不等同于逐帧语义质量验收。

## 实现参考

使用Remotion官方 [remotion-best-practices Skill](https://github.com/remotion-dev/skills/blob/main/skills/remotion-best-practices/SKILL.md) 和官方API。Shell/JSON为主要操作方式，动态配置来自spec，不依赖画布。

frontal-v2为被否决的构图，不再选用；v3基于原宽景仅调整脸部朝向。

v4以v3宽景为底，按两张原始人像修正面部；现由spec.json选用。

人物名牌最新样式：Songti SC/宋体，常规字重，竖排24px，无底板边框；坐标上移到人物脸部左侧空隙，避免覆盖前景大臣。对白样式不变。

## 字幕统一由后期制作

正常生成不使用--names-only：H3只生成摄影画面、对白音轨、环境声和配乐；Remotion统一添加对白字幕及人物名称。prompt不再讲述“后期将添加字幕”的流程，只保留简短的无字画面限制；中文<d>内容仍作为声音台词，不能为了去字幕删掉对白。

原片是否真正无字仍需验收，当前没有自动检测或去除H3画面文字的步骤。若raw.mp4仍有内嵌字幕，不能将叠了第二套字的结果作为最终版本；优先重新生成干净原片，或另行处理该区域。--names-only仅作为保留原片字幕时的旧素材兼容选项，不是默认制作方案。对白时间仍需根据实际音频校准，本次并未接入ASR。

## 统一分辨率策略（当前）

本镜使用resolution_requested=auto，每次启动读取根目录profiles/resolution-duration.json：≤4秒1080P、≤8秒800P、≤10秒768P、≤12秒640P、≤15秒576P；按请求秒数选档。旧的帧数验证阈值仅保留为证据，不再决定自动档位。
