# QueueLess – Backup & Rollback Procedure

## 1. Existing Backup
A complete, unmodified snapshot of QueueLess v1 is preserved at:
`/Users/shreyaumesh/.gemini/antigravity/scratch/QueueLess_backup_v1`

## 2. Full Rollback to QueueLess v1
If you ever need to restore the exact v1 application and database:
```bash
rm -rf /Users/shreyaumesh/.gemini/antigravity/scratch/QueueLess
cp -R /Users/shreyaumesh/.gemini/antigravity/scratch/QueueLess_backup_v1 /Users/shreyaumesh/.gemini/antigravity/scratch/QueueLess
```

## 3. Database-Only Backup Before Phase 5 Migrations
Before executing any additive schema migrations in Phase 5, create a timestamped copy of `database/queueless.db`:
```bash
cp database/queueless.db database/queueless.db.bak_v1
```
All v2 database additions will use additive `CREATE TABLE IF NOT EXISTS` / `CREATE VIEW IF NOT EXISTS` / `DROP ... IF EXISTS` statements so they can be cleanly reversed without touching existing tables or records.
