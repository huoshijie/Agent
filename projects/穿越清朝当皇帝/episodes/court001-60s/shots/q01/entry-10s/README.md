# q01 新版上朝单镜测试

本目录是独立测试包。旧 q01 和 `court60.sh` 的整集清单保持原状；确认新版效果后再替换整集镜头。

## 剧本和声音

| 时间 | 画面与声音 |
|---|---|
| 0–1.2秒 | 六名官员站立，走最后一步入班；鞋底、衣料声。 |
| 1.2–2.5秒 | 依次停步、屈膝跪下，保留自然的轻微错落。 |
| 2.5–4.9秒 | 群臣面向高位慈禧，齐声“老佛爷万岁万岁万万岁！”；出现“慈禧皇太后”名牌。 |
| 4.9–5.1秒 | 留一小段呼号间隙。 |
| 5.1–7.6秒 | 群臣微调视线向光绪，齐声“皇上万岁万岁万万岁！”；出现“光绪皇帝”名牌。 |
| 7.6–8秒 | 保持跪姿，两位主角保持端坐，余音回响。 |

这是架空历史影视调度。一个连续全景，缓慢微推；慈禧右侧高位、光绪左侧低位，全程不说话。只用一张首帧，通过multipart的 `first-frame` 字段上传，prompt中的 `<Picture 1>` 对应这张图片，并非让模型读取本机路径。

`video-prompt.en.txt` 使用H3的图像引用引言、`integrated_multimodal_description`、`overall_soundscape`、`non_diegetic_music` 结构；中文对白使用 `<d>[Chinese] ...</d>`。结构参考 [H3 prompt skill](https://github.com/MiniMax-AI/MiniMax-H3/tree/main/skills/h3-prompt-writing)。

对白、环境声、低沉鼓点、钟磬配乐均请求 H3 原生生成；不调用TTS、不额外铺音乐。器乐无人声只约束配乐，群臣中文呼号保留。模型不保证逐字、节奏和音乐配比完全符合要求，必须听原片验收。字幕和名牌由FFmpeg叠加，不让视频模型画中文字。

## Mac mini 运行

先将本次新增文件同步至Mac mini仓库；在仓库根目录执行：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
bash scripts/q01-entry.sh --plan
nohup bash scripts/q01-entry.sh > q01-entry-nohup.log 2>&1 < /dev/null &
tail -f q01-entry-nohup.log
```

Shell自动使用 `PILOT_PYTHON`、当前虚拟环境、仓库 `.venv` 或PATH中的python3，依次择一。依赖沿用根目录 `requirements.txt`；缺少时用同一个Python安装。沿用 `config.local.json`、`MMH3_DIR`、`OUTPUT_ROOT` 和 `MMH3_PORT`。服务繁忙会退出，不取消已有任务。不要多次后台启动同一测试。

固定800P：模型画布和成片均为1408×800（接近16:9，宽高为32的倍数），192帧/24FPS，实际8秒；不裁剪，保留全部帧和原生音轨。使用FastH3补丁4步。800P约10秒已报错，本轮缩短到8秒，尚未验证能否成功，仍可能触发 packed matrix shape mismatch；不会自动降档或缩短时长。

## 输出与排查

默认在 `OUTPUT_ROOT/穿越清朝当皇帝/court001-q01-entry/时间戳-随机值/` 新建目录；日志会打印绝对路径。可用 `--output /绝对路径/新目录`，要求目录不存在。

- `raw.mp4`：原始H3结果，有原生声音，无后期叠字。
- `sample-800p.mp4`：最终800P样片，带两个名牌和两句字幕，保留原生音轨。
- `submitted.json`、`events.jsonl`：任务ID和服务状态，提交只进行一次，失败不自动重试。
- `request.json`、首帧、prompt、spec副本：复现实验参数与输入哈希。
- `overlay.ass`、`expected-dialogue.srt`：后期叠字；SRT只是按剧本估计的对白，不是音频转写。
- `finish.log`、`ffmpeg-command.json`：合成日志；`result.json`：最终状态或错误。

名牌位置是固定屏幕坐标，不是人脸追踪。编辑本目录 `spec.json` 的 `overlays` 时间与坐标可调字幕，不需要重新推理。试听后如对白偏移，调整时间再执行：

```bash
bash scripts/q01-entry.sh --finish '/绝对路径/上次输出目录/raw.mp4'
```

会创建新的输出目录，保留原片。合成依赖FFmpeg的libass和中文字体Heiti SC；缺字或合成失败查看 `finish.log`。如果H3没说对对白，改字幕不能修复音频，需要改prompt重测。开发Mac只检查脚本、参数与素材，不执行Mac mini推理。

目录名 `entry-10s` 为原路径，沿用以兼容Shell入口；当前实际参数以spec.json为准：800P、8秒。
