# AGENTS.md

Databricks private-equity portfolio-intelligence demo (Isar Capital Partners, Munich; PortCos in CH and PL). All data is synthetic.

## Layout
- `datagen/` deterministic generator (`python3 datagen/generate.py` -> `datagen/out/`, git-ignored). Seed in `datagen/model.py`.
- `src/setup/` catalogs, schemas, volumes. `src/portco/` PortCo-side tables (Env B). `src/hub/` hub model, numbered in run order.
- `src/hub/onboarding/day1_onboarding.py` Databricks notebook: Excel -> AI COA mapping -> staged tables.
- `src/jobs/run_sql_files.py` notebook used by bundle jobs to run the `.sql` files.
- `scripts/run_sql.py` runs `.sql` files on a SQL warehouse from your machine (`${var}` substitution, statements end with `;` at end of line).

## Conventions
- SQL files: one statement per `;`-terminated line ending; use `${hub_catalog}`, `${alpen_catalog}`, `${wisla_catalog}`, `${llm_endpoint}` placeholders, never hard-coded catalogs.
- Model tables are `CREATE OR REPLACE` so every file is re-runnable.
- Amounts: `_local` = PortCo currency (CHF/PLN), `_eur` = converted with `reference.fx_rates` (P&L at monthly average, balance sheet at month-end).
- Never commit credentials; auth uses Databricks CLI profiles (`hub`, `portco`).

## Verify
- `python3 datagen/generate.py` must succeed; then `scripts/upload_data.sh hub` and run `src/setup/*.sql`, `src/portco/*.sql`, `src/hub/0*.sql` with `scripts/run_sql.py --profile hub`.
