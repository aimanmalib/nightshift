# Runbook: high CPU on the shop box

1. Check which process is busy (`list_processes`).
2. The usual cause is the order worker getting stuck. Restart `shop-worker`.
3. If CPU stays high after the restart, page the on-call engineer.
