"""
Quick CLI utility to verify database connectivity.

Run with:
    python check_db.py
"""

import asyncio
from sqlalchemy import text
from app.core.database import AsyncSessionLocal
from app.core.config import settings


async def check():
    print(f"Connecting to database...")
    print(f"URL: {settings.DATABASE_URL.split('@')[-1]}")  # prints host/db without exposing password
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                text("SELECT current_database(), current_user, version();")
            )
            row = result.fetchone()
            print("\n[SUCCESS] Database connection is ACTIVE!")
            print(f"  - Database : {row[0]}")
            print(f"  - User     : {row[1]}")
            print(f"  - Engine   : {row[2].split(',')[0]}")
    except Exception as e:
        print(f"\n[FAILED] Could not connect to database:")
        print(f"  Error: {e}")


if __name__ == "__main__":
    asyncio.run(check())
