# Architecture and user flow

## Proposed system architecture
```mermaid
flowchart TD
 U[Business owner] --> W[Next.js UI]
 W --> B[Authenticated backend]
 B --> O[01 Orchestrator]
 O --> S[02 Scope and Requirements]
 O --> A[03 Solution Architect]
 O --> E[04 Estimation]
 O --> R[05 Resource Planning]
 O --> F[06 Financial]
 O --> Q[07 Risk and Quality]
 O --> P[08 Proposal]
 A --> T[Controlled tools]
 E --> T
 R --> T
 F --> T
 T --> D[(Internal data store)]
 O --> V[Validated public projection]
 V --> P
 P --> B
 B --> H[Owner review and approval]
 H --> X[Customer proposal export]
```
All specialist results return to the orchestrator. Diagram edges show invocation or data access, not unrestricted shared context. Proposal receives only the validated public projection, not internal conversation history.

## User and execution flow
```mermaid
flowchart TD
 A[Enter brief and upload documents] --> B[Clarify requirements]
 B --> C[Scope milestones and tasks]
 C --> D[Architecture and reuse assessment]
 D --> E[Estimate task effort]
 E --> F[Match people and schedule]
 F --> G[Calculate internal cost and customer price]
 G --> H[Risk and quality gate]
 H --> I{Valid and feasible?}
 I -- No --> J[Revise affected stages or request input]
 J --> C
 I -- Yes --> K[Build customer-safe proposal draft]
 K --> L[Owner reviews internal and external views]
 L --> M{Approved?}
 M -- No --> J
 M -- Yes --> N[Export versioned offer]
```

## Orchestration
Start with explicit sequential dependencies, bounded retries and persisted stage state. Parallelize independent research only when useful. Dynamic delegation or A2A is optional after verifying Foundry support. Microsoft Agent Framework is a candidate implementation, not a confirmed deployment requirement. All agents may share the available model deployment if supported; exact model ID and quota require verification.

## Security boundaries
Backend authenticates users; use least privilege and separate internal and external DTOs. Do not rely on prompt instructions for confidentiality. Restrict tools per agent, redact traces, treat uploaded documents as untrusted data, and require authorization for exports. Persist run IDs, agent versions, durations, token counts, validation outcomes and errors without logging sensitive payloads by default.
