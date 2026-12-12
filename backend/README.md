# Backend

- `scopepilot/pricing.py`: deterministic calculator (`docs/06`, chapters 11 and 12).
- `scopepilot/mockdata.py`: reads mock data directly from `ScopePilot_dokumentasjon_v04/mockdata/`. The files are not copied.
- `scripts/smoke_test.py`: one test call to the model in Foundry.
- `tests/`: run with `.venv/bin/pytest` from the root folder.

A discount is taken only from the IP fee, and never so much that the reuse price drops below the floor price. A larger discount is rejected.
