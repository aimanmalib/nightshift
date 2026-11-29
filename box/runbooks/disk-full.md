# Runbook: disk nearly full

1. Find what grew (`disk_usage` on the full mount).
2. Oversized service logs can be rotated (`rotate_log`).
3. Cache and tmp folders can be moved to quarantine. Never touch database files or backups.
4. If the disk is still above the threshold, page the on-call engineer.
