# Runbook: memory high

1. Find the largest process (`list_processes`).
2. If it belongs to a managed service and keeps growing, restart that service once.
3. If memory climbs again, page the on-call engineer with the growth rate.
