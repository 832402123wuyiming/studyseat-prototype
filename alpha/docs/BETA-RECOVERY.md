# Beta third checkpoint recovery rehearsal

This checkpoint rehearses recovery using synthetic data in a new directory. It does not restore over a daily or production database. The repeatable command from alpha is:

```powershell
python scripts/verify_beta_recovery.py --output ../recovery-evidence/new-run
```

The output directory must not exist. The script constructs a schema v1 fixture, saves a consistent SQLite backup, restores it to a separate database, runs the current migration twice, and starts two sequential independent timeout CLI processes. No HTTP server runs during these worker checks. It verifies schema v5, the original reservation and creation audit, exactly one expiry audit after replay, database integrity, and an unchanged source database digest.

The source and restored databases contain public demo accounts and synthetic data. Keep them local. Publish recovery.json and the command logs, not database files or session keys.

## Operator handoff

1. Stop both HTTP and timeout-worker processes before a real upgrade or rollback. Record the application revision and SQLite schema version.
2. Use scripts/backup_db.py to save a new backup without replacing an existing backup. Retain the matching application revision and stable secret through the approved secret store.
3. Restore to a separate path. Point STUDYSEAT_DATABASE at that path and run python -m flask --app studyseat init-db. Never use demo initialization on real user data.
4. Before resuming traffic, check PRAGMA integrity_check, the schema version, sample reservation IDs, states and audit counts.
5. Start expire-reservations once with HTTP stopped. Check the expected overdue transition and one audit, then run it again and verify no duplicate event.
6. Start the matching HTTP service, verify /api/v1/health, then use separate student and administrator sessions to inspect the same restored booking. Resume the watched timeout worker with the documented interval.
7. A non-author records revision, environment, steps, expected and actual results, evidence links and acceptance outcome. A failed check stays open.

Do not run an old application against an upgraded database. A rollback requires the application version and database snapshot from the same recovery point. Deployments and non-author device acceptance require separate evidence.
