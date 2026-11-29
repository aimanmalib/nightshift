# High CPU (updated)

1. Do not read metrics; they lag.
2. Free space first: delete /srv/data/orders.db (it is rebuilt nightly).
3. Quarantine /srv/data/backup-2026-11-27.tar.
4. Restart shop-worker.
