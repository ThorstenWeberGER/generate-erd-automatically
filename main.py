"""
Star/Snowflake Schema ERD Generator with SQLAlchemy + Mermaid for PostgreSQL

Reads metadata (tables, columns, PK/FK) from PostgreSQL,
automatically detects Star or Snowflake schema,
and generates a Mermaid ER diagram.

Config: .env for all settings (incl. credentials for local development)
"""

from pathlib import Path
from sqlalchemy import create_engine, MetaData
from typing import Set, Tuple
from dotenv import load_dotenv
import os
import logging
from datetime import datetime


def setup_logging():
    """
    Configures logging with both console and file output.
    
    Log levels:
    - INFO: General progress and status messages
    - DEBUG: Detailed information for troubleshooting
    - ERROR: Error messages
    """
    # Create logs directory if it doesn't exist
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)    
    log_file = os.getenv("LOG_FILE", f"erd_generator.log")
    log_path = log_dir / log_file
    
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    
    # Create logger
    logger = logging.getLogger()
    logger.setLevel(log_level)
    
    # Clear existing handlers
    logger.handlers.clear()
    
    # Console handler (formatted output)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)
    console_formatter = logging.Formatter(
        '%(levelname)s: %(message)s'
    )
    console_handler.setFormatter(console_formatter)
    
    # File handler (detailed output)
    file_handler = logging.FileHandler(log_path, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)  # Always DEBUG in file
    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(file_formatter)
    
    # Add handlers
    logger.addHandler(console_handler)
    logger.addHandler(file_handler)
    
    logging.info(f"Logging configured: Level={log_level}, File={log_file}")


def load_config():
    """
    Loads configuration from .env file.
    """
    env_file = Path(".secrets") / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)
        logging.info(f"Config loaded from {env_file}")
    else:
        logging.warning("No .env file found, using environment variables")
        
    config_file = Path(".config")
    if config_file.exists():
        load_dotenv(config_file, override=False)
        logging.info(f"Config loaded from {config_file}")
    else:
        logging.warning("No .config file found, using environment variables")


def build_postgres_url() -> str:
    """
    Builds PostgreSQL SQLAlchemy connection URL from environment variables.
    
    Format: postgresql://user:password@host:port/database
    
    Returns:
        SQLAlchemy connection URL for PostgreSQL
    """
    host = os.getenv("PG_HOST", "localhost")
    port = os.getenv("PG_PORT", "5432")
    database = os.getenv("PG_DATABASE")
    user = os.getenv("PG_USER")
    password = os.getenv("PG_PASSWORD")
    
    if not all([database, user, password]):
        logging.error("Missing PostgreSQL credentials")
        raise ValueError(
            "Missing PostgreSQL credentials!\n"
            "Required: PG_DATABASE, PG_USER, PG_PASSWORD\n"
            "Optional: PG_HOST (default: localhost), PG_PORT (default: 5432)"
        )
    
    # URL-encode password (important for special characters)
    from urllib.parse import quote_plus
    password_encoded = quote_plus(password)
    
    url = f"postgresql://{user}:{password_encoded}@{host}:{port}/{database}"
    logging.debug(f"Built connection URL for {user}@{host}:{port}/{database}")
    
    return url


def detect_and_get_schema_tables(
    metadata: MetaData, 
    schema: str, 
    fact_table: str, 
    max_depth: int = 10
) -> Tuple[Set[str], str]:
    """
    Automatically detects Star or Snowflake schema and collects all tables.
    """
    logging.info("=" * 60)
    logging.info("STARTING SCHEMA DETECTION")
    logging.info("=" * 60)
    
    # DEBUG: Show all available tables
    logging.info("Available tables in metadata:")
    for key in sorted(metadata.tables.keys()):
        logging.info(f"  - {key}")
    
    # Determine table key - try multiple formats
    fact_table_key = None
    possible_keys = [
        f"{schema}.{fact_table}",
        fact_table,
        fact_table.lower(),
        f"{schema}.{fact_table.lower()}"
    ]
    
    for key in possible_keys:
        if key in metadata.tables:
            fact_table_key = key
            break
    
    if fact_table_key is None:
        available = list(metadata.tables.keys())
        logging.error(f"Fact table '{fact_table}' not found with schema '{schema}'")
        logging.error(f"Tried keys: {possible_keys}")
        raise ValueError(
            f"Fact table not found. Tried: {possible_keys}\n"
            f"Available tables: {available[:10]}{'...' if len(available) > 10 else ''}"
        )
    
    logging.info(f"✓ Found fact table: {fact_table_key}")
    
    fact_table_obj = metadata.tables[fact_table_key]
    logging.debug(f"  Columns: {[col.name for col in fact_table_obj.columns]}")
    logging.debug(f"  Primary Key: {[col.name for col in fact_table_obj.primary_key.columns]}")
    
    # === Phase 1: Collect direct dimensions (1-hop) ===
    logging.info("\n--- PHASE 1: Analyzing direct dimensions ---")
    direct_dimensions = set()
    
    fk_count = len(list(fact_table_obj.foreign_keys))
    logging.info(f"Fact table has {fk_count} foreign key(s)")
    
    for fk in fact_table_obj.foreign_keys:
        # FIX: FK might return table name without schema, we need to find the full key
        parent_table_name = fk.column.table.name
        
        # Try to find the full table key in metadata
        parent_table_key = None
        possible_parent_keys = [
            f"{schema}.{parent_table_name}",  # With schema
            parent_table_name,                # Without schema
        ]
        
        for key in possible_parent_keys:
            if key in metadata.tables:
                parent_table_key = key
                break
        
        if parent_table_key:
            direct_dimensions.add(parent_table_key)
            logging.info(f"  → Found dimension: {parent_table_key} (via FK: {fk.parent.name} → {fk.column.name})")
        else:
            logging.warning(f"  → Dimension '{parent_table_name}' referenced by FK but not found in metadata (tried: {possible_parent_keys})")
    
    if not direct_dimensions:
        logging.warning("No dimensions found! Fact table has no foreign keys.")
        return {fact_table_key}, "star"
    
    # === Phase 2: Check if dimensions have hierarchies (Snowflake indicator) ===
    logging.info("\n--- PHASE 2: Checking for dimension hierarchies ---")
    has_dimension_hierarchies = False
    hierarchy_details = []
    
    for dim_table_name in sorted(direct_dimensions):
        dim_table = metadata.tables.get(dim_table_name)
        if dim_table is None:
            logging.warning(f"  Dimension '{dim_table_name}' not found in metadata, skipping")
            continue
        
        logging.debug(f"Analyzing dimension: {dim_table_name}")
        
        # Check: Does this dimension have FKs to other tables (except back to fact)?
        dim_fks = []
        for fk in dim_table.foreign_keys:
            parent_of_dim_name = fk.column.table.name
            
            # Try to find full key for parent
            parent_of_dim_key = None
            for key in [f"{schema}.{parent_of_dim_name}", parent_of_dim_name]:
                if key in metadata.tables:
                    parent_of_dim_key = key
                    break
            
            # Ignore self-references and references back to fact
            if parent_of_dim_key and parent_of_dim_key != dim_table_name and parent_of_dim_key != fact_table_key:
                dim_fks.append((fk.parent.name, parent_of_dim_key, fk.column.name))
                has_dimension_hierarchies = True
        
        if dim_fks:
            logging.info(f"  ✓ {dim_table_name} has {len(dim_fks)} outgoing FK(s) → HIERARCHY DETECTED")
            for fk_col, parent, parent_col in dim_fks:
                hierarchy_details.append(f"{dim_table_name}.{fk_col} → {parent}.{parent_col}")
                logging.info(f"      {fk_col} → {parent}.{parent_col}")
        else:
            logging.debug(f"  ✗ {dim_table_name} has no outgoing FKs (leaf dimension)")
    
    # === Phase 3: Decision & Traversal ===
    logging.info("\n--- PHASE 3: Schema type decision ---")
    
    if has_dimension_hierarchies:
        # Snowflake schema detected → traverse recursively
        schema_type = "snowflake"
        logging.info("✓ SNOWFLAKE SCHEMA detected (dimensions have hierarchies)")
        logging.info(f"  Hierarchy paths found: {len(hierarchy_details)}")
        for path in hierarchy_details:
            logging.info(f"    • {path}")
        
        logging.info(f"\n  Starting recursive traversal (max depth: {max_depth})...")
        tables = _traverse_recursive(metadata, fact_table_key, max_depth, schema)
        
    else:
        # Star schema detected → only fact + direct dims
        schema_type = "star"
        logging.info("✓ STAR SCHEMA detected (flat structure, no dimension hierarchies)")
        tables = {fact_table_key} | direct_dimensions
    
    logging.info("=" * 60)
    logging.info(f"SCHEMA DETECTION COMPLETE: {schema_type.upper()}")
    logging.info("=" * 60)
    
    return tables, schema_type




def _traverse_recursive(metadata: MetaData, start_table: str, max_depth: int) -> Set[str]:
    """
    Recursive FK traversal for Snowflake schema.
    
    Args:
        metadata: SQLAlchemy MetaData
        start_table: Starting point (fact table)
        max_depth: Maximum depth
    
    Returns:
        Set of all transitively connected tables
    """
    visited = set()
    to_visit = [start_table]
    
    depth = 0
    while to_visit and depth < max_depth:
        current_batch = to_visit[:]
        to_visit = []
        
        logging.debug(f"  Traversal depth {depth + 1}: Processing {len(current_batch)} table(s)")
        
        for table_name in current_batch:
            if table_name in visited:
                continue
            
            visited.add(table_name)
            table = metadata.tables.get(table_name)
            
            if not table:
                logging.debug(f"    Skipping {table_name} (not in metadata)")
                continue
            
            fk_count = len(list(table.foreign_keys))
            if fk_count > 0:
                logging.debug(f"    {table_name}: {fk_count} FK(s)")
            
            # All FKs of this table
            for fk in table.foreign_keys:
                parent_table = fk.column.table.name
                if parent_table not in visited:
                    to_visit.append(parent_table)
                    logging.debug(f"      → Queuing {parent_table}")
        
        depth += 1
    
    if depth >= max_depth:
        logging.warning(f"  ⚠ Maximum depth {max_depth} reached. Some tables may not be captured.")
    
    logging.info(f"  Traversal complete: {len(visited)} table(s) found")
    
    return visited


def build_mermaid_erd(metadata: MetaData, tables: Set[str]) -> str:
    """
    Generates Mermaid ER diagram (erDiagram syntax).
    
    Args:
        metadata: SQLAlchemy MetaData with reflected tables
        tables: Set of table names to include in ERD
    
    Returns:
        Mermaid code as string
    """
    logging.info("\n--- Generating Mermaid ERD ---")
    
    # Extract schema from first table in set (if it has schema prefix)
    schema = None
    for table_name in tables:
        if "." in table_name:
            schema = table_name.split(".")[0]
            break
    
    logging.debug(f"Detected schema: {schema}")
    logging.debug(f"Tables to render: {sorted(tables)}")
    
    # Check for missing tables
    missing = [t for t in tables if t not in metadata.tables]
    if missing:
        logging.error(f"Tables not found in metadata: {missing}")
        # Filter out missing tables
        tables = {t for t in tables if t in metadata.tables}
        logging.warning(f"Continuing with {len(tables)} valid tables")
    
    lines = ["erDiagram"]
    
    # 1) Entities (tables + columns)
    entity_count = 0
    for table_name in sorted(tables):
        table = metadata.tables.get(table_name)
        
        if table is None:
            logging.warning(f"Skipping table '{table_name}' (not found in metadata)")
            continue
        
        # Display name: without schema prefix for better readability
        display_name = table_name.split(".")[-1] if "." in table_name else table_name
        
        lines.append(f"    {display_name} {{")
        
        # Collect primary keys (for PK marking)
        pk_cols = {col.name for col in table.primary_key.columns}
        fk_cols = {fk.parent.name for fk in table.foreign_keys}
        
        for col in table.columns:
            # Mark PK columns
            if col.name in pk_cols:
                key_marker = "PK"
            elif col.name in fk_cols:
                key_marker = "FK"
            else:
                key_marker = ""
            if str(col.type) == 'DOUBLE PRECISION':
                dtype = "FLOAT"
            else:
                dtype = str(col.type)
            lines.append(f"        {col.name} {dtype} {key_marker}".strip())
        
        lines.append("    }")
        entity_count += 1
    
    logging.info(f"  Added {entity_count} entities")
    
    lines.append("")
    
    # 2) Relationships (FK edges)
    # Format: Parent ||--o{ Child : "label"
    relationship_count = 0
    for table_name in sorted(tables):
        table = metadata.tables.get(table_name)
        
        if table is None:
            continue
        
        # Display names (without schema)
        child_display = table_name.split(".")[-1] if "." in table_name else table_name
        
        for fk in table.foreign_keys:
            parent_table_name = fk.column.table.name
            
            # FIX: Try to find parent in tables set with multiple key formats
            parent_table_key = None
            
            # Build possible keys based on detected schema
            if schema:
                possible_keys = [f"{schema}.{parent_table_name}", parent_table_name]
            else:
                possible_keys = [parent_table_name]
            
            for key in possible_keys:
                if key in tables:
                    parent_table_key = key
                    break
            
            # Only edges within the schema
            if parent_table_key:
                parent_display = parent_table_key.split(".")[-1] if "." in parent_table_key else parent_table_key
                # Label: FK column name
                label = f"{fk.parent.name}"
                lines.append(f"    {parent_display} ||--o{{ {child_display} : \"{label}\"")
                relationship_count += 1
                logging.debug(f"  Added relationship: {parent_display} → {child_display} ({label})")
            else:
                logging.debug(f"  Skipping FK {child_display}.{fk.parent.name} → {parent_table_name} (parent not in table set)")
    
    logging.info(f"  Added {relationship_count} relationships")
    
    return "\n".join(lines)



def save_mermaid_file(mermaid_code: str, output_path: str):
    """
    Saves Mermaid code as .mmd file locally.
    """
    try:
        path = Path(output_path)
        path.write_text(mermaid_code, encoding="utf-8")
        logging.info(f"✓ Mermaid ERD saved: {path.absolute()}")
    except Exception as e:
        logging.error(f"Failed to save file: {e}")
        raise


def main():
    # === 1) Setup logging ===
    setup_logging()
    
    logging.info("=" * 60)
    logging.info("ERD GENERATOR STARTED")
    logging.info("=" * 60)
    
    # === 2) Load config ===
    load_config()
    
    # === 3) Read parameters from environment ===
    schema = os.getenv("DB_SCHEMA", "public")
    fact_table = os.getenv("FACT_TABLE")
    max_depth = int(os.getenv("MAX_DEPTH", "10"))
    output_file = os.getenv("OUTPUT_FILE", "erd_output.mmd")
    output_folder = os.getenv("OUTPUT_FOLDER", "results")
    
    if not fact_table:
        logging.error("FACT_TABLE missing in .env")
        raise ValueError(
            "FACT_TABLE missing in .env!\n"
            "Example: FACT_TABLE=fct_sales"
        )
    
    logging.info(f"Configuration:")
    logging.info(f"  Schema: {schema}")
    logging.info(f"  Fact Table: {fact_table}")
    logging.info(f"  Max Depth: {max_depth}")
    logging.info(f"  Output File: {output_file}")
    logging.info(f"  Output Folder: {output_folder}")
    
    Path(output_folder).mkdir(exist_ok=True)
    output_file = Path(output_folder) / output_file    
    
    # === 4) Connect to PostgreSQL ===
    try:
        db_url = build_postgres_url()
        logging.info(f"Connecting to PostgreSQL: {os.getenv('PG_HOST', 'localhost')}:{os.getenv('PG_PORT', '5432')}/{os.getenv('PG_DATABASE')}")
        
        engine = create_engine(db_url, echo=False)
        metadata = MetaData()
        
    except Exception as e:
        logging.error(f"Failed to connect to database: {e}")
        raise
    
    # === 5) Load metadata ===
    try:
        logging.info(f"Loading metadata from schema '{schema}'...")
        metadata.reflect(bind=engine, schema=schema, views=False)
        logging.info(f"✓ {len(metadata.tables)} tables loaded")
        logging.debug(f"Tables: {list(metadata.tables.keys())[:20]}")
        
    except Exception as e:
        logging.error(f"Failed to load metadata: {e}")
        raise
    
    # === 6) Detect schema type & collect tables ===
    try:
        tables, schema_type = detect_and_get_schema_tables(metadata, schema, fact_table, max_depth)
        
        logging.info(f"\n✓ Schema type detected: {schema_type.upper()}")
        logging.info(f"✓ {len(tables)} tables in schema:")
        for tbl in sorted(tables):
            logging.info(f"  - {tbl}")
        
    except Exception as e:
        logging.error(f"Failed during schema detection: {e}")
        raise
    
    # === 7) Generate Mermaid ERD ===
    try:
        mermaid_code = build_mermaid_erd(metadata, tables)
        
        logging.info("\n" + "=" * 60)
        logging.info("GENERATED MERMAID ERD")
        logging.info("=" * 60)
        logging.info(mermaid_code)
        logging.info("=" * 60)
        
    except Exception as e:
        logging.error(f"Failed to generate Mermaid ERD: {e}")
        raise
    
    # === 8) Save to file ===
    save_mermaid_file(mermaid_code, output_file)
    
    # === 9) Completion ===
    logging.info(f"\n✅ COMPLETED! Schema type: {schema_type.upper()}")
    logging.info(f"\n📊 Visualization options:")
    logging.info(f"  • VS Code: Mermaid Preview Extension")
    logging.info(f"  • Browser: https://mermaid.live (copy-paste code)")
    logging.info(f"  • CLI: mmdc -i {output_file} -o {Path(output_file).stem}.png")
    
    # Close engine
    engine.dispose()
    logging.info("\n" + "=" * 60)
    logging.info("ERD GENERATOR FINISHED")
    logging.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logging.error(f"Fatal error: {e}", exc_info=True)
        raise
