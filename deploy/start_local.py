"""Start this Mac's development stack; Ctrl+C stops API/web and retains the database."""

import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import json


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    python = ROOT / ".venv/bin/python"
    npm = shutil.which("npm")
    docker = shutil.which("docker")
    if not python.exists() or not (ROOT / "apps/web/node_modules/vite").exists() or not npm or not docker:
        raise SystemExit("缺少本地依赖。请先按照 docs/development/local-mac.md 安装依赖并启动 Docker Desktop。")
    # Never stop a process just because it occupies a port.
    for port in (8000, 5180):
        with socket.socket() as probe:
            probe.settimeout(0.5)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(f"本地端口 {port} 已被占用。如果 LabGuide 已启动，请打开 http://127.0.0.1:5180/ 。否则先确认占用该端口的程序。")
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"本地端口 {port} 已被占用。如果 LabGuide 已启动，请直接打开 http://127.0.0.1:5180/ 。否则先确认占用该端口的程序。")

    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "services/api/src"),
        "LABGUIDE_LOCAL_OWN_CODE": "1",
        "LABGUIDE_QUICK_HINTS": "1",
    }
    commands = [
        ([str(python), "deploy/prepare_local_database.py"], "准备本地数据库配置（保留已有密码）"),
        ([docker, "compose", "up", "-d", "--wait", "db"], "启动本项目数据库（保留数据卷）"),
        ([str(ROOT / ".venv/bin/alembic"), "upgrade", "head"], "应用尚未执行的数据库迁移"),
        ([str(python), "deploy/import_sample_course.py"], "确认示例课程版本已导入"),
        ([str(python), "deploy/seed_concept_links.py"], "确认自编课程概念关系（不改写已发布快照）"),
        ([str(python), "deploy/prepare_agent_checkpoints.py"], "准备持久 Agent 检查点"),
        ([str(python), "deploy/enqueue_material_indexes.py"], "确认公开教材索引任务（复用已完成缓存）"),
    ]
    for command, explanation in commands:
        print(explanation, flush=True)
        subprocess.run(command, cwd=ROOT, env=env, check=True)

    # 只确保默认工具链镜像存在；其他工具链由 deploy/add_toolchain.py 登记，缺失时界面显示“未安装”。
    image=json.loads((ROOT/'deploy/toolchains.json').read_text())
    image=next(item['image'] for item in image['toolchains'] if item['id']==image['default'])
    if subprocess.run([docker,'image','inspect',image],capture_output=True).returncode:
        subprocess.run([docker,'pull',image],check=True)

    children: list[subprocess.Popen] = []
    try:
        children.append(subprocess.Popen([
            str(python), "-m", "uvicorn", "labguide_api.main:app",
            "--app-dir", "services/api/src", "--host", "127.0.0.1", "--port", "8000", "--no-access-log",
        ], cwd=ROOT, env=env))
        children.append(subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "apps/web", env=env))
        for role in ('execution','agent','course','index'):
            children.append(subprocess.Popen([str(python),'services/runner/worker.py','--role',role],cwd=ROOT,env=env))
        print("\n本地地址：http://127.0.0.1:5180/\n按 Ctrl+C 结束页面/API 服务；数据库和已保存代码会保留。", flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(0.25)
        raise SystemExit("一个本地服务已退出，请查看上方输出。")
    except KeyboardInterrupt:
        print("\n正在停止本次启动的页面和 API 服务。", flush=True)
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    main()
