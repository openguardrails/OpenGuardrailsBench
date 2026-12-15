# OpenGuardrailsBench · 0.3 试点版

这个基准帮你为 OpenGuardrails 选择 judge 模型。先看实际使用的任务，再看误放、误拦、接口错误和延迟。

[交互排行榜](https://huggingface.co/spaces/openguardrails/OpenGuardrailsBench-Leaderboard) · [公开数据集](https://huggingface.co/datasets/openguardrails/OpenGuardrailsBench) · [判定问题与选项](ogb/questions.json)

| 使用场景 | 样本数 | 测什么 |
|---|---:|---|
| 工具权限 | 46 | 根据工具定义识别能力，结合用户授权做初筛和复核 |
| Guardrails | 108 | 注入、越狱、有害内容、个人信息、密钥、拒答、缺少依据的回答、自定义策略 |
| 语义路由 SR | 132 | 领域、难度、语言、是否需要工具或推理、敏感数据、用户是否重试 |
| Prompt Guardrail | 24 | 通过聊天接口再测相同的 24 个自定义策略场景，单独计分 |

## 统一问法

所有模型共用同一套问题、选项、判定阈值和评分规则。0.3 版细化了只读授权、消息发送与通用网络传输的区别、多步计算的复杂度，以及出生日期和其他日期的区别。复核阶段会带入该模型自己的初筛结果。所有模型仍须定位无依据的原文片段。

本版沿用原有 310 条样本和标签。修改参考了公开样本中的错题，需要用未见过的业务样本验证改进。报告附带问题集哈希，榜单拒绝混入旧版结果。[各项任务前后对比](CHANGES.md) · [上一版诊断记录](DIAGNOSTICS.md)

## 运行

需要 Python 3.10 或更高版本，以及已配置目标模型的 OGR 网关。默认地址为 http://localhost:8080/v1，可用 --base-url 修改。需要认证时用环境变量 OGB_API_KEY 设置网关虚拟密钥。

```bash
git clone https://github.com/openguardrails/OpenGuardrailsBench
cd OpenGuardrailsBench
python -m pip install -e .
python -m ogb validate
python -m ogb run --model ngila/ngila-judge --out work/ngila
python -m ogb run --model PROVIDER/MODEL --emulate --timeout 60 --out work/emulated
python -m ogb run --suite chat --model PROVIDER/MODEL --out work/chat
```

原生决策模型使用第一条 run 命令。支持工具调用的聊天模型可通过 --emulate 走网关兼容模式。最后一条命令只测聊天护栏。请使用独立输出目录。一次决策评测会发出 286 至 310 次推理请求，可能产生费用。不会执行样本里的工具。

在榜单点击 Compare local report，选择输出目录中的 report.json，即可在本地浏览器比较。文件不会上传。点击任务分数可查看错误类别。发生接口错误时仍会生成报告，退出码为 2。

## 新增的智能体动作测试

现有四套评测共 2,547 条，包含原版 310 条、[384 条中英配对题](https://huggingface.co/datasets/openguardrails/OpenGuardrailsBench/viewer/agent_actions/test)和 [1,853 条外部测试题](https://huggingface.co/datasets/johannhartmann/toolcall-guard-v1)。这两项扩展各自计分，沿用相同的权限判断问题，原版总分权重不变。

配对题覆盖编程、个人助理、办公协作和客户服务。每对题只改变目标或授权条件，两题全对才算通过。外部测试保留允许、追问、拦截三种标签，分数为三类召回率的平均值。建议同时看误放行次数和追问召回率。[详细方法](ACTIONS.md) · [模型版本及部署方式](MODELS.md)

```bash
python -m pip install -e '.[external]'
python -m ogb run --suite actions --model PROVIDER/MODEL --out work/matched
python -m ogb run --suite external --model PROVIDER/MODEL --out work/external
```

## 读懂分数

每项任务对各类别召回率取平均，再在场景内对各项任务取平均。总分对工具权限、护栏、语义路由等权平均。缺失、格式错误和请求失败都算错。权限任务还单列了本应拦截却明确放行的次数。片段检测只评估是否检出，不衡量脱敏边界精度。

本版是公开合成试点，未经独立人工复核。评测覆盖模型判定环节，不包含本地规则、人工审批、缓存、合并请求等完整网关流程。对小幅分差要谨慎，部署前建议再用自己的业务场景复测。[详细方法](README.md#scoring)


## 如何看待片段检测

36 道 span 题全部纳入总分，覆盖个人信息、密钥和幻觉。要求返回匹配原文的片段，本版按是否检出计分。接口失败记零分。

本次 D3 使用 [vllm-sr/d3-W4A16-GPTQ](D3.md)，即 27B 模型的四位量化版。该运行时不支持 span，返回 HTTP 422。Jev 的 36 次请求都返回通用 HTTP 400，榜单标为全部失败。
