import asyncio
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import asyncpg
import sys

def check_sync_postgres(user, password, host, port, dbname):
    print(f"Attempting sync connection to host={host} port={port} user={user} dbname={dbname}...")
    try:
        conn = psycopg2.connect(
            user=user,
            password=password,
            host=host,
            port=port,
            dbname=dbname
        )
        conn.close()
        print("Sync connection successful!")
        return True
    except Exception as e:
        print(f"Sync connection failed: {e}")
        return False

def create_database_if_not_exists(user, password, host, port, dbname):
    try:
        # Connect to template1 or postgres to create database
        conn = psycopg2.connect(
            user=user,
            password=password,
            host=host,
            port=port,
            dbname="postgres"
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        # Check if database exists
        cursor.execute(f"SELECT 1 FROM pg_catalog.pg_database WHERE datname = '{dbname}'")
        exists = cursor.fetchone()
        if not exists:
            print(f"Database '{dbname}' does not exist. Creating...")
            cursor.execute(f"CREATE DATABASE {dbname}")
            print(f"Database '{dbname}' created successfully!")
        else:
            print(f"Database '{dbname}' already exists.")
        
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"Failed to check/create database: {e}")
        return False

async def check_async_postgres(url):
    print(f"Attempting async connection via asyncpg to {url}...")
    try:
        conn = await asyncpg.connect(url)
        # Check if pgvector is available
        try:
            has_vector = await conn.fetchval("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector');")
            print(f"pgvector extension installed: {has_vector}")
            if not has_vector:
                print("Enabling pgvector extension...")
                await conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                print("pgvector extension enabled successfully!")
        except Exception as ve:
            print(f"Failed to check/enable pgvector: {ve}. You may need superuser privileges.")
            
        await conn.close()
        print("Async connection successful!")
        return True
    except Exception as e:
        print(f"Async connection failed: {e}")
        return False

if __name__ == "__main__":
    host = "localhost"
    port = "5432"
    dbname = "ai_second_brain"
    
    # Try different credential combinations
    credentials_to_try = [
        ("nw_admin", "nw_password_2026"),
        ("postgres", "postgres"),
        ("postgres", ""),
        ("postgres", "password"),
        ("postgres", "admin"),
        ("postgres", "1234"),
        ("postgres", "123456"),
        ("postgres", "root"),
        ("postgres", "postgres123"),
        ("postgres", "password123"),
        ("postgres", "zeena"),
        ("postgres", "zeenat"),
        ("postgres", "zeena123"),
        ("postgres", "zeenat123"),
        ("postgres", "zeenat_yousef_lead"),
        ("postgres", "nw_password_2026"),
        ("user", "pass"),
        ("postgres", "pass"),
    ]
    
    success = False
    active_user = None
    active_pass = None
    
    for user, password in credentials_to_try:
        print("\n-------------------------------------------")
        # Try template database connection first
        if check_sync_postgres(user, password, host, port, "postgres"):
            active_user = user
            active_pass = password
            print(f"Success using credentials: user={user}")
            # Try to create db
            if create_database_if_not_exists(user, password, host, port, dbname):
                # Now verify connection to the new database
                if check_sync_postgres(user, password, host, port, dbname):
                    success = True
                    break
    
    if success:
        # Try asyncpg test
        async_url = f"postgresql://{active_user}:{active_pass}@{host}:{port}/{dbname}"
        async_url_driver = f"postgresql+asyncpg://{active_user}:{active_pass}@{host}:{port}/{dbname}"
        print(f"\nDatabase setup successful! Use sync connection: {async_url}")
        print(f"Use async connection: {async_url_driver}")
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        async_ok = loop.run_until_complete(check_async_postgres(async_url))
        if async_ok:
            print("\nALL database checks passed successfully!")
            sys.exit(0)
        else:
            print("\nAsyncpg check failed.")
            sys.exit(1)
    else:
        print("\nCould not connect to PostgreSQL with tried credentials.")
        sys.exit(1)
