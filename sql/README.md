# Database setup and upgrades

[简体中文](README_ZH.md)

The Compose service initializes a new PostgreSQL 16 database with [pgvector](https://github.com/pgvector/pgvector) and `init.sql`. The default connection URL is `postgresql://find_my_goods:find_my_goods@127.0.0.1:8941/find_my_goods`, using the public local-development settings in `docker-compose.yml`.

To use a separate PostgreSQL 16 server, make pgvector available and set `DATABASE_URL` to a PostgreSQL connection URL. Apply the schema once with a role that can create the extension and tables. For an upgrade, stop the old application and run the same file as the existing table owner with pgvector installed. Install `psql`, set `DATABASE_URL` in your shell and run the command from the project root. It does not read `.env`.

```sh
psql -X -v ON_ERROR_STOP=1 "$DATABASE_URL" -f sql/init.sql
```

The script can be reapplied. A fresh database uses one table. An upgraded 2024 database keeps its existing rows and gains a catch-all partition for other dates. The query uses exact vector distance, so the script removes the old approximate index. Old capture times that were replaced on insertion cannot be recovered from the database. Old rows left pending may be uploaded again using the original photos and capture times.

Keep the app's working directory and photo files together. PostgreSQL stores the photo paths, metadata and vectors. Back up the photo directory alongside the database.
