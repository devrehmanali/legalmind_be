"""
Centralized seeder exports.
All seeders can be imported from this module.
"""

from .auth_seeders import AuthSeeder, seed_admin_account
from .base_seeder import BaseSeeder
from .permission_seeders import PermissionSeeder, RoleSeeder, seed_permissions_and_roles

__all__ = [
    # Base
    "BaseSeeder",
    # Permission seeders
    "PermissionSeeder",
    "RoleSeeder",
    "seed_permissions_and_roles",
    # Auth seeders
    "AuthSeeder",
    "seed_admin_account",
]


# Main seeder orchestrator
async def run_all_seeders(db):
    """
    Run all seeders in correct order.
    Call this in main.py on startup.
    """
    from loguru import logger

    logger.info("🌱 Running all database seeders...")

    try:
        # 1. Seed permissions and roles
        await seed_permissions_and_roles(db)

        # 2. Seed admin account
        admin_creds = await seed_admin_account(db)

        # 3. Seed demo users (partner, associate)
        try:
            from .auth_seeders import AuthSeeder

            demo = await AuthSeeder.seed_partner_and_associate(db)
            logger.info(f"Demo users seeded: {demo}")
        except Exception as e:
            logger.warning(f"Failed to seed demo users: {e}")

        # 4. Seed sample documents for demo users
        try:
            from sqlalchemy import select

            # find partner user id
            from modules.auth.models.auth_model import User
            from modules.documents.utilities.document_seeder import DocumentSeeder

            res = await db.execute(select(User).where(User.email == "partner@example.com"))
            partner = res.scalar_one_or_none()
            if partner:
                await DocumentSeeder.seed_sample_document(db, owner_id=partner.id)
        except Exception as e:
            logger.warning(f"Failed to seed sample documents: {e}")

        logger.success("✅ All seeders completed successfully!")
        return admin_creds

    except Exception as e:
        logger.error(f"❌ Seeder execution failed: {str(e)}")
        raise
