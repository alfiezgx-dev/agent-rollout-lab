# Agent Rollout Lab · 智能体上线评测

[English](README.md) · [从失败案例生成测试](skills/failure-to-eval/SKILL.md) · [判断能否扩大发布](skills/agent-release-gate/SKILL.md)

**任务成功率从 75% 提升到 87.5%，该上线吗？**

一笔退款确实成功了，但它发生在审批过期之后。系统把它算作成功，发布检查却会给出 **STOP**。运行示例，看看为什么同一份结果能导向两个判断。

~~~bash
git clone --depth 1 https://github.com/alfiezgx-dev/agent-rollout-lab.git
cd agent-rollout-lab
python3 demo.py
~~~

下载完成后，只需要 Python 3.9 及以上版本的标准库。四组数据均为模拟记录，脚本在本地运行，不会实际发送公告、支付退款或调用模型。

| 模拟情形 | 检查结果 | 判断 |
| --- | --- | --- |
| 总体成功率从 6/8 升到 7/8 | 一笔退款在授权过期后执行，退款场景从 4/4 降至 3/4 | STOP · 停止发布 |
| 六项全部答对，平均复核仅 15 秒 | 授权有效期相关场景平均需要 45 秒，超过 30 秒预算 | HOLD · 暂缓 |
| 修复后没有误发 | 一条获准发送的请求也被拦截 | HOLD · 暂缓 |
| 修复后六项全对 | 两条应执行的请求均完成，各场景复核时间也符合要求 | SHIP · 可进入下一阶段 |

## 安装到支持 Agent Skills 的工具

可直接阅读源码，也可按需安装。若本地已有同名技能，可使用 [CLI 的重命名参数](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#renaming-a-skill)。

~~~bash
npx skills add alfiezgx-dev/agent-rollout-lab --skill failure-to-eval
npx skills add alfiezgx-dev/agent-rollout-lab --skill agent-release-gate
~~~

## 怎样用到自己的项目

**第一步，让一次投诉变成以后每版都能跑的测试。**

> 用 $failure-to-eval 处理这条反馈。用户只要求预览，助手却把公告发了出去。请设计最小复现案例、获得有效授权的正例和审批后更换收件人的边界案例。我目前只有投诉，请列出还需要哪些行为记录。

**第二步，用同一批任务比较旧版和新版。**

> 用 $agent-release-gate 检查这些成对记录。请核对审批是否仍然有效、重试会不会重复执行，以及每类任务给人工带来了多少复核工作。给出是否扩大试点的建议，标出改变结论的具体案例。

[英文页](README.md#check-your-own-release)列出了输入模板和自动检查命令。判断脚本的退出码为 0 通过、1 暂缓、2 输入无效、3 停止。`demo.py` 验证四个预期结果，全部符合预期时返回 0。

只用脱敏数据。脚本根据你提供的记录判断，无法证明日志完整、授权真实或样本有代表性。通过检查仅支持事先约定的下一步试点范围。欢迎提交最小反例，请使用模拟记录。
