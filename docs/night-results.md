# 查看夜间测试结果

在运行夜间文生/图生测试的Mac mini上，进入代码仓库：

```bash
cd /Users/apple/Documents/qinchaohuangdi/Agent
bash scripts/night-results.sh
```

默认打印最近一次测试的summary.txt。其余命令：

```bash
bash scripts/night-results.sh compare   # 浏览器打开视频对比页
bash scripts/night-results.sh csv       # 打开CSV详细记录
bash scripts/night-results.sh log       # 最近100行日志
bash scripts/night-results.sh follow    # 持续看日志；Ctrl+C不停止生成
bash scripts/night-results.sh folder    # 访达打开结果目录
bash scripts/night-results.sh dir       # 只打印完整目录
```

自动查找本机config.local.json（没有则config.example.json）所配置output_root下，名称最近的night-test-*目录；也遵循现有OUTPUT_ROOT环境变量。之前示例的默认位置是`/Users/apple/Documents/qinchaohuangdi/video/night-test-日期时间-编号/`。若生成时使用其他目录，可明确指定：

```bash
bash scripts/night-results.sh compare --dir "/你的实际测试目录/night-test-日期时间-编号"
```

如果最新一批还没写出summary.txt，默认命令会显示已有日志的最后50行，便于排查启动失败。不会自动改为打开更早一批的成功结果。缺少目录或文件时给出提示并返回非零退出码。

本脚本只读取已有测试结果，没有启动夜间测试、生成视频或终止后台任务的功能。新脚本需先同步到Mac mini；开发Mac上的查看命令不会读取另一台电脑的文件。CSV/HTML的“成功”是任务产出状态，实际画质、动作和音轨仍需看片确认。
