# Validate matching failure signatures and regression gate receipts

Run `python tools/repro.py < receipt.json`. See the adjacent test for the receipt fields. Record the exact input, probe and full gate before making edits. Use this helper only when the gate starts green and a failed probe exits 1. Reproduce twice with a specific signature. After fixing the cause repeat the identical probe and full gate. Exit zero means the recorded checks agree. The helper never executes a command or authenticates the log. Inspect skips, changed assertions and artifacts separately. For non-green baselines use the skill's full comparison protocol.

Run the focused test with `cd tools && python -m unittest test_repro`.
