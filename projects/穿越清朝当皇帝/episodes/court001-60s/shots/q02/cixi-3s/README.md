# 第二镜：慈禧问政（约3秒）

独立测试包，不覆盖原q02八秒版本，也未自动替换整集清单。画面从q01群臣请安切到慈禧单人胸像近景，她端坐不转头，朝殿下问：“众爱卿，有何事启奏？”

- 0–0.25秒：闭口端坐，视线向殿下。
- 0.25–2.75秒：完整问句，只说一次，爱卿后短暂停顿，嘴唇、下颌自然同步。
- 2.75–3.0417秒：闭口，等待答奏，不加入大臣回答。

默认按profiles/resolution-duration.json自动选图生视频档位：请求3秒选择1080P，模型画布1920×1088，24FPS，73帧（3.0417秒），FastH3四步。Remotion仅上下各裁4像素，成片1920×1080，不截时长。是摄影机切到近景，人物与座椅自然透视，不是在全景中放大人头。首帧参照慈禧原照与q01的v4形象，保留年龄、五官、服饰和晨光。生成模型仍可能改变人脸、台词或产生画面字，需看raw.mp4验收。

## Mac mini运行

先同步新图片、q02目录、scripts/q02-cixi.sh、修改的q01/run.py与video-renderer/render.mjs。复用现有mmh3和Remotion依赖：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
bash scripts/q02-cixi.sh --plan
nohup bash scripts/q02-cixi.sh > q02-cixi.log 2>&1 < /dev/null &
tail -f q02-cixi.log
```

首次未安装Remotion时先运行bash scripts/q02-cixi.sh --setup。Shell复用q01-entry.sh，用--shot-dir选择本包；q01仍默认800P八秒，不受本镜时长影响。

输出目录会打印，默认OUTPUT_ROOT/穿越清朝当皇帝/court001-q02-cixi/时间戳。raw.mp4是H3原片；sample-1080p-remotion.mp4是最终合成。台词、宫殿环境声、低音鼓/钟磬请求H3原生生成，没有额外TTS；Remotion只播放一次原音轨并重新编码。人物名用上一镜确认的无框24px宋体，置于脸部左侧空隙；对白为底部白字黑描边。字幕时间按剧本估计，未做ASR校时。

只验证包装，不跑H3，可运行bash scripts/q02-cixi.sh --preview。结果是静态底图、无声音，带明确预览标注，不代表H3动作已生成。

已有本镜原片需要重新叠字：bash scripts/q02-cixi.sh --finish '/绝对路径/raw.mp4'。不要传sample-1080p-remotion.mp4，否则会重复叠字。--names-only仅用于保留H3原生字幕的兼容模式，不能去除原片字。正常制作默认Remotion统一加字幕。

spec.json保存参数与字幕，video-prompt.en.txt为H3三段结构提示词，image-prompt.en.txt与image-generation.json保存首图来源和实际提示词。输出events.jsonl/finish.log/result.json分别可查推理状态、后期日志与最终结果；服务忙不会重复提交。实际推理需你在Mac mini运行。

人名及对白保留1408×800参考坐标，经Remotion按成片宽高缩放；无需重新做首帧。默认输出1080P，非把800P视频放大到1080P。第一镜的手动800P配置不随本次改变。

## 统一分辨率策略（当前）

本镜使用resolution_requested=auto，每次启动读取根目录profiles/resolution-duration.json：≤4秒1080P、≤8秒800P、≤10秒768P、≤12秒640P、≤15秒576P；按请求秒数选档。旧的帧数验证阈值仅保留为证据，不再决定自动档位。
