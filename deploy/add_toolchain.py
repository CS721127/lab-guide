"""登记一个本机已有的编译器镜像为可选工具链。

示例：
    .venv/bin/python deploy/add_toolchain.py --image gcc:13.3.0 --compiler gcc --standard c17
    .venv/bin/python deploy/add_toolchain.py --image my-clang:local --compiler clang --standard c11 --label "本机 Clang · C11"

镜像必须已在本机（自己 docker pull 或 docker build）。登记时按仓库摘要固定；本机构建的镜像
没有仓库摘要，按不可变的镜像 ID 固定。登记前会在受限容器里实际编译并运行一个小程序。
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'services/api/src'))
from labguide_api import toolchains  # noqa: E402
from labguide_api.container_runner import run_code  # noqa: E402

SMOKE = '#include <stdio.h>\nint main(void) { printf("ok %ld\\n", (long)__STDC_VERSION__); return 0; }\n'


def pinned(image):
    try:
        data = json.loads(subprocess.run(['docker', 'image', 'inspect', image], capture_output=True,
                                         check=True, timeout=15).stdout)[0]
    except subprocess.CalledProcessError:
        raise SystemExit(f'本机没有镜像 {image}。请先自行 docker pull 或 docker build。') from None
    digests = data.get('RepoDigests') or []
    return digests[0] if digests else data['Id']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', required=True, help='本机已有的镜像名或标签')
    parser.add_argument('--compiler', required=True, choices=sorted(toolchains.COMPILERS))
    parser.add_argument('--standard', required=True, choices=sorted(toolchains.STANDARDS))
    parser.add_argument('--id', help='默认按镜像标签与标准生成，例如 gcc13-c17')
    parser.add_argument('--label', help='界面显示的名称')
    parser.add_argument('--default', action='store_true', help='设为默认工具链（也用于独立验收）')
    args = parser.parse_args()
    version = re.search(r':(\d+)', args.image)
    identifier = args.id or f"{args.compiler}{version.group(1) if version else 'local'}-{args.standard}"
    entry = toolchains.validate({
        'id': identifier, 'compiler': args.compiler, 'standard': args.standard, 'image': pinned(args.image),
        'label': args.label or f"{args.compiler.upper() if args.compiler == 'gcc' else 'Clang'} {version.group(1) if version else '本机'} · {args.standard.upper()}",
        'tag_at_verification': args.image,
    })
    report = run_code(SMOKE, [{'name': 'smoke', 'input_file': '', 'expected_stdout': ''}],
                      reviewed_only=False, warnings_as_errors=False, toolchain=entry)
    compiled = report.get('compile') or {}
    output = (report.get('tests') or [{}])[0].get('stdout', '')
    if compiled.get('exit_code') or not output.startswith('ok '):
        raise SystemExit('试编译未通过，未登记：\n' + (compiled.get('stderr') or report.get('outcome', '')))
    registry = json.loads(toolchains.PATH.read_text())
    if any(item['id'] == identifier for item in registry['toolchains']):
        raise SystemExit(f'已存在 id 为 {identifier} 的工具链，请换一个 --id。')
    registry['toolchains'].append(entry)
    if args.default:
        registry['default'] = identifier
    toolchains.PATH.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + '\n')
    toolchains.load()
    print(f"已登记 {entry['label']}（{compiled['toolchain']['version']}，__STDC_VERSION__={output.split()[1]}）。"
          '刷新页面后即可在运行面板中选择。')


if __name__ == '__main__':
    main()
