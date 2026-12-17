# Document 02 – System Architecture Specification

**Project:** ScopePilot AI (proposed project name)  
**File name:** `02-System-Architecture.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

## 1. Overall system architecture

**Current deployment and V2 sequencing (15 December 2026):** Next.js on Vercel is the UI and protected proxy; FastAPI on Azure Container Apps owns the agent workflow. Keep the existing access boundary. V2 plans PostgreSQL for new owner projects, a durable worker/checkpoints and private Blob storage for artefacts; preserve the existing files as a read-only archive. Introduce server-enforced workspace ownership with one owner first. Invitations, guests, additional members and scale-out are deferred. The new product entry must never preload workspace data. See the [current roadmap](13-V2-Roadmap-and-Product-Experience.md) for acceptance gates; the earlier architecture statements below are historical design context where they conflict with this update.

The application shall be built as an integrated Next.js application with TypeScript, where both frontend and backend are handled within the same application. Microsoft Foundry shall be used as the platform for the AI agents.

The architecture shall be modular, so that new agents, tools and integrations can be added without extensive changes to existing functionality.

The MVP shall not be based on an unnecessarily complicated microservice architecture. The components shall nevertheless have a clear division of responsibility, so that individual services can later be separated out if the system's complexity or scaling needs call for it.

## 2. Technology stack

| Component                    | Technology                                             | Status                |
| ---------------------------- | ------------------------------------------------------ | --------------------- |
| Frontend                     | Next.js, React, TypeScript                             | Planned, used in the MVP (locally) |
| Backend                      | Next.js, TypeScript                                    | Planned, used in the MVP (locally) |
| Agent platform               | Microsoft Foundry                                      | Approved              |
| Agent orchestration          | Microsoft Agent Framework / Foundry Workflows          | Technical choice pending |
| Database                     | PostgreSQL (locally via Docker, Azure Database for PostgreSQL in production) | Planned, deferred in the MVP |
| ORM                          | Prisma                                                 | Planned, deferred in the MVP |
| Document storage             | Azure Blob Storage                                     | Proposed              |
| Advanced knowledge retrieval | Azure AI Search / Foundry IQ                           | Phase 2 (deferred)    |
| Transcription                | Azure AI Speech, post-processing of recordings first   | Approved |
| Email                        | Resend, behind an internal EmailService interface      | Approved |
| Observability                | Azure Monitor, Application Insights and Foundry Tracing | Proposed             |
| Version control              | GitHub                                                 | Planned               |
| CI/CD                        | GitHub Actions                                         | Proposed              |
| Authentication               | Microsoft Entra ID                                     | Approved, deferred in the MVP |
| Hosting                      | Local development first. Then Next.js frontend on Vercel (free tier) and agent chain/backend on Azure (credits) | Approved, deferred in the MVP |
| Job queue                    | PostgreSQL-based job queue with a separate worker process | Approved, deferred in the MVP |
| Secrets                      | Azure Key Vault                                        | Approved, deferred in the MVP |

The existing Azure account, Microsoft Foundry project and model deployment shall be reused where this is technically and economically appropriate.

### 2.1 MVP scope (12 December 2026)

The MVP is for one user (the owner), runs locally on his Mac and is not an enterprise solution. The table above is the target architecture. For the MVP the following applies:

| Area | MVP | Deferred |
| --- | --- | --- |
| Runtime environment | Local. Next.js as UI, Python (venv) and Foundry SDK in step 0 | Hosting |
| Storage | JSON files and mock data in the repo | PostgreSQL and Prisma, until the need arises |
| Authentication | None (local single user) | Microsoft Entra ID |
| Hosting | Local | Frontend on Vercel, agent chain/backend on Azure |
| Job queue | Simple chain that stops for approval | PostgreSQL queue and worker |
| Secrets | `.env` locally, never in git | Azure Key Vault |
| Foundry | Existing project with GPT-4.1 mini is set up | No "test Foundry" step, just one test call |

The UI in the MVP is Next.js running locally. Next.js is connected to the Python agent chain through a small FastAPI service (ADR-062). The frontend (Vercel) calls FastAPI, which runs the agent chain (Azure) and the Foundry SDK. The decisions in the rest of the document describe the target architecture and apply when the MVP is extended.

Model name, deployment and quota in Foundry must be verified. All agents may share the available model deployment if supported (carried over from V3).

## 3. User interface

The dashboard shall be the application's primary interface.

The orchestrator's AI chat shall be available from all pages and be able to receive context about the customer, project or scope the user is working on.

The user interface shall support display of agent activity, workflow status, documents, clarification questions and approval requests.

Main navigation (conceptual): Dashboard, Customers, Projects, Meetings, Documents, Resources, Finance, Knowledge, Agents, Approvals and Settings.

The project overview on the dashboard shows key figures and agent activity, with the orchestrator's chat available alongside:

| Key figure | Example value |
| --- | --- |
| Active projects | 4 |
| Approvals | 2 |
| Active scopes | 6 |
| Agent tasks | 3 |

Examples of agent activity: "Requirements specification prepared", "Estimation in progress", "Clarification needed". Example of an orchestrator message: "The requirements specification is ready. I have identified two questions that affect the delivery date."

_Conceptual wireframe with fictitious example data. Not final UI design._

## 4. High-level architecture diagram

```mermaid
flowchart TD
  U[Internal user] --> W[Next.js Dashboard]
  W --> C[AI chat]
  W --> B[Next.js Backend]
  C --> B
  B --> F[Microsoft Foundry]
  F --> O[Orchestrator]
  O --> S[Specialist agents]
  S --> T[Agent Tools]
  T --> B
  B --> P[(PostgreSQL)]
  B --> DS[(Document Storage)]
  B --> K[(Technical Knowledge Library)]
  B --> A[Approval Engine]
  A --> E[Email Service]
  B -.-> OBS[Observability]
  F -.-> OBS
```

The system architecture is divided into six logical layers:

| Layer                  | Area of responsibility                        |
| ---------------------- | --------------------------------------------- |
| Presentation Layer     | Dashboard, chat and document viewing          |
| Application Layer      | APIs, workflows and business logic           |
| Agent Layer            | Orchestrator and specialist agents            |
| Tool Layer             | Controlled tools and integrations             |
| Data & Knowledge Layer | Database, documents and knowledge             |
| Governance Layer       | Security, approval, logging and evaluation    |

## 5. Microsoft Foundry and agent orchestration

Microsoft Foundry shall be the central platform for agent execution and model access.

An overall Orchestrator Agent shall coordinate the specialist agents, manage task dependencies, delegate work and compile results.

The workflows shall support both sequential and parallel execution where appropriate.

Dynamic orchestration shall be used when the task requires it. Magentic Orchestration may be considered for more complex workflows, but shall not be introduced if simpler orchestration covers the need.

The final technical orchestration mechanism must be verified against the available Foundry setup.

Orchestration starts with explicit sequential dependencies, bounded retries and persisted state per step (carried over from V3). Independent research and analysis is parallelised only when it adds value.

### 5.0 Agent hosting (ADR-065)

The agents are hosted in Foundry Agent Service on the model deployment `gpt-4.1-mini`. Each agent's instructions and JSON output schema are configured in the Foundry portal. The Python backend calls an agent by name or ID through `AIProjectClient` and validates the result against the common result format (`10-Agent-Tools-and-API-Contracts.md` chapter 3). The backend still owns tools, approvals and calculations. Because prompts live outside Git, the instructions in `agents/*.md` are the source of truth, and the Foundry configuration shall mirror them (instruction text and version recorded in each run).

### 5.1 Logical agent roles

```mermaid
flowchart LR
  O[Orchestrator Agent] --> MI[Meeting Intelligence]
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
```

The system has twelve defined logical agent roles, including the orchestrator.

This does not necessarily mean that all roles must be implemented as separate, deployed Foundry agents in the MVP. The technical implementation shall be assessed on the basis of functionality, complexity, cost and the need for isolation.

Individual agent instructions are documented in separate agent specifications.

## 6. Backend and agent tools

The agents shall communicate with the application's backend through clearly defined tools.

The backend shall handle validation, access control, business rules, database operations and approvals.

The agents shall not have unlimited, direct access to the database.

Each tool shall have a clear area of responsibility, structured input and output contracts, error handling and logging.

MCP may be used where it provides a real architectural advantage, but shall not be a mandatory intermediate layer for all internal functions.

### 6.1 Tool categories

| Tool category          | Example                           | Approval    |
| ---------------------- | --------------------------------- | ----------- |
| Data Retrieval         | Fetch project information         | No          |
| Knowledge Retrieval    | Fetch technical references        | No          |
| Analysis               | Calculate project cost            | No          |
| Draft Management       | Create PRD draft                  | No          |
| Data Modification      | Change approved employee cost     | Yes         |
| Commercial Actions     | Change approved proposal          | Yes         |
| External Communication | Send email to customer            | Yes         |

### 6.2 Tool execution

```mermaid
sequenceDiagram
  participant A as Agent
  participant T as Tool Layer
  participant B as Backend
  participant D as Database
  A->>T: Structured tool request
  T->>B: Validated request
  B->>B: Check access and policy
  alt Operation allowed
    B->>D: Execute operation
    D-->>B: Result
    B-->>T: Structured result
    T-->>A: Tool response
  else Approval or access missing
    B-->>T: Rejected or waiting
    T-->>A: Status and justification
  end
```

Business-critical rules shall be enforced in the backend, not solely through the agents' system instructions.

**Internal and customer-facing information (carried over from V3).** The arrows in the architecture diagrams show calls or data access, not unlimited shared context. Proposal Agent shall only receive a validated, customer-facing projection of project data (without internal rates, costs, margins or private effort data), not the internal conversation history. Internal and external DTOs shall be kept separate in the backend. See `11-Security-and-GenAIOps.md`.

## 7. Database and document storage

PostgreSQL is the planned structured store for new V2 projects. Confirm the data-access approach with the existing FastAPI service before choosing an ORM; the earlier Prisma proposal is not an implementation commitment.

The database shall handle, among other things, customers, projects, scopes, requirements, decisions, employees, competence, availability, estimates, financial calculations, proposals and approvals.

A separate document storage solution shall handle meeting transcriptions, uploaded documents and generated documents.

Private Azure Blob Storage is the V2 direction for recordings and files. PostgreSQL holds their workspace, project and version references. Deployment, storage configuration and retention rules are not decided by this document.

### 7.1 Division of responsibility between storage components

| Component | Role | Content |
| --- | --- | --- |
| **PostgreSQL** | Structured and authoritative information | Customers, projects, scopes, requirements, decisions, employees, estimates, finance, approvals and agent status |
| **Document Storage** | Documents and larger files | Audio recordings, transcription files, customer documents, PDFs, attachments and generated project deliverables |
| **Technical Knowledge** | Curated reference library | Reusable components, reference estimates, technical templates and documented experience |
| **Knowledge Retrieval** | Contextual information retrieval | Relevant project history, source references and future semantic search through RAG |

Document metadata, ownership, versions and source references shall be registered in the structured database.

Any search index shall be a derived representation of authoritative data, not the system's primary source of truth.

## 8. Knowledge Management and RAG

The architecture shall be prepared for Retrieval-Augmented Generation (RAG).

The agents shall be able to retrieve relevant information from earlier customer meetings, decisions, project phases, requirements specifications and technical knowledge sources.

The MVP shall prioritise structured data storage and simple, targeted information retrieval over establishing extensive search infrastructure from day one.

### 8.1 Knowledge Retrieval Architecture

```mermaid
flowchart TD
  A[Agent request] --> R[Retrieval Service]
  R --> F[Project and scope filter]
  F --> S1[(Structured project data)]
  F --> S2[(Document store)]
  F --> S3[(Technical knowledge library)]
  F -.-> S4[(Semantic search index - future)]
  S1 --> X[Relevant context]
  S2 --> X
  S3 --> X
  S4 -.-> X
  X --> M[Sources and metadata]
  M --> A
```

### 8.2 Knowledge areas

The system shall distinguish between project-specific knowledge and the organisation's general technical knowledge.

Project-specific knowledge includes customer meetings, requirements, earlier proposals, clarifications, exclusions, decisions and change history.

General technical knowledge includes existing components, technical templates, approved reference estimates, integration patterns and documented development experience.

### 8.3 Retrieval principles

The agents shall not load the customer's entire history on every request.

Information retrieval shall be limited by project, scope, document type, relevance and approval status.

Approved decisions and structured requirements shall have priority when the agent assesses previously agreed commitments.

Closed scopes shall still be usable as a historical knowledge base.

### 8.4 Future extension

Azure AI Search, Foundry IQ, embeddings, semantic search and hybrid retrieval may be considered when the data volume and information needs call for it.

RAG is a strategic architectural direction.

Approved: Implement basic RAG in the MVP, but without a separate vector database or advanced search infrastructure. The MVP retrieves relevant structured information and document excerpts (limited by project and scope) before the agent performs the analysis. Semantic search, embeddings, Azure AI Search and Foundry IQ are deferred to phase 2, unless the simple solution proves insufficient.

## 9. Agent autonomy and Human-in-the-Loop

The agents shall be able to work independently within defined authority.

They shall be able to analyse customer data, retrieve information, delegate tasks through the orchestrator, produce document drafts and store intermediate results without requiring approval after each individual step.

The user shall be involved when a significant decision or approval is required.

### 9.1 Approval Engine

```mermaid
flowchart TD
  A[Agent proposes action] --> P[Backend Policy Engine]
  P --> Q{Requires approval?}
  Q -- No --> X[Execute allowed action]
  Q -- Yes --> R[Create approval request]
  R --> U[User reviews]
  U -- Approve --> V[Validate action and version]
  V --> Y[Execute approved action]
  U -- Reject --> Z[Register rejection]
  U -- Request change --> W[Agent revises proposal]
  Z --> W
  X --> L[(Audit Log)]
  Y --> L
  Z --> L
```

The approval mechanism shall be common to all agents.

An approval shall be linked to a concrete action, document version or data version, so that it cannot be reused on substantially changed content.

### 9.2 Missing information

The agents shall not invent information.

The recommended workflow is that critical information gaps block the affected task, while other independent tasks may continue.

The agents shall identify what is missing, why the information is necessary and what consequences the gap has.

Approved policy: critical gaps block the affected task, not necessarily the whole project.

| Situation | Action |
| --- | --- |
| Critical customer requirements missing | Block the affected requirements specification |
| Internal cost rate missing | Block the final financial calculation |
| Resource availability missing | Block a binding delivery date |
| Minor, non-critical detail missing | Register an open question |
| Independent tasks have sufficient basis | Continue |
| A temporary assumption is necessary | Mark clearly and ask for approval before it becomes authoritative |

Preliminary scenarios may be prepared with explicit assumptions, but shall not be presented as approved estimates or binding proposals.

### 9.3 Automatic start

Automatic start of relevant agent work when a customer meeting or project description is registered is proposed.

The user shall be able to pause, cancel or override the workflow.

Approved: Yes. When the user finalises the registration of a customer meeting, a transcription or a project basis, the relevant agent analysis starts automatically. The user can pause, cancel and override the workflow. Uploading an unfinished document shall not necessarily trigger an expensive agent run. Automatic start does not mean automatic approval.

## 10. Workflow Execution and task status

The system shall preserve the workflow's status outside the language model's conversation context.

The orchestrator shall have access to structured information about tasks, dependencies, results, errors, clarifications and approvals.

The following task statuses are proposed:

| Status                | Description                    |
| --------------------- | ------------------------------ |
| `pending`             | The task has been created      |
| `queued`              | The task is waiting for execution |
| `running`             | The agent is working on the task |
| `validating`          | The result is checked before the task can be set to completed |
| `needs_clarification` | Information is missing         |
| `awaiting_approval`   | Human approval is required     |
| `needs_revision`      | The result has been rejected or revision has been ordered; a new version must be prepared |
| `paused`              | The task has been paused       |
| `completed`           | The task is performed and validated |
| `failed`              | The task has failed            |
| `cancelled`           | The task has been cancelled    |

```mermaid
stateDiagram-v2
  [*] --> pending
  pending --> queued
  pending --> cancelled
  queued --> running
  queued --> cancelled
  running --> paused
  paused --> running: resume
  paused --> cancelled
  running --> needs_clarification
  needs_clarification --> running: information supplied
  running --> awaiting_approval
  awaiting_approval --> running: approved
  awaiting_approval --> needs_revision: revision requested
  awaiting_approval --> needs_revision: rejected
  needs_revision --> running
  running --> validating
  validating --> completed
  validating --> needs_revision
  running --> failed
  failed --> queued: safe retry
  running --> cancelled
  completed --> [*]
  cancelled --> [*]
```

Rules for task status (approved):

- A task is not `completed` until the result has been validated.
- A rejected approval shall never automatically lead to execution.
- Pause shall preserve the workflow's state.
- A completed result shall not be overwritten. Revisions create new versions.

Automatic retries shall be limited, be idempotent and only be performed when the operation is safe to repeat.

Approved: PostgreSQL-based job queue with a separate worker process in the MVP. Long-running agent workflows shall not depend on a single HTTP request remaining open. This provides persistent task status, controlled retry, pause, resumption and handling of interruptions. Azure Service Bus or a more advanced workflow engine may be considered later. Redis, Kafka or extensive distribution architecture is not necessary in the MVP.

```mermaid
flowchart LR
  UI[Next.js UI] --> API[Backend API]
  API --> Q[(Persistent Job Queue - PostgreSQL)]
  Q --> W[Workflow Worker]
  W --> F[Microsoft Foundry]
  W --> S[(Workflow State)]
  S --> API
```

## 11. Meeting recording and transcription architecture

The system shall support processing of customer meetings in Norwegian and English, including identification of different speakers through speaker diarization.

Recording shall not be started without documented consent.

Flow for meeting processing:

1. **Customer meeting** – recording with documented consent.
2. **Speech-to-Text** – Norwegian, English and speaker diarization.
3. **Structured transcription** – timestamps and speaker references.
4. **Meeting Intelligence Agent** – analysis of statements, requirements and decisions.
5. **The project's knowledge base** – minutes, source references and decision register.

Transcriptions shall be linkable to specific projects and scopes.

Speaker identification, uncertain transcriptions and missing information shall be correctable manually.

Approved: Azure AI Speech, with processing of audio recordings after the meeting as the first implementation. Microsoft documents support for Norwegian, language identification and speaker diarization, but the concrete combination of language, model and features must be tested. Advanced real-time analysis is not included at first. The quality of recordings, transcriptions, speaker references and timestamps is secured first.

## 12. Document management and versioning

The system shall support creation, editing, AI-assisted revision and approval of documents.

This includes PRDs, technical architecture documents, estimates, resource plans, financial calculations and customer proposals.

Approved document versions shall be preserved.

```mermaid
flowchart TD
  A[AI-generated draft] --> B[Manual or AI editing]
  B --> C[New document version]
  C --> D[Approval]
  D --> E[Approved version]
  E --> F[Later need for change]
  F --> G[New draft]
  G --> B
```

A later change shall create a new version rather than overwrite an approved document.

A simple structured document editor is sufficient in the MVP. Advanced document editing and detailed visual comparison of document versions may be implemented later.

## 13. Project and scope architecture

The system shall support several projects per customer and several parallel scopes per project.

Example of a customer project with three parallel scopes (fictitious customer):

| Scope | Status | Content |
| --- | --- | --- |
| Scope 01 | Closed | Original delivery |
| Scope 02 | Active | New functionality |
| Scope 03 | Draft | Future delivery |

All scopes have their own requirements, their own estimate, their own proposal and their own history, but share the customer project's common history and decision basis.

Each scope shall be able to have its own lifecycle, document versions, proposals, approvals and deliverables.

Historical decisions shall be available when the agents analyse new customer requests.

Changes in one scope shall not automatically change other scopes.

## 14. Financial calculation architecture

Language models shall be used for analysis, recommendations and explanation of financial results, but shall not be responsible for authoritative mathematical calculations.

Financial calculations shall be implemented as deterministic, testable backend functions.

```mermaid
flowchart TD
  EA[Estimation Agent] --> CS[Calculation Service]
  RP[Resource Planning Agent] --> CS
  RA[Risk Assessment] --> CS
  KS[Approved cost rates] --> CS
  FS[Financial Settings] --> CS
  CS --> FA[Financial Agent]
  FA --> PA[Price recommendation]
  PA --> GK[Approval check]
  GK --> PR[Proposal Agent]
```

The calculation layer shall support project cost, hourly costs, external costs, risk buffer, margin, sales price, discounts and financial alternatives.

The standard target margin is 35 percent.

Internal financial information shall not be exposed in customer-facing documents.

## 15. Email and external communication

The architecture shall be prepared for a dedicated email address for project communication.

The agents shall be able to prepare email drafts, link communication to relevant projects and analyse incoming customer replies.

All external sending shall go through the backend's approval check.

```mermaid
flowchart TD
  subgraph UT[Outgoing]
    direction LR
    A[Agent] --> U[Email draft] --> G[Approval] --> P[Email Provider] --> K[Customer]
  end
  subgraph INN[Incoming]
    direction LR
    I[Incoming email] --> ID[Project identification] --> MI[Meeting Intelligence]
  end
  UT -->|Customer reply| INN
```

Approved: Resend as provider, behind an internal `EmailService` interface so that the provider can be replaced without changing the agents' instructions. Resend documents incoming email via webhooks and idempotency keys when sending, which fits the requirements for project communication and protection against double sending. All actual sending requires a valid approval. Resend is classified as communication infrastructure, not an external business system. The email domain and details for inbound handling remain.

| Action | MVP |
| --- | --- |
| Prepare email drafts | Allowed autonomously |
| Suggest replies to customer enquiries | Allowed autonomously |
| Analyse incoming email | Allowed autonomously |
| Send email after explicit approval | Allowed |
| Send email without approval | Not allowed |
| Automatic sales follow-up | Out of scope |
| Integration with external CRM, ERP and accounting systems | Out of scope |

Since the project is fictitious, test sendings shall go to controlled test addresses.

## 16. Security architecture

The system shall follow the principle of least privilege and clearly separate the user's access, the agents' authority and the backend's system rights.

| Security boundary | Responsibility |
| --- | --- |
| User and browser | Authenticated user. No database or model keys in the client |
| The application's security boundary | Authentication, Authorization, Input Validation, Approval Engine, Tool Policies and Audit Logging |
| Microsoft Foundry | Limited tool access |
| Data and services | Controlled server access |

### 16.1 Security requirements

- Authentication and authorisation shall be enforced on the server side.
- API keys and other secrets shall never be exposed in the frontend.
- The agents shall only have access to explicitly assigned tools.
- Project data shall be limited to the relevant project context.
- Imported documents shall be treated as data, not as authoritative system instructions.
- The system shall have protection against prompt injection and unauthorised tool calls.
- External actions shall require explicit approval.
- Significant changes shall be registered in the audit log.
- Consent, data storage, deletion and privacy shall be handled as explicit system requirements.
- The MVP shall use synthetic data.

Approved: Microsoft Entra ID for the application's internal user, and Azure Key Vault for secrets. User authentication in ScopePilot and the application's access to Foundry are treated as separate security mechanisms. The Azure access model (RBAC) must be determined before rollout.

### 16.2 Security boundary around Proposal Agent

The separation between internal and customer-facing data is enforced technically in the backend, not just through system instructions. Proposal Agent receives a validated Public Proposal DTO, not internal calculations.

```mermaid
flowchart TD
  A[Internal Project Data] --> B[Financial Calculation]
  B --> C[Risk and Quality Validation]
  C --> D[Public DTO Builder]
  D --> E[Disclosure Validation]
  E --> F[Proposal Agent]
  F --> G[Proposal Draft]
  G --> H[Final Validation]
  H --> I[Owner Approval]
  I --> J[Export or Approved Email]
```

## 17. Observability and GenAIOps

Observability shall be an integrated part of the architecture from the first development milestone.

The system shall make it possible to follow a user request through the orchestrator, the specialist agents, the tool calls and the backend operations.

```mermaid
flowchart TD
  U[User request] --> C[Correlation ID]
  C --> O[Orchestrator Run]
  O --> A1[Agent Run 1]
  O --> A2[Agent Run 2]
  A1 --> T1[Tool Call 1]
  A2 --> T2[Tool Call 2]
  O --> TM[Tracing and Monitoring]
  A1 --> TM
  A2 --> TM
  T1 --> TM
  T2 --> TM
  TM --> OD[Observability Dashboard]
```

### 17.1 Information to be registered

| Area           | Information                                |
| -------------- | ------------------------------------------ |
| Agent identity | Agent name and version                     |
| Model          | Model and deployment                       |
| Instructions   | System prompt version                      |
| Context        | Project ID and scope ID                    |
| Workflow       | Run ID and Task ID                         |
| Tool calls     | Tool name, status and duration             |
| Resource use   | Token consumption and available cost data  |
| Quality        | Evaluation results                         |
| Errors         | Error code and error category              |
| Approvals      | Status and action                          |
| Results        | Output status and document references      |

Sensitive information and secrets shall not be stored uncritically in logs.

Observability shall be based on verifiable actions, sources, results and available telemetry, not hidden internal reasoning from the language model.

### 17.2 Cost monitoring

The system shall be able to monitor model usage, agent runs, repeated tool calls and Azure-related operating costs.

Appropriate limits shall be established for the number of agent iterations, retries, model usage and execution time.

Exact limits are determined when the available model, workflows and Azure costs have been verified.

## 18. Deployment Architecture

Existing Azure resources and the Microsoft Foundry project shall be reused where appropriate.

The following diagram shows a proposed future deployment architecture. It does not represent resources that have already been created.

```mermaid
flowchart TD
  subgraph Azure
    FP[Microsoft Foundry Project] --> MD[Model Deployment]
    PG[(PostgreSQL)]
    BS[(Blob Storage)]
    KV[Key Vault]
    AM[Azure Monitor]
  end
  subgraph Development
    LOC[Local development environment] --> GH[GitHub Repository]
    GH --> GA[GitHub Actions CI/CD]
  end
  GA --> HOST[Next.js Hosting - Azure Container Apps]
  HOST --> FP
  HOST --> PG
  HOST --> BS
  HOST --> KV
  HOST --> EP[Email Provider]
  HOST -.-> AM
```

### 18.1 Development environments

The architecture shall be able to support a local development environment, a test environment and a production environment.

In the first phase we shall prioritise a simple development environment that works with existing Foundry resources.

Unnecessary Azure resources shall not be created, and no new costs shall be incurred, without the need having been assessed.

Approved hosting model: local development first, then split hosting. The Next.js frontend is hosted on Vercel (free tier). The agent chain and backend run on Azure with the owner's credits, because long agent runs may hit the time limits of Vercel functions (ADR-061). Costs and availability shall be verified before rollout.

| Component | Approved solution |
| --- | --- |
| Local development | MacBook and Next.js |
| Local database | PostgreSQL through Docker |
| Agent platform | Existing Microsoft Foundry project |
| Application hosting | Frontend: Vercel (free tier). Agent chain/backend: Azure |
| Production database | Azure Database for PostgreSQL |
| Document storage | Azure Blob Storage |
| Secrets | Azure Key Vault (deferred in the MVP) |
| Monitoring | Application Insights |

## 19. Scalability and future extensions

The MVP shall be designed for one internal user, but with an architecture that does not unnecessarily limit future development.

Possible later extensions include:

- Several internal users and role-based access.
- Several organisations and possible SaaS architecture.
- Advanced RAG and semantic knowledge retrieval.
- Advanced AI-assisted meeting guidance.
- Extended document editing.
- Calendar integrations.
- Agent-to-agent communication through A2A where it adds value.
- Invoicing and payment follow-up.
- More advanced orchestration and automation.

These extensions shall not be implemented in the MVP without an explicit scope change.

## 20. Architecture decisions and unresolved points

| Decision                                           | Status                       |
| -------------------------------------------------- | ---------------------------- |
| Microsoft Foundry as agent platform                | Approved                     |
| One internal user in the MVP                       | Approved                     |
| Synthetic project data                             | Approved                     |
| Dashboard with global AI chat                      | Approved                     |
| Central orchestrator                               | Approved                     |
| Modular architecture without unnecessary microservices | Approved direction       |
| High agent autonomy                                | Approved                     |
| Human approval of significant actions              | Approved                     |
| Several parallel scopes                            | Approved                     |
| Document versioning and traceability               | Approved                     |
| Curated technical knowledge library                | Approved                     |
| Observability and tracing                          | Approved requirement         |
| Next.js and TypeScript                             | Planned, used in the MVP (locally) |
| PostgreSQL and Prisma                              | Planned, deferred in the MVP (JSON/files first) |
| Microsoft Agent Framework                          | Implementation choice pending |
| Azure Blob Storage                                 | Proposed                     |
| Azure AI Search / Foundry IQ                       | Phase 2 (deferred); basic RAG in the MVP recommended |
| Automatic start of agent work                      | Approved |
| Policy for missing information                     | Approved |
| Transcription service                              | Approved: Azure AI Speech |
| Resend                                             | Approved |
| Authentication provider                            | Deferred in the MVP (Entra ID when needed) |
| Hosting and deployment                             | Backend in Azure Container Apps (ADR-080, live). Commit `1056ecb` is READY on Vercel; production redeployment `dpl_6ifKiVSVcVvrHZAATtkw4x4hbkuD` is READY (ADR-081) |
| Exact-origin frontend proxy and Vercel access guard | Implemented and deployed; exact production origin configured and tested (ADR-081) |
| Job queue and durable workflows                    | Deferred in the MVP (simple chain) |
| Foundry SDK and model configuration                | Existing project, GPT-4.1 mini. One test call in step 0 |

## 21. Acceptance criteria for the architecture

The system architecture shall be considered sufficiently demonstrated for the MVP when the following can be documented:

1. The Next.js application can communicate securely with Microsoft Foundry.
2. The orchestrator can retrieve the correct project context and delegate relevant tasks.
3. The specialist agents can communicate with controlled backend tools.
4. Structured project information can be stored in and retrieved from the database.
5. Documents and approved versions can be created and preserved.
6. The agents can retrieve relevant project and knowledge history.
7. The approval mechanism blocks unauthorised actions.
8. Several parallel scopes can exist without overwriting each other's history.
9. Financial calculations are performed deterministically.
10. Agent runs, tool calls and errors can be traced through observability.
11. A complete synthetic customer workflow can be carried out from customer meeting to proposal draft.
12. A later project phase can be created with reuse of relevant history.

## MVP API (13 December 2026)

`backend/scopepilot/api.py` (ADR-062, ADR-074): `GET /health`, `POST /runs` (transcript or audio; returns `run_id`), `GET /runs/{id}` (steps, results and the transcript, internal view), `GET /runs/{id}/proposal` (customer view only), `POST /runs/{id}/retry` (a new run; optional `transcript` replaces the original, ADR-078), `POST /runs/{id}/approval` and `POST /runs/{id}/contract`. It calls the same chain and approval functions as the scripts.

**Hosting (ADR-080).** The API runs in Azure Container Apps from the `Dockerfile`. `runs/` is an Azure Files share mounted at `/app/runs` (`RUNS_DIR`). It runs as one replica at most. Secrets are Container App secrets, never in the image or the repository.

**Task01 baseline verification (13 December 2026).** Azure Container Apps revision `ca-scopepilot-api--0000005` ran `scopepilotacr.azurecr.io/scopepilot-api:git-1056ecb-task01b`, was Provisioned and received 100 % traffic with one replica; `/health` returned `{"status":"ok"}`. Azure Files was mounted at `/app/runs`, with `RUNS_DIR=/app/runs`. The synthetic run, approval status and proposal remained readable through the protected Vercel production proxy after deployment; the run was `awaiting_approval` and the proposal was not approved. Earlier same-image revision checksums matched for the run, approval request and proposal files. A synthetic WAV transcribed through the API returned HTTP 200 (Speech path), and a synthetic Meeting Intelligence call returned a structured object through the container's managed identity. Application Insights ingestion was verified in the existing workspace: the matching synthetic run identifier appeared once in `AppDependencies` at 2026-12-13 20:20 UTC. The deployed image digest was `sha256:d0ea6fd530790ade54b9bc582b08ba788cc6d183e57db2681ecadbc259e8bf58`; this baseline was superseded by Task02B below.

## MVP frontend (13 December 2026)

`frontend/` (ADR-075) includes a new-run flow, run status with summaries and a margin badge, proposal review with approval and contract draft, and Settings. The dashboard (home) shows what needs the owner (proposals to review and stopped runs), the pipeline from started runs to approved proposals, and margin health.

The New run page has three steps (ADR-078): Prepare (customer, project, market, start date and the interview guide in English or Norwegian), Meeting (record with a consent box, upload or paste, with the guide beside it) and Check and start. Audio goes to `POST /transcriptions`, which returns text for the owner to correct before the run; when `RECORDINGS_BLOB_ENABLED=true` the audio is first stored in the private `recordings` Blob container (retention 30 days, config only) and the response includes its blob name in `recording`; otherwise nothing is kept.

**API proxy and origins (ADR-081).** The browser calls same-origin `/api` routes. The Next.js proxy adds the backend key on the server and forwards only requests from allowed origins: the local origins and the exact origins in the server-only `SCOPEPILOT_FRONTEND_ORIGINS`. Wildcards and malformed values are rejected (fail closed). The key is never sent to the browser. Commit `1056ecb` and redeployment `dpl_6ifKiVSVcVvrHZAATtkw4x4hbkuD` are READY in Vercel; the exact production origin is configured. A scoped production request reached the Azure API and an unlisted Origin was rejected. Vercel deployment protection (SSO) is an access guard, not application authentication (ADR-074).

## Task 05 clarification lifecycle and revision execution (backend deployed; Foundry instructions not synchronized)

Each proposal revision remains a child run in its explicit Task 04 lineage. The backend persists an append-only clarification ledger in each run JSON snapshot; it does not add PostgreSQL, a new Azure resource, or a customer/project-name grouping heuristic. A stable clarification ID is derived from lineage, category, and normalized original question. Per-agent question IDs remain source references only.

The ledger retains aliases, current status, blocking/materiality/priority, customer answer, complete answer history, source evidence, originating agent/run, creation and resolution timestamps/reasons, reopening justification, and revision-tagged events. Supported states are `open`, `answered`, `resolved`, `deferred`, and `reopened`. Omission never resolves a question. A confirmed complete answer resolves only when neither clarification agent re-raises it in the new revision. Changed or partial answers are retained and flagged; resolved items reopen only with new evidence or a changed blocking assessment. Deferral does not erase the issue or count as resolution.

Meeting Intelligence, Scope & Requirements, and Risk & Quality receive structured prior context on revisions: original transcript/meeting information, prior questions and answers, prior scope interpretation and decisions, approved requirements/assumptions where applicable, unresolved material questions, and submitted answers/scope changes. Answers are persisted separately and never appended to the source transcript. Matching is conservative: normalized exact aliases, clear checklist paraphrases and unambiguous lead-in matches merge; uncertain or negated matches remain separate with duplicate candidates rather than being silently suppressed.

Per-stage input fingerprints let the orchestrator reuse only outputs whose actual inputs are unchanged. Clarification-sensitive stages rerun; architecture/estimation and downstream stages rerun when their dependency inputs change. Proposal generation and human approval remain in place. Progress metrics record new/repeated/resolved questions, revision rounds, stalled state and per-run executed/reused agents; content is not emitted as telemetry. Two consecutive stalled rounds escalate to the owner, but do not force approval or suppress material risks. Token and execution-duration telemetry remains whatever the existing instrumentation can verify.

The owner view supports batched answers, explicit completeness confirmation, question history, source evidence, documented assumptions, progress and reasoned reopenings. No pricing, margin, risk, or approval guard is relaxed. Tracked V4 agent addenda are proposals only; deployed Foundry instructions/schemas have not been changed and require owner authorization.

## System health and diagnostics (Task 02)

`GET /health` remains an unauthenticated liveness endpoint and returns only `{"status":"ok"}`. Dependency diagnostics are separate: `GET /diagnostics` returns a cached, authenticated snapshot, and `POST /diagnostics/deep` manually refreshes bounded read-only checks. Both use the existing `X-API-Key` authentication and are exposed to the browser only through the exact-origin Next.js proxy. Routine checks never invoke Foundry models or transcribe audio.

Each check reports one of `healthy`, `degraded`, `unhealthy`, `unknown` or `planned`, along with its check time, latency, a sanitized description, verification method and stale flag. Overall status is deterministic: `unhealthy` takes precedence over `degraded`, then `unknown`, then `healthy`; `planned` checks do not affect the aggregate. Unknown means the runtime cannot prove the dependency's health, not that it has failed.

Checks are independent. Runtime probes may verify the currently executing FastAPI process, mounted Azure Files read/write behavior, token issuance, Foundry agent metadata and Speech endpoint reachability. They do not invoke paid model inference or create a transcription. The Next.js proxy can verify that the active frontend request was served, but does not inspect Vercel's control plane. Azure Container Apps revision state, ACR availability, Docker daemon/image digest, and Application Insights ingestion remain `unknown` unless a direct, least-privilege verification is available; FastAPI liveness is not evidence for those services. PostgreSQL is `planned` and is excluded from overall health.

Routine and deep results are cached separately. Slow or expired results are marked stale and cannot silently remain healthy indefinitely. The deep endpoint is rate-limited and accepts no user-supplied target, endpoint or prompt. No Azure permissions, Azure resources or Docker socket access are added.

The frontend Settings page and sidebar present these same checks rather than a separate monitoring service. Browser preferences control appearance, meeting defaults and lightweight refresh; deep diagnostics remain an explicit action. Session history is local to the browser session, and planned or unverified integrations are distinguished from live health. The UI does not treat the incomplete Foundry agent metadata page as a verified inventory.

**Production verification (Task02B, 13 December 2026):** Linux/AMD64 image `scopepilotacr.azurecr.io/scopepilot-api:task02b-6db1ff6` was pushed with registry digest `sha256:b7d68b1140cda56c8691a9c76cbe934776d08ab16c7745ad3843c27aba7c2682`. ACA revision `ca-scopepilot-api--0000006` is Provisioned and Healthy, with one replica and 100% traffic; its image update preserved system-assigned Managed Identity, `RUNS_DIR=/app/runs`, and the Azure Files mount at `/app/runs`. Direct `GET /health` returned HTTP 200 and `{"status":"ok"}`. Authenticated `GET /diagnostics` and `POST /diagnostics/deep` through the Vercel proxy returned HTTP 200; the aggregate was `unknown`. The latest deep results were: frontend, FastAPI, Managed Identity, Foundry project access, Speech reachability and Azure Files probe `healthy`; required-agent/model verification `unknown` because the first page was truncated; ACA, ACR, Docker metadata and App Insights exporter `unknown` by the runtime checks; PostgreSQL `planned`. A read-only App Insights query observed 11 requests in the preceding 30 minutes. Existing run listing returned two records; the awaiting-approval run and its proposal remained readable and unapproved. The proxy does not expose `/health` (`/api/health` returns 404); liveness was verified directly against ACA.

## Task 06A production deployment and single-writer operation (14 December 2026)

Tasks 04 and 05 were included in source commit `9040536ad066f60ea589a50baadcfb37c9737961`. Linux/AMD64 image `scopepilotacr.azurecr.io/scopepilot-api:git-9040536ad066f60ea589a50baadcfb37c9737961` was pushed to the existing ACR with digest `sha256:4d939f8f3ff1f5a907b8b1eb1985800df555b5c75195a5e308dd9af0a78c626c` and deployed to ACA revision `ca-scopepilot-api--0000007`. The revision is Healthy with 100% traffic; direct `/health` returned HTTP 200. The Vercel production proxy successfully returned diagnostics GET and bounded deep POST responses.

The existing system-assigned Managed Identity, environment-variable names, Azure Files `runs` share mounted at `/app/runs` with `nobrl`, `RUNS_DIR=/app/runs`, external HTTPS ingress on port 8000, and 0–1 replica limit were preserved. The previous revision `ca-scopepilot-api--0000006` is inactive and stopped at zero replicas, and remains available for rollback. The deep Azure Files temporary-file probe passed. Managed Identity and Foundry metadata results were `unknown`; no Foundry inference, instruction synchronization, new Azure resource or runtime model change occurred. The diagnostic aggregate remained `unknown`.

**Operational architecture decision:** The product remains a single-user MVP. Retain the current file-backed storage and replica limit, accept short deployment downtime, and defer distributed locking until multi-client or multi-replica operation is required. The same-client synthetic `flock` probe passed but does not establish cross-client locking; do not scale out or permit overlapping writers.

**Cutover evidence and limitation:** Ingress was disabled and the previous revision was deactivated before the image update. ACA nevertheless briefly brought up both revisions after the update. With ingress still disabled, both revisions were stopped and only the new revision was activated; the final state is one running new-revision replica and the previous revision stopped. A read-only record manifest was identical before and after deployment, with no active-run or startup-reconciliation candidates. This confirms final state and record preservation, but does not prove that the image-update operation itself prevents overlapping writers. Verify a reliable ACA stop-before-start mechanism before the next deployment.
