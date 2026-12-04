# Run IndexMaxxer without Docker

Use this path if you already have a local PostgreSQL installation or cannot run Docker. The report used PostgreSQL 17.12 in Docker. Use PostgreSQL 17 for this path as well; timings and plans may differ with your local server's configuration.

## 1. Install the host tools and project dependencies

Install PostgreSQL 17 and its `psql` client from the [PostgreSQL download page](https://www.postgresql.org/download/), which links to packages or installers for macOS, Linux, and Windows. Start the PostgreSQL service using your installation's instructions. Confirm that `psql --version` works. If it does not, add the PostgreSQL installation's `bin` directory to your PATH or use the full path to `psql`.

Install Python and Node.js using the links in the [README](../README.md#requirements). From the project root, run the dependency installer for your shell. These commands also create `.env` if it does not already exist.

- macOS and Linux: `bash ./install_dependencies.sh`
- Windows PowerShell: `.\install_dependencies.ps1`

## 2. Create a dedicated database and seed it

Open `psql` as your local PostgreSQL administrator on the `postgres` database. For example, if your installation uses the `postgres` administrator and the default port:

```text
psql -X -h 127.0.0.1 -p 5432 -U postgres -d postgres
```

Use your installation's administrator login method if it differs. At the `psql` prompt, run the following once, and enter a local password when prompted:

```sql
CREATE ROLE indexmaxxer LOGIN;
\password indexmaxxer
CREATE DATABASE indexmaxxer OWNER indexmaxxer;
\q
```

If the dedicated role and database already exist, reuse them. In the project's `.env`, set the connection URL, replacing `YOUR_PASSWORD` with the password you chose. Use the port of your native server; the Docker example uses `5433`, while these commands assume `5432`. URL-encode reserved characters in the password.

```dotenv
DATABASE_URL=postgresql://indexmaxxer:YOUR_PASSWORD@127.0.0.1:5432/indexmaxxer
```

From the project root, connect as the project role and seed the **new** database. This command works in both PowerShell and macOS/Linux terminals and prompts for the database password:

```text
psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 5432 -U indexmaxxer -d indexmaxxer -f experiments/seed_data.sql
```

The seed should report 10,000 customers and 100,000 orders. Skip it if you have already seeded this database.

## 3. Enable HypoPG for the HypoPG and retail experiments

Install HypoPG for your **local** PostgreSQL 17 server using the [HypoPG installation guide](https://hypopg.readthedocs.io/en/rel1_stable/installation.html). For example, with the PostgreSQL APT repository configured on Debian/Ubuntu, the version-matched package is `postgresql-17-hypopg`. Package availability depends on the platform and PostgreSQL distribution. If your installation has no compatible HypoPG build, use the README's Docker setup to rerun those two experiments.

After installing the extension files, connect to the `indexmaxxer` database as the PostgreSQL administrator and run:

```sql
CREATE EXTENSION IF NOT EXISTS hypopg;
SELECT extversion FROM pg_extension WHERE extname = 'hypopg';
```

Keep the application connection pointed at the dedicated project role in `.env`. You can start the API and dashboard and run the other benchmarks without installing HypoPG.

## 4. Start the app and run the experiments

Keep your local PostgreSQL service running. Follow the [macOS/Linux launch commands](../README.md#macos-and-linux-setup) (the two terminal blocks after the seed step) or the [Windows launch commands](../README.md#start-or-restart-the-application-on-windows), skipping `docker start`. Then follow [Reproduce the experiments](../README.md#reproduce-the-experiments). Skip the Docker-only HypoPG installation block; use step 3 of this guide instead.
