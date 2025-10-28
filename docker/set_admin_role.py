import sys
import asyncio
from infrastructure.repository.db import Database

async def main():
    admin_id = int(sys.argv[1])
    role = sys.argv[2]
    db = Database()
    await db.ensure_connection()
    ok = await db.curate_admin(admin_id, role)
    await db.shutdown()
    print('OK' if ok else 'FAIL')

if __name__ == '__main__':
    asyncio.run(main()) 