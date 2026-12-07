# Simulated Strategy-Based Task Scheduling and Resource Limitation System

## Refactoring Summary

The original script used global variables and a single `run()` function mixing
four responsibilities: user/quota data, task data, execution logic, and
scheduling logic. The refactor splits these into dedicated classes:

- `UserQuotaManager` — user registration and quota tracking
- `Task` — task data model (dataclass), with configurable `params: dict`
- `ActionStrategy` / `ActionRegistry` — pluggable action execution (Strategy pattern)
- `TaskExecutor` — runs a task against the quota manager and action registry, with logging and error handling
- `Scheduler` — synchronous scheduling loop
- `AsyncScheduler` — concurrent execution of matching tasks via `asyncio`

### Requirements covered

| Requirement | Where |
|---|---|
| User management & quota control module | `UserQuotaManager` |
| Task data model | `Task` |
| Task executor (extensible) | `TaskExecutor` |
| Scheduling system | `Scheduler` |
| A single user can have multiple tasks simultaneously | Tasks stored as a list, no per-user limit |
| Task parameters configurable via dictionary | `Task.params: Dict[str, Any]` |
| Task execution must include logging | `logging` module used throughout `TaskExecutor` |
| Support different action strategies (OOP) | `ActionStrategy` subclasses + `ActionRegistry` |
| Async execution version | `AsyncScheduler` |

## Follow-up Questions

### How did you design your prompts to guide AI for refactoring?

The refactor was done in stages rather than one large prompt:

1. First, identify the responsibilities mixed together in the original script (user/quota data, task data, execution logic, scheduling logic).
2. Then split those into one class per responsibility (Single Responsibility Principle).
3. Only after the base structure was in place, add the optional design patterns (Strategy pattern for actions, `asyncio` for the async version).

This kept the AI from generating one large, tangled rewrite and instead building on a structure defined up front.

### Did you reject any AI-generated suggestions? Why?

Two notable rejections:

- A suggestion to back the scheduler with a database or Redis queue was rejected — the brief explicitly states *"Scheduling system (simple implementation is fine)"*, so an in-memory list is sufficient and avoids over-engineering.
- A suggestion to add docstrings/comments to every method was rejected in favor of descriptive class and method names only, per personal coding preference.

### If this system needs to handle tens of thousands of tasks daily, how would you scale the architecture?

- Replace the linear `for task in tasks` scan (O(n) per tick) with a time-indexed structure, e.g. a dict keyed by `HH:MM`, so lookups become O(1) per tick.
- Move execution onto a task queue (Celery/RQ-style) so execution doesn't block the scheduler loop, and workers can scale horizontally.
- Move quota state out of in-memory dicts into a centralized store (Redis/DB) so quota stays consistent across multiple scheduler instances/pods.
- `AsyncScheduler` is a first step in this direction — `asyncio.to_thread` would be swapped for dispatching to the queue.

### Which parts would you extract into reusable modules for other teams?

- `ActionStrategy` + `ActionRegistry` — a generic "run a different action based on type" pattern, usable outside task scheduling entirely.
- `UserQuotaManager` — quota/rate-limiting logic is common enough to be its own package.
- `Scheduler`/`AsyncScheduler` would need the time-matching logic abstracted (e.g. cron expressions instead of a fixed `HH:MM` string) to be truly reusable outside this specific system. `TaskExecutor` is more tightly coupled to `Task` and the quota manager, so it's less reusable as-is.
