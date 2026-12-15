# Document 01 – Product Requirements Document (PRD)

**Project:** ScopePilot AI (proposed project name)  
**File name:** `01-PRD.md`  
**Revision:** v0.4  
**Date:** 12 December 2026  
**Status:** Draft for review

_Chapters 1–10 are the V4 basis for changes to the PRD. Chapters 11–13 are carried over from V3 where V4 says nothing else._

## 1. Product overview and purpose – approved

The platform shall be an internal AI agent platform for a consulting firm. It handles the whole process from customer meeting to requirements specification, architecture, estimation, resource planning, finance and proposal. The platform shall also preserve project knowledge and decisions throughout the customer's project lifecycle.

## 2. Goals and success criteria – approved

The MVP shall demonstrate a complete workflow with a fictitious customer, including a subsequent project phase. The agents shall collaborate independently, document their sources and produce realistic estimates and proposals. The standard target for gross project margin is 35 percent.

## 3. User groups – approved

One internal human user in the MVP. Customers do not have access to the application. Employees, customers and projects are represented through fictitious data.

**V2 sequencing (15 December 2026):** The first V2 delivery still serves the existing owner. Design for later workspace membership, while deferring invitation and guest flows, additional users and workspace switching. Team roles and resources never grant application access. See the [V2 roadmap](13-V2-Roadmap-and-Product-Experience.md).

## 4. User interface – approved

A dashboard as the main interface, with the orchestrator's AI chat available from all pages. The user shall be able to navigate between customers, projects, scopes, documents, resources and approvals.

The redesigned entry explains the product and links to a separate protected workspace. It does not display or retrieve workspace records. The dashboard remains the main working interface inside the workspace. Use a restrained, professional palette and make the next action and document version unambiguous in each project. See the [design brief](13-V2-Roadmap-and-Product-Experience.md#design-brief).

## 5. Agent autonomy

The agents shall be able to analyse information, delegate tasks, produce document drafts and store intermediate results without continuous human approval. Automatic start after customer meetings are registered, with the ability to pause and override, is approved. See `02-System-Architecture.md` chapter 9.3.

## 6. Missing information – approved

The recommendation is that critical missing information stops the affected workflow, while independent tasks may continue. The agents shall never present assumptions as confirmed facts. Detailed policy: `02-System-Architecture.md` chapter 9.2.

## 7. Human approval

External communication, binding commercial decisions, changes to approved scope and updates to authoritative baseline data require the user's approval.

## 8. Project phases and scope

Each project shall be able to contain several parallel scopes, each with its own estimates, proposals, approvals and deliverables. Previously agreed scopes shall not be overwritten. New customer requests shall be assessed as either changes to an existing scope or new, separate deliverables.

## 9. Traceability and history

Requirements, decisions, exclusions and customer acceptances shall be traceable back to meetings, transcriptions, email or other documented sources. Verbal agreements and no-cost changes shall also be registered.

## 10. Document management

AI-generated documents shall be editable manually, refined further with AI, versioned and approved. An advanced document editor is deferred to phase 2.

## 11. Business requirements (carried over from V3)

The project is a fictitious demonstration. All business data, employees, rates, availability, historical actuals and reusable components shall be synthetic. Integrations with external business systems are out of scope. The email service for project communication (see chapter 15 in document 02) is a communication service and is not counted as a business system (interpretation, see the changelog).

The first scope is software development, design, technical management and project management. Marketing is deferred.

- **BR-01:** Register the customer's brief or project description (in V4 also customer meetings), attachments, constraints, target dates and unanswered questions.
- **BR-02:** Break scope down into milestones and tasks with acceptance criteria and dependencies.
- **BR-03:** Assess existing templates and reusable components before estimation.
- **BR-04:** Estimate task effort from historical data and technology-specific reference estimates, and make the uncertainty visible.
- **BR-05:** Match tasks against competence, availability and capacity, including the responsible delivery lead, design, QA and development where needed.
- **BR-06:** Calculate internal costs and profitability separately from customer-facing prices.
- **BR-07:** Protect the commercial value of reusable IP. The customer's price need not equal actual internal effort multiplied by a rate. Agreed invoicing terms and IP rights shall be respected.
- **BR-08:** Produce a reviewable proposal with deliverables, assumptions, exclusions, schedule and commercial terms.
- **BR-09 (changed in V4):** The owner's approval is required before anything is released. In V3 there was no automatic customer communication in the MVP. In V4 email drafts may be prepared and sending may take place in a controlled way, but never without the user's approval (cf. chapter 7).
- **BR-10:** Register versions, sources, approvals and changes, and compare estimates against actuals when such figures exist.

## 12. Success criteria (carried over from V3)

- Every proposed deliverable can be traced to planned tasks.
- Every planned task has feasible capacity, or a visible capacity gap.
- Every financial result can be reproduced.
- No confidential internal rates or margins appear in customer-facing documents.

## 13. Detailed functional requirements

**Status: approved by the owner on 12 December 2026.** The requirements are a detailing of the existing scope, not a general expansion of the MVP. In total 79 requirements (including those limited to phase 2). The requirement IDs are used as references in agent specifications and the test plan.

### 13.1 Meeting handling and customer information

| Req. ID | Functional requirement | Phase |
| --- | --- | --- |
| FR-MTG-001 | Create and register customer meetings linked to customer, project and one or more relevant scopes. | MVP |
| FR-MTG-002 | Offer a structured interview guide for needs clarification before and during customer meetings. | MVP |
| FR-MTG-003 | Register documented consent before meeting recording starts. | MVP |
| FR-MTG-004 | Support audio recording and import of existing audio files. | MVP |
| FR-MTG-005 | Transcribe customer meetings in Norwegian and English. | MVP |
| FR-MTG-006 | Distinguish between different speakers through speaker diarization. | MVP |
| FR-MTG-007 | Allow manual correction of transcriptions and speaker identity. | MVP |
| FR-MTG-008 | Generate structured meeting minutes with requirements, decisions, exclusions and open questions. | MVP |
| FR-MTG-009 | Link significant findings to concrete sources and timestamps where these exist. | MVP |
| FR-MTG-010 | Compare new meetings with earlier decisions and approved scopes. | MVP |
| FR-MTG-011 | Identify conflicting requirements and new customer requests. | MVP |
| FR-MTG-012 | Register the customer's stated preferences for proposals and decision processes. | MVP |
| FR-MTG-013 | Import meeting notes, email, attachments and other relevant customer communication. | MVP |
| FR-MTG-014 | Provide AI-assisted follow-up questions in real time during customer meetings. | Phase 2 |

**Acceptance criteria:** The system shall be able to process a synthetic customer meeting with several speakers, generate editable minutes, identify requirements and decisions, and document the sources. Recording without registered consent shall be blocked.

### 13.2 Knowledge base and technical reuse

| Req. ID | Functional requirement | Phase |
| --- | --- | --- |
| FR-KB-001 | Create a structured technical knowledge library. | MVP |
| FR-KB-002 | Register reusable components, templates and technical implementation patterns. | MVP |
| FR-KB-003 | Register reference estimates with technology, task type, degree of reuse and source basis. | MVP |
| FR-KB-004 | Distinguish between in-house development, third-party integration and reuse of existing components. | MVP |
| FR-KB-005 | Assess the components' compatibility, licence, maturity and adaptation needs. | MVP |
| FR-KB-006 | Require approval before proposed knowledge becomes authoritative reference knowledge. | MVP |
| FR-KB-007 | Version approved references and preserve the history. | MVP |
| FR-KB-008 | Search earlier projects, scopes, decisions and documents. | MVP |
| FR-KB-009 | Limit information retrieval to relevant and authorised context. | MVP |
| FR-KB-010 | Preserve closed scopes as an available knowledge base. | MVP |
| FR-KB-011 | Compare estimates with registered actual hours when such data is available. | MVP |
| FR-KB-012 | Support import and validation of technical reference knowledge. | MVP |
| FR-KB-013 | Extend knowledge retrieval with semantic search, embeddings and hybrid retrieval. | Phase 2 |

**Acceptance criteria:** When an existing authentication component is registered, Solution Architect and Estimation shall be able to find the component and assess reuse, including necessary adaptation, licence terms, integration and testing.

### 13.3 Resource planning and employee administration

| Req. ID | Functional requirement | Phase |
| --- | --- | --- |
| FR-RES-001 | Register fictitious employees with roles and competence profiles. | MVP |
| FR-RES-002 | Register documented skills and competence levels. | MVP |
| FR-RES-003 | Register internal, time-dependent cost rates per employee. | MVP |
| FR-RES-004 | Register working hours, holidays, absence and availability. | MVP |
| FR-RES-005 | Register existing project allocations in hours or percent. | MVP |
| FR-RES-006 | Match development tasks against employees' competence. | MVP |
| FR-RES-007 | Identify capacity conflicts and over-allocation. | MVP |
| FR-RES-008 | Calculate realistic start and delivery dates based on task dependencies and capacity. | MVP |
| FR-RES-009 | Distinguish between work effort in hours and delivery time on the calendar. | MVP |
| FR-RES-010 | Suggest alternative employees or delivery dates when capacity is lacking. | MVP |
| FR-RES-011 | Distinguish between a preliminary resource plan and a confirmed allocation. | MVP |
| FR-RES-012 | Prevent automatic resource reservation on the basis of proposal drafts. | MVP |
| FR-RES-013 | Preserve historical employee information after deactivation. | MVP |
| FR-RES-014 | Support manual registration and import of employee data from CSV and Excel. | MVP |
| FR-RES-015 | Require approval before changes to authoritative employee data. | MVP |
| FR-RES-016 | Integrate external calendars and HR systems. | Phase 2 |

**Acceptance criteria:** The system shall be able to plan several parallel projects without overbooking employees. Missing competence, capacity or availability shall be made visible before a delivery date can be approved.

Approved: The MVP supports manual, approved registration of confirmed allocations. No agent shall independently book employees or make reservations in external systems.

### 13.4 Finance and pricing

| Req. ID | Functional requirement | Phase |
| --- | --- | --- |
| FR-FIN-001 | Calculate direct labour costs based on estimated hours and current internal cost rates. | MVP |
| FR-FIN-002 | Include relevant external costs and indirect costs without double counting. | MVP |
| FR-FIN-003 | Calculate and show the risk buffer separately. | MVP |
| FR-FIN-004 | Calculate the recommended sales price with 35 % as the default target margin. | MVP |
| FR-FIN-005 | Distinguish between margin and markup. | MVP |
| FR-FIN-006 | Support fixed price, time-based invoicing and hybrid pricing models. | MVP |
| FR-FIN-007 | Support value-based pricing independent of actual internal work effort. | MVP |
| FR-FIN-008 | Calculate the consequence of discounts and alternative delivery scopes. | MVP |
| FR-FIN-009 | Warn when margin is below defined thresholds. | MVP |
| FR-FIN-010 | Allow the owner to approve a deviating price with documented justification. | MVP |
| FR-FIN-011 | Preserve the original recommended price, the approved price and the discount justification. | MVP |
| FR-FIN-012 | Prevent automatic carry-over of discounts to new scopes. | MVP |
| FR-FIN-013 | Perform authoritative financial calculations through deterministic backend functions. | MVP |
| FR-FIN-014 | Block the final calculation when required cost rates are missing. | MVP |
| FR-FIN-015 | Version calculations, cost rates and financial assumptions. | MVP |
| FR-FIN-016 | Protect internal costs and margins against external exposure. | MVP |
| FR-FIN-017 | Handle currency, rounding and explicit treatment of value added tax. | MVP |
| FR-FIN-018 | Compare calculated and realised project margin. | Phase 2 |
| FR-FIN-019 | Invoicing and payment follow-up. | Phase 2 |

**Acceptance criteria:** All calculations shall be reproducible from stored assumptions, and the agents shall not be able to change approved prices through free-text generation.

### 13.5 Proposals and commercial follow-up

| Req. ID | Functional requirement | Phase |
| --- | --- | --- |
| FR-PRO-001 | Generate proposals from a validated requirements specification, architecture, estimate and resource plan. | MVP |
| FR-PRO-002 | Group detailed development tasks into customer-facing work packages. | MVP |
| FR-PRO-003 | Support total price, high-level price breakdown and detailed work package breakdown. | MVP |
| FR-PRO-004 | Adapt the level of detail to the customer's documented preferences. | MVP |
| FR-PRO-005 | Include deliverables, acceptance criteria, exclusions and significant assumptions. | MVP |
| FR-PRO-006 | Include a delivery forecast and commercial conditions. | MVP |
| FR-PRO-007 | Use 14 days as the standard proposal validity. | MVP |
| FR-PRO-008 | Require a new assessment of price and capacity when a proposal has expired. | MVP |
| FR-PRO-009 | Support manual editing and AI-assisted revision. | MVP |
| FR-PRO-010 | Preserve earlier proposal versions. | MVP |
| FR-PRO-011 | Require explicit approval before external sending. | MVP |
| FR-PRO-012 | Generate professional proposal documents for export. | MVP |
| FR-PRO-013 | Prepare email drafts and suggested replies to customer objections. | MVP |
| FR-PRO-014 | Send approved proposals through the configured email service. | MVP, to be clarified |
| FR-PRO-015 | Register the customer's acceptance and related documentation. | MVP |
| FR-PRO-016 | Create separate proposals for new scopes and project phases. | MVP |
| FR-PRO-017 | Handle automated sales follow-up. | Phase 2 |

**Acceptance criteria:** Proposal Agent shall only receive a validated, customer-safe representation of the project basis (Public Proposal DTO), not internal cost rates, margins or full internal agent history (carried over from V3).

Open points in the PRD are collected in `09-Decision-Log.md`.
