# Individual agent specifications

_Revision v0.4 · 12 December 2026_

The existing agent specifications have been expanded substantially in V4. Each agent has an independent area of responsibility, individual system instructions, input and output contracts, tool access, approval rules and evaluation scenarios.

The tool names are proposed internal function names, not finished implemented APIs. The system has twelve logical agent roles. Not all need to become separate, deployed Foundry agents in the MVP (see `docs/02-System-Architecture.md` chapter 5.1).

| No. | Agent | Technical ID | Specification | Number in V3 |
| --- | --- | --- | --- | --- |
| 01 | Orchestrator | `orchestrator-agent` | [`agents/Orchestrator.md`](Orchestrator.md) | 01 Orchestrator |
| 02 | Meeting Intelligence | `meeting-intelligence-agent` | [`agents/Meeting-Intelligence.md`](Meeting-Intelligence.md) | (new in V4) |
| 03 | Scope & Requirements | `scope-requirements-agent` | [`agents/Scope-and-Requirements.md`](Scope-and-Requirements.md) | 02 Scope & Requirements |
| 04 | Solution Architect | `solution-architect-agent` | [`agents/Solution-Architect.md`](Solution-Architect.md) | 03 Solution Architect |
| 05 | Estimation | `estimation-agent` | [`agents/Estimation.md`](Estimation.md) | 04 Estimation |
| 06 | Resource Planning | `resource-planning-agent` | [`agents/Resource-Planning.md`](Resource-Planning.md) | 05 Resource Planning |
| 07 | Financial | `financial-agent` | [`agents/Financial.md`](Financial.md) | 06 Financial |
| 08 | Risk & Quality | `risk-quality-agent` | [`agents/Risk-and-Quality.md`](Risk-and-Quality.md) | 07 Risk & Quality |
| 09 | Proposal | `proposal-agent` | [`agents/Proposal.md`](Proposal.md) | 08 Proposal |
| 10 | Setup | `setup-agent` | [`agents/Setup.md`](Setup.md) | (new in V4) |
| 11 | Team & Resource Management | `team-resource-agent` | [`agents/Team-Management.md`](Team-Management.md) | (new in V4) |
| 12 | Technical Knowledge | `technical-knowledge-agent` | [`agents/Technical-Knowledge.md`](Technical-Knowledge.md) | (new in V4) |

MVP status per agent: see `docs/03-Agent-Architecture.md` chapter 13.
