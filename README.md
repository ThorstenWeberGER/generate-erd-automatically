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
* **Snowflake or PostgreSQL**: Target warehouse storing constraint metadata.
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

**Example dbt `schema.yml`:**
```yaml
seeds:
  - name: fct_orders
    columns:
      - name: order_id
        tests:
          - dbt_constraints.primary_key              - 
      - name: customer_id
        tests:
          - relationships:
              arguments:
                to: ref('dim_customers')
                field: customer_id

```

**Add the package** to your `dbt_project.yml` and run dbt deps:
```yaml
packages:
  - package: Snowflake-Labs/dbt_constraints
    version: ">=0.6.0"
```

## License

MIT License, copyright (c) 2026 Thorsten Weber. See [LICENSE](LICENSE).
