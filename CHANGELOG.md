# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-27

### Added
- Initial public release
- Multi-agent pre-accounting system for accounting firms
- Document upload (PDF text, CSV, TXT)
- Field extraction and balanced journal entry proposals
- Duplicate and VAT risk detection
- Mandatory human validation before export
- CSV export with SHA-256 fingerprint
- FastAPI REST API
- LangGraph supervisor with 4 specialists
- PostgreSQL 16 persistence (read-only role for tools)
- MemorySaver (dev) / AsyncPostgresSaver + AES-256-GCM (prod)
- 35 golden evaluation cases with LLM-as-judge
- Hardened Docker image (non-root, read-only root)
- 159 passing tests
- GitHub Actions CI (pytest)
- LICENSE, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY

### Changed
- N/A

### Deprecated
- N/A

### Removed
- N/A

### Fixed
- N/A

### Security
- PII redacted before LLM calls and logs
- Write operations require human approval (re-verified in code)
- User identity injected by code, never from LLM
- Secrets kept in `.env` (gitignored and docker-ignored)