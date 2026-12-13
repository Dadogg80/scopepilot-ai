# Demo script: Nordlys Trening member portal (5–7 minutes)

Synthetic data only. Nothing is sent to anyone.

## Before the demo (10 minutes ahead)

Sign in, then start the two servers, each in its own terminal, from the repository root:

```bash
az login
```

```bash
.venv/bin/uvicorn scopepilot.api:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

```bash
cd frontend && npm run dev
```

Optional audio clip for the upload path:

```bash
say -v Samantha --file-format=WAVE --data-format=LEI16@16000 -o /tmp/nordlys.wav -f docs/demo-transcript.txt
```

Do one full run beforehand and leave it in the list. It is the fallback if the live run is slow or fails. Open http://localhost:3000.

## Walkthrough

| Time | Click | Say |
| --- | --- | --- |
| 0:00 | Dashboard | "Every meeting that became a proposal is here: status, price and margin. Margin is internal." |
| 0:45 | **New run** | "Three ways in: record with consent, upload audio, or paste." |
| 1:00 | **Paste transcript**, paste `docs/demo-transcript.txt`. Customer `Nordlys Trening AS`, project `Member portal`, market **Norway and the UK** | "A gym chain wants booking, waiting lists and reminders. No payment, no app." |
| 1:30 | **Start the run** | "Eight agents, each with one job. They count and describe; code computes hours, price and margin." |
| 2:00 | Open **Show result** on Scope, then Estimate | "What is in, what is explicitly out, and hours per task from a fixed sizing table." (The run takes one to two minutes.) |
| 3:15 | Price and Quality check cards | "The calculator sets the price. A separate agent looks for gaps." |
| 4:00 | **Review & approve** | "Left: exactly what the customer sees. Right: internal, never sent." |
| 4:45 | Tick the warnings, name, comment, **Approve proposal** | "Nothing is final without me, and the decision is logged." |
| 5:30 | **Continue to the contract**, fill registration number `999 999 998` and address, **Create contract draft** | "Deterministic, no AI, from the approved proposal only. It still needs legal review." |
| 6:15 | **Download .md** or **Print or save as PDF**, then **Done** | "Back to the dashboard: approved, with its price." |

## If something goes wrong

| Problem | Do this |
| --- | --- |
| "Cannot reach the API" or "Method Not Allowed" | Restart the uvicorn command above |
| "Sign-in failed" | `az login`, then **Run again with the same input** |
| A step fails or the run is slow | Open the run you prepared and continue from **Review & approve** |
| Transcription fails | Switch to **Paste transcript** |
| "I accept that there is no valid resource plan" appears | Say: "The plan failed a code check (someone would be overbooked), so it is not used." Tick it, or use the prepared run |

## Good to know

- Numbers vary a little between runs, because the agents count views, entities and rules differently.
- Don't use real customer data in a demo.
