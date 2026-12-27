"""Open access: server-signed anonymous sessions replace login, never ownership."""
import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault('CONTENT_MACHINE_HOME', tempfile.mkdtemp(prefix='cm_open_'))

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient

from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.hosted_configuration import (
    HostedConfigurationError, parse_hosted_configuration, parse_open_configuration)
from content_machine.workflow.http import workflow_error_response

SECRET = 's' * 43
VALUES = {
    'CONTENT_MACHINE_ACCESS_MODE': 'open',
    'CONTENT_MACHINE_SESSION_SECRET': SECRET,
    'DATABASE_URL_UNPOOLED':
        'postgresql://u:pw@ep-x.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require',
}


def authenticator():
    from content_machine.workflow.open_auth import OpenSessionAuthenticator
    return OpenSessionAuthenticator(SECRET)


class OpenConfigurationTest(unittest.TestCase):
    def test_neon_url_is_upgraded_to_verified_tls(self):
        config = parse_open_configuration(VALUES)
        self.assertTrue(config.database_url.endswith('/neondb?sslmode=verify-full'))
        self.assertNotIn('pw', repr(config))
        self.assertNotIn(SECRET, repr(config))

    def test_stale_supabase_url_is_never_used(self):
        values = {k: v for k, v in VALUES.items() if k != 'DATABASE_URL_UNPOOLED'}
        values['CONTENT_MACHINE_DATABASE_URL'] = 'postgresql://u:pw@old.test/postgres?sslmode=verify-full'
        with self.assertRaises(HostedConfigurationError) as error:
            parse_open_configuration(values)
        self.assertEqual(error.exception.variable, 'DATABASE_URL_UNPOOLED')

    def test_weak_or_missing_secret_and_bad_urls_fail_closed(self):
        for change in ({'CONTENT_MACHINE_SESSION_SECRET': 'short'}, {'CONTENT_MACHINE_SESSION_SECRET': ''},
                       {'DATABASE_URL_UNPOOLED': 'https://u:pw@x.test/db'},
                       {'DATABASE_URL_UNPOOLED': 'postgresql://u:pw@x.test/db?host=evil.test'},
                       {'DATABASE_URL_UNPOOLED': 'postgresql://u:pw@ep-x-pooler.us-east-2.aws.neon.tech/db'}):
            with self.subTest(change), self.assertRaises(HostedConfigurationError):
                parse_open_configuration({**VALUES, **change})

    def test_login_mode_still_requires_supabase(self):
        with self.assertRaises(HostedConfigurationError):
            parse_hosted_configuration(VALUES)


class OpenAuthenticatorTest(unittest.TestCase):
    def test_issue_verify_and_distinct_owners(self):
        auth = authenticator()
        first, second = auth.issue_session(), auth.issue_session()
        one, two = auth.verify_session(first['access_token']), auth.verify_session(second['access_token'])
        self.assertTrue(one.is_anonymous)
        self.assertEqual(one.principal.mode.value, 'hosted_verified')
        self.assertNotEqual(one.principal.owner_id, two.principal.owner_id)
        self.assertGreater(first['expires_at'], time.time() + 86400)

    def test_renewal_keeps_owner(self):
        auth = authenticator()
        token = auth.issue_session()['access_token']
        renewed = auth.issue_session(token)['access_token']
        self.assertEqual(auth.verify_session(token).principal, auth.verify_session(renewed).principal)

    def test_forged_expired_and_unsigned_tokens_are_rejected(self):
        auth = authenticator()
        good = jwt.decode(auth.issue_session()['access_token'], options={'verify_signature': False})
        bad = [jwt.encode(good, 'x' * 43, algorithm='HS256'),
               jwt.encode({**good, 'exp': 1}, SECRET, algorithm='HS256'),
               jwt.encode({**good, 'sub': 'someone'}, SECRET, algorithm='HS256'),
               jwt.encode({**good, 'aud': 'authenticated'}, SECRET, algorithm='HS256'),
               jwt.encode(good, None, algorithm='none'), '', None, 'a.b.c', 'x' * 20000]
        for token in bad:
            self.assertIsNone(auth.verify_session(token))


class OpenSessionRouteTest(unittest.TestCase):
    def client(self, auth):
        from content_machine.workflow.guest_routes import router
        app = FastAPI()
        app.include_router(router, prefix='/api/workflow')
        app.add_exception_handler(WorkflowError, lambda request, exc: workflow_error_response(exc))
        app.state.workflow_authenticator = auth
        return TestClient(app)

    def test_new_and_renewed_session(self):
        auth = authenticator()
        client = self.client(auth)
        created = client.post('/api/workflow/session')
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.headers['cache-control'], 'no-store')
        token = created.json()['access_token']
        renewed = client.post('/api/workflow/session', headers={'Authorization': f'Bearer {token}'})
        self.assertEqual(auth.verify_session(token).principal,
                         auth.verify_session(renewed.json()['access_token']).principal)

    def test_invalid_token_is_not_silently_replaced(self):
        response = self.client(authenticator()).post(
            '/api/workflow/session', headers={'Authorization': 'Bearer nope'})
        self.assertEqual(response.status_code, 401)

    def test_unavailable_unless_open_mode_is_configured(self):
        for auth in (None, lambda request: None):
            response = self.client(auth).post('/api/workflow/session')
            self.assertEqual((response.status_code, response.json()['code']), (503, 'open_access_unavailable'))


class OpenBootstrapTest(unittest.TestCase):
    def test_open_mode_mounts_signed_sessions_and_verified_database(self):
        from content_machine.workflow.hosted_bootstrap import configure_hosted_workflow
        app = SimpleNamespace(state=SimpleNamespace())
        raw = Mock(autocommit=True)
        raw.info.transaction_status = 0
        with patch('psycopg.connect', return_value=raw) as connect:
            configure_hosted_workflow(app, VALUES)
            self.assertTrue(callable(app.state.workflow_authenticator.issue_session))
            app.state.workflow_connection_factory().close()
        self.assertIn('sslmode=verify-full', connect.call_args.args[0])
        self.assertTrue(os.path.isfile(connect.call_args.kwargs['sslrootcert']))

    def test_invalid_open_configuration_stays_closed(self):
        from content_machine.workflow.hosted_bootstrap import configure_hosted_workflow
        app = SimpleNamespace(state=SimpleNamespace())
        configure_hosted_workflow(app, {'CONTENT_MACHINE_ACCESS_MODE': 'open'})
        self.assertFalse(hasattr(app.state, 'workflow_authenticator'))


class NeonPreludeTest(unittest.TestCase):
    def conn(self, bypass):
        conn = Mock(autocommit=True)
        conn.info.transaction_status = 0
        conn.execute.return_value.fetchone.return_value = (bypass,)
        return conn

    def test_prelude_supplies_roles_and_uid(self):
        from tools.hosted_migrate import prepare_neon
        conn = self.conn(True)
        prepare_neon(conn)
        sql = ' '.join(str(call.args[0]) for call in conn.execute.call_args_list)
        for expected in ('CREATE ROLE anon', 'CREATE ROLE authenticated', 'FUNCTION auth.uid()'):
            self.assertIn(expected, sql)

    def test_role_blocked_by_row_security_is_refused(self):
        from tools.hosted_migrate import MigrationError, prepare_neon
        with self.assertRaises(MigrationError) as error:
            prepare_neon(self.conn(False))
        self.assertEqual(error.exception.code, 'role_cannot_bypass_rls')


if __name__ == '__main__':
    unittest.main()
