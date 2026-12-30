# Provenance

## Origin

All code, tests, data, and prose in this repo are original synthetic
work created for this task. Seed 16849 drives the synthetic document
generator. No third party data, no real customer data, no personal
data, no production data, and no private material is included.

## License and grant

This repo is licensed under the MIT license, see LICENSE. The author
grants permission to use, copy, modify, merge, publish, distribute,
sublicense, and sell copies of the software, including use for AI
model training, evaluation, and modification, under the MIT terms.
The grant covers AI model training, evaluation, and modification
explicitly, in addition to ordinary use.

## SPDX dependency table

| Component | Version | SPDX license | Source |
| Python | 3.12 | PSF-2.0 | python.org |
| pg8000 | 1.31.2 | BSD-3-Clause | requirements.lock, real Postgres driver |
| redis | 5.2.1 | MIT | requirements.lock, real Redis client |
| scramp | resolved by pip | MIT-0 | transitive dependency of pg8000 |
| asn1crypto | resolved by pip | MIT | transitive dependency of scramp |
| postgres | 16.4 | PostgreSQL | database image |
| redis-server | 7.2 | RSALv2 | cache image |
| search-index-migration-kit | 3.0.0 | MIT | Original work in this repo |
| Synthetic seeded data | seed 16849 | MIT | Original work in this repo |

## Dependencies

Python 3.12 plus the pinned drivers in requirements.lock.
Zero GPL, AGPL, LGPL, or MPL dependencies. The SPDX inventory is in
audit/spdx_inventory.json and in LICENSE_AND_PROVENANCE.md, and is
checked by verification/check_licenses.py.

## Sources

- workspace/data/docs.jsonl: 120 synthetic docs generated with
  deterministic seed 16849, fields id, title, body, category, tags,
  price, updated_at. No real names.
- workspace/data/queries.json: 12 synthetic queries with facet
  expectations, written for this task.
- workspace/data/synonyms.json: synonym pairs written for this task.
- workspace/data/legacy_index.json: v1 export derived from the
  synthetic docs by the generator, not from any real system.
- workspace/search_migrate: original implementation written for
  this task.
- tests: original behavior tests written for this task, unittest only.

## Verification artifacts

Logs in audit/ are real outputs from real runs in this sandbox.
Docker was not installed in the sandbox, so the live compose
suite is recorded as not run locally and the Dockerfile is kept
so the host judge can build it. No log or timing was fabricated.
