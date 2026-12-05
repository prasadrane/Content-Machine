"""Editorial agent: one durable LangGraph run per workflow item.

The model plans, drafts and reviews; plain code routes between steps, enforces
budgets and owns every write. The agent never approves or publishes: a run ends
at "ready for your approval" and the existing exact-version approval remains
the only consent point.

Modules:
    brief    -- ContentBrief schema and the planning prompt (plain function)
    policy   -- pure routing decision after a review (revise or stop)
    storage  -- agent_runs / agent_events tables, leases, timeline events
    graph    -- LangGraph StateGraph wiring plain-code nodes
    runner   -- start / advance / resume a run one step at a time
    routes   -- FastAPI endpoints under /api/agent
"""
