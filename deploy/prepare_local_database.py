"""Create local-only credentials once, preserving existing database passwords."""

import os
from pathlib import Path
import secrets


ROOT = Path(__file__).resolve().parents[1]
directory = ROOT / ".local"
directory.mkdir(mode=0o700, exist_ok=True)
directory.chmod(0o700)

for filename in ("db-admin-password", "db-app-password"):
    path = directory / filename
    try:
        # The parent is owner-only; readable files support the container's DB user.
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        print(f"Preserved .local/{filename}")
    else:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(secrets.token_urlsafe(32))
        print(f"Created .local/{filename} (contents hidden)")

environment = ROOT / ".env"
try:
    with environment.open("x") as stream:
        stream.write((ROOT / ".env.example").read_text())
except FileExistsError:
    print("Preserved .env")
else:
    print("Created .env from the example")
