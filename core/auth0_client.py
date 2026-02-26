"""Auth0 client for JWT validation and token management."""

import json
from typing import Dict, Optional

import httpx
from jose import JWTError, jwt
from loguru import logger

from core.config import settings


class Auth0Client:
    """Client for Auth0 JWT validation and JWKS management."""

    def __init__(self):
        """Initialize Auth0 client."""
        self.domain = settings.auth0_domain
        self.client_id = settings.auth0_client_id
        self.client_secret = settings.auth0_client_secret
        self.audience = settings.auth0_audience
        self.enabled = settings.auth0_enabled
        self._jwks_cache: Optional[Dict] = None
        self._jwks_url = f"https://{self.domain}/.well-known/jwks.json" if self.domain else None
        self.issuer = f"https://{self.domain}/" if self.domain else None

    async def get_jwks(self) -> Dict:
        """Fetch JWKS from Auth0."""
        if not self.enabled or not self._jwks_url:
            return {}

        if self._jwks_cache:
            return self._jwks_cache

        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(self._jwks_url, timeout=10.0)
                response.raise_for_status()
                self._jwks_cache = response.json()
                logger.info("✅ Auth0 JWKS cached successfully")
                return self._jwks_cache
        except Exception as e:
            logger.error(f"Failed to fetch Auth0 JWKS: {e}")
            raise

    def _get_signing_key(self, jwks: Dict, key_id: str) -> Optional[Dict]:
        """Extract signing key from JWKS by key ID."""
        keys = jwks.get("keys", [])
        for key in keys:
            if key.get("kid") == key_id:
                return key
        return None

    async def verify_token(self, token: str) -> Dict:
        """
        Verify Auth0 JWT token.

        Args:
            token: JWT token string

        Returns:
            Decoded token payload

        Raises:
            JWTError: If token is invalid
        """
        if not self.enabled:
            # If Auth0 is disabled, allow token to pass through
            logger.warning("Auth0 verification disabled - token bypass enabled")
            return {}

        try:
            # Decode header without verification to get key ID
            unverified_header = jwt.get_unverified_header(token)
            key_id = unverified_header.get("kid")

            if not key_id:
                raise JWTError("No key ID in token header")

            # Get JWKS and find the corresponding signing key
            jwks = await self.get_jwks()
            signing_key = self._get_signing_key(jwks, key_id)

            if not signing_key:
                raise JWTError(f"Signing key {key_id} not found in JWKS")

            # Convert RSA public key to PEM format
            rsa_key = {
                "kty": signing_key.get("kty"),
                "kid": signing_key.get("kid"),
                "use": signing_key.get("use"),
                "n": signing_key.get("n"),
                "e": signing_key.get("e"),
            }

            # Verify and decode token
            payload = jwt.decode(
                token,
                json.dumps(rsa_key),
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"verify_signature": True},
            )

            logger.debug(f"Auth0 token verified for user: {payload.get('sub')}")
            return payload

        except JWTError as e:
            logger.error(f"Auth0 token validation failed: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error during Auth0 token validation: {e}")
            raise JWTError(f"Token validation failed: {e}")

    def extract_user_info(self, payload: Dict) -> Dict:
        """
        Extract user information from Auth0 token payload.

        Args:
            payload: Decoded JWT payload

        Returns:
            User information dictionary
        """
        return {
            "sub": payload.get("sub"),
            "email": payload.get("email"),
            "email_verified": payload.get("email_verified", False),
            "name": payload.get("name"),
            "picture": payload.get("picture"),
            "updated_at": payload.get("updated_at"),
            "nickname": payload.get("nickname"),
            "roles": payload.get(f"{self.audience}/roles", []) or payload.get("roles", []),
            "permissions": payload.get(f"{self.audience}/permissions", [])
            or payload.get("permissions", []),
        }


# Singleton instance
auth0_client = Auth0Client()
