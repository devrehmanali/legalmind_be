"""
Migrate existing users to RBAC system.
Assigns default 'user' role to all existing users.
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger
from sqlalchemy import select

from core.database import async_session
from modules.auth.models.auth_model import User
from modules.auth.utilities.seeders.auth_seeders import AuthSeeder


async def migrate_existing_users():
    """Assign default role to all existing users"""
    async with async_session() as db:
        # Get all users
        result = await db.execute(select(User))
        users = result.scalars().all()

        logger.info(f"Found {len(users)} users to migrate")

        migrated = 0
        errors = 0

        for user in users:
            try:
                # Check if user already has a role
                from modules.auth.services import authorization_service

                roles = await authorization_service.get_user_roles(user.id, db)

                if roles:
                    logger.debug(f"User {user.id} already has roles: {[r.name for r in roles]}")
                    continue

                # Assign default user role
                await AuthSeeder.assign_default_user_role(db, user)
                migrated += 1
                logger.info(f"Migrated user {user.id} ({user.email})")

            except Exception as e:
                errors += 1
                logger.error(f"Failed to migrate user {user.id}: {str(e)}")

        logger.success(f"Migration complete: {migrated} users migrated, {errors} errors")


if __name__ == "__main__":
    asyncio.run(migrate_existing_users())
