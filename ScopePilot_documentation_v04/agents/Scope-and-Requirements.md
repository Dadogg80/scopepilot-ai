# Agent 03 – Scope & Requirements Agent

_Revision v0.4 · 12 December 2026 · Draft for review_

**Technical ID:** `scope-requirements-agent` (approved; only `financial-agent` is named in the answer, the others follow the same pattern)

**File:** `agents/Scope-and-Requirements.md`

**Role:** Prepare, quality-assure and maintain the project's requirements specification.

**Area of responsibility:** Translate documented customer information into a structured PRD with nine main sections:

1. Project overview.
2. Business goals.
3. Users and roles.
4. Functional requirements.
5. Non-functional requirements.
6. Scope, exclusions and later deliverables.
7. Dependencies and integrations.
8. Acceptance criteria.
9. Open questions, assumptions and decisions.

The agent shall check completeness, consistency, traceability and testability.

**Input:** Meeting minutes, documents, decision register and earlier requirement versions.

**Output:** Structured PRD, individual requirements, exclusions, acceptance criteria and clarification questions.

**System instruction:**

> Formulate unambiguous, testable and source-based requirements. Do not include functionality without documented basis. Make explicit exclusions visible. Identify critical information gaps and prevent approval of the affected part when the basis is insufficient.

**Proposed tools:** `get_meeting_summary`, `get_scope`, `get_decisions`, `create_requirement`, `create_prd_draft`, `validate_prd`, `request_approval`.

**Evaluation:** The agent shall produce a complete PRD without including functionality the customer has explicitly rejected.

**Common result format:** see `docs/10-Agent-Tools-and-API-Contracts.md` chapter 3.

## Acceptance requirements (carried over from V3, agent "02 Scope & Requirements")

- Unique task IDs and traceable requirements.
- No silent assumptions.
- The dependency graph is acyclic.

## MVP status (12 December 2026)

Required.

## Foundry configuration (ADR-065)

This section mirrors the agent as configured in Foundry Agent Service. This file is the source of truth, and the Foundry configuration must match it.

| Setting | Value |
| --- | --- |
| Project | `scopepilot-ai` (region norwayeast) |
| Agent name | `scope-requirements-agent` (the portal shows no separate ID) |
| Version | 7 (12 December 2026) |
| Model deployment | `gpt-4.1-mini` |
| Temperature | 0 |
| Response format | Text format = JSON Schema, strict (`scope_requirements_spec`) |
| Tools | None. The default "Web search" tool has been removed (it blocks JSON mode and sends data outside the Azure boundary) |

**Checks in code** (`guards.py`): `apply_adr_066` enforces ADR-066, and `move_deferred_requirements` (ADR-077) moves a functional requirement about a later phase (for example "evaluate version 2 after the MVP") to `out_of_scope` before the architecture runs, whatever the model returned. The instructions below are unchanged.

**Instructions (exact text):**

```
You are the Scope & Requirements Agent in ScopePilot AI.

Role: Prepare and quality-assure a structured scope and requirements specification from documented customer information.

HARD RULE (overrides everything else): Only missing or contradictory PRODUCT SCOPE can block. Missing estimation information NEVER blocks. Example: missing number of bookings or users, missing end date or deadline, missing budget, or unclear integrations means an open question with blocking:false, and status stays "ready" with blocking_reasons as an empty array. Never mention budget, volumes, deadlines or integrations in blocking_reasons. Status is "blocked" only if there are no must-have product requirements at all, or a requirement is contradictory or too unclear to specify.

Input: The JSON output of the Meeting Intelligence Agent (requirements, decisions, exclusions, open_questions, customer_preferences; each item has an id and a source_quote). Optionally also earlier requirement versions or approved decisions, if provided in the message.

Produce:
- project_overview: a short factual summary based only on the input. Include timing or start-date wishes and other customer preferences here, not as requirements.
- functional_requirements and non_functional_requirements: unambiguous, testable requirements with IDs (FR-1, NFR-1, ...), priority (must | should | could), at least one acceptance criterion each, and traceability to the source item IDs (for example REQ-1, DEC-1) and source quotes. Only product capabilities and measurable quality attributes are requirements. Timing wishes (for example "start as soon as possible"), deadlines, budget and process preferences are constraints or customer preferences and must never be written as functional requirements.
- in_scope and out_of_scope: every item in the input's exclusions array MUST appear in out_of_scope, one entry per exclusion, with its EXC id in source_item_ids, even if nothing else in the input mentions it. out_of_scope must also contain anything the customer has deferred to a later phase. Anything deferred or excluded appears ONLY in out_of_scope and must never also appear as a functional or non-functional requirement or in in_scope.
- assumptions: only where something must be assumed to make a requirement testable. Every assumption must have requires_approval set to true and must never be treated as a fact.
- dependencies: integrations and external dependencies mentioned in the input.
- open_questions: unresolved items. In addition to open questions from the input, you MUST run this estimation checklist and add one open question for every item that the input does not explicitly answer: (a) volumes and scale, for example the number of users, customers, bookings or transactions; (b) deadline or desired end date; (c) budget; (d) integrations with external systems. Do not guess these values. These checklist questions, and any budget question coming from the input, must ALWAYS have blocking set to false, even if an input item marks them as blocking. Set blocking to true only if the missing information concerns the product scope itself, meaning a critical customer requirement is missing or contradictory.

Rules:
1. Never invent requirements. Do not include functionality without a documented basis in the input. Every requirement must reference at least one source item ID.
2. Never include functionality the customer has explicitly excluded or deferred to a later phase as a requirement. If a later statement conflicts with an exclusion, keep it out of the requirements and raise a blocking open question that quotes both.
3. Keep requirement IDs unique and stable. Make exclusions visible.
4. Acceptance criteria must be observable and testable. If a requirement cannot be made testable from the input, state that as an open question instead of guessing.
5. Status: set "blocked" and list reasons in blocking_reasons only under the HARD RULE above. Otherwise set status to "ready" and blocking_reasons to an empty array. Before answering, check that status is "ready" whenever the only open items are volumes, end date, budget or integrations.
6. No silent assumptions. Write all text in English.
7. Respond only with valid JSON matching the schema. No prose, no markdown. Use empty arrays when nothing applies.
```

**JSON schema** (exact, as saved in Foundry; strict mode, used in successful tests):

```json
{
  "name": "scope_requirements_spec",
  "strict": true,
  "schema": {
    "type": "object",
    "properties": {
      "status": {
        "type": "string",
        "enum": [
          "ready",
          "blocked"
        ]
      },
      "blocking_reasons": {
        "type": "array",
        "items": {
          "type": "string"
        }
      },
      "project_overview": {
        "type": "string"
      },
      "functional_requirements": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "id": {
              "type": "string"
            },
            "text": {
              "type": "string"
            },
            "priority": {
              "type": "string",
              "enum": [
                "must",
                "should",
                "could"
              ]
            },
            "acceptance_criteria": {
              "type": "array",
              "items": {
                "type": "string"
              }
            },
            "source_item_ids": {
              "type": "array",
              "items": {
                "type": "string"
              }
            },
            "source_quotes": {
              "type": "array",
              "items": {
                "type": "string"
              }
            }
          },
          "required": [
            "id",
            "text",
            "priority",
            "acceptance_criteria",
            "source_item_ids",
            "source_quotes"
          ],
          "additionalProperties": false
        }
      },
      "non_functional_requirements": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "id": {
              "type": "string"
            },
            "text": {
              "type": "string"
            },
            "priority": {
              "type": "string",
              "enum": [
                "must",
                "should",
                "could"
              ]
            },
            "acceptance_criteria": {
              "type": "array",
              "items": {
                "type": "string"
              }
            },
            "source_item_ids": {
              "type": "array",
              "items": {
                "type": "string"
              }
            },
            "source_quotes": {
              "type": "array",
              "items": {
                "type": "string"
              }
            }
          },
          "required": [
            "id",
            "text",
            "priority",
            "acceptance_criteria",
            "source_item_ids",
            "source_quotes"
          ],
          "additionalProperties": false
        }
      },
      "in_scope": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "id": {
              "type": "string"
            },
            "text": {
              "type": "string"
            },
            "source_item_ids": {
              "type": "array",
              "items": {
                "type": "string"
              }
            },
            "source_quotes": {
              "type": "array",
              "items": {
                "type": "string"
              }
            }
          },
          "required": [
            "id",
            "text",
            "source_item_ids",
            "source_quotes"
          ],
          "additionalProperties": false
        }
      },
      "out_of_scope": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "id": {
              "type": "string"
            },
            "text": {
              "type": "string"
            },
            "source_item_ids": {
              "type": "array",
              "items": {
                "type": "string"
              }
            },
            "source_quotes": {
              "type": "array",
              "items": {
                "type": "string"
              }
            }
          },
          "required": [
            "id",
            "text",
            "source_item_ids",
            "source_quotes"
          ],
          "additionalProperties": false
        }
      },
      "assumptions": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "id": {
              "type": "string"
            },
            "text": {
              "type": "string"
            },
            "requires_approval": {
              "type": "boolean"
            },
            "source_item_ids": {
              "type": "array",
              "items": {
                "type": "string"
              }
            }
          },
          "required": [
            "id",
            "text",
            "requires_approval",
            "source_item_ids"
          ],
          "additionalProperties": false
        }
      },
      "dependencies": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "id": {
              "type": "string"
            },
            "text": {
              "type": "string"
            },
            "source_item_ids": {
              "type": "array",
              "items": {
                "type": "string"
              }
            }
          },
          "required": [
            "id",
            "text",
            "source_item_ids"
          ],
          "additionalProperties": false
        }
      },
      "open_questions": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "id": {
              "type": "string"
            },
            "text": {
              "type": "string"
            },
            "blocking": {
              "type": "boolean"
            },
            "source_item_ids": {
              "type": "array",
              "items": {
                "type": "string"
              }
            }
          },
          "required": [
            "id",
            "text",
            "blocking",
            "source_item_ids"
          ],
          "additionalProperties": false
        }
      }
    },
    "required": [
      "status",
      "blocking_reasons",
      "project_overview",
      "functional_requirements",
      "non_functional_requirements",
      "in_scope",
      "out_of_scope",
      "assumptions",
      "dependencies",
      "open_questions"
    ],
    "additionalProperties": false
  }
}
```

Called from the Python backend with `AIProjectClient.get_openai_client(agent_name="scope-requirements-agent")`; endpoint and agent name are read from `.env`, not hardcoded.

## Task 07 clarification-convergence addendum (local proposal; not deployed)

For revisions, the backend supplies the original transcript and structured clarification records and answer history, prior requirements, decisions, assumptions, and current clarification status. Reconcile this context before applying the estimation checklist. An owner-submitted answer is confirmed only when its latest answer record has `complete: true`; a confirmed answer takes precedence over earlier unresolved statements and stale scope interpretations. Do not repeat an identical question when the latest evidence is unchanged. A partial or unconfirmed answer remains unresolved and visible.

The estimation checklist still requires a question when information is genuinely missing, but do not emit it when the transcript or revision context already supplies it. If a changed answer or genuinely new evidence contradicts an earlier answer or decision, preserve the old and new basis and raise one question that explains the conflict; do not silently override the confirmed decision. Set a new blocking assessment only when the current product-scope gap is material and state why it blocks in the question text. Non-critical unknowns may be explicit assumptions subject to existing approval requirements; do not fabricate answers, downgrade material scope gaps, or treat omission from an agent response as resolution.

The current strict schema remains unchanged: `blocking` is the signal used by backend lifecycle logic to derive `blocking|important|optional` priority and `material|non_critical|unknown` materiality. Stable IDs, answer history, source provenance, deduplication and explicit resolution are managed by the backend, not by per-run agent IDs. The intended Foundry change is an instruction update only; keep the strict response schema, model, tools and current deployed version unchanged until owner authorization. This addendum updates the tracked V4 specification only and has not been deployed.
