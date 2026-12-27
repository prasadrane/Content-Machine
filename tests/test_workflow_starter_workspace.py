"""New guests start with a sample profile, sources and lessons, seeded once."""
from contextlib import closing
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from content_machine.storage.db import connect
from content_machine.workflow import preferences, settings, starter_workspace as starter
from content_machine.workflow.guests import GUEST_MIGRATION_STATEMENTS, VerifiedGuestSession, bootstrap_guest
from content_machine.workflow.schemas import Principal


class StarterWorkspaceTest(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory(prefix='starter-check-')
        self.addCleanup(home.cleanup)
        self.path = Path(home.name) / 'workflow.db'
        self.guest = Principal(owner_id='guest-1', mode='hosted_verified')
        with closing(connect(self.path)) as conn:
            for statement in GUEST_MIGRATION_STATEMENTS:
                conn.execute(statement)
            conn.commit()

    def boot(self):
        with closing(connect(self.path)) as conn:
            return bootstrap_guest(conn, 'proof', lambda _: VerifiedGuestSession(self.guest, is_anonymous=True))

    def read(self):
        with closing(connect(self.path)) as conn:
            return (settings.get_profile(conn, self.guest), settings.list_sources(conn, self.guest),
                    preferences.list_preferences(conn, self.guest))

    def test_new_guest_gets_a_profile_five_sources_and_lessons(self):
        self.boot()
        profile, sources, rules = self.read()
        self.assertEqual(profile['name'], 'John Doe')
        self.assertIn('sample profile', profile['bio'])
        self.assertEqual(len(sources), 5)
        self.assertTrue(all(source['enabled'] for source in sources))
        self.assertEqual(sum(rule['status'] == 'active' for rule in rules), 6)
        self.assertEqual(sum(rule['status'] == 'pending' for rule in rules), 2)
        self.assertTrue(all(rule['origin_ref'] == 'starter' for rule in rules))

    def test_a_lesson_history_shows_how_the_rule_improved(self):
        self.boot()
        lesson = next(rule for rule in self.read()[2] if rule['revision'] == 3)
        with closing(connect(self.path)) as conn:
            history = preferences.preference_history(conn, self.guest, lesson['preference_id'])
        self.assertEqual([entry['event'] for entry in history], ['created', 'activate', 'edit'])
        self.assertEqual(history[-1]['text'], lesson['text'])
        self.assertNotEqual(history[0]['text'], lesson['text'])

    def test_returning_never_restores_or_duplicates_what_the_guest_changed(self):
        self.boot()
        with closing(connect(self.path)) as conn:
            settings.save_profile(conn, self.guest, settings.ProfileSave(
                name='', role='', bio='', expected_revision=1), request_id='clear-profile')
        before = self.read()
        self.boot()
        self.assertEqual(self.read(), before)
        self.assertEqual(before[0]['name'], '')

    def test_existing_guest_is_filled_only_when_nothing_was_set_up(self):
        self.boot()
        with closing(connect(self.path)) as conn:
            other = Principal(owner_id='guest-2', mode='hosted_verified')
            settings.create_source(conn, other, settings.SourceCreate(
                kind='rss', name='Mine', url='https://example.com/feed', enabled=True), request_id='own-source')
            self.assertFalse(starter.seed_starter_workspace(conn, other))
            self.assertEqual(settings.get_profile(conn, other)['revision'], 0)
            empty = Principal(owner_id='guest-3', mode='hosted_verified')
            self.assertTrue(starter.seed_starter_workspace(conn, empty))

    def test_starter_content_is_valid_free_of_claims_and_small(self):
        for name, url in starter.SOURCES:
            settings.SourceCreate(kind='rss', name=name, url=url, enabled=True)
        settings.ProfileSave(**starter.PROFILE, expected_revision=0)
        self.assertIsNone(re.search(r'\d', starter.PROFILE['bio']), 'the sample author must not claim figures')
        used = [*starter.PREFERENCES, *(lesson[-1][2] for lesson in starter.LESSONS), *starter.SUGGESTIONS]
        # Every prompt carries these, within a 12,000-byte guest input limit.
        self.assertLess(len(json.dumps([starter.PROFILE, used]).encode()), 2_500)
        with closing(connect(self.path)) as conn:
            for number, text in enumerate(used):
                preferences.mutate_preference(conn, self.guest, 'create', None,
                                              {'text': text, 'consent': True}, f'rule-{number}')


if __name__ == '__main__':
    unittest.main()
