# IndexMaxxer

Database workload analysis and experimental index advice for PostgreSQL.

IndexMaxxer uses a supplied SQL workload and then analyzes it to propose single-column or two-column indexes that can be used to improve the performance of both reads and writes. It then measures these performances, ranks them in order of best to worst and then explains the results. It also serves these results to a React dashboard that displays the recommendations, the comparisons between queries, their performances and costs.

The current advisor ranks **individual indexes**. We also performaed experiments to compare the selected index with a naive index set and examine dataset size, predicate selectivity, write overhead, query frequency, data skew, TPC-H-derived queries, joins, hypothetical indexes (HypoPG) and a real retail dataset.

## Highlights

- **You need one command to do the setup and run the React App:** `bash ./indexmaxxer.sh` (macOS/Linux) or `.\indexmaxxer.ps1` (Windows) installs what is missing, sets up PostgreSQL and opens the dashboard. This command runs scripts and commands required to install Docker (if not installed), setup the container, install the dependencies, seed the data, fetch the retail datasets and finally run the frontend React app.
- **You need one command to reproduce the experiments:** `run_experiments` runs every experiment and export in order to the `./results` directory.
- **Measured, not estimated:** every candidate index is physically created and timed against a baseline in paired trials, then removed.
- **Recorded results included:** all reports, figures and tables used in the presentation are committed under `results/`, so they can be viewed without rerunning anything.
- **Synthetic data is reproducible:** generated from fixed random seeds by the supplied SQL and Python code. \
\
`** Please note that the final run times and the results may vary slightly from the final report submitted. Some rankings are decided by very small time differences and run times vary based on the machine itself causing the rankings to be different **`

## Authors

Group 6

- Abhijit Variyar
- Atharva Karle
- Michael Heinz
- Priyanshu Patra

## Contents

1. [Repository layout](#repository-layout)
2. [Implemented components](#implemented-components)
3. [Datasets](#datasets)
4. [Experiments and recorded results](#experiments-and-recorded-results)
5. [Installation](#installation)
6. [Using the dashboard](#using-the-dashboard)
7. [Reproducing the experiments](#reproducing-the-experiments)
8. [Measurement method](#measurement-method)
9. [Scope and limitations](#scope-and-limitations)
10. [Further documentation](#further-documentation)

## Repository layout

| Path | Contents |
| --- | --- |
| `backend/` | Source code: query, plan and metadata analyzers, index advisor, evaluation system, and the FastAPI server for the dashboard. |
| `frontend/` | Source code: React dashboard (Vite). Dependencies are pinned in `frontend/package-lock.json`. |
| `experiments/` | One script per experiment, the exporters for figures and tables, and `seed_data.sql`, which generates the base synthetic dataset. |
| `data/workload.json` | The input SQL workload (eight queries with frequency weights). |
| `data/generated/` | Downloaded external data (the UCI retail dataset). Created on demand; not committed. |
| `results/` | Recorded experiment reports (JSON) and exported figures and tables (PNG, SVG, CSV). |
| `docs/` | Demo guide, additional-experiment methods, system design diagram, proposal and presentation. |
| `*.sh` / `*.ps1` | Setup and run scripts for macOS/Linux and Windows. See [Setup scripts](#setup-scripts). |
| `requirements.txt` | Pinned Python dependencies. |
| `.env.example` | Database connection settings for local development; copied to `.env` during setup. |

## Implemented components

| Component | Project implementation | PostgreSQL provides |
| --- | --- | --- |
| Query analyzer | Workload validation, SQL feature extraction, query-pattern grouping and frequency handling | SQL execution |
| Plan analyzer | Traversal of EXPLAIN JSON, summaries and diagnostic observations | Execution plans, estimates, actual rows and buffer counters |
| Metadata analyzer | Catalog/statistics collection and interpretation for candidate analysis | Catalogs, table statistics and existing index definitions |
| Index advisor | Candidate generation, duplicate checks, read-performance ranking and explanations | B-tree implementation and optimizer choices |
| Evaluation system | Repeated measurements, paired comparisons, index cleanup, experiment reports and exports | Query execution and transactional DDL |

FastAPI and React connect these components to a results viewer. This project does not implement PostgreSQL's storage engine, B-tree algorithms, or query optimizer.

## Datasets

| Dataset | Type | Size | How it is obtained | Used by |
| --- | --- | --- | --- | --- |
| Workload `data/workload.json` | Input queries | 8 SELECT queries; synthetic frequency weights totaling 100 | Committed in the repository | All core experiments, frequency, skew, HypoPG, and the dashboard's **Run analysis** |
| Base orders/customers (`benchmark` schema) | Synthetic | 10,000 customers, 100,000 orders | Generated by `experiments/seed_data.sql` with a fixed seed (`setseed(0.42)`) during database setup | Individual index comparison, write overhead, strategy comparison, HypoPG, **Run analysis** |
| Scaled orders/customers | Synthetic | 100K, 500K and 1M orders; 10,000 customers | Generated by `compare_scales.py` with the same rules and seed as `seed_data.sql`, in isolated schemas | Dataset-size experiment |
| Selectivity datasets | Synthetic | 100,000 orders | Generated by `compare_selectivity.py` with the same rules and seed | Selectivity experiment (four target match fractions) |
| Uniform vs. skewed customers | Synthetic | 100,000 orders, 10,000 customers each | Generated by `compare_skew.py`. Uniform: every customer equally likely. Skewed: 80% of orders go to customers 1–100 | Data-skew experiment |
| Join dataset | Synthetic | Same rules as the base data, including customers without orders | Generated by `compare_joins.py` in an isolated schema | INNER vs. LEFT JOIN experiment |
| TPC-H-derived (scale factor 0.1) | Synthetic benchmark | customer, orders and lineitem tables; queries Q1, Q3, Q6 | Generated by DuckDB's `tpch` extension in `compare_tpch.py` (needs internet access the first time to download the extension) | Selected TPC-H experiment |
| UCI Online Retail | Real, public | 541,909 transactions | Downloaded by `download_retail.sh` / `.ps1` from https://archive.ics.uci.edu/dataset/352/online+retail; imported by `compare_retail.py` | Retail experiment |

Experiments that generate their own data create uniquely named schemas and remove them afterwards; the base `benchmark` schema is left unchanged. The raw retail dataset is not included in the repository or the submission archive; the download script fetches it.

## Experiments and recorded results

These measurements are from the committed experiments, not performance guarantees. Recorded measurements may differ when reproduced on another machine.

### Experiment list

Each experiment is a script in `experiments/`, run as `python -m experiments.<name>`. Each run writes a timestamped JSON report to `results/`.

| Group | Experiment | Question | Dataset | Script | Report in `results/` |
| --- | --- | --- | --- | --- | --- |
| Core | Baseline (optional) | Workload timing with no added index | Base | `workload_baseline` | `workload_baseline_*.json` |
| Core | Individual index comparison | Which single candidate index helps the workload most? | Base | `compare_indexes`, then `recommend_indexes` | `index_comparison_*.json`, `recommendations_*.json` |
| Core | Write overhead | What does the selected index cost on INSERT/UPDATE? | Base | `write_overhead` | `write_comparison_*.json` |
| Core | Strategy comparison | Selected index vs. indexing every filtered column | Base | `compare_strategies` | `strategy_comparison_*.json` |
| Core | Dataset size | Does the benefit hold at 100K, 500K and 1M orders? | Scaled | `compare_scales` | `scale_comparison_*.json` |
| Core | Selectivity | When does PostgreSQL stop using the index? | Selectivity | `compare_selectivity` | `selectivity_comparison_*.json` |
| Additional | Measurement controls | How much timing variation occurs with no change or an unrelated index? | Base | `compare_controls` (after `compare_indexes`) | `control_comparison_*.json` |
| Additional | Frequency weighting | Do frequency weights change the selected index? | Recorded index comparison (offline) | `compare_frequency` | `frequency_comparison_*.json` |
| Additional | Data skew | How does a skewed distribution change the benefit? | Uniform vs. skewed | `compare_skew` | `skew_comparison_*.json` |
| Additional | Selected TPC-H | Do hand-designed layouts help TPC-H Q1, Q3, Q6? | TPC-H SF 0.1 | `compare_tpch --scale 0.1` | `tpch_comparison_*.json` |
| Final | Joins | Does an index help INNER and LEFT OUTER JOINs? | Join dataset | `compare_joins` | `join_comparison_*.json` |
| Final | Hypothetical indexes | Do HypoPG cost estimates predict measured gains? | Base | `compare_hypopg` | `hypopg_comparison_*.json` |
| Final | Retail dataset | Does the advisor work on real data? | UCI Online Retail | `compare_retail` | `retail_hypopg_comparison_*.json` |

Figures and tables are produced by `export_results` (core), `export_remaining` (additional) and `export_final_results` (final). See [Exporting figures and tables](#exporting-figures-and-tables).

### Core results

| Experiment | Recorded observation |
| --- | --- |
| Individual index comparison | `orders(customer_id)` reduced the frequency-weighted read score from 9.098 ms to 6.221 ms: 31.6%, with 0.90 MiB added storage. |
| Write batches | INSERT, customer-ID UPDATE, and amount UPDATE took 13.6%, 26.3%, and 15.5% longer respectively with the selected index. Each batch affected 1,000 rows. |
| Strategy comparison | The selected index measured 7.249 ms with 0.90 MiB added storage; the naive three-index set measured 6.294 ms with 2.26 MiB. These are medians across three paired trials. |
| Dataset sizes | Median paired read gains were 31.8%, 27.4%, and 22.7% at 100K, 500K, and 1M orders, with 10K customers held fixed. |
| Selectivity | Diagnostic plans used the candidate at 0.090%, 0.974%, and 9.817% actual matching rows. At 49.845%, they used sequential scans in all three trials. |

The 49.845% selectivity case recorded a 30.6% median paired timing decrease even though the candidate was unused in every diagnostic plan. Both configurations recorded 787 shared-buffer hits and zero shared blocks read. Timing also varied across trials. The cause is not established; this decrease is **not presented as demonstrated index benefit**.

![Read performance and added index storage](results/exports_20261117T235416165129Z/03_strategy_comparison.png)

Figures and tables: `results/exports_20261117T235416165129Z/`.

### Additional and final results

| Experiment | Recorded finding |
| --- | --- |
| Frequency weighting | Both weighting methods selected the same index. |
| Data skew | Read improvement decreased from 31.4% to 16.5% under the skewed distribution. |
| Selected TPC-H | The manually selected query-targeted layout reduced weighted read time by 12.3%. |
| Join comparison | The added index was not used in any of the tested join scenarios. |
| HypoPG | The leading composite candidate achieved 63.7% estimated cost reduction and 29.2% measured read time reduction. |
| Retail dataset | The invoice number index reduced measured read time by 25.5%. |

Optimizer cost estimates are not execution times.

Recorded reports and figures:

- Frequency, skew and TPC-H graphs and tables: `results/additional_exports_20261118T052319192824Z/`
- [Join comparison](results/join_comparison_20261125T192449300779Z.json)
- [HypoPG comparison](results/hypopg_comparison_20261126T165134378494Z.json)
- [Retail comparison](results/retail_hypopg_comparison_20261126T165223339632Z.json)
- Join and HypoPG/retail figures and tables: `results/final_exports/`

## Installation

### Requirements

After downloading and extracting the ZIP file, open the folder containing this README and `requirements.txt`. No Git clone is needed. Run project commands from that folder. If using Git instead, clone the repository and enter the cloned folder.

Install these before you start:

- **Python 3.12**: https://www.python.org/downloads/
- **Node.js 22.12 or newer** (22.14 was used), with npm: https://nodejs.org/
- **Docker** with Linux containers. The setup script below installs Docker for you if it is missing.
- **Internet access** for the first setup (Docker, PostgreSQL and package downloads) and for the TPC-H and retail experiments.

The recorded Windows setup used Python 3.12.10, Node.js 22.14.0, npm 10.9.2, Docker Desktop with Linux containers, and PostgreSQL 17.12. Python packages are pinned in `requirements.txt`; frontend dependencies are recorded in `frontend/package-lock.json`.

### Quick start

Run one command from the project folder.

macOS and Linux (Terminal):

```sh
bash ./indexmaxxer.sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File .\indexmaxxer.ps1
```

What this does: sets up everything the project needs and starts the dashboard. The individual steps are listed below.

When it prints `Dashboard: http://127.0.0.1:5173`, open that address. Press Ctrl+C to stop. This shuts down the dashboard and API, and also the database container and Docker if the command started them; anything that was already running beforehand is left running. Your data is kept. To start again later, run the same command.

The script runs the other setup scripts in order and checks each step before continuing:

1. Python 3.12 and Node.js 22.12+ are installed.
2. Docker is installed and running (`install_docker`). It installs Docker if it is missing.
3. Python and frontend packages are installed (`install_dependencies`). This is skipped when they are already up to date.
4. Ports 8000 and 5173 are free.
5. PostgreSQL is created or started and seeded once, then the API and dashboard start (`start_app`, which uses `setup_database`).

If a step fails, the script stops with `STOPPED:` and what to do. Fix that and run it again; finished steps are skipped. Two cases need one extra action the first time Docker is installed:

- **Windows:** run the command from PowerShell opened with **Run as administrator**, restart Windows when asked, and run it again.
- **Linux:** sign out and back in when asked (so you can use Docker without `sudo`), and run it again.

To reproduce the experiments before opening the dashboard, add `--experiments` (core experiments) or `--all-experiments` (every experiment) on macOS/Linux, or `-Experiments` / `-AllExperiments` on Windows. These take a long time.

### Setup scripts

Each step can also be run on its own. Every script is safe to run again: it skips work that is already done.

| Task | macOS / Linux | Windows PowerShell |
| --- | --- | --- |
| Do everything below in order, with checks, and start the dashboard | `bash ./indexmaxxer.sh` | `.\indexmaxxer.ps1` |
| Install and start Docker if it is missing | `bash ./install_docker.sh` | `.\install_docker.ps1` |
| Install Python and frontend dependencies and create local configuration | `bash ./install_dependencies.sh` | `.\install_dependencies.ps1` |
| Create or start PostgreSQL and seed it once | `bash ./setup_database.sh` | `.\setup_database.ps1` |
| Same, and install the HypoPG extension | `bash ./setup_database.sh --hypopg` | `.\setup_database.ps1 -HypoPG` |
| Start the database, API and dashboard; on Ctrl+C, stop them (and Docker, if this run started it) | `bash ./start_app.sh` | `.\start_app.ps1` |
| Run the core experiments and exports | `bash ./run_experiments.sh` | `.\run_experiments.ps1` |
| Run every experiment (core, additional and final) | `bash ./run_experiments.sh --all` | `.\run_experiments.ps1 -All` |
| Download UCI Online Retail | `bash ./download_retail.sh` | `.\download_retail.ps1` |

If Windows blocks a script, run it as `powershell -ExecutionPolicy Bypass -File .\<script>.ps1`.

### Manual setup

The [setup scripts](#setup-scripts) perform these steps for you. Use this section to run them by hand.

#### Install Docker

First check whether Docker is already installed and running:

```sh
docker --version
docker info
```

What this does: `docker --version` shows whether Docker is installed; `docker info` shows whether its engine is running.

If both commands succeed, skip to the setup for your operating system.

**macOS.** Install Docker Desktop with [Homebrew](https://brew.sh), then start it:

```sh
brew install --cask docker
open -a Docker
```

What this does: downloads and installs the Docker Desktop app, then opens it so its engine starts. The first time, accept Docker's terms in its window.

Without Homebrew, download Docker Desktop for your chip (Apple silicon or Intel) from https://docs.docker.com/desktop/setup/install/mac-install/.

**Windows.** In PowerShell, enable WSL 2 (restart if prompted), then install Docker Desktop:

```powershell
wsl --install
winget install -e --id Docker.DockerDesktop
```

What this does: `wsl --install` turns on the Windows Subsystem for Linux, which Docker Desktop uses to run Linux containers. `winget` then downloads and installs Docker Desktop.

Without winget, download the installer from https://docs.docker.com/desktop/setup/install/windows-install/. Start Docker Desktop and keep the default Linux containers.

**Linux (Ubuntu or Debian).** Install Docker Engine with Docker's official script, then allow your user to run Docker without `sudo`:

```sh
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
```

What this does: downloads Docker's install script and runs it as administrator to install Docker Engine, then adds your user to the `docker` group so `docker` works without `sudo`.

Sign out and back in for the group change to apply. For other distributions, see https://docs.docker.com/engine/install/.

Wait until Docker has finished starting, then confirm it works:

```sh
docker run --rm hello-world
```

What this does: downloads a tiny test image and runs it once. A "Hello from Docker!" message means Docker works. `--rm` deletes the test container afterwards.

On macOS and Windows, start Docker Desktop before the steps below. On Linux, start Docker Engine or Docker Desktop and make sure your user can run `docker info`.

#### macOS and Linux

Use Terminal on macOS (the default zsh is fine) or a terminal on Linux. With Python 3.12, Node/npm, and Docker installed, run from the project folder:

```sh
bash ./install_dependencies.sh
source .venv/bin/activate
```

What this does: creates a Python virtual environment in `.venv`, installs the pinned Python packages into it, installs the frontend packages into `frontend/node_modules`, and copies `.env.example` to `.env`. `source` then activates the environment so `python` uses it in this terminal.

If Docker is ready and this is your first run, create the PostgreSQL container:

```sh
docker run -d --name indexmaxxer-db --shm-size=256m \
  -e POSTGRES_USER=indexmaxxer \
  -e POSTGRES_PASSWORD=indexmaxxer_dev \
  -e POSTGRES_DB=indexmaxxer \
  -p 127.0.0.1:5433:5432 \
  -v indexmaxxer_pgdata:/var/lib/postgresql/data postgres:17
```

What this does: downloads PostgreSQL 17 and starts it in a background container named `indexmaxxer-db`, with the project's database, user and password. It accepts connections only from this computer, on port 5433, and its data is kept in the `indexmaxxer_pgdata` volume so it survives restarts.

If the container already exists, run `docker start indexmaxxer-db` instead. Check database readiness and seed **only a new database**:

```sh
docker exec indexmaxxer-db pg_isready -U indexmaxxer -d indexmaxxer
# Wait for "accepting connections" before running the seed.
docker exec -i indexmaxxer-db psql -X -v ON_ERROR_STOP=1 -U indexmaxxer -d indexmaxxer < experiments/seed_data.sql
```

What this does: `pg_isready` reports whether PostgreSQL accepts connections yet. `psql` then runs `experiments/seed_data.sql` inside the container, which creates the `benchmark` schema with 10,000 customers and 100,000 orders.

Start the API from the project folder in one terminal:

```sh
source .venv/bin/activate
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

What this does: starts the FastAPI backend on port 8000, which serves saved results to the dashboard and runs analyses. `--reload` restarts it when you edit Python files. Leave this terminal open.

From the same folder in a second terminal, start the frontend:

```sh
npm --prefix frontend run dev
```

What this does: starts the Vite development server for the React dashboard on port 5173 and forwards its `/api` requests to the backend. Leave this terminal open too.

Open <http://127.0.0.1:5173>. To start again later, run `docker start indexmaxxer-db` and the two server commands above.

#### Windows

**1. Get the code and dependencies**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
npm --prefix .\frontend ci
```

What this does: creates a Python virtual environment in `.venv`, activates it for this window, installs the pinned Python packages, and installs the frontend packages into `frontend\node_modules`.

Create the local configuration if it does not already exist:

```powershell
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
```

What this does: copies `.env.example` to `.env`, which tells the backend how to connect to the database.

The example credentials are for local development. `.env` is excluded from Git.

**2. Create PostgreSQL once**

Start Docker Desktop and wait for its engine to become ready. For a new installation:

```powershell
docker run -d --name indexmaxxer-db --shm-size=256m -e POSTGRES_USER=indexmaxxer -e POSTGRES_PASSWORD=indexmaxxer_dev -e POSTGRES_DB=indexmaxxer -p 127.0.0.1:5433:5432 -v indexmaxxer_pgdata:/var/lib/postgresql/data postgres:17
```

What this does: downloads PostgreSQL 17 and starts it in a background container named `indexmaxxer-db`, with the project's database, user and password. It accepts connections only from this computer, on port 5433, and its data is kept in the `indexmaxxer_pgdata` volume so it survives restarts.

Check readiness:

```powershell
docker exec indexmaxxer-db pg_isready -U indexmaxxer -d indexmaxxer
```

What this does: reports whether PostgreSQL is accepting connections yet. Wait until it says it is. If the container already exists, use the start instructions in step 4 instead of creating another one.

**3. Seed a new database once**

```powershell
Get-Content -Raw experiments\seed_data.sql | docker exec -i indexmaxxer-db psql -X -v ON_ERROR_STOP=1 -U indexmaxxer -d indexmaxxer
```

What this does: sends `experiments\seed_data.sql` to PostgreSQL inside the container, which creates 10,000 customers and 100,000 orders in the `benchmark` schema. The seed script is intended for a new database: it is not an incremental loader and will fail if its tables already exist. PostgreSQL data is retained in the `indexmaxxer_pgdata` Docker volume.

**4. Start or restart the application**

Start Docker Desktop, then start the existing database container:

```powershell
docker start indexmaxxer-db
```

What this does: starts the existing database container. Your data is unchanged.

In the first PowerShell window, from the project root:

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

What this does: starts the FastAPI backend on port 8000, which serves saved results to the dashboard and runs analyses. `--reload` restarts it when you edit Python files. Leave this window open.

In a second PowerShell window, also from the project root:

```powershell
npm --prefix .\frontend run dev
```

What this does: starts the Vite development server for the React dashboard on port 5173 and forwards its `/api` requests to the backend. Leave this window open too.

Open <http://127.0.0.1:5173>.

#### HypoPG extension

HypoPG is a PostgreSQL extension required only for the [hypothetical index comparison](#hypothetical-index-comparison) and the [retail experiment](#uci-online-retail-experiment). `setup_database --hypopg` installs it for you. To install it by hand in the Debian-based PostgreSQL 17 Docker container, with the PostgreSQL package repository configured:

```powershell
docker exec -u 0 indexmaxxer-db apt-get update
docker exec -u 0 indexmaxxer-db apt-get install -y postgresql-17-hypopg
docker exec indexmaxxer-db psql -U indexmaxxer -d indexmaxxer -c "CREATE EXTENSION IF NOT EXISTS hypopg;"
docker exec indexmaxxer-db psql -U indexmaxxer -d indexmaxxer -c "SELECT extversion FROM pg_extension WHERE extname = 'hypopg';"
```

What this does: the first two commands install the HypoPG package inside the container as its administrator (root) user. The third enables the extension in the project database, and the fourth prints its version to confirm it worked.

These Docker commands are the same on all three platforms. The recorded experiments used HypoPG 1.4.5. Package availability and installed versions may vary.

Installation reference: https://hypopg.readthedocs.io/en/rel1_stable/installation.html

## Using the dashboard

Once the application is running:

- Dashboard: <http://127.0.0.1:5173>
- Database health check: <http://127.0.0.1:8000/health>
- API documentation: <http://127.0.0.1:8000/docs>

Committed experiment reports can be viewed without rerunning experiments. Those reports describe the environment and data at recording time; displaying them does not benchmark the current database.

**Run analysis** starts a new individual-index read benchmark using the supplied `data/workload.json` in the local test database. The dashboard polls progress and reloads the newest completed report automatically. Temporary indexes are rolled back after each test. Existing recorded reports are retained; results may vary between runs. Write costs are shown only for a matching completed write experiment; the button does not run the write, scale, join, HypoPG, or retail experiments. To reproduce the original published figures, use the committed recorded reports. Keep PostgreSQL running and do not run other benchmarks simultaneously. Run the local server with one worker.

**Reload saved results** reads completed report files. It does not execute a new benchmark or apply an index. The database health check requires PostgreSQL; saved-report endpoints and graph export read files.

The Vite development server proxies `/api` requests to FastAPI. `npm run build` creates frontend assets; serving those assets in a deployed environment also requires routing API requests to the backend.

## Reproducing the experiments

### With the script

Complete the [installation](#installation) first. Then, from the project folder:

| Experiments | macOS / Linux | Windows PowerShell |
| --- | --- | --- |
| Core experiments and their exports | `bash ./run_experiments.sh` | `.\run_experiments.ps1` |
| Every experiment: core, additional and final, with all exports | `bash ./run_experiments.sh --all` | `.\run_experiments.ps1 -All` |

What this does: starts the database container if needed (Docker must already be running), then runs each experiment in the [experiment list](#experiment-list) one at a time, in the order below, stopping at the first failure. `--all` / `-All` also installs HypoPG and downloads the retail dataset if they are missing. It takes a long time and writes new reports to `results/`; the dashboard then shows the newest report. Do not run experiments while the dashboard's **Run analysis** is in progress.

New reports and export folders are added alongside the recorded ones, with new timestamps. The one exception is `results/final_exports/`, which `export_final_results` rewrites in place. Compare the new reports with the [recorded results](#experiments-and-recorded-results). Timings will differ on another machine, but the direction of each finding should be comparable.

The full run includes the measurement controls just after the individual index comparison and recommendation, before the write benchmark. The core-only run skips the controls.

### By hand

Activate the Python environment for your platform first (`source .venv/bin/activate` or `.\.venv\Scripts\Activate.ps1`). Keep PostgreSQL running and run database experiments one at a time. The Python experiment commands are the same on all platforms.

#### Core experiments

The input workload is `data/workload.json`. It contains eight controlled queries with synthetic frequency weights totaling 100.

```text
# Optional baseline-only measurement
python -m experiments.workload_baseline

# Generate and test individual candidates; print/save recommendations
python -m experiments.compare_indexes
python -m experiments.recommend_indexes

# Optional for the core run; included in the full run. Uses the latest index comparison.
python -m experiments.compare_controls

# Measure write cost for the selected read candidate
python -m experiments.write_overhead

# Selected index versus a jointly tested naive index set
python -m experiments.compare_strategies

# Fixed selected index at 100K, 500K and 1M orders
python -m experiments.compare_scales

# Four target predicate match fractions on 100K orders
python -m experiments.compare_selectivity

# Export saved results; this command does not need a running database
python -m experiments.export_results
```

Individual candidate tests undo their added indexes using transaction rollback. Strategy comparisons use savepoints and a final rollback. Write, scale, and selectivity experiments create uniquely named schemas, remove their own generated objects, and record cleanup status. Only completed reports with verified cleanup are accepted by the relevant loaders.

If a process or database connection is forcibly terminated, inspect the failed/incomplete report before continuing. Generated schema names are recorded in the reports; do not remove the original `benchmark` schema as an experiment-cleanup step.

Re-running individual candidate selection creates a new source report. Matching write, strategy, and scale experiments should then be run for that source before exporting all five experiment sets together.

#### Additional experiments

Frequency weighting, data skew, and selected TPC-H:

```text
python -m experiments.compare_frequency
python -m experiments.compare_skew
python -m experiments.compare_tpch --scale 0.1
python -m experiments.export_remaining
```

`compare_frequency` is offline and reuses the latest individual index comparison. `compare_tpch` downloads DuckDB's `tpch` extension the first time, so it needs internet access. If that download fails, check the connection and retry it on its own:

```text
python -c "import duckdb; c=duckdb.connect(); c.execute('INSTALL tpch'); c.execute('LOAD tpch'); print('TPC-H extension ready')"
```

Full methods for these three experiments, including the skew distribution and the TPC-H index layouts, are in [docs/ADDITIONAL_EXPERIMENTS.md](docs/ADDITIONAL_EXPERIMENTS.md).

#### INNER JOIN and LEFT OUTER JOIN

```text
python -m experiments.compare_joins
```

The experiment compares narrow and full INNER JOIN and LEFT OUTER JOIN queries with and without an additional customer_id index. It includes customers without orders to demonstrate the difference between the join operations.

#### Hypothetical index comparison

Requires the [HypoPG extension](#hypopg-extension).

```text
python -m experiments.compare_hypopg
```

The advisor generates candidate indexes and compares PostgreSQL's estimated optimizer costs with measured performance after physically creating each candidate. By default, all generated candidates are physically benchmarked.

#### UCI Online Retail experiment

Requires the [HypoPG extension](#hypopg-extension). Dataset source: https://archive.ics.uci.edu/dataset/352/online+retail

The dataset is obtained separately from the repository. Download it with the helper for your shell, or place the original UCI ZIP or XLSX workbook under `data/generated/` manually.

macOS and Linux:

```sh
bash ./download_retail.sh
```

Windows PowerShell:

```powershell
.\download_retail.ps1
```

What this does: downloads the dataset ZIP from the UCI repository to `data/generated/online-retail.zip`.

Then run:

```text
python -m experiments.compare_retail --file "data/generated/online-retail.zip" --actual-limit 3
```

Adjust the file path to match the downloaded filename. An XLSX file is also accepted.

The script imports 541,909 transaction records, generates four experimental queries, evaluates hypothetical indexes and physically benchmarks the three highest-ranked candidates. The retail preprocessing and database import are performed by `compare_retail.py`.

#### Exporting figures and tables

None of the exports require a running PostgreSQL database.

`python -m experiments.export_results` (the last core command) creates a new `results/exports_<UTC timestamp>/` folder containing:

- Five PNG figures for slides and five editable SVG versions.
- Five CSV tables with recorded values.
- `manifest.json`, listing source report filenames, SHA-256 hashes, software versions, and interpretation notes.

Whiskers represent observed minimum-to-maximum times or paired changes, not confidence intervals. Graphs preserve the unused-index selectivity result and label its timing difference as unexplained.

`python -m experiments.export_remaining` creates `results/additional_exports_<UTC timestamp>/` with the frequency, skew and TPC-H figures and tables (see [docs/ADDITIONAL_EXPERIMENTS.md](docs/ADDITIONAL_EXPERIMENTS.md)).

To export the saved join results and HypoPG/retail comparison figures, run:

```text
python -m experiments.export_final_results
```

Outputs are saved under `results/final_exports/`.

## Measurement method

- Read timing measures client `execute + fetchall`. EXPLAIN execution time and buffer counters come from separate diagnostic runs.
- Each phase uses two warmup rounds and seven measured runs per query. Query order is shuffled. No forced cache clearing is performed.
- The workload score is `sum(frequency * per-query median_ms) / sum(frequency)`. It is not total workload runtime or database-only execution time.
- Strategy, scale and selectivity experiments use three paired trials. Baseline runs first in trials 1 and 3; indexed configuration runs first in trial 2.
- A median of paired percentage changes need not equal the percentage calculated from two separately reported timing medians.
- Row counts are checked between configurations. This is not a full result-content comparison.
- The advisor's 5% read-improvement threshold is a project heuristic, not a statistical significance test.
- Root-plan buffer counters include descendant activity; node buffer counts are not summed across the tree.
- Write tests use fresh logged tables per sample, retain primary-key/foreign-key constraints, and time the statement plus commit. Setup and index construction are excluded. INSERT uses explicit IDs, so identity-sequence allocation is not measured.

Synthetic datasets are generated by the supplied SQL and experiment scripts (see [Datasets](#datasets)).

We used AI assistants during development for coding suggestions and debugging. IndexMaxxer does not call a large language model during benchmarking, and no LLM prompts are needed to reproduce the reported results.

## Scope and limitations

- The workload is supplied as a file; this version does not continuously capture production traffic.
- SQL support is a controlled subset of SELECT queries. The analyzer is not a security boundary for arbitrary untrusted SQL.
- The advisor selects among individually tested candidates; it does not optimize every possible multi-index configuration.
- Write measurements are displayed alongside read recommendations. Write costs do not currently change the read-based ranking, and only the selected index has been tested for write cost.
- The dashboard can rerun the supplied benchmark workload. Live entry of arbitrary SQL is not implemented.
- Evaluation includes synthetic workloads and the UCI Online Retail dataset. Retail queries were designed for the experiment rather than collected from production query logs. The raw public dataset is excluded from the submission archive.
- The INNER JOIN and LEFT OUTER JOIN case study found that PostgreSQL selected hash joins and did not use the additional index in the tested scenarios.
- Measurements reflect a local development environment. Variation across trials is retained and should be considered when interpreting differences.

The last recorded frontend `npm audit` reported five high-severity dependency entries in the `picomatch` dependency chain. Remediation has not been validated in this project. Check `npm audit` before deployment; the local development setup binds the servers to loopback addresses.

## Further documentation

- [Additional experiments](docs/ADDITIONAL_EXPERIMENTS.md): methods for the frequency, skew and TPC-H experiments.
- [Demo guide](docs/DEMO.md): walkthrough and presentation preparation.
- [System design diagram](docs/system_design.png): how the dashboard, API, database and experiment runner fit together.
