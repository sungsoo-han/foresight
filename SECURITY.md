# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in ForeSight (for example in the FastAPI engine, authentication checks, Tauri shell IPC commands, URL validation, or scraper parsing), please do **not** open a public GitHub issue.

Instead, report it privately using GitHub's **Security -> Advisories -> Report a vulnerability** feature on this repository.

Please include:
- A clear description of the vulnerability and its potential impact.
- Steps to reproduce or a minimal proof of concept.
- Any suggested fix, if you have one.

We will acknowledge your report promptly and coordinate a fix before public disclosure.

## Scope Notes

- ForeSight runs locally by default and binds to `127.0.0.1` unless explicitly configured otherwise.
- API keys and optional admin password hashes are stored outside the repository in `~/.foresight/keys.env` (`0600`) or environment variables, and should never be committed.
