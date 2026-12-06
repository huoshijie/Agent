# h3-lab001：官方范式提示词对照测试

本轮从一个能清楚表达的事件开始：男主在机舱阅读，一次颠簸使他停止阅读、抬头警觉。使用官方h3-prompt-writing的I2VA格式，借鉴awesome-seedance的连续时间段、每段一个主要事件、角色和物品状态约束。具体依据见reference-notes.md，各组中文导演稿和英文实用提示词见cases/。

## 三组方案

| 组 | 相同的画面事件 | 声音变化 | 需要验证什么 |
| --- | --- | --- | --- |
| A | 阅读→颠簸→警觉 | 引擎、通风、桌板响、呼气，无可辨识对白，无音乐 | 动作和物理声音能否成立 |
| B | 与A共用相同动作段落 | 增加画外乘务员中文广播“请系好安全带。” | 中文能否清晰、男主会不会误张嘴 |
| C | 与B完全相同的画面及广播描述 | 只在音乐字段增加轻低弦 | 配乐能否生成且不盖过其他声音 |

三组是同一镜头的不同方案，不是连续剧情，不会拼成24秒故事。每组1344×768、24FPS、192帧（8秒）、FastH3四步、seed42，同一张首帧。总共生成三次，每次8秒。使用原本FL2VA INT8模型和FastH3补丁，没有切换框架或盲目增加步数。

H3联合生成音画，声音提示词变化也可能改变画面；相同种子不能保证逐帧一致。提示词写了什么与模型实际执行了什么要分开判断；所有方案都待Mac mini实际测试，不宣称比上一版必然更好。

## 在Mac mini运行

先把开发Mac `/Users/huoshijie/Documents/git/Agent` 的新增文件提交推送，再到Mac mini同步：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
git pull
bash scripts/test-prompts.sh --plan
```

先只跑A，听清动作和环境声：

```bash
nohup bash scripts/test-prompts.sh --case A > prompt-test-nohup.log 2>&1 < /dev/null &
tail -f prompt-test-nohup.log
```

或者一次测试全部三组：

```bash
nohup bash scripts/test-prompts.sh > prompt-test-nohup.log 2>&1 < /dev/null &
```

不要同时启动两条测试命令。已有mmh3任务运行时先用`bash scripts/status.sh`检查，等待结束或明确停止后再测试；本脚本不会自动杀任务，也不会在忙碌服务上重复排队。Ctrl+C退出tail不会停止后台生成。

A满意后只跑B、C，不重复生成A：

```bash
nohup bash scripts/test-prompts.sh --case B --case C > prompt-test-nohup.log 2>&1 < /dev/null &
```

三组已有视频，只想重新汇总到一个对比页：

```bash
bash scripts/test-prompts.sh --skip-generation
```

脚本优先选择PILOT_PYTHON指定解释器、当前虚拟环境、仓库.venv，最后使用PATH的python3。Mac上使用caffeinate覆盖整个实验防止空闲睡眠。只做原片生成与复制，不需要say中文声音，不增加Python依赖。单组失败就停止后续生成，保留已经成功的结果和失败原因。

## 查看结果

终端打印本次实际compare.html路径，通常在：

```text
/Users/apple/Documents/qinchaohuangdi/video/穿越清朝当皇帝/h3-lab001/run-日期时间-随机后缀/
├── compare.html         单独播放每组原生音画、展开英文提示词
├── A.mp4 / B.mp4 / C.mp4 实际完成的组；直接复制原片，保留全部原声
├── A.prompt.txt 等      本次实际提示词快照
├── first-frame.png      相同的首帧
├── experiment.used.json 本次计划、图片哈希与实验组
├── summary.csv          来源、计划时长、生成耗时和错误
├── results.json         每组状态；ready_for_review不代表质量通过
└── review.md            人工记录动作、脸、环境声、中文和音乐是否达标
```

每次新建目录，原视频不覆盖，不加系统旁白、后期音乐、合成音效或烧录字幕。对比页中的中文台词是预期文本，不是语音识别结果。播放时打开音量，一次只播一条。

若A身体基本不动或脸明显变形，先停下分析原片，不继续生成长篇；若A合格但B说不清中文，问题集中到原生对白控制；若B合格但C盖住广播，就单独调整配乐字段。不要将所有失败统称为“提示词不好”，也不要用系统旁白盖住原生错误再作比较。

原生成批次仍在video/qing-…，其中有plan.json、request.json、events.jsonl、results.json和compare.html。服务日志仍在video/.mmh3-server-8833/server.log。实验只复用图片哈希、提示词、参数匹配的当前成功文件，不会选到旧49秒试片素材。
