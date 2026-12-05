"""Buffer (buffer.com) GraphQL client for scheduling approved posts.

Opt-in: used only when BUFFER_API_KEY is set. Buffer's free plan includes one
personal API key (Buffer > Settings > API). API reference:
https://developers.buffer.com (checked 2026-12-05).

Only two scheduling modes are offered, both documented by Buffer:
``addToQueue`` (next free slot in the channel's schedule) and
``customScheduled`` (exact UTC ``dueAt``). Nothing is ever posted "now".
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

API_URL = "https://api.buffer.com"
KEY_ENV = "BUFFER_API_KEY"
MODES = {"queue": "addToQueue", "scheduled": "customScheduled"}

_ORGS = "query Orgs { account { organizations { id name } } }"
_CHANNELS = ("query Channels($organizationId: OrganizationId!) { "
             "channels(input: { organizationId: $organizationId }) { id name service type } }")
_CREATE = """mutation CreatePost($input: CreatePostInput!) {
  createPost(input: $input) {
    ... on PostActionSuccess { post { id dueAt status } }
    ... on MutationError { message }
  }
}"""


_POST_ID = __import__("re").compile(r"^[A-Za-z0-9_-]{1,64}$")
# Buffer's normalized metric types -> Content Machine metric names.
METRIC_MAP = {"impressions": "impressions", "reach": "reach", "reactions": "reactions",
              "comments": "comments", "reposts": "reposts", "shares": "shares", "clicks": "clicks",
              "engagementrate": "engagement_rate", "viewers": "video_views"}


class BufferError(Exception):
    """A Buffer request failed; the message is safe to show (no key)."""

    def __init__(self, message: str, *, status: int = 502):
        super().__init__(message)
        self.status = status


class BufferNotConfigured(BufferError):
    def __init__(self):
        super().__init__("Buffer is not connected. Add BUFFER_API_KEY to .env "
                         "(Buffer > Settings > API > Create a new API key) and restart.", status=409)


@dataclass(frozen=True)
class Channel:
    id: str
    name: str
    service: str
    type: str
    organization: str

    @property
    def scheduling_type(self) -> str:
        """Buffer only allows reminder ('notification') posts for these."""
        if (self.service, self.type) in {("instagram", "profile"), ("facebook", "group")}:
            return "notification"
        return "automatic"

    def as_json(self) -> dict:
        return {"id": self.id, "name": self.name, "service": self.service, "type": self.type,
                "organization": self.organization, "reminder_only": self.scheduling_type == "notification"}


def configured(env=None) -> bool:
    env = os.environ if env is None else env
    return bool((env.get(KEY_ENV) or "").strip())


class BufferClient:
    def __init__(self, api_key: str, *, timeout_s: float = 20.0, transport: Any = None):
        if not isinstance(api_key, str) or not api_key.strip():
            raise BufferNotConfigured()
        self._key = api_key.strip()
        self._timeout_s = timeout_s
        self._transport = transport  # test seam only

    @classmethod
    def from_env(cls, env=None, **kwargs) -> "BufferClient":
        env = os.environ if env is None else env
        return cls(env.get(KEY_ENV) or "", **kwargs)

    def _graphql(self, query: str, variables: dict | None = None) -> dict:
        try:
            with httpx.Client(transport=self._transport, trust_env=False, follow_redirects=False,
                              timeout=self._timeout_s) as client:
                resp = client.post(API_URL, json={"query": query, "variables": variables or {}},
                                   headers={"Authorization": f"Bearer {self._key}",
                                            "Content-Type": "application/json"})
        except httpx.HTTPError:
            raise BufferError("Could not reach Buffer. Check your connection and try again.") from None
        if resp.status_code == 401:
            raise BufferError("Buffer rejected the API key. Create a new one in Buffer > Settings > API.",
                              status=401)
        if resp.status_code == 429:
            raise BufferError("Buffer's rate limit was reached. Try again in a few minutes.", status=429)
        if resp.status_code != 200:
            raise BufferError(f"Buffer request failed (HTTP {resp.status_code}).")
        try:
            body = resp.json()
        except ValueError:
            raise BufferError("Buffer returned an unreadable response.") from None
        if body.get("errors"):
            message = str((body["errors"][0] or {}).get("message") or "unknown error")[:200]
            raise BufferError(f"Buffer error: {message}")
        return body.get("data") or {}

    def channels(self) -> list[Channel]:
        orgs = (self._graphql(_ORGS).get("account") or {}).get("organizations") or []
        result: list[Channel] = []
        for org in orgs:
            data = self._graphql(_CHANNELS, {"organizationId": org["id"]})
            for ch in data.get("channels") or []:
                result.append(Channel(id=str(ch["id"]), name=str(ch.get("name") or ""),
                                      service=str(ch.get("service") or ""), type=str(ch.get("type") or ""),
                                      organization=str(org.get("name") or "")))
        return result

    def schedule(self, channel: Channel, text: str, mode: str, due_at: datetime | None = None) -> dict:
        """Create one scheduled post; returns {'post_id', 'due_at', 'status'}."""
        if mode not in MODES:
            raise ValueError("mode must be 'queue' or 'scheduled'")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text is required")
        payload: dict[str, Any] = {"text": text, "channelId": channel.id, "mode": MODES[mode],
                                   "schedulingType": channel.scheduling_type}
        if mode == "scheduled":
            payload["dueAt"] = utc_iso(due_at)
        data = self._graphql(_CREATE, {"input": payload}).get("createPost") or {}
        post = data.get("post")
        if not post:
            raise BufferError(f"Buffer did not schedule the post: {str(data.get('message') or 'no reason given')[:200]}",
                              status=422)
        return {"post_id": str(post.get("id")), "due_at": post.get("dueAt"), "status": post.get("status")}


def _metrics_query(post_id: str) -> str:
    # The id is inlined after strict validation, so no variable type has to be guessed.
    return ("query PostMetrics { post(input: { id: \"%s\" }) "
            "{ id status metrics { type name value unit } metricsUpdatedAt } }" % post_id)


def post_metrics(client: "BufferClient", post_id: str) -> dict:
    """Metrics Buffer reports for one sent post (needs a key with insightsRead).

    Returns {'metrics': {name: value}, 'updated_at': str | None, 'status': str}.
    Buffer refreshes metrics about daily and stops 30 days after sending.
    """
    if not isinstance(post_id, str) or not _POST_ID.match(post_id):
        raise ValueError("invalid Buffer post id")
    post = client._graphql(_metrics_query(post_id)).get("post") or {}
    metrics = {}
    for metric in post.get("metrics") or []:
        name = METRIC_MAP.get(str(metric.get("type") or "").replace("_", "").lower())
        value = metric.get("value")
        if name and isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
            metrics[name] = float(value)
    return {"metrics": metrics, "updated_at": post.get("metricsUpdatedAt"), "status": post.get("status")}


def utc_iso(value: datetime | None) -> str:
    """Future, timezone-aware datetime -> Buffer's UTC ISO string."""
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("A timezone-aware schedule time is required")
    value = value.astimezone(timezone.utc)
    if value <= datetime.now(timezone.utc):
        raise ValueError("The schedule time must be in the future")
    return value.strftime("%Y-%m-%dT%H:%M:%S.000Z")
