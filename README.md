# LabGuide

本地可运行的C编程学习工作区：阅读课程、保存代码版本、在受限容器中运行、根据实际证据获得提示，再独立验收。

主仓库：`/path/to/LabGuide`。另一个 `Documents/ChatGPT/LabGuide` 目录不是本项目主地址。

**2026-11-03：Mac学习闭环和NVIDIA免费端点已真实验证。** 学生账户隔离、持久LangGraph、课程检索、公开运行、独立验收及可纠正历史可用。教师API和浏览器导入/回归/发布/回滚已通过，新增提示质量反馈、教师复核回复和开发实验面板。公网部署按用户要求暂缓。

**本轮增量：** 学生可保存目标/当前工作/卡点，提示绑定提交时说明与代码版本；Agent经本地多服务商网关调度。真实NVIDIA回合已完成，Google/Groq接口与模拟切换可检查，但尚缺密钥和真实质量评审；remote lab/SQLite/云端Secrets仍是后续。[项目上下文](docs/guides/ai-project-context.md)、[网关说明](docs/guides/llm-gateway.md)、[新增上手检查](docs/review/start-here.md)。

## 启动

Docker Desktop运行、依赖已安装时：

```sh
cd /path/to/LabGuide
.venv/bin/python deploy/start_local.py
```

打开 <http://127.0.0.1:5180/>。启动器保留数据、应用新迁移，启动API、页面与独立worker。Ctrl+C只停止本次进程，数据库保留。首次安装见[Mac手册](docs/development/local-mac.md)。

模型密钥仅放后端本机 `.env`，不进入前端或Git；聊天、向量与故障切换共用每天200次物理请求开发上限，学生另限15次。不重发未知结果，不启用付费后备；明确限流/故障可在已允许的合格池内跨家尝试。见[NVIDIA指南](docs/guides/nvidia.md)与[多服务商指南](docs/guides/llm-gateway.md)。

## 建议阅读

| 目的 | 文档 |
| --- | --- |
| 原始目标与完成项 | [原始计划](docs/reference/LabGuide_Project_Plan_v1.0.md)、[清单](tasks/todo.md)、[需求映射](tasks/requirements-matrix.md) |
| 后续怎样推进 | [当前路线图](tasks/roadmap-2026-11-03.md) |
| 第一次上手评审 | [先做这5个检查](docs/review/start-here.md)；完整[审核清单](docs/review/local-review.md)与[提示量表](docs/review/hint-rubric.md)按需使用 |
| 做了什么以及为什么 | [早期过程](docs/process/2026-11-01.md)、[本轮过程](docs/process/2026-11-03.md)、[架构决策](docs/decisions/0004-durable-execution-and-agent.md) |
| 结构与读代码顺序 | [系统结构](docs/architecture/system-overview.md)、[代码导读](docs/guides/code-reading.md) |
| 实际使用 | [学生](docs/guides/student.md)、[教师](docs/guides/teacher.md) |
| 实验、恢复与演示 | [评测](docs/guides/evaluation.md)、[备份](docs/guides/backup.md)、[演示脚本](docs/guides/demo.md) |
| 证据与限制 | [技术报告](docs/reports/technical-report.md)、[模型实验](docs/reports/model-experiments-2026-11-03.md)、[试用协议](docs/usability/protocol.md) |

## 文件夹职责

| 目录 | 职责 |
| --- | --- |
| apps/web | 学生、历史、账户和教师界面，不持有模型密钥或私有答案 |
| services/api | 身份、课程版本、保存、任务状态、提示、检索与权限 |
| services/runner | 执行、Agent、课程回归与公开索引四个后台角色 |
| data/sample_courses | 自编学生公开课程 |
| data/teacher_examples | 含私有参考的教师导入示例，不属于前端资源 |
| evals | 12家族60例、独立oracle、冻结清单与提示对照原型 |
| deploy | Mac启动、数据库、镜像、备份与故障演练 |
| docs | 分开的过程、结构、决策、指南和报告 |

## 验证

```sh
.venv/bin/python -m pytest -q
PYTHONPATH=services/api/src .venv/bin/python deploy/prepare_test_database.py
LABGUIDE_DB_NAME=labguide_test .venv/bin/python -m pytest -q services/api/integration_tests
.venv/bin/python -m pytest -q services/runner/tests
cd apps/web
npm run build
```

普通测试不消耗真实NVIDIA额度。已通过64项离线、32项独立数据库、8项真实容器检查，以及60例语料回归。10个真实产品开发回合保留7次生成、2次守卫误拦截、1次超时；修复后3例单独回归全部生成，原失败保留。真实worker终止/120秒恢复、迟到保护、孤儿回收和备份恢复均有报告。CI文件已添加；仓库没有远端，尚无GitHub Actions运行结果。

## 证据边界

普通Docker不等于公网任意代码隔离。当前只执行已审阅指纹的代码；修改后需本地维护者重新审阅。Linux/gVisor验收暂缓。

格式和引用ID通过不等于诊断正确。固定开发子集B0–B3原型用于开发观察；完整系统重复实验、独立评阅、3–5名真实志愿者试用及演示视频仍需完成，不用合成结果替代。

整体仓库尚未选择分发许可证或远端托管。自编评测语料清单标注来源与CC0-1.0；第三方软件遵守各自许可证。
