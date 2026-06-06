import sqlite3
import re

def parse_backup_columns():
    with open('Backup/tutortrack_backup.sql', 'r') as f:
        content = f.read()
        
    # Find all CREATE TABLE blocks
    table_blocks = re.findall(r'CREATE TABLE public\.(\w+) \((.*?)\);', content, re.DOTALL)
    
    backup_schema = {}
    for table_name, columns_block in table_blocks:
        # Extract column names from the block
        cols = []
        for line in columns_block.strip().split('\n'):
            line = line.strip()
            if not line or line.startswith('--') or line.startswith('CONSTRAINT') or line.startswith('UNIQUE'):
                continue
            # Get first word as column name
            match = re.match(r'^(\w+)\b', line)
            if match:
                cols.append(match.group(1))
        backup_schema[table_name] = cols
        
    return backup_schema

def compare():
    backup_schema = parse_backup_columns()
    
    conn = sqlite3.connect('tutortrack.db')
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    db_tables = [r[0] for r in cur.fetchall() if not r[0].startswith('sqlite_')]
    
    print("COMPARISON RESULTS:")
    for table in db_tables:
        if table == 'alembic_version':
            continue
        cur.execute(f"PRAGMA table_info({table})")
        db_cols = [r[1] for r in cur.fetchall()]
        
        backup_cols = backup_schema.get(table)
        if backup_cols is None:
            print(f"Table {table} is missing entirely in the backup!")
            continue
            
        missing = [c for c in db_cols if c not in backup_cols]
        if missing:
            print(f"Table {table}: columns missing in backup -> {missing}")

if __name__ == "__main__":
    compare()
