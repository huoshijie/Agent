# 统一时长与分辨率配置

唯一生效配置：`profiles/resolution-duration.json`（schema_version 2）。旧测试证据单独保存为`profiles/resolution-duration-evidence.json`，不参与自动选档。

| 请求秒数 | 自动档位 | 模型画布 | 成片 |
|---|---|---|---|
| 0＜时长≤4 | 1080P | 1920×1088 | 1920×1080，上下各裁4像素 |
| 4＜时长≤8 | 800P | 1408×800 | 1408×800 |
| 8＜时长≤10 | 768P | 1344×768 | 1344×768 |
| 10＜时长≤12 | 640P | 1152×640 | 1152×640 |
| 12＜时长≤15 | 576P | 1024×576 | 1024×576 |

当前生产入口接受3–15秒请求。720P仍可手动指定，但不在自动区间中。规则按请求秒数匹配，不按实际补帧秒数匹配；请求10秒生成243帧/10.125秒仍选768P，请求5秒生成124帧/5.167秒仍选800P。保留全部生成帧，不通过截短来提高分辨率。

配置的rules保存严格递增的区间上限和档位ID；profiles保存生成尺寸、成片尺寸、裁边和可用模式。文生和图生使用相同区间。自动选择和手动档位的尺寸均从此文件读取，生产入口不再另写尺寸表；修改配置后下次启动即生效。请求超出范围、档位缺失、模式不支持或裁剪无效会在提交前报错，不自动改尺寸或重试。

## 接入入口

- `scripts/text-to-video.sh` → `text_to_video.py`：默认auto；choose_resolution需要requested_seconds，以防误用补帧后时长。
- `scripts/q01-entry.sh`、`scripts/q02-cixi.sh` → 共享单镜run.py：两个镜头均配置resolution_requested=auto，使用image_to_video模式读取同一文件。
- 输出request.json记录实际选中档位、匹配区间、配置路径与SHA256。单镜输出spec.json也保存本次解析结果，便于追溯。

显式`--resolution`可用于手动测试；尺寸仍来自同一配置，但不受自动时长区间限制。旧整集清单、night-test/test-duration-limits边界测试脚本的显式固定参数保持原样，不属于当前自动制作入口，避免改动历史实验含义。后续新自动制作入口应复用choose_resolution，不能复制区间表。

## 风险和证据

这是用户2026-12-13确认的制作策略，不是硬件稳定性保证。800P八秒出现过Metal内存不足，768P约十秒出现过矩阵数量上限。代码按指定档位提交，失败保留日志，不自动降档；若需调整，修改此配置的rules或profiles，勿改散落在脚本中的常量。

示例：

```bash
bash scripts/text-to-video.sh --text-file examples/text-to-video.txt --seconds 10 --plan
bash scripts/q01-entry.sh --plan
bash scripts/q02-cixi.sh --plan
```
