![ER diagrams from dbt constraints: define keys once in dbt tests, and the diagram is read from the database itself. The right side shows the generator's real output, results/star_erd.mmd rendered with Mermaid: fct_orders with foreign keys to dim_products and dim_customers](docs/hero-banner.png)

# Auto-Generate ERD from dbt Constraints

Turn dbt tests into database constraints and always-up-to-date ER diagrams.

![Overview](docs/dbt_to_erd_image.png)

> **For Recruiters:** A Python tool that turns dbt tests into live database constraints and auto-generates always-current ER diagrams. It shows both data modeling depth and a builder's instinct for automating away manual documentation.

When the schema evolves (a new column, a new dimension table or changed relationships), the ERD updates automatically. This project shows how dbt can act as the single source of truth for both data integrity and data model documentation. It generates ER diagrams directly from database metadata.

## Why this is useful

Modern analytics stacks evolve quickly, but documentation often lags behind reality. This project keeps modeling, enforcement and documentation aligned by design:

* **Documentation that cannot go out of sync.** ER diagrams come from the database schema, not from manually maintained files. If the schema changes, the documentation changes with it.
* **dbt tests become real constraints.** You code them only once. Standard dbt tests turn into primary key and foreign key constraints.
* **Automatic schema intelligence.** The Python generator traverses foreign key relationships recursively. It can identify fact tables, detect star and snowflake schemas, and build a complete relationship graph starting from a fact table.
* **Native Mermaid output.** Use the generated .mmd files directly in GitHub, VS Code or Confluence. Plugins exist.

## How it works

The workflow is code-first and metadata-driven:

1. Define relationships and keys once in dbt tests.
2. dbt materializes them as database constraints and stores them as metadata in the database.
3. SQLAlchemy reflects those constraints.
4. The generator builds Mermaid ER diagrams directly from the database, not by hand.

```mermaid
flowchart TD
    dbt[dbt Models & Tests] 
    --> db[Database with Constraints] 
    --> Py[Python Generator] 
    --> MMD[Mermaid ERD .mmd]
```

## Example result

The tool generated this diagram automatically:

  <img src="docs/erd_example.png" alt="ERD-Diagram" width="500" height="350">

## Technology stack

The project uses:

* **dbt Core**: Defines models and tests that act as the semantic layer.
* **PostgreSQL**: Target database storing constraint metadata. `main.py` connects to PostgreSQL only.
* **dbt_constraints** (Snowflake Labs): Translates dbt tests into physical database constraints.
* **SQLAlchemy**: Reflects schema metadata from the database.
* **Mermaid.js**: Renders ER diagrams from generated .mmd files.

## How to set the constraints with dbt

The ERD generator relies on physical database constraints. The dbt_constraints package creates them from dbt tests:

| dbt Test	 | Database Constraint |
| -- | --  |
| dbt_constraints.primary_key	| Primary Key |
| relationships	| Foreign Key | 

Most OLAP databases do not enforce these constraints, but they persist them as metadata. That metadata is exactly what the ERD generator uses.

**Example dbt `schema.yml`** (shortened from `dbt/seeds/schema.yml`):
```yaml
seeds:
  - name: fct_orders
    columns:
      - name: order_key
        tests:
          - dbt_constraints.primary_key
      - name: customer_key
        tests:
          - relationships:
              arguments:
                to: ref('dim_customers')
                field: customer_key

```

**Add the package** to your `packages.yml` (here: `dbt/packages.yml`) and run dbt deps:
```yaml
packages:
  - package: Snowflake-Labs/dbt_constraints
    version: 1.0.7
```

## How to run the generator

The generator reads the keys from a PostgreSQL database, so set the constraints with dbt first (see the section above). Start `main.py` from the repository root. It looks for `.config`, `.secrets/.env` and `logs/` relative to the folder you start it in.

1. Install the Python packages:

   ```bash
   pip install -r requirements.txt
   ```

2. Put your database login in `.secrets/.env`. The `.gitignore` keeps that folder out of Git.

   ```
   PG_DATABASE=...
   PG_USER=...
   PG_PASSWORD=...
   ```

   `PG_HOST` and `PG_PORT` are optional. They default to `localhost` and `5432`.

3. Check the settings in `.config`:

   | Setting | Value in `.config` | Default in `main.py` | What it does |
   |---|---|---|---|
   | `FACT_TABLE` | `fct_orders` | none (required) | Table the diagram starts from |
   | `DB_SCHEMA` | `automatic_erd_generating` | `public` | Schema to read |
   | `OUTPUT_FILE` | `star_erd.mmd` | `erd_output.mmd` | Name of the Mermaid file |
   | `OUTPUT_FOLDER` | `results` | `results` | Folder for the Mermaid file |
   | `MAX_DEPTH` | not set | `10` | How many foreign key levels to follow |

   A variable already set in your shell wins over both files. `.secrets/.env` wins over `.config`.

4. Run the generator:

   ```bash
   python main.py
   ```

   With the settings above, it writes `results/star_erd.mmd` and a log file, `logs/erd_generator.log`.

5. To turn the diagram into a PNG, use the Mermaid CLI command that `main.py` prints at the end:

   ```bash
   mmdc -i results/star_erd.mmd -o star_erd.png
   ```

## License

MIT License, copyright (c) 2026 Thorsten Weber. See [LICENSE](LICENSE).
