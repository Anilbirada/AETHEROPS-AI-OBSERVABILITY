# Security Policy

## Reporting a Vulnerability
If you discover a security vulnerability in **AetherOps**, please report it responsibly by contacting the repository maintainers privately rather than opening a public issue.

## Security Controls Implemented
- **Password Hashing:** `bcrypt` salted hashes.
- **Authentication:** Short-lived JWT access tokens + rotating refresh tokens with reuse detection + optional TOTP MFA.
- **Tenant Isolation:** Every workspace-scoped query enforces `workspace_id` resolved from verified JWT membership or SHA-256 hashed API keys (`aeth_...`).
- **PII & Secret Redaction:** Automatic regex redaction of emails, phone numbers, SSNs, card numbers, Bearer tokens, and API keys before persistence.
- **SSRF Protection:** Outbound webhook/Slack/PagerDuty URLs are validated against loopback, private, and cloud metadata IP ranges.
- **Rate Limiting & Backpressure:** Sliding-window per-key/IP rate limiting (`429`) and Redis queue depth limits (`503`).
