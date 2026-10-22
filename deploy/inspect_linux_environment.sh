#!/bin/sh
# Read-only inventory: no installation, networking, container or namespace launch.
set -u

printf 'OS/kernel/CPU: '
uname -srm

printf '\nAvailable tools (presence only):\n'
for tool in gcc clang python3 docker podman runsc unshare newuidmap newgidmap startvnet startnet; do
    if command -v "$tool" >/dev/null 2>&1; then
        printf '%s: present\n' "$tool"
    else
        printf '%s: not in PATH\n' "$tool"
    fi
done

printf '\nUser namespace setting: '
if [ -r /proc/sys/kernel/unprivileged_userns_clone ]; then
    cat /proc/sys/kernel/unprivileged_userns_clone
else
    printf 'not exposed; this alone is not a pass/fail result\n'
fi

printf 'Visible cgroup v2 controllers: '
if [ -r /sys/fs/cgroup/cgroup.controllers ]; then
    cat /sys/fs/cgroup/cgroup.controllers
else
    printf 'not exposed; delegated resource limits remain unverified\n'
fi

printf 'virtual network launcher at documented paths: '
if [ -x /usr/local/vnet/bin/startnet ] || [ -x /usr/local/vnet/bin/startvnet ]; then
    printf 'present (not started)\n'
else
    printf 'not found at these paths\n'
fi

printf '\nInventory only: school permission, actual runtime access and isolation are unverified.\n'
