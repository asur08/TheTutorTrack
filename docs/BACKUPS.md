# Backups and recovery — The Tutor Track

Plain-English guide to what is backed up, how often, and how to restore it.
The site runs on one AWS Lightsail server (see `deploy/`). Update this guide
before changing the hosting.

## What is saved, and when

| What | How | When | Kept |
|---|---|---|---|
| Database | `deploy/db-backup.sh nightly` (pg_dump for Postgres, a safe copy for SQLite) | Every night at 02:30 IST, by the `tutortrack-backup.timer` systemd timer | Newest 7 nights |
| Uploaded files (`instance/uploads`: Study Lab files, logos) | Same script, as one `.tar.gz` | Every night | Newest 7 nights |
| Database, just before a deploy that changes it | `deploy/db-backup.sh pre-deploy`, called by `deploy/deploy.sh` | Only when a deploy has database updates to run | Newest 5 |

Files are saved on the server in `/home/ubuntu/tutortrack-backups/`
(`nightly/` and `pre-deploy/`). Each Postgres copy is checked right after it is
made (`pg_restore --list`), and each SQLite copy is opened and checked for
tables, so a broken or empty file is noticed the same night.

`deploy/deploy.sh` switches the nightly timer on by itself. To check it:

```bash
systemctl list-timers tutortrack-backup.timer
tail -n 20 /var/www/html/backup.log
```

The server needs `pg_dump` for Postgres backups:
`sudo apt-get install -y postgresql-client`. Its version must be the same as,
or newer than, the database's Postgres version.

## Keeping a copy off the server (strongly advised)

Copies on the same server are lost if the server is lost. To also copy every
file to cloud storage, add this line to `/var/www/html/.env`:

```
BACKUP_S3_URI=s3://your-bucket-name/tutortrack
```

and install the AWS command line tool with an access key that may write to
that bucket. A Lightsail bucket or an S3 bucket both work. Storage there may
cost a small monthly fee.

## Being told when a backup fails

Add an n8n webhook address to `/var/www/html/.env`:

```
BACKUP_ALERT_URL=https://your-n8n-host/webhook/backup-failed
```

A failed backup posts `{"event": "backup_failed", ...}` there, with no password
or data in it.

## Restoring

Stop the app first so nothing writes while you restore:

```bash
sudo systemctl stop tutortrack
```

Postgres (replace the file name):

```bash
pg_restore --clean --if-exists --no-owner --dbname="$DATABASE_URL" \
  /home/ubuntu/tutortrack-backups/nightly/db-20270101T210000Z.dump
```

(`DATABASE_URL` must start with `postgresql://`, not `postgresql+psycopg2://`.)

SQLite:

```bash
gunzip -c /home/ubuntu/tutortrack-backups/nightly/db-20270101T210000Z.sqlite3.gz \
  > /var/www/html/instance/tutortrack.db
```

Uploaded files:

```bash
tar -xzf /home/ubuntu/tutortrack-backups/nightly/uploads-20270101T210000Z.tar.gz \
  -C /var/www/html/instance
```

Then start the app again: `sudo systemctl start tutortrack`.

## If a deploy's database update fails

`deploy/deploy.sh` now stops and puts the previous code back. Postgres runs
each update inside a transaction, so a failed one leaves the database as it
was. If an update went through but the new version still had to be rolled
back, restore the `pre-deploy` copy made just before it (see Restoring).

The deploy log also says which database the updates ran against
("Migrations will run against: ..."). If it says a local file while the live
site uses Postgres, the server's `.env` needs checking.

## Restore drill (every three months)

1. Copy the newest nightly database file to your own computer.
2. Restore it into a throwaway local Postgres (`createdb tt_drill`, then the
   `pg_restore` line above with `--dbname=tt_drill`).
3. Open a few tables and check the newest rows look right.
