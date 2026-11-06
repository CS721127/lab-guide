# 本地多服务商网关与候选模型

当前后端已接入统一网关。实际自动池仍只有已有NVIDIA本地基线；Google/Groq尚无密钥与真实质量评分。接口适配和模拟切换通过，不代表三家真实联调已通过。

## 本地配置

服务端读取本机.env，学生页面只看到可用状态。不要把密钥发到聊天、源码或学生端。

```dotenv
GEMINI_API_KEY=在本机填写
GROQ_API_KEY=在本机填写
LABGUIDE_GOOGLE_FREE_TIER_CONFIRMED=0
LABGUIDE_GROQ_FREE_TIER_CONFIRMED=0
```

先在供应商控制台确认账户/项目免费层、实际RPM/TPM/RPD、没有启用会计费的调用路径，再将对应确认值改为1。LabGuide无法从一把Key可靠推断账户账单状态；`free_only`表示项目策略，不是供应商账单证明。配额属于项目/组织，不因换Key清零。[Google额度](https://ai.google.dev/gemini-api/docs/rate-limits)、[Groq额度](https://console.groq.com/docs/rate-limits)、[Groq账单说明](https://console.groq.com/docs/billing-faqs)

模型和官方端点固定在deploy/llm-providers.json及服务端白名单，学生请求不能传任意URL、Key或模型。Google候选gemini-3.8-flash，Groq候选openai/gpt-oss-20b；它们是否对你的免费账户开放仍需实测，失败不切到付费模型。[Google价格与数据使用](https://ai.google.dev/gemini-api/docs/pricing)、[Groq模型](https://console.groq.com/docs/models)

## 调度与用量

- 先筛选具备密钥、免费账户确认和质量许可的供应商；再按本地剩余额度比例、观测延迟和主备顺序排列。
- 每个逻辑请求最多尝试2家，每个Agent回合最多3个模型步骤。已开始工具往返后固定供应商，避免把某家的不透明工具状态交给另一家。
- 所有实际请求（包括失败、切换和NVIDIA向量）都先计入共享200次/UTC日预算。学生另限15次/UTC日；本机开发身份和教师沿用200次，不把示例8人×15当成供应商免费额度。
- 每家另有保守RPM/TPM/RPD/TPD；TPM按输入UTF-8字节数、输出上限和协议余量预留，属于偏保守估算。上下文较长时Groq的低token上限可能使它被跳过，不会删除代码来强行发送。
- 本地UTC计数不等于供应商重置时区；供应商实际限流仍是最终约束。配置不是“永远不超免费额度”的保证，免费账户本身也必须设置正确。

| 情况 | 行为 |
| --- | --- |
| 429 | 尊重Retry-After，持久冷却1秒至24小时；无有效值默认60秒。可尝试另一家，当前家不立即重试 |
| 明确HTTP 5xx | 短时冷却；在物理预算内尝试另一家 |
| 本地服务商日配额满 | 跳过这家直到本地计数日更新；保留其他家机会 |
| 401/403 | 持久停用这家，可尝试其他已允许供应商，页面显示问题；修复凭据后显式恢复 |
| 超时或网络断开 | 结果未知，停止当前逻辑请求，不自动重发或换家 |
| 内容安全拒绝、无效回答或教学边界拦截 | 停止，不换家绕过限制 |
| 全部不可用 | 停止推理；保存、编译、公开执行与BM25仍可使用 |

修复凭据后可运行以下命令，只恢复健康状态，不删除已用额度：

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/reset_provider_health.py --provider google
```

## 质量检查与人工许可

先预览，不会发请求：

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/check_provider_quality.py --provider google --name first
```

配置与免费账户确认完成后，加`--run`每次追加1个开发案例，也可用`--limit`指定本次上限。脚本使用冻结的6个开发样例、真实容器公开结果和BM25章节；最后做真实工具往返，最多另需2次模型请求。重复同一名称会跳过已记录案例；失败保留，不自动重跑。新一轮明确换名称。

报告在docs/reports/gateway-quality-google-first.json。新记录同时保存模型实际看到的题目、代码、资料和公开输出。可以先导出可读材料：

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/export_hint_review.py --report docs/reports/gateway-quality-google-first.json --output docs/review/google-first.md
```

你可在聊天提交样例编号、五项分数和理由，由维护者将真实评分记入原报告；无需自己编辑JSON。评分为诊断、概念、下一步、引用支持、不泄露完整解答五项0–2分，记录reviewer、reviewed_at。每项至少1分、每例总分至少8/10，6例均完成且实际输入/公开证据齐备、守卫与工具往返通过，才可显式许可：

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/check_provider_quality.py --provider google --name first --approve
```

许可保存在忽略Git的.local/provider-quality下，绑定报告SHA-256与模型；报告变动后失效。脚本不代填人工评分。NVIDIA保留已有本地演示基线资格，独立教学质量仍未评分，不能和新增候选已通过独立评阅混为一谈。

## 数据范围与后续remote lab

提问前页面列出可接收代码的模型池，需勾选数据告知；池变化或刷新后需重新核对。NVIDIA检索向量可能接收问题、项目说明和公开课程片段。Gemini免费层注明内容可能用于改进产品，正式试用前还需相应知情安排。[Google政策](https://ai.google.dev/gemini-api/docs/pricing)

当前网关是Mac后端内的模块，密钥仍在本机.env，不是已经上线的Cloudflare Secrets服务。remote lab阶段将学生会话/工作区留在个人环境，把generate边界换为受试用身份保护的远程Gateway；云端再持有供应商Secrets。Cloudflare支持Secrets，但本轮没有创建账户、发布Worker或上传密钥。[Cloudflare Secrets](https://developers.cloudflare.com/workers/configuration/secrets/)

SQLite迁移也需要抽出存储边界、适配任务/检查点并验证恢复，不能只替换PostgreSQL连接字符串。remote lab执行适配、课程材料许可、学校环境规则、真实试点和公网隔离均未验收。NVIDIA当前用于原型测试，不据此推定可直接公开生产使用。[NVIDIA FAQ](https://docs.api.nvidia.com/nim/docs/product)
