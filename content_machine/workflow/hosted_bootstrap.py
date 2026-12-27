"""Explicit hosted wiring. Schema installation remains an operator migration."""
import sys
from urllib.parse import urlsplit

from content_machine.agent import hosted
from content_machine.workflow.errors import WorkflowError
from content_machine.workflow.hosted_auth import SupabaseAuthenticator
from content_machine.workflow.hosted_configuration import (
    HostedConfigurationError, is_open_access, parse_hosted_configuration, parse_open_configuration)
from content_machine.workflow.open_auth import OpenSessionAuthenticator
from content_machine.workflow.postgres_session import PostgresSession


_FAILURE_HINTS = (
    ('root certificate', 'root_certificate_missing'),
    ('certificate verify failed', 'certificate_untrusted'),
    ('password authentication failed', 'bad_credentials'),
    ('tenant or user not found', 'bad_pooler_user'),
    ('could not translate host', 'dns'),
    ('network is unreachable', 'network_unreachable'),
    ('timeout', 'timeout'),
    ('ssl', 'tls_other'),
)


def configure_hosted_workflow(app, values):
    try:
        if is_open_access(values):
            import certifi
            config = parse_open_configuration(values)
            authenticator = OpenSessionAuthenticator(config.session_secret)
            tls = {'sslrootcert': certifi.where()}
        else:
            config = parse_hosted_configuration(values)
            authenticator = SupabaseAuthenticator(config.supabase_url)
            tls = {}
    except HostedConfigurationError as exc:
        # Typed, value-redacted: names the failing variable, never its value.
        print(f'hosted_configuration_invalid code={exc.code} variable={exc.variable}',
              file=sys.stderr, flush=True)
        # Keep readiness/static routes available while workspace access fails
        # closed through the existing missing-auth/storage guards.
        return

    agent_on = hosted.enabled(values)
    search_path = hosted.SESSION_SEARCH_PATH if agent_on else 'public,pg_catalog'

    def open_storage(build):
        raw = None

        def connect(**options):
            nonlocal raw
            import psycopg
            raw = psycopg.connect(config.database_url, autocommit=True, connect_timeout=10, **options, **tls)
            return raw
        try:
            return build(connect)
        except Exception as exc:
            if raw is not None:
                raw.close()
            # Operator diagnostic: a fixed category only, never driver text.
            text = str(exc).lower()
            category = next((name for key, name in _FAILURE_HINTS if key in text), 'other')
            detail = ' '.join(str(exc).split())
            for secret in {config.database_url, urlsplit(config.database_url).password or ''}:
                if secret:
                    detail = detail.replace(secret, '***')
            print(f'workflow_storage_unavailable class={type(exc).__name__} category={category} '
                  f'detail={detail[:200]}', file=sys.stderr, flush=True)
            raise WorkflowError(503, 'workflow_storage_unavailable',
                                'Workspace storage is temporarily unavailable. Try again.') from None

    def connection():
        return open_storage(lambda connect: PostgresSession(connect(
            prepare_threshold=None,
            options=f'-c search_path={search_path} -c statement_timeout=30000 -c lock_timeout=10000')))

    if agent_on:
        app.state.agent_checkpointer_factory = lambda: open_storage(hosted.open_checkpointer)
    app.state.workflow_authenticator = authenticator
    app.state.workflow_connection_factory = connection
