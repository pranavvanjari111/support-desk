# Support Desk: multi-agent customer support demo
A customer chats on the left; the real LangGraph execution appears on the right.

```mermaid
flowchart LR
  UI[React] -->|POST /api/chat| API[FastAPI] --> S[Supervisor]
  S --> K[Knowledge] & O[Order] & P[Payment] & E[Escalation]
  K & O & P & E --> S
  O & P -->|sensitive action| H[Human approval]
  H --> S
  S --> R[Respond]
  K --> M[(MongoDB)]
  O & P & E --> M
  R -->|SSE events and tokens| UI
```

## Setup
1. `cp .env.example .env`, then set `OPENAI_API_KEY`.
   For Ollama: `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:7b`, `EMBED_MODEL=nomic-embed-text`,
   `OLLAMA_URL=http://host.docker.internal:11434`, and pull both models.
2. `docker compose up --build`
3. Open http://localhost:5173. API docs: http://localhost:8000/docs

Reset demo data (deletes everything): `docker compose down -v`

## Checks
    docker compose exec backend python -m pytest       # offline, scripted model
    docker compose exec backend python -m app.evaluate # routing with your model
    docker compose exec backend python -m app.rag.check # retrieval quality

## Demo walkthrough (reset data first)
| Customer | Say | Show |
|---|---|---|
| Aarav | Where is my order ORD-1001? | Routing and tool input/output |
| Aarav | What is your refund policy? | Retrieval |
| Priya | Can I cancel ORD-1004, and what is the policy? Don't cancel yet. | Two agents |
| Priya | Cancel ORD-1004 | Approval pause and resume |
| Aarav | I was charged twice for ORD-1002. Refund one. | Duplicate detection, approval |
| Rohan | I want to talk to a human | Ticket |

## Code map
- `backend/app/graph`: supervisor loop, approval node
- `backend/app/tools`: business rules, scoped to one customer
- `backend/app/rag`: ingestion and search
- `backend/app/events`, `services/runs.py`: events, redaction, background runs
- `frontend/src/components`: chat and monitor

## Interview talking points
- Why a supervisor: one place for routing, isolated tools per agent, visible decisions. Cost: more model calls.
- Why rules sit in tools: a prompt can be ignored; a conditional database update can't.
- Why approval is its own node: resuming re-runs a node, so it holds only one action and interrupts first.

## Known limits
- One shared password, no user accounts or roles: anyone signed in can act as any demo customer and approve actions.
- One backend process (live events are in memory). A run interrupted mid-execution is marked failed.
- Vector search is a linear scan. No MongoDB schema validators.
- Retries are configured for OpenAI calls only.
- After a backend restart, reopen the conversation to see the reply to a resumed approval.

## Deploy (Render + MongoDB Atlas)
1. Push this folder to a private GitHub repository. `.env` is ignored by git; check before pushing.
2. Atlas: create a free cluster and a database user with a strong password. Under Network Access,
   add your Render service's outbound IP ranges. Copy the `mongodb+srv://` connection string.
3. Render: New, Blueprint, choose the repository. Enter `MONGO_URI`, `OPENAI_API_KEY` and `APP_PASSWORD`.
4. Open the URL and sign in (any username, your password). Set a budget alert on your OpenAI account.

Test the production image locally with Docker:

    docker build -t support-desk .
    docker run --env-file .env -e MONGO_URI=<atlas-uri> -p 8000:8000 support-desk
