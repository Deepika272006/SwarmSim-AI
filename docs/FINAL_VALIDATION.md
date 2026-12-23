# Final Validation - 23 December 2026

## Regression execution

- Total scripts: 26
- Successful executions: 26
- Failed executions: 0
- Timeouts: 0
- Errors: 0
- Unverified scripts: 0

## AgentBoxd validation

- Mocked unit tests: 6/6 passed
- Render-hosted reporting syntax check: passed
- Live native agent events: verified
- Operator-review draft: created successfully

## Route planning and clearance

- A* routes found: 10/10
- Controlled clearance tests: 5/5 passed
- Saved routes meeting clearance requirements: 4/10
- Saved routes flagged as unsafe: 6/10

Successful script execution does not imply that every
candidate route is safe or that all mission modes
have been validated.

## Reproduction prerequisites

Python 3.12 and dependencies from requirements.txt.

The following archived simulation artifacts were
recovered from the original development workspace:

- data/continuous_occupancy_map.npy
- data/frontier_map.npy
- data/geofence_exploration_assignments.json
- data/exploration_routes.json

These runtime artifacts are excluded from Git.
A fresh clone requires recovery or regeneration
of these artifacts before running the full suite.

Run the regression suite with:

    python run_final_regression.py

Results are written to results/validation/regression/.

This validation concerns software simulation and
does not establish physical drone flight safety.
