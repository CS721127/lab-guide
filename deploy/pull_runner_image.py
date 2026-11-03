"""仅获取仓库锁定的官方编译镜像，不使用滚动标签。"""
import json
from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[1]
image=json.loads((root/'deploy/runner-image.json').read_text())['image']
subprocess.run(['docker','pull',image],check=True)
