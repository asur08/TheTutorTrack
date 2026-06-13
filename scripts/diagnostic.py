#!/usr/bin/env python3
import os
import re
import psycopg2

def main():
    env_path = '/opt/tutortrack/.env'
    if not os.path.exists(env_path):
        print(f"Error: env file not found at {env_path}")
        return

    with open(env_path) as f:
        content = f.read()
    
    env = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '=' in line:
            key, val = line.split('=', 1)
            env[key.strip()] = val.strip()

    db_url = env.get('DATABASE_URL')
    if not db_url:
        print("Error: DATABASE_URL not set in .env")
        return

    if db_url.startswith('postgres://'):
        db_url = db_url.replace('postgres://', 'postgresql://', 1)

    print(f"Connecting to database...")
    try:
        conn = psycopg2.connect(db_url)
        cur = conn.cursor()
        
        # 1. Active Queries
        cur.execute('''
            SELECT pid, age(clock_timestamp(), query_start), usename, state, query
            FROM pg_stat_activity
            WHERE state != 'idle' AND query NOT LIKE '%pg_stat_activity%'
            ORDER BY age DESC
        ''')
        print('\n=== ACTIVE QUERIES ===')
        rows = cur.fetchall()
        for row in rows:
            print(f"PID: {row[0]} | Age: {row[1]} | User: {row[2]} | State: {row[3]}")
            print(f"Query: {row[4]}")
            print("-" * 50)
        if not rows:
            print("No active queries.")

        # 2. Blocked Locks
        cur.execute('''
            SELECT
                blocked_locks.pid     AS blocked_pid,
                blocked_activity.usename  AS blocked_user,
                blocking_locks.pid    AS blocking_pid,
                blocking_activity.usename AS blocking_user,
                blocked_activity.query    AS blocked_statement,
                blocking_activity.query   AS blocking_statement
            FROM  pg_catalog.pg_locks         blocked_locks
            JOIN pg_catalog.pg_stat_activity blocked_activity ON blocked_activity.pid = blocked_locks.pid
            JOIN pg_catalog.pg_locks         blocking_locks 
                ON blocking_locks.locktype = blocked_locks.locktype
                AND blocking_locks.database IS NOT DISTINCT FROM blocked_locks.database
                AND blocking_locks.relation IS NOT DISTINCT FROM blocked_locks.relation
                AND blocking_locks.page IS NOT DISTINCT FROM blocked_locks.page
                AND blocking_locks.tuple IS NOT DISTINCT FROM blocked_locks.tuple
                AND blocking_locks.virtualxid IS NOT DISTINCT FROM blocked_locks.virtualxid
                AND blocking_locks.transactionid IS NOT DISTINCT FROM blocked_locks.transactionid
                AND blocking_locks.classid IS NOT DISTINCT FROM blocked_locks.classid
                AND blocking_locks.objid IS NOT DISTINCT FROM blocked_locks.objid
                AND blocking_locks.objsubid IS NOT DISTINCT FROM blocked_locks.objsubid
                AND blocking_locks.pid != blocked_locks.pid
            JOIN pg_catalog.pg_stat_activity blocking_activity ON blocking_activity.pid = blocking_locks.pid
            WHERE NOT blocked_locks.granted;
        ''')
        print('\n=== BLOCKED LOCKS ===')
        blocked = cur.fetchall()
        for row in blocked:
            print(f"Blocked PID: {row[0]} ({row[1]}) <--- Blocking PID: {row[2]} ({row[3]})")
            print(f"Blocked statement: {row[4]}")
            print(f"Blocking statement: {row[5]}")
            print("-" * 50)
        if not blocked:
            print("No blocked locks.")

    except Exception as e:
        print(f"Database query failed: {e}")

if __name__ == '__main__':
    main()
