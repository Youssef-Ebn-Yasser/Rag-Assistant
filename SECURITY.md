# Security Policy

## Reporting a Vulnerability
If you discover a security issue, please report it privately to the repository maintainers rather than opening a public issue. Include reproduction steps, affected endpoints/files, and potential impact.

## Security Model & Current Limitations
- **Authentication**: Static API keys configured via `API_KEYS` (`key:tenant_id`), validated with constant-time comparison (`hmac.compare_digest`).
- **Tenant Isolation**: Projects, uploaded assets, chunks, vector collections, and conversation sessions are scoped by `tenant_id` derived from the verified API key.
- **Rate Limiting**: In-memory sliding-window middleware (`InMemoryRateLimitMiddleware`) intended for single-instance deployments. Multi-replica deployments should place an API gateway or shared Redis limiter in front of the service.
- **Secret Hygiene**: Never commit `.env` files or embed provider keys in source code or Docker images.
