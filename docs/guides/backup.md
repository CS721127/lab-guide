# Backup and restore drill

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/backup_local.py --verify-restore
```

The script backs up the main business database and the LangGraph checkpoints to
`.local/backups/` with mode `0600` files in a `0700` directory. Nothing is uploaded;
existing files are never overwritten. A backup contains student code, account
summaries and any teacher-private material, so treat it as private data. It does
not contain the plaintext API key from `.env`.

Restore verification creates a randomly named temporary database, revokes PUBLIC
connections, restores the dump, and checks the migration version, object counts,
checkpoints and every code SHA-256. It then removes only the temporary database it
created. The main database and the existing `labguide_test` database are never
overwritten. Reports are named by the current UTC date by default; use
`--report-name` to avoid overwriting an earlier observation.

A real restore drill has been performed locally; the recovered database matched
the migration version and reported zero code-hash mismatches. Older reports are
kept locally as the schema evolved.

A production disaster recovery procedure should first preserve current data,
restore into a new database, verify it, and have a maintainer confirm the switch.
The script has no switch to overwrite the main database directly, and it does not
replace an off-site encrypted backup or a production recovery plan.
