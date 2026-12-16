# Security policy

## Reporting a vulnerability

Please don't open a public issue for security problems. Report them privately through
[GitHub's private vulnerability reporting](https://github.com/fuzzybear-dev/interview-copilot/security/advisories/new).
You'll get a reply as soon as possible.

## Running it safely

- The backend has no login. Keep it on `localhost` (the default) and don't expose port 8000 to a network or tunnel.
- `ALLOWED_ORIGINS` in `backend/.env` limits which web pages can use the backend; keep it to the frontend's own address.
- Never commit `backend/.env` or `backend/data/profile.json` (your resume data). Both are in `.gitignore`.
