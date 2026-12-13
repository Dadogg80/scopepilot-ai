# Document 03 – Agent Architecture Specification

**Project:** ScopePilot AI (proposed project name)  
**File name:** `03-Agent-Architecture.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

## 1. Central orchestration

The Orchestrator Agent shall be the user's primary point of contact and coordinate the work between the specialist agents.

The orchestrator shall understand the user's intent, identify relevant agents, delegate tasks, handle dependencies, follow progress and compile the results.

The user shall not have to manage each agent manually.

## 2. Orchestration patterns

The architecture shall be able to support the following patterns from Microsoft Agent Framework:

| Pattern    | Area of use                                       |
| ---------- | ------------------------------------------------- |
| Sequential | Requirements specification → architecture → estimation |
| Concurrent | Independent technical analyses and risk assessments |
| Handoff    | Transfer of responsibility between specialists    |
| Group Chat | Joint assessment of complex issues                |
| Magentic   | Dynamic coordination of composite tasks           |

Orchestration in the MVP starts with explicit sequential dependencies, bounded retries and persisted step status (carried over from V3). Dynamic delegation and A2A are optional and require verified Foundry support. Microsoft Agent Framework is a candidate, not a confirmed requirement.

The recommendation is to prioritise sequential and parallel orchestration in the MVP. Magentic may be considered where dynamic task distribution actually adds value. It is not a requirement to implement all patterns in the first version.

## 3. Logical agent architecture

```mermaid
flowchart LR
  U[Internal user] --> O[Orchestrator Agent]
  O --> MI[Meeting Intelligence]
  O --> SR[Scope and Requirements]
  O --> SA[Solution Architect]
  O --> ES[Estimation]
  O --> RP[Resource Planning]
  O --> FI[Financial]
  O --> RQ[Risk and Quality]
  O --> PR[Proposal]
  O --> SE[Setup]
  O --> TM[Team Management]
  O --> TK[Technical Knowledge]
  MI & SR & SA & ES & RP & FI & RQ & PR & SE & TM & TK --> TL[Controlled tool layer]
  TL --> GK[Approval check]
  TL --> PG[(PostgreSQL)]
  TL --> DL[(Document storage)]
  TL --> KB[(Knowledge library)]
```

These are twelve logical agent roles, including the orchestrator. The number of independently deployed Foundry agents may be lower in the MVP.

## 4. Agent autonomy

The agents shall be able to independently retrieve relevant data, analyse information, prepare document drafts, delegate through the orchestrator and store intermediate results.

Human approval shall be required for external communication, changes to approved baseline data, binding commercial decisions and changes to approved scope.

The approval rules shall be enforced in the backend and not only through the agents' system instructions.

## 5. Missing information

No agent shall fabricate facts, employee competence, project requirements, costs or earlier customer agreements.

The recommended solution is that critical missing information stops the affected workflow, while independent tasks may continue.

Approved policy: see `02-System-Architecture.md` chapter 9.2. Critical gaps block the affected task, not necessarily the whole project.

| Situation | Action |
| --- | --- |
| Critical customer requirements missing | Block the affected requirements specification |
| Internal cost rate missing | Block the final financial calculation |
| Resource availability missing | Block a binding delivery date |
| Minor, non-critical detail missing | Register an open question |
| Independent tasks have sufficient basis | Continue |
| A temporary assumption is necessary | Mark clearly and ask for approval before it becomes authoritative |

Preliminary scenarios may be prepared with explicit assumptions, but shall not be presented as approved estimates or binding proposals.

## 6. Knowledge base and RAG

The agents shall be able to retrieve relevant history from earlier projects, scopes, documents, decisions and technical references.

The MVP shall prioritise structured data storage and simple, context-limited information retrieval. The architecture shall be prepared for extension with RAG, Azure AI Search and Foundry IQ.

Approved: Implement basic RAG in the MVP, but without a separate vector database or advanced search infrastructure. The MVP retrieves relevant structured information and document excerpts (limited by project and scope) before the agent performs the analysis. Semantic search, embeddings, Azure AI Search and Foundry IQ are deferred to phase 2, unless the simple solution proves insufficient.

## 7. Common tool contracts

All agent tools shall have a clear responsibility, documented parameters, structured results, input validation, access control and error handling.

Tools shall be limited to one clear task. Operations with side effects shall have approval checks and protection against unintended double execution.

## 8. Observability

All agent runs shall be traceable with agent identity, instruction version, model, project context, tool calls, execution time, errors, token consumption where available and result status.

The agents' basis for decisions shall be verifiable through sources, actions and results.

## 9. Agent overview

Twelve logical agent roles. The numbering has changed from V3 because Meeting Intelligence is new as agent 02. Individual specifications are in `agents/`.

| No. | Agent | Technical ID | Specification | Number in V3 |
| --- | --- | --- | --- | --- |
| 01 | Orchestrator | `orchestrator-agent` | [`agents/Orchestrator.md`](../agents/Orchestrator.md) | 01 Orchestrator |
| 02 | Meeting Intelligence | `meeting-intelligence-agent` | [`agents/Meeting-Intelligence.md`](../agents/Meeting-Intelligence.md) | (new in V4) |
| 03 | Scope & Requirements | `scope-requirements-agent` | [`agents/Scope-and-Requirements.md`](../agents/Scope-and-Requirements.md) | 02 Scope & Requirements |
| 04 | Solution Architect | `solution-architect-agent` | [`agents/Solution-Architect.md`](../agents/Solution-Architect.md) | 03 Solution Architect |
| 05 | Estimation | `estimation-agent` | [`agents/Estimation.md`](../agents/Estimation.md) | 04 Estimation |
| 06 | Resource Planning | `resource-planning-agent` | [`agents/Resource-Planning.md`](../agents/Resource-Planning.md) | 05 Resource Planning |
| 07 | Financial | `financial-agent` | [`agents/Financial.md`](../agents/Financial.md) | 06 Financial |
| 08 | Risk & Quality | `risk-quality-agent` | [`agents/Risk-and-Quality.md`](../agents/Risk-and-Quality.md) | 07 Risk & Quality |
| 09 | Proposal | `proposal-agent` | [`agents/Proposal.md`](../agents/Proposal.md) | 08 Proposal |
| 10 | Setup | `setup-agent` | [`agents/Setup.md`](../agents/Setup.md) | (new in V4) |
| 11 | Team & Resource Management | `team-resource-agent` | [`agents/Team-Management.md`](../agents/Team-Management.md) | (new in V4) |
| 12 | Technical Knowledge | `technical-knowledge-agent` | [`agents/Technical-Knowledge.md`](../agents/Technical-Knowledge.md) | (new in V4) |

## 10. Common requirements for agent output (carried over from V3)

All output shall be structured, schema-validated and versioned. Agents shall report missing data instead of inventing facts. The common result format is defined in `10-Agent-Tools-and-API-Contracts.md`. Per-agent acceptance requirements from V3 are included in each agent specification under "Acceptance requirements (carried over from V3)".

## 11. Risk & Quality Agent runs several times (approved)

Risk & Quality Agent is one agent that is activated several times, not several agents.

- **Before finance:** identifies technical risk, unknown dependencies, missing tasks, uncertainty and the need for a risk buffer.
- **After finance:** checks calculations, margins, cost basis and consistency between scope and price.
- **Final proposal check:** checks that the customer proposal does not contain internal cost rates or unapproved commitments.

In case of deviations the orchestrator goes back to the step that actually needs correcting, not necessarily the whole workflow.

## 12. Permanent technical agent IDs (approved)

The agents' identity shall not depend on the numbering. Each agent has a permanent technical ID (see the table in chapter 9), used in `agentId` in the result format.

## 12b. Agent hosting (approved, ADR-065)

The agents are hosted in Foundry Agent Service, not defined in code. Instructions and the JSON schema are configured in the Foundry portal and called from the Python backend by agent name or ID via `AIProjectClient`. The model deployment is `gpt-4.1-mini`. The owner writes the agent code himself. The instruction in each `agents/*.md` file is the source of truth, because prompts in the portal are outside Git. The Foundry configuration must be kept identical to it, and the instruction version is registered per run (chapter 8).

## 13. MVP status per agent (12 December 2026)

| No. | Agent | MVP status | Note |
| --- | --- | --- | --- |
| 01 | Orchestrator | Required | Simple chain that stops for approval |
| 02 | Meeting Intelligence | Required | Separate agent, not merged with Scope & Requirements |
| 03 | Scope & Requirements | Required | |
| 04 | Solution Architect | Required | Queries the component library for reuse |
| 05 | Estimation | Required | Checks the component list first. Reuse gives few hours, new work is estimated from scratch for the owner's developers |
| 06 | Resource Planning | Required | Uses a mock team file with bookings over time and cross-checks per person across projects |
| 07 | Financial | Required | Never calculates itself. Calls deterministic calculators as tools |
| 08 | Risk & Quality | Required, light | One review after Financial. Flags red margin, missing exclusions and deviating estimates |
| 09 | Proposal | Required | Fills a fixed Markdown template: summary, scope, exclusions, timeline, price. No internal finance |
| 10 | Setup | Optional | Runs at first start-up and when needed, outside the normal flow. Hand-written mock files replace it for now |
| 11 | Team & Resource Management | Optional | Bookings are in the mock team file for now |
| 12 | Technical Knowledge | Optional | The mock component file covers it for now |

MVP adjustment of chapter 11: Risk & Quality runs once after Financial in the MVP, not before and after. The full version (before finance, after finance and final check) applies later.

Later: the owner has free Azure credit, but the cost driver is tokens per run. A cost cap per run shall be set, and the number of agents may have to be consolidated. To be taken up later.

## 14. Task 05 clarification continuity and convergence (local; not deployed)

The application backend, not per-run agent IDs, owns the clarification lifecycle. It creates stable lineage-scoped IDs, appends answer/source/event history, records explicit resolution/reopening reasons, and derives blocking/important/optional priority from the scope agent's existing `blocking` signal. Meeting Intelligence and Scope & Requirements must check the original transcript and structured history before asking again; Risk & Quality receives the same context to detect contradiction without weakening its existing gates.

Convergence is measured by completed material answers/resolutions, not by a lower raw question count. Repeated questions merge only on exact normalized identity, conservative checklist paraphrases, or unambiguous lead-in matches. Ambiguous semantic candidates remain visible and are not suppressed. A material issue repeated without meaningful progress increments the stalled-round counter; two consecutive stalls surface owner escalation. This is a review signal only and never authorizes an incomplete proposal.

Agent reuse is controlled by deterministic per-stage input fingerprints. Outputs are reused only when the stage's inputs match; proposals are regenerated, and any changed scope/dependency invalidates downstream outputs. The run carries executed/reused counts and existing token/step timing data where available. No content is placed in telemetry.

The corresponding `agents/*.md` addenda are local proposals. They do not update Foundry portal configuration or deployed schemas; owner authorization is required before synchronization.
