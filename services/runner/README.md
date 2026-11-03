# 独立执行 worker

执行链：API 写任务 → worker 领取 → 容器编译与逐例测试 → 校验尝试编号/期限后提交结果。

```sh
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py --role execution
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py --role agent
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py --role course
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py --role index
.venv/bin/python -m pytest services/runner/tests -q
```

正常使用start_local.py自动启动四个独立角色，慢模型不会阻塞执行。--role all仅用于兼容调试，--once只处理一次；生产调度不依赖单个串行all进程。索引任务带切分版本、租约和显式重试命名空间，旧缓存不会冒充新算法已完成。

镜像与预置审核清单位于deploy/runner-image.json、deploy/reviewed-sources.json。还可由教师维护者审阅确切题目版本和源码SHA-256后授权。任意修改不会自动继承审批，执行拒绝不被误判为答错。

每个用例使用新容器。容器不挂载 Docker socket、个人目录或密钥，根目录只读、UID65534、无网络、无cap、限制CPU/内存/进程/文件大小，输出各64KiB。宿主只通过固定参数操作 Docker，不执行学生程序。

独立验收文件只由worker读取，持久化时统一收敛为安全结果摘要，不保存隐藏输入/输出到学生接口。普通容器不能代替生产 gVisor 及对外开放的隔离验收。
