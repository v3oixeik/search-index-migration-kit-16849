# License and provenance

This package is MIT licensed. The search migration source and
fixtures are original code written for this task.

Direct dependencies, pinned in requirements.lock:

- pg8000==1.31.2, BSD-3-Clause, real Postgres driver used
  by workspace/search_migrate/db_store.py through pg8000.dbapi.
- redis==5.2.1, MIT, real Redis client used by
  workspace/search_migrate/cache_store.py through redis.Redis.

Transitive dependencies, resolved by pip at image build
time, all permissive:

- scramp, MIT-0, required by pg8000 for SCRAM auth.
- asn1crypto, MIT, required by scramp.

Container images:

- python:3.12-slim, PSF-2.0, runtime image.
- postgres:16.4-alpine, PostgreSQL license, database image.
- redis:7.2-alpine, RSALv2, cache image.

Zero GPL, zero AGPL, zero LGPL dependencies in the direct
or transitive set. No other third party code is bundled.
The image packs requirements.lock, the starting business
source, db/init, fixtures, and instruction.md only.
