# Architecture

```mermaid
flowchart LR
    U[User: question + free-text facts] --> O
    subgraph Pipeline
      O[Orchestrator<br/>routes, logs JSONL trace,<br/>allows ONE send-back]
      I[Intake drafter<br/>facts -> Form 37A draft<br/>+ questions for missing fields]
      R[Researcher<br/>MCP server: search_law, get_passage, cite]
      D[Answer drafter<br/>extractive offline / LLM optional<br/>[n] markers to passages]
      V[Reviewer<br/>claim -> cited passage,<br/>citation exists, numbers, scope]
    end
    O -->|facts| I
    O -->|query| R
    R -->|passages| O
    O -->|passages + question| D
    D -->|draft| V
    V -->|approve| OUT[Answer + sources + disclaimer]
    V -->|revise: issues| D
    V -.->|still failing after 1 revision| W[Withheld: needs human review]
    R --- IDX[(Hybrid index<br/>public: BM25 statutes + rules<br/>full local: + judgments, BM25 + bge-small)]
    O -.-> T[(traces/run.jsonl)]
```

## Agents

| Agent | Module | Job | Model call |
|---|---|---|---|
| Orchestrator | `idg/orchestrator.py` | Routes a case, logs every step to a JSONL trace, enforces at most one send-back | none |
| Researcher | `idg/researcher.py`, served by `idg/mcp_server.py` | `search_law`, `get_passage`, `cite` over the index; judgments only as capped attributed extracts | none |
| Intake drafter | `idg/intake.py`, `idg/form37a.py` | Turns facts into Form 37A sections B-F and asks for what is missing | none (rules) |
| Answer drafter | `idg/drafter.py` | Writes a short answer with `[n]` markers | optional (`IDG_LLM_BASE_URL`) |
| Reviewer | `idg/reviewer.py` | Checks claims against the cited passages, citations against the corpus, scope | none (rules) |

## Trace format

One JSON object per line: `run_id`, `seq`, `ts`, `agent`, `event`, `data`. Events: `start`, `route`, `drafted` (intake),
`search_law` / `get_passage` / `cite` (researcher; `mcp_call:*` over MCP), `draft`, `review` (verdict, issues, stats),
`send_back`, `finish` (status).

## Backends

| Backend | Contents | Needs |
|---|---|---|
| `public` (default, CI) | 1,781 statute and court-rule passages, BM25 in memory | nothing but the repo |
| `full` | statutes, rules, guidance, 549 judgments (about 32,500 passages), BM25 + bge-small dense | a local Version A checkout (`IDG_TOOL_DIR`), not published |
| `full` + `IDG_VARIANT=eval` | the same with the 34 TEST disputes' judgments removed | as above |
