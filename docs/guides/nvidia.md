# NVIDIA 免费 API 接入

本项目使用 NVIDIA 官方托管聊天接口，无需在 Mac 上安装 CUDA 或下载模型。
接口固定为 `https://integrate.api.nvidia.com/v1/chat/completions`，不会自动转发到付费供应商。

## 本地配置

在主目录的 `.env` 添加以下内容，真实密钥只放本机，不提交 Git、不发送到聊天：

```dotenv
NVIDIA_API_KEY=你的密钥
NVIDIA_MODEL=minimaxai/minimax-m3.1-flash
LABGUIDE_MODEL_MAX_CALLS=20
```

默认模型来自 NVIDIA 在 2026-11-01 标为免费可用的端点。模型名称可以自行调整，
但旧模型的免费端点可能已下线，不能据过去的教程判断仍可调用。

每天的请求上限按 UTC 自然日计算，针对本项目所有用户合计，而非每用户各20次。
每次请求先在 PostgreSQL 预留；超时、限流等失败也计入尝试次数。没有自动模型重试，
也不会在不确定第一次是否已执行时发第二个同样的请求。修改上限需显式修改本地配置。

连通检查只发送一句非敏感测试文本，完成后记录模型、token 与延迟：

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/check_nvidia.py
```

同一天重复运行复用原请求编号，已完成就读取记录。失败记录不会变成伪造成功。
NVIDIA 账户的实际免费配额和账单以控制台为准；本项目的计数器不是供应商计费查询。

模型只接收当前学习请求、选定代码及允许访问的资料/运行证据。密钥、其他用户的数据、
教师答案和隐藏验收用例不会进入请求。保留可见回答与工具调用，不保存隐藏推理字段。

依据：[官方接口](https://docs.api.nvidia.com/nim/reference/llm-apis)、
[免费原型使用说明](https://docs.api.nvidia.com/nim/docs/product)、
[当前默认模型](https://build.nvidia.com/minimaxai/minimax-m3.1-flash)。
