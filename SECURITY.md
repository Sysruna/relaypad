# Security Policy — `relaypad`

Open a **private security advisory** on GitHub. Do not disclose vulnerabilities in public issues.

- `relaypad` never stores plaintext secrets, API keys, or OTP values; store credentials in [`Sysruna/safedok`](https://github.com/Sysruna/safedok).
- Optimistic locking (`409 Conflict`) prevents silent overwrite races across concurrent agents.
- All errors return sanitized `RFC 9457` Problem Details JSON.
