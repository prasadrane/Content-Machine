"""Wiring for workflow AI, with request-time configuration.

CONTENT_MACHINE_WORKFLOW_AI: '0' = off; '1' = legacy configured router (relay);
'auto' = free-provider router (Cloudflare/Gemini, whichever has credentials);
unset/blank = 'auto' on a hosted deployment, otherwise off.
Injected providers take precedence, including an explicit None disablement.
No router or credential is retained across requests or creator identities.
"""
import os

from content_machine.bootstrap import make_router
from content_machine.config import load_config
from content_machine.council.loop import DEFAULT_RUBRIC
from content_machine.router.free_providers import build_free_router, free_ai_available
from content_machine.workflow.access import _hosted_deployment
from content_machine.workflow.reviews import review_snapshot, validate_review_advice
from content_machine.workflow.writing_adapters import cleanup_wording, generate_proposal, suggest_wording


def ai_mode():
    """Return 'off', 'legacy' or 'auto'."""
    raw = os.environ.get('CONTENT_MACHINE_WORKFLOW_AI')
    value = (raw or '').strip().lower()
    if value == '1':
        return 'legacy'
    if value == 'auto':
        return 'auto'
    if value == '':
        return 'auto' if _hosted_deployment() else 'off'
    return 'off'


def get_provider(app, kind):
    if kind not in ('generate', 'review'):
        raise ValueError('Unknown workflow provider kind')
    attribute = 'workflow_generator' if kind == 'generate' else 'workflow_reviewer'
    if hasattr(app.state, attribute):
        provider = getattr(app.state, attribute)
        return provider if callable(provider) else None
    mode = ai_mode()
    if mode == 'off' or (mode == 'auto' and not free_ai_available()):
        return None
    return generate if kind == 'generate' else review


def _router_and_config():
    if ai_mode() == 'auto':
        return build_free_router()  # never falls back to the legacy relay router
    cfg = load_config()
    return make_router(cfg), cfg


def generate(snapshot, *, execution=None, guidance=None):
    router, cfg = _router_and_config()
    if execution is not None:
        router = execution.wrap_router(router)
    if guidance is None:
        return generate_proposal(snapshot, router, [cfg.models.writer])
    return generate_proposal(snapshot, router, [cfg.models.writer], guidance=guidance)


def plan(snapshot, *, execution=None, performance=None):
    """Agent planning step: one structured brief from the frozen editorial input."""
    from content_machine.agent.brief import plan_brief
    router, cfg = _router_and_config()
    if execution is not None:
        router = execution.wrap_router(router)
    return plan_brief(snapshot, router, [cfg.models.writer], performance=performance)


def research(payload, *, execution=None):
    """Agent research step for one claim: a bounded search-and-quote loop (fast model)."""
    from content_machine.agent.research import research_claim
    router, cfg = _router_and_config()
    if execution is not None:
        router = execution.wrap_router(router)
    return research_claim(payload["claim"], payload["passages"], router, [cfg.models.scanner])


def ground(payload, *, execution=None):
    """Agent grounding critic: map draft claims to evidence ids (fast model)."""
    from content_machine.agent.grounding import check_grounding
    router, cfg = _router_and_config()
    if execution is not None:
        router = execution.wrap_router(router)
    return check_grounding(payload["segments"], payload["pack"], router, [cfg.models.scanner])


_AGENT_PROVIDERS = {'plan': ('agent_planner', 'plan'), 'research': ('agent_researcher', 'research'),
                    'ground': ('agent_grounder', 'ground')}


def get_agent_provider(app, kind):
    """An agent step provider, honouring an injected ``app.state.agent_<role>`` seam."""
    attribute, name = _AGENT_PROVIDERS[kind]
    if hasattr(app.state, attribute):
        provider = getattr(app.state, attribute)
        return provider if callable(provider) else None
    mode = ai_mode()
    if mode == 'off' or (mode == 'auto' and not free_ai_available()):
        return None
    return globals()[name]


def get_agent_planner(app):
    return get_agent_provider(app, 'plan')


def _scored(snapshot, execution):
    router, cfg = _router_and_config()
    if execution is not None:
        router = execution.wrap_router(router)
    return review_snapshot(snapshot, router, cfg, DEFAULT_RUBRIC.read_text(encoding='utf-8')), router, cfg


def review_scores(snapshot, *, execution=None):
    """Council scores and notes only. The agent revises from the notes, so it never
    pays for the separate wording suggestion."""
    return validate_review_advice(_scored(snapshot, execution)[0], snapshot)


def review(snapshot, *, execution=None):
    advice, router, cfg = _scored(snapshot, execution)
    try:
        advice['proposals'] = suggest_wording(snapshot, router, [cfg.models.writer])
    except Exception:
        try:
            advice['proposals'] = cleanup_wording(snapshot)
        except Exception:
            advice['proposals'] = []
        advice['actions']['notes'].append(
            'Local cleanup suggested because model wording assistance was unavailable. Review before saving.'
            if advice['proposals'] else 'Wording suggestion unavailable. Your Council advice is preserved.')
    return validate_review_advice(advice, snapshot)


AGENT_REVIEW = {review: review_scores}


def get_agent_reviewer(app):
    """The configured reviewer without its wording call; injected reviewers are kept."""
    provider = get_provider(app, 'review')
    return AGENT_REVIEW.get(provider, provider)
