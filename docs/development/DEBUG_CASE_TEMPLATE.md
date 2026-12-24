# Debugging / verification case template

Copy only sanitized, non-sensitive fields into a public issue or PR. Store private evidence in an authorized private location. This template is not a record of an actual incident.

- Case / scope / owner-approved non-goals:
- Base and candidate commit; environment; affected module:
- Symptom, expected/actual result (units, dates, status), run/attempt:
- Minimal reproduction and outcome; known-good comparison:
- Bisect range, skipped commits (`exit 125`), and verified culprit SHA (if used):
- Boundary trace (source -> calculation -> storage/readback -> UI):
- Hypothesis, discriminating test, result, root-cause confidence:
- Minimal correction and negative regression witness:
- Required verification gates, evidence reference, target SHA and actual outcome:
- Independent review findings; unresolved risks and exceptions:
- Deployment, rollback and authorization requirements:

Do not expose raw portfolio data, secrets or private logs. A failed check is evidence, not permission to change production. Preserve immutable research/receipt history.
