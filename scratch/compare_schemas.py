import sqlite3

def compare():
    conn_ref = sqlite3.connect('tutortrack.db')
    cur_ref = conn_ref.cursor()
    
    conn_test = sqlite3.connect('scratch/drift_test.db')
    cur_test = conn_test.cursor()
    
    cur_ref.execute("SELECT name FROM sqlite_master WHERE type='table'")
    ref_tables = [r[0] for r in cur_ref.fetchall() if not r[0].startswith('sqlite_')]
    
    diffs = {}
    for table in ref_tables:
        cur_ref.execute(f"PRAGMA table_info({table})")
        ref_cols = {r[1]: (r[2], r[3]) for r in cur_ref.fetchall()} # name -> (type, notnull)
        
        try:
            cur_test.execute(f"PRAGMA table_info({table})")
            test_cols = {r[1]: (r[2], r[3]) for r in cur_test.fetchall()}
        except sqlite3.OperationalError:
            test_cols = {}
            
        missing = []
        for col, (coltype, notnull) in ref_cols.items():
            if col not in test_cols:
                missing.append((col, coltype, notnull))
        if missing:
            diffs[table] = missing
            
    print("MISSING TABLES / COLUMNS COMPARED TO FULL SCHEMA:")
    for table, cols in diffs.items():
        print(f"\nTable: {table}")
        for col, coltype, notnull in cols:
            print(f"  - Column: {col}, Type: {coltype}, NotNull: {notnull}")

if __name__ == "__main__":
    compare()
