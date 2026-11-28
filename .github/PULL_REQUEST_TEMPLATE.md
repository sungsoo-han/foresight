## Summary
<!-- Briefly describe what this PR changes and why. -->

## Type of Change
- [ ] Bug fix
- [ ] New feature or election cycle / race support
- [ ] Data source or scraper improvement
- [ ] UI / responsiveness improvement
- [ ] Documentation

## Testing
- [ ] `cd engine && pytest -q` passes
- [ ] `cd ui && npm run typecheck && npm run build` passes
- [ ] Added or updated unit tests where applicable

## Checklist
- [ ] No hardcoded election years (uses `current_cycle()` / `forecast.cycle_year`)
- [ ] No secrets, API keys, or local database files included
- [ ] Primary-source links included (if modifying candidate stances, profiles, or rubric rules)
- [ ] Screenshots attached (if modifying the UI)
