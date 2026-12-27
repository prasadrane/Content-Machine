"""Install the hosted agent tables in their own ``agent`` schema; never run at startup.

Uses the same operator environment as ``hosted_migrate.py``, which must have been
applied first. ``check`` is read-only. ``apply`` only adds: it can be repeated and
never alters the foundation tables. To remove it: ``DROP SCHEMA agent CASCADE``.
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from content_machine.agent import hosted
from content_machine.workflow.hosted_configuration import (
    is_open_access, parse_hosted_configuration, parse_open_configuration)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('check', 'apply'))
    args = parser.parse_args(argv)
    record = {'success': False}
    try:
        import psycopg
        if is_open_access(os.environ):
            import certifi
            config, tls = parse_open_configuration(os.environ), {'sslrootcert': certifi.where()}
        else:
            config, tls = parse_hosted_configuration(os.environ), {}
        with psycopg.connect(config.database_url, autocommit=True, connect_timeout=10, **tls) as conn:
            if conn.execute("SELECT to_regclass('public.workflow_items')").fetchone()[0] is None:
                record['code'] = 'foundation_missing'
            else:
                before = hosted.installed(conn)
                if args.mode == 'apply':
                    hosted.install(conn)
                after = hosted.installed(conn)
                record['status'] = ('already_installed' if before else 'applied' if after else 'not_installed')
                record['success'] = after or args.mode == 'check'
    except Exception as exc:  # driver text can carry the address or password
        record['code'] = 'migration_failed'
        record['class'] = type(exc).__name__
    print(json.dumps(record))
    return 0 if record['success'] else 1


if __name__ == '__main__':
    sys.exit(main())
