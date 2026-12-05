"""Performance memory: what past posts earned, in a form the planner can use.

Built from confirmed feedback only. With a handful of posts a year this is
directional evidence, so the planner receives it as context ("these angles did
well for you"), never as a rule; rules still go through the lessons store's
human approval.
"""
from __future__ import annotations

import difflib

from content_machine.feedback import storage

ENGAGEMENT_METRICS = ("reactions", "comments", "reposts", "shares")


def edit_similarity(agent_segments: list[str], approved_segments: list[str]) -> float:
    """1.0 means you approved the agent's draft unchanged; lower means more editing."""
    return round(difflib.SequenceMatcher(None, "\n\n".join(agent_segments),
                                         "\n\n".join(approved_segments)).ratio(), 3)


def item_results(events: list[dict]) -> dict:
    """Latest confirmed value per metric, plus a derived engagement rate when possible."""
    latest: dict[str, float] = {}
    rating_total = 0.0
    ratings = 0
    for event in events:
        if not event["confirmed"] or event["value"] is None:
            continue
        if event["metric"] == "rating":
            rating_total += event["value"]
            ratings += 1
            continue
        latest[event["metric"]] = event["value"]
    if "engagement_rate" not in latest and latest.get("impressions"):
        engaged = sum(latest.get(m, 0.0) for m in ENGAGEMENT_METRICS)
        if engaged:
            latest["engagement_rate"] = round(100.0 * engaged / latest["impressions"], 2)
    if ratings:
        latest["rating"] = round(rating_total / ratings, 2)
    return latest


def summary(conn, principal, titles: dict[str, str] | None = None, angles: dict[str, str] | None = None,
            limit: int = 5) -> dict:
    """Per-item results and the best and worst posts by engagement rate."""
    events = storage.list_events(conn, principal, confirmed_only=True)
    by_item: dict[str, list[dict]] = {}
    for event in events:
        by_item.setdefault(event["item_id"], []).append(event)
    items = []
    for item_id, item_events in by_item.items():
        results = item_results(item_events)
        items.append({"item_id": item_id, "title": (titles or {}).get(item_id),
                      "angle": (angles or {}).get(item_id), "results": results})
    ranked = sorted((i for i in items if "engagement_rate" in i["results"]),
                    key=lambda i: -i["results"]["engagement_rate"])
    similarities = [i["results"]["edit_similarity"] for i in items if "edit_similarity" in i["results"]]
    return {
        "items": items,
        "top": ranked[:limit],
        "bottom": list(reversed(ranked[-limit:])) if len(ranked) > limit else [],
        "posts_with_results": len(ranked),
        "mean_edit_similarity": round(sum(similarities) / len(similarities), 3) if similarities else None,
    }


def planner_context(summary_data: dict, limit: int = 3) -> list[dict]:
    """The small slice handed to the planner: past angles with their engagement."""
    context = []
    for label, group in (("did_well", summary_data["top"][:limit]), ("did_poorly", summary_data["bottom"][:limit])):
        for item in group:
            context.append({"result": label, "title": item.get("title"), "angle": item.get("angle"),
                            "engagement_rate": item["results"].get("engagement_rate"),
                            "impressions": item["results"].get("impressions")})
    return context
