# StudySeat Beta Sprint Blog 3

Software Engineering Practice 2601_FZU MU SE
Third checkpoint implemented on December 6 2026

This checkpoint rehearsed backup, restore, database upgrade and timeout-worker recovery. The rehearsal retained an existing reservation and its audit, upgraded a restored database from v1 to v5, and recorded exactly one expiry after the worker restarted. The current backend passed 209 tests. Formal non-author acceptance remains pending.

## Scrum Report

Blog 2 scheduled recovery and integration for December 7. This technical work was completed a day early on December 6. PR #12 is still open, so the tested source snapshot is its evidence revision ab71b8a89243a21b24196e4c60716d0151efbdbc, rather than assuming the second checkpoint has already reached main.

Work area | Completed work | Next step

Backend and recovery | Added a repeatable isolated recovery rehearsal and two regression tests. | A non-author repeats it on the candidate.

Testing and integration | 209 backend tests, real HTTP restart and independent worker checks passed. | Retest the merged candidate after PR #12 review.

Documentation | Recovery runbook, command logs and this blog prepared. | Record team review and acceptance links.

The team should attach actual member progress, hours spent, remaining estimates, blockers and a genuine Scrum photograph after its meeting. The 44 person-hours in Blog 2 belong to that checkpoint and are not carried forward as new work.

## Changes and verification

The new scripts/verify_beta_recovery.py uses a fresh output directory and synthetic accounts. It saves a consistent SQLite backup, restores to a separate path, repeats the migration and starts the timeout CLI twice in separate processes. Its tests check preserved records, one effective expiry and refusal to overwrite existing evidence. No production database, secret or real user record is included in the published evidence.

## Recovery and integration results

The current run used Windows 11, Python 3.12.14 and SQLite 3.53.1. All accounts and reservations in the rehearsal were synthetic. The application source came from the fixed Day 2 evidence revision; the added recovery files are recorded with this checkpoint.

Check | Observed result

Backup and restore | Synthetic v1 reservation and creation audit restored into a separate database.

Upgrade and replay | Both init-db executions returned exit code 0; restored schema is v5.

Worker restart | First CLI expired the overdue booking; the second added no duplicate transition.

Persisted evidence | One RESERVATION_CREATED and one CHECKIN_EXPIRED audit; state EXPIRED.

Integrity and isolation | integrity_check returned ok; the original database SHA-256 remained unchanged.

Current regression | 209 tests passed; no test failures or collection errors.

Real process integration | v1 migration, service restart, retained session/leave state and concurrent independent timeout workers passed.

Shared HTTP records | Student conflict/release/rebooking and the administrator shared audit checks passed.

Static checks | Ruff check and format check passed.

The source snapshot manifest checks the Git blob hashes of 82 retained baseline files against the fixed Day 2 revision. New recovery files are additional changes. Each rehearsal uses independent database paths. No HTTP service is started during the backup/restore timeout check; separate process smoke tests cover service restart and shared HTTP state.

## What the rehearsal showed

A successful backup is only the first step. The restored copy must accept the current migration and still expose the expected booking and audit history. Repeating the worker is especially useful: a second successful process must leave the same effective transition count. Checking both state and audit count makes duplicate recovery effects visible.

The preliminary run exposed setup issues in the temporary directory and missing Git HEAD metadata in the downloaded snapshot. The final run uses an independent workspace directory and a committed checkout, then repeats the complete backend suite. Only the final successful run is used for the result above.

## Project Manager Report

Issue #14 tracks the third checkpoint. The prior scope contains Issues #10 and #13. With #14 added, the public Issue scope is three. No formal non-author acceptance is claimed here. The next plot keeps planned scope separate from recorded acceptance; a technical test pass does not close an acceptance gap.

![Burn-up](evidence/burn-up.png)

## Recovery handoff and next checkpoint

From alpha, run python scripts/verify_beta_recovery.py --output ../recovery-evidence/new-run using the project environment. The directory must not exist. Review recovery.json, the upgrade logs, the two worker logs and final-pytest.xml. Keep the generated demo databases local.

For an operational restore, stop both the HTTP service and worker, save a new backup, restore to a separate path, migrate with the matching application revision and verify integrity and sample audit history. Run the timeout CLI once, repeat it to check for duplicate effects, then resume HTTP and the watched worker. A rollback requires a matching database snapshot and application revision.

PR #12 review and SRS sign-off remain open dependencies. A non-author still needs to verify clean startup, the restored booking in both roles and the recorded recovery steps. Windows/Edge and physical phone acceptance, pilot feedback and public deployment are not completed by these backend rehearsals. The December 9 checkpoint remains focused on pilot use and device checks.

## Project and evidence links

Previous blog https://blog.csdn.net/2501_91679864/article/details/171909406
Third checkpoint Issue https://github.com/hoangthithang880-dotcom/studyseat-prototype/issues/14
Dependency PR https://github.com/hoangthithang880-dotcom/studyseat-prototype/pull/12
Code and evidence https://github.com/832402123wuyiming/studyseat-prototype/tree/beta/checkpoint3-recovery/alpha/docs/beta-checkpoint3