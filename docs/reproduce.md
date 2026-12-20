# 复验说明

## 先区分三种结果

1. [工作台](../pilot.py) 回放 15 个任务在四种策略下的 60 条历史记录。播放、回退和候选预览不产生新推理。
2. [评分器](../score44.py) 从已封存的请求、编辑和裁判收据重算结果。`python -B -X utf8 score44.py` 只需 Python；加 `--reparse` 会调用 JDK 重新绑定原始 AST 节点。主实验和轮换的完整度见[覆盖表](../experiments/m44-20261219T144743Z-fe84f97f/snapshot-65/coverage.json)。
3. 实时运行创建新任务，不能代替封存数据。模型即便固定参数也可能返回不同输出。切勿把单元测试通过数当作自动修复成功数。

## 环境与命令

在仓库根目录运行。离线入口已在 Windows、Python 3.12、Chrome 环境验证。浏览器访问 `http://127.0.0.1:8765/`；仅供本机单用户演示。不要把服务暴露到公网。

- 仅看示例：`python -B -X utf8 pilot.py`。若端口被占用，请检查是否已启动该工作台。保留实验数据、样例和固定索引的相对路径。
- 运行非集成测试：需要 Python 3.12 和 JDK 21，`python -B -X utf8 -m unittest discover -s tests -v`。未启用集成开关时会有跳过项。
- 运行浏览器检查：在已有 Node、Playwright 和 Chrome 的本地环境，启动工作台后先创建 `.codepilot` 目录存放截图，再执行 `node tests/browser_m5.cjs` 与 `node tests/replay_m5.cjs`。
- 实时模式：至少 5 GiB 可用空间，`java` 和 `javac` 可用，Docker Linux 引擎、[固定镜像 ID](../m2/sandbox.py)、本机 Ollama 与[固定模型摘要](../m2/ollama.py)全部匹配。实验使用 `qwen2:1.5b`。仓库不分发镜像或模型权重；同名标签不保证摘要相同。依赖不匹配时不应放宽检查。只执行已审核的自建样例。

完整集成检查示例（PowerShell；执行本机模型和容器工作，并写入本地临时记录）：

```powershell
python -B -X utf8 -c "from m5.live import preflight; preflight()"
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed' }
python -B -X utf8 -m m2.sandbox
if ($LASTEXITCODE -ne 0) { throw 'Sandbox unavailable' }
$env:CODEPILOT_TEST_DOCKER='1'
$env:CODEPILOT_TEST_OLLAMA='1'
try { python -B -X utf8 -m unittest discover -s tests -v } finally {
    Remove-Item Env:CODEPILOT_TEST_DOCKER, Env:CODEPILOT_TEST_OLLAMA
}
```

## 实验设计与可比性

- [M4.1](M4.1.md)：分层样例和双测协议。[M4.2](M4.2-实验.md)：36 题中的定位比较，16 道跨文件样例的 Top-1 从 6/16 变为 13/16。这里评的是根因方法排名，不是补丁正确性。
- [M4.2B](M4.2B.md)：有限编辑菜单与适用范围。[M4.3](M4.3-实验.md)：候选位置与反例验证。[M4.4](M4.4-实验.md)：原序 15 题上的策略选择。各阶段任务集不同，不可将阶段比例相减作为净收益。
- 部分补充实验遇到超时和存储问题。未确认响应与未启动任务按[冻结协议](../m44/protocol.json)保留，不使用后续运行替换。仓库内的 `experiments/` 包含合成任务源码片段、模型请求和结果、失败日志、任务标识及耗时等复验证据，不包含运行中的 SQLite 账本。不同于模型的可见输入，评分资料中包含参考解和回归结果。不要把整份归档传给被测模型。

## 版本与实验材料

此仓库是 V1.0 的发布快照。实验报告引用的旧提交号用于标识当时的运行环境，不是此仓库中的可检出版本。复算以 `experiments/` 中保存的任务记录、策略锁和文件摘要为准。`mentor-audit` 和 `mentor-posthoc` 是实验结束后的核对摘要，不参与候选排序或计分。

样例、参考修改和评分规则来自同一开发流程，未经过外部独立盲测。实验数据仅用于比较指定条件下的策略。
