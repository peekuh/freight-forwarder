# Freight Forwarder implementation guidelines

- Read docs/implementation-contract.md and the current world/UI contracts before changing behavior. New user decisions supersede historical wireframe documents.
- Django + Django Ninja + PostgreSQL. Transport in api.py/schemas.py; business functions and transactions in services.py. Application models inherit core.models.TimestampedModel. Use HTTPStatus, ninja.Status, and typed response schemas.
- Native LangGraph graph/tool execution and PostgreSQL checkpoints. Do not introduce a custom LLM loop, transcript persistence, scripted agent, or Jev dependency.
- One persistent enquiry session per chat; one intelligent orchestrator routes external evidence and sets allocation restrictions. Deterministic workers deliver committed events and addressed work, not commercial judgments.
- Quotes do not hold space. Only acquiring a new reservation checks the allocation guard. Existing valid holds can be accepted during another review. Default hold is five simulated minutes; record receipt time, not model completion time.
- Facts, guard changes, and outbox events commit together. Protect reservations with PostgreSQL transactions and current revisions. No database transaction spans an LLM call. Reset invalidates prior run work.
- Keep current UI styling. The database owns world state; frontend owns only view selection and unsent drafts. Show actual progress and errors, never invented replies or success.
- Project-root .env is ignored and contains credentials. Never print or commit secrets. Use .env.example for documentation.
- Verify domain invariants with meaningful tests; exercise real model/API/UI workflows separately. Report actual evidence rather than claiming fixture assertions prove live agents.
- Run with make setup and make dev. Do not add services, infrastructure, or features unrelated to the agreed scenarios.
