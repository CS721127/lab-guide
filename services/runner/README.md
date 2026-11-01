# 独立执行 worker

执行链：API 写任务 → worker 领取 → 容器编译与逐例测试 → 校验尝试编号/期限后提交结果。

```sh
PYTHONPATH=services/api/src .venv/bin/python services/runner/worker.py
.venv/bin/python -m pytest services/runner/tests -q
```

镜像和审核清单位于 `deploy/runner-image.json`、`deploy/reviewed-sources.json`。普通执行只接受审核清单中的精确源码哈希，任意编辑会收到 `code_review_required` 基础设施状态，不被误判为答错。

每个用例使用新容器。容器不挂载 Docker socket、个人目录或密钥，根目录只读、UID65534、无网络、无cap、限制CPU/内存/进程/文件大小，输出各64KiB。宿主只通过固定参数操作 Docker，不执行学生程序。

独立验收文件只由worker读取，持久化时统一收敛为安全结果摘要，不保存隐藏输入/输出到学生接口。普通容器不能代替生产 gVisor 及对外开放的隔离验收。
