"""获取工具链登记表中的锁定镜像（默认工具链，或 --id 指定的一项），不使用滚动标签。"""
import argparse
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
registry = json.loads((root / 'deploy/toolchains.json').read_text())
parser = argparse.ArgumentParser()
parser.add_argument('--id', default=registry['default'])
args = parser.parse_args()
image = next(item['image'] for item in registry['toolchains'] if item['id'] == args.id)
if image.startswith('sha256:'):
    raise SystemExit('这是本机构建的镜像，只能在本机重新构建，无法从仓库获取。')
subprocess.run(['docker', 'pull', image], check=True)
