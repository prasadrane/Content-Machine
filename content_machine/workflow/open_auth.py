"""Server-signed anonymous sessions for open (no-login) hosted deployments.

Every browser receives its own random owner id inside a signed token, so the
existing owner checks and guest AI limits apply unchanged. The browser can
neither choose nor alter its owner id. Losing the token loses the workspace.
"""
from __future__ import annotations

import time
import uuid

import jwt
from fastapi import Request

from content_machine.workflow.guests import VerifiedGuestSession
from content_machine.workflow.schemas import Principal

_ALGORITHM = 'HS256'
_ISSUER = 'content-machine-open'
_AUDIENCE = 'content-machine-workspace'
_MAX_TOKEN_LENGTH = 4096
SESSION_LIFETIME_S = 365 * 24 * 60 * 60


class OpenSessionAuthenticator:
    def __init__(self, secret: str):
        self._secret = secret

    def __call__(self, request: Request) -> Principal | None:
        parts = request.headers.get('Authorization', '').split()
        if len(parts) != 2 or parts[0].lower() != 'bearer':
            return None
        session = self.verify_session(parts[1])
        return session.principal if session else None

    def issue_session(self, token: str | None = None) -> dict | None:
        """Start a new workspace, or renew the one a valid ``token`` names.

        An invalid token returns None rather than a different workspace, so
        the visitor is told instead of silently losing sight of their work.
        """
        if token is None:
            subject = str(uuid.uuid4())
        else:
            current = self.verify_session(token)
            if current is None:
                return None
            subject = current.principal.owner_id
        now = int(time.time())
        expires = now + SESSION_LIFETIME_S
        claims = {'iss': _ISSUER, 'aud': _AUDIENCE, 'sub': subject, 'iat': now, 'exp': expires}
        return {'access_token': jwt.encode(claims, self._secret, algorithm=_ALGORITHM),
                'expires_at': expires}

    def verify_session(self, token: str) -> VerifiedGuestSession | None:
        if not isinstance(token, str) or not token or len(token) > _MAX_TOKEN_LENGTH:
            return None
        try:
            claims = jwt.decode(token, self._secret, algorithms=[_ALGORITHM], audience=_AUDIENCE,
                                issuer=_ISSUER, options={'require': ['iss', 'aud', 'sub', 'iat', 'exp'],
                                                         'strict_aud': True})
            subject = claims['sub']
            if str(uuid.UUID(subject)) != subject:
                return None
            return VerifiedGuestSession(Principal(owner_id=subject, mode='hosted_verified'), is_anonymous=True)
        except (jwt.PyJWTError, ValueError, TypeError, AttributeError):
            return None


__all__ = ['OpenSessionAuthenticator', 'SESSION_LIFETIME_S']
