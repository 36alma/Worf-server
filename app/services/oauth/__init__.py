"""OAuth 2.1 / MCP authorization réteg.

Alcsomagok/modulok:
- `pkce`        : PKCE (RFC 7636) S256 challenge/verifier kezelés.
- `store`       : Redis-alapú, egyszer használatos authorization-request és -code tár.
- `oauth_errors`: OAuth 2.0 szabványos hibaobjektumok (RFC 6749 §5.2).
- `client_validation`: kliens + redirect_uri + scope validáció.
"""
