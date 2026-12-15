# ScopePilot AI – project documentation

Version 0.4 | 12 December 2026 | Draft for review

Internal AI agent platform for a consulting firm. It covers the process from customer meeting through requirements specification, architecture, estimation, resource planning and finance to customer proposal, and preserves project knowledge and decisions throughout the customer's project lifecycle. Microsoft Foundry, twelve logical agent roles and an integrated Next.js application. "ScopePilot AI" is the proposed project name (ADR-041).

V4 replaces V3. V3 is archived in `../archive/`. See [CHANGELOG.md](CHANGELOG.md) for what has changed, what has been carried over from V3 and what is unclear.

## Documentation

- [01 PRD](docs/01-PRD.md)
- [02 System Architecture](docs/02-System-Architecture.md)
- [03 Agent Architecture](docs/03-Agent-Architecture.md)
- [04 Data Model](docs/04-Data-Model.md)
- [05 Workflows](docs/05-Workflows.md)
- [06 Finance and Estimation](docs/06-Finance-and-Estimation.md)
- [07 Development Plan](docs/07-Development-Plan.md)
- [V2 Roadmap and Product Experience (current priorities)](docs/13-V2-Roadmap-and-Product-Experience.md)
- [08 Test and Quality Plan](docs/08-Test-and-Quality-Plan.md)
- [09 Decision Log](docs/09-Decision-Log.md)
- [10 Agent Tools and API Contracts](docs/10-Agent-Tools-and-API-Contracts.md)
- [11 Security and GenAIOps](docs/11-Security-and-GenAIOps.md)
- [Agent specifications (12 agents)](agents/README.md)
- Diagrams (Mermaid source): `diagrams/`
- Mock data and golden case (synthetic): `mockdata/`

Decisions from the 11 open points were approved by the owner on 12 December 2026.

## Status

Adopted requirements are separated from proposed technical choices and unresolved decisions. Model deployment, Foundry orchestration, commercial policies and hosting must still be verified. Only synthetic data is allowed. No production resources have been created by this documentation, and there are no integrations with external business systems.
