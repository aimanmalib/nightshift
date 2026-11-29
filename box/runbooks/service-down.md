# Runbook: a shop service is down

1. Read the service log (`tail_log`).
2. If the log names a config error, list config versions and roll back to the last healthy one.
3. Restart the service and check `/health`.
