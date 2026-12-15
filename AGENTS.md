# Agent rules for ScopePilot AI

These rules apply to all AI agents and everyone who works in this repo. They always apply, even when a task does not mention them.

## 1. Secrets must never be shared

Never read aloud, print, paste, commit, push or forward:

- API keys, tokens, passwords and connection strings
- `.env` files and other files with environment variables
- Private keys and certificates (`.pem`, `.key`, `.pfx`)
- Azure and Foundry keys, client secrets and access tokens
- Credentials files and local configurations with login details

Secrets belong in environment variables or Azure Key Vault, never in code, documentation, example data, logs or chat. Use placeholders such as `<API_KEY>` in documentation and examples.

## 2. Double-check before every commit and push

Before every `git commit` and every `git push` to Git or GitHub, the agent shall:

1. Run `git status` and `git diff --staged` and read through what is actually included.
2. Check that no `.env` files, keys, tokens, passwords or credentials are included.
3. Check that no sensitive or personal information is included (real customer, employee or financial data). The project shall only use synthetic data.
4. Stop and tell the owner if anything is uncertain, instead of pushing.

Never use `git add .` or `git add -A` without first checking what will be added. Stage specific files instead.

## 3. If a secret has leaked

Stop immediately and tell the owner. Do not try to hide it with a new commit. The key must be rotated (replaced), and the history must be cleaned up in agreement with the owner.

## 4. Other rules

- Do not send email, publish or make changes outside the repo without the owner's approval.
- The repo is planned to be public (portfolio). Everything in it must be able to be public: only synthetic data, no secrets. Switch on GitHub secret scanning and push protection.
- All documentation is written in English. The active version is in `ScopePilot_documentation_v04/`. Older versions are in `archive/` and shall not be changed.

## 5. Keep the handoff and roadmap current

- The developer or agent making a change owns its documentation. In the same PR, update the relevant active V4 workflow, architecture or agent contract and record any owner decision or changed milestone in the decision log and roadmap. Do not update unrelated documents or the archive.
- Every handoff and PR summary must say what changed, where it changed, which tests ran and their result, what is still unverified or blocked, and the next concrete step. Link the PR and relevant documentation. Explicitly distinguish planned, implemented, merged, deployed and verified in production; record a verification result only after checking it.
- The project lead keeps the cross-PR roadmap and priorities coherent, reconciles conflicting handoffs and checks the release status. The lead does not replace each implementer's responsibility to document their own changes.
- If the change has no documentation impact, say why in the PR instead of making a token edit. Keep real rates, customer details, private scenarios and secrets out of project documentation and public handoffs.
