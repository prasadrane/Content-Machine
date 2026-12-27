"""Sample settings and lessons that give a new guest a working setup.

The author is fictional. Profile text reaches AI prompts, so it says it is a
sample and describes a point of view only: no employers, results, numbers or
events that a draft could repeat as the visitor's own experience.
"""
import sqlite3
import uuid

from content_machine.workflow.preferences import _event, _insert
from content_machine.workflow.schemas import Principal, utc_timestamp

STARTER_REF = 'starter'

PROFILE = {
    'name': 'John Doe',
    'role': 'Senior software engineer (sample profile)',
    'bio': (
        'This is a sample profile. Replace it with your own background.\n\n'
        'I write for engineers who build and run backend services. My topics are reliability, '
        'distributed systems, developer experience and practical uses of AI in engineering work.\n\n'
        'I prefer simple designs, clear limits and honest trade-offs. I explain why a decision was made, '
        'what it costs and when I would choose something else. My tone is calm, direct and curious.'
    ),
}

SOURCES = (
    ('Hacker News', 'https://news.ycombinator.com/rss'),
    ('The GitHub Blog', 'https://github.blog/feed/'),
    ('Cloudflare Blog', 'https://blog.cloudflare.com/rss/'),
    ('Stack Overflow Blog', 'https://stackoverflow.blog/feed/'),
    ('Martin Fowler', 'https://martinfowler.com/feed.atom'),
)

# Reusable writing guidance, already in use.
PREFERENCES = (
    'Use short sentences and plain words. Explain any term a new engineer might not know.',
    'Make one point per post. Cut anything that does not support it.',
    'Only state numbers, results and personal experience that appear in my notes or sources.',
    'Avoid hype words such as "game-changer", "revolutionary" and "unlock". Skip emojis and hashtags.',
)

# Lessons that were sharpened after use: each history shows (event, status, text).
LESSONS = (
    (
        ('created', 'pending', 'Start with the problem.'),
        ('activate', 'active', 'Start with the problem.'),
        ('edit', 'active', 'Open with what went wrong, then name the pattern that fixes it. '
                           'Readers skip openings that begin with a definition.'),
    ),
    (
        ('created', 'pending', 'Mention trade-offs.'),
        ('edit', 'active', 'Name the cost of every recommendation, and say when you would not use it.'),
    ),
)

# Waiting for the guest to use, edit or dismiss.
SUGGESTIONS = (
    'Replace vague verbs like "handle" or "respond to" with the exact behaviour: reject, delay, retry or drop.',
    'End with a question readers can answer from their own work, not a request to like or follow.',
)


def _is_untouched(conn: sqlite3.Connection, owner: str) -> bool:
    """None of these rows can be deleted, so having none means never set up."""
    return all(
        conn.execute(f'SELECT 1 FROM {table} WHERE owner_id=? LIMIT 1', (owner,)).fetchone() is None
        for table in ('workflow_profiles', 'workflow_sources', 'workflow_preferences')
    )


def seed_starter_workspace(conn: sqlite3.Connection, principal: Principal) -> bool:
    """Fill an untouched workspace once, inside the caller's write transaction."""
    owner = principal.owner_id
    if not _is_untouched(conn, owner):
        return False
    now = utc_timestamp()
    conn.execute(
        'INSERT INTO workflow_profiles (owner_id, name, role, bio, revision, updated_at) VALUES (?, ?, ?, ?, 1, ?)',
        (owner, PROFILE['name'], PROFILE['role'], PROFILE['bio'], now),
    )
    for name, url in SOURCES:
        conn.execute(
            'INSERT INTO workflow_sources (source_id, owner_id, kind, name, url, enabled, revision, created_at, updated_at)'
            " VALUES (?, ?, 'rss', ?, ?, 1, 1, ?, ?)",
            (f'src_{uuid.uuid4().hex}', owner, name, url, now, now),
        )
    for text in PREFERENCES:
        _insert(conn, principal, text, 'active', 'manual', STARTER_REF)
    for (_, status, text), *changes in LESSONS:
        lesson = _insert(conn, principal, text, status, 'item', STARTER_REF)
        for event, status, text in changes:
            lesson.update(status=status, text=text, revision=lesson['revision'] + 1, updated_at=utc_timestamp())
            _event(conn, lesson, event)
        conn.execute(
            'UPDATE workflow_preferences SET text=?, status=?, revision=?, updated_at=? WHERE owner_id=? AND preference_id=?',
            (lesson['text'], lesson['status'], lesson['revision'], lesson['updated_at'], owner, lesson['preference_id']),
        )
    for text in SUGGESTIONS:
        _insert(conn, principal, text, 'pending', 'item', STARTER_REF)
    return True


__all__ = ['seed_starter_workspace']
