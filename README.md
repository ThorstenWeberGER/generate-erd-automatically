![ER diagrams from dbt constraints: define keys once in dbt tests, and the diagram is read from the database itself. The right side shows the generator's real output, results/star_erd.mmd rendered with Mermaid: fct_orders with foreign keys to dim_products and dim_customers](docs/hero-banner.png)

# Auto-Generate ERD from dbt Constraints


### Turn dbt tests into database constraints and always-up-to-date ER diagrams.

This project shows how dbt can act as a single source of truth for both data integrity and data model documentation, by generating ER diagrams directly from database metadata. 

![Overview](docs/dbt_to_erd_image.png)

> **For Recruiters:** A Python tool that turns dbt tests into live database constraints and auto-generates always-current ER diagrams, showing both data modeling depth and a builder's instinct for automating away manual documentation.

## Short Summary

* Define relationships and keys once in dbt tests
* Automatically materialize them as database constraints
* Reflect those constraints via SQLAlchemy
* Generate Mermaid ER diagrams directly from the database
* Documentation stays in sync with the actual schema

## Example result - automatically generated

  <img src="docs/erd_example.png" alt="ERD-Diagram" width="500" height="350">

## The Core Idea

### Schema evolution, a new column, a new dimension table or changed relationships, the ERD updates automatically. 

No manual diagrams, no drift, no extra work: documentation that's always up to date.

Modern analytics stacks evolve quickly, but documentation often lags behind reality. This repository is a code-first, metadata-driven workflow where:

1. dbt tests define logical relationships

2. dbt stores these relationships as metadata in the database

3. ER diagrams are generated from this metadata / the database itself, not hand-drawn

This keeps modeling, enforcement, and documentation aligned by design.


## Why This Is Useful

#### Documentation That Cannot Go Out of Sync

* ER diagrams are derived from the database schema, not from manually maintained files. If the schema changes, the documentation changes with it.

#### dbt Tests Become Real Constraints. 

* Code only once. Standard dbt are translated into: Primary Keys and Foreign Keys constraints.

#### Automatic Schema Intelligence

* The Python generator traverses foreign key relationships recursively and can identify fact tables, detect star and snowflake schemas and build a complete relationship graph starting from a fact table

#### Native Mermaid Output

* Use the generated .mmd files directly in: Github, VS Code, Confluence. Plugins exist.

## The Workflow

```mermaid
flowchart TD
    dbt[dbt Models & Tests] 
    --> db[Database with Constraints] 
    --> Py[Python Generator] 
    --> MMD[Mermaid ERD .mmd]
```
## Technology Stack

* **dbt Core**: Defines models and tests that act as the semantic layer.
* **Snowflake or PostgreSQL**: Target warehouse storing constraint metadata.
* **dbt_constraints** (Snowflake Labs): Translates dbt tests into physical database constraints.
* **SQLAlchemy**: Reflects schema metadata from the database.
* **Mermaid.js**: Renders ER diagrams from generated .mmd files.

## How to set the constraints with dbt

The ERD generator relies on physical database constraints.
These constraints are created using the dbt_constraints package. The package converts dbt tests into database constraints:

| dbt Test	 | Database Constraint |
| -- | --  |
| dbt_constraints.primary_key	| Primary Key |
| relationships	| Foreign Key | 

Most OLAP databases do not enforce these constraints, but they persist them as metadata, which is exactly what the ERD generator uses.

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
