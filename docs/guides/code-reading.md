# 从一次点击理解项目

不必先读所有文件。沿一条请求看数据怎么走，更容易理解每层为什么存在。

## 保存：页面没有直接操作数据库

`App.tsx`负责布局，`useWorkspace.ts`保留草稿和待确认请求，`api.ts`统一发送请求与账户凭据。`learning.py`检查归属、旧版本指针和请求编号，在同一事务内新增不可变版本、移动当前指针。

这区分了“网络没收到回复”和“数据库没保存”。同一请求重试返回原结果，其他页面已保存则报告冲突，不偷偷覆盖。

## 运行：先排队，后领取

`execution.py`创建绑定题目、代码和测试版本的记录，立即返回编号。`services/runner/worker.py`独立领取，`run_store.py`维护期限和尝试编号，`container_runner.py`按固定参数在容器编译、逐例运行。

页面不必等待编译，worker崩溃后任务可恢复。旧worker稍后返回，已失效的编号也不能覆盖新结果。

## 提示：给模型证据和限定工具

`agent_api.py`创建回合，`agent_worker.py`推进 `agent_graph.py`。图读取当前代码、允许的课程章节和公开结果，再由NVIDIA选择检索或公开运行。工具未完成时，原生Postgres检查点暂停，等真实结果再恢复。

`retrieval.py`先限定课程版本，再用中文/代码BM25和NVIDIA/pgvector融合。`embeddings.py`只处理公开章节与查询向量，`model_budget.py`统一计数。`hint_guard.py`检查实际来源ID和提示范围；这不能证明语义正确，仍需独立评阅。

## 验收、账户与历史

worker独立读取私有grader，学生只看摘要；模型看不到隐藏输入输出。`RuntimePanel.tsx`将结果绑定当前版本，公开通过不等于完成。

`auth.py`识别学生/教师，每个后端读取都检查归属。`history.py`追加实际观察、自述和纠正。`teacher.py`管理草稿、发布、回滚与源码审阅；`package_worker.py`后台执行参考实现的公开+私有回归。

数据库结构位于迁移目录，应用账户没有建表权限。管理脚本使用本机凭据；凭据仅在被忽略的 `.local` 和 `.env`。

```mermaid
flowchart LR
  UI[浏览器] --> API[身份与版本检查]
  API --> DB[(任务与快照)]
  DB --> W[独立worker]
  W --> C[受限容器]
  W --> G[LangGraph]
  G --> R[公开课程检索]
  G --> N[NVIDIA]
  C --> DB
  G --> DB
  DB --> UI
```

过程文档讲本次选择和失败，结构文档讲最终职责，指南讲操作，报告只讲观测。分开记录，便于区分目标和实际结果。
