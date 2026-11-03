# NVIDIA 免费 API 接入

本项目使用 NVIDIA 官方托管聊天接口，无需在 Mac 上安装 CUDA 或下载模型。
接口固定为 `https://integrate.api.nvidia.com/v1/chat/completions`，不会自动转发到付费供应商。

## 本地配置

在主目录的 `.env` 添加以下内容，真实密钥只放本机，不提交 Git、不发送到聊天：

```dotenv
NVIDIA_API_KEY=你的密钥
NVIDIA_MODEL=minimaxai/minimax-m3.1-flash
LABGUIDE_MODEL_MAX_CALLS=200
```

默认模型来自 NVIDIA 在 2026-11-01 标为免费可用的端点。模型名称可以自行调整，
但旧模型的免费端点可能已下线，不能据过去的教程判断仍可调用。

每天的请求上限按 UTC 自然日计算，针对本项目所有用户合计，而非每用户各200次。
每次请求先在 PostgreSQL 预留；超时、限流等失败也计入尝试次数。没有自动模型重试，
也不会在不确定第一次是否已执行时发第二个同样的请求。修改上限需显式修改本地配置。

连通检查只发送一句非敏感测试文本，完成后记录模型、token 与延迟：

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/check_nvidia.py
```

同一天重复运行复用原请求编号，已完成就读取记录。失败记录不会变成伪造成功。
NVIDIA 账户的实际免费配额和账单以控制台为准；本项目的计数器不是供应商计费查询。

2026-11-03用户明确允许提高开发预算，现为200次/UTC日。200不是NVIDIA承诺的免费配额。deploy/nvidia-free-endpoints.json记录已核对的聊天/向量模型；不在清单中的模型在发出请求前拒绝。请求地址固定为NVIDIA官方，禁止重定向，没有合作伙伴或付费后备。限流、无权访问或额度不足会记录失败，批量实验停止，不购买资源或改变账户计费设置。

聊天总期限90秒、向量45秒，输出体积和token有上限。产品Agent最多3次聊天调用、3个工具动作；输出预算4096 token，概念提示仍限制500字。旧B0基线保持原2048配置，新实验另命名并记录预算，不能改写旧成绩。

模型只接收当前学习请求、选定代码及允许访问的资料/运行证据。密钥、其他用户的数据、
教师答案和隐藏验收用例不会进入请求。保留可见回答与工具调用，不保存隐藏推理字段。

依据：[官方接口](https://docs.api.nvidia.com/nim/reference/llm-apis)、
[免费原型使用说明](https://docs.api.nvidia.com/nim/docs/product)、
[当前默认模型](https://build.nvidia.com/minimaxai/minimax-m3.1-flash)。
