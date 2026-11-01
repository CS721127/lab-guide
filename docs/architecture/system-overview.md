# 系统结构与阅读路线

## 从一次操作理解结构

浏览器把一次编辑保存为独立版本；API 将执行请求写入 PostgreSQL，worker 在独立容器中编译与测试，结果只绑定当时的版本。提示服务加载当前题目、允许访问的资料及运行证据，再通过 NVIDIA API 生成有来源的分层指导。独立验收只返回结果，不向学生或模型暴露隐藏输入和参考解答。

```mermaid
flowchart LR
  UI[React 学习工作区] --> API[FastAPI 权限与接口]
  API --> DB[(PostgreSQL 状态与证据)]
  DB --> W[独立 worker]
  W --> C[限资源的编译/执行容器]
  API --> R[课程过滤与检索]
  API --> A[LangGraph 主 Agent]
  A --> R
  A --> N[NVIDIA 官方免费模型端点]
  W --> G[独立 grader 边界]
```

## 文件夹职责

| 位置 | 负责什么 | 为什么单独放 |
| --- | --- | --- |
| `apps/web` | 选题、代码、输出、提示、历史和教师界面 | 界面不持有模型密钥和验收答案 |
| `services/api/src/labguide_api` | 参数、身份、事务、检索和提示接口 | 在服务端检查权限及版本 |
| `services/api/migrations` | 有序数据库变更 | 避免启动时随意改表 |
| `services/runner` | worker 与固定执行协议 | API 请求不会直接等待编译进程 |
| `data/sample_courses` | 自编的学生可见题目、材料与公开测试 | 可以审阅并发布固定版本 |
| `evals` | 开发/验证/测试划分、独立验收和故障样例 | 参考答案不进入学生检索 |
| `experiments` | B0–B3 配置、原始轨迹及汇总程序 | 将实验设置和产品逻辑分开 |
| `deploy` | 本地启动、镜像、迁移、备份和复现工具 | 一条命令的动作可查，不碰其他项目 |
| `docs/process` | 按时间记录真实动作与结果 | 让读者能跟随开发过程 |
| `docs/guides` | 可直接照做的手册 | 使用者不用阅读开发日记才能启动 |
| `docs/reports` | 验证、实验与局限 | 把预期目标和已取得证据区分 |

图展示目标调用关系。已完成与未完成状态以 `tasks/todo.md` 为准；图中存在组件不代表已经验证。
