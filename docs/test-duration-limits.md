# 1080P、720P最长时长测试

入口：`scripts/test-duration-limits.sh`。默认后台顺序测试四组：文生1080P、文生720P、q02图生1080P、q02图生720P。每组从15秒向下逐整数秒试到3秒，首次生成并下载成功后停止该组。不是并行提交，不修改旧night-test.sh。

在Mac mini同步新文件后：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
bash scripts/test-duration-limits.sh --plan
bash scripts/test-duration-limits.sh
```

默认内部使用nohup和caffeinate，不需要另外加nohup。终端会打印本次结果目录与日志路径。`--foreground`可改为当前终端运行并同时保存日志。已有任务运行时会报忙碌并停止；连接异常不会自动重试提交。服务器明确报告某个时长生成失败，才继续缩短。

文生输入为`examples/text-to-video.txt`，图生输入为`projects/穿越清朝当皇帝/episodes/court001-60s/shots/q02/`的首帧和提示词；本批保存输入快照，统一seed=42、FastH3四步。同一模式使用同一输入。q02时间段会按原8秒镜头比例缩放，以适应短时长；中文台词保持不变，较短镜头可能说不完整，本轮不判断对白质量。

mmh3画布要求32的倍数，因此1080P档实际测试1920×1088，720P档测试1280×736。保存这两个尺寸的原片，不做裁剪或超分；若后续输出标准1920×1080/1280×720，可分别上下裁4/8像素。这里测试的是推理能力边界。

时长按17n+5帧向上补足、24FPS计算：例如请求5秒生成124帧约5.167秒，请求9秒生成226帧约9.417秒。汇总同时记录请求时长和实际计划时长。本轮是3至15秒范围内按整数请求秒数的搜索，不能视为亚秒精度的绝对上限；若15秒成功，只能说明本轮至少成功到15秒请求。这里只确认任务产出与下载成功，未解码验证实际帧数、音轨或画质。

结果在本机output_root的`night-test-日期时间-PID-limits/`中，包含：

- `summary.txt`：四组最长成功请求与实际计划秒数。
- `summary.csv`：模式、清晰度档位、请求秒数、计划秒数、帧数、画布尺寸、状态、耗时、任务ID、文件和错误。
- `compare.html`：播放已成功的视频及查看失败记录。
- `nohup.log`：本批日志；每次请求另有request.json和events.jsonl。

沿用结果查看脚本：

```bash
bash scripts/night-results.sh
bash scripts/night-results.sh compare
bash scripts/night-results.sh follow
```

它会找最近的night-test-*目录。如果还启动了其他夜间批次，可加`--dir "本次结果目录"`明确指定。

已有1344×768的10秒失败记录，不能标为已验证最长10秒；640P约12秒、576P约15秒只是上一轮测试列表中的成功点。不同提示词、首帧及mmh3版本可能改变边界。上一轮两种模式落在相同尺寸档位，不代表二者计算量或极限完全相等。
