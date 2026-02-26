"""
Seeders for auth-specific data (admin user, default roles for new users).
"""

import secrets
import string
from typing import Dict

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.security import get_password_hash
from modules.auth.models.auth_model import Role, User, UserRole
from modules.auth.utilities.constants import AdminDefaults, RoleType

from .base_seeder import BaseSeeder


class AuthSeeder(BaseSeeder):
    """Seeder for authentication-related data"""

    @staticmethod
    def generate_secure_password(length: int = 16) -> str:
        """Generate a cryptographically secure random password"""
        alphabet = string.ascii_letters + string.digits + string.punctuation
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        return password

    @staticmethod
    async def seed_admin_user(db: AsyncSession) -> tuple[User, str]:
        """
        Create or get the default admin user.
        Returns (user, password) where password is only set if newly created.
        """
        logger.info("Seeding admin user...")

        # Check if admin exists
        query = select(User).where(User.email == AdminDefaults.EMAIL)
        result = await db.execute(query)
        admin_user = result.scalar_one_or_none()

        if admin_user:
            logger.info(f"Admin user already exists: {AdminDefaults.EMAIL}")
            return admin_user, ""

        # Load admin password from env if provided, otherwise generate one
        env_password = settings.admin_default_password
        if env_password:
            plain_password = env_password
        else:
            plain_password = AuthSeeder.generate_secure_password()

        # Always store hashed password
        hashed_password = get_password_hash(plain_password)

        # Create admin user
        admin_user = User(
            email=AdminDefaults.EMAIL,
            full_name=AdminDefaults.DISPLAY_NAME,
            hashed_password=hashed_password,
            is_active=True,
            is_superuser=True,
            metadata_={"created_by": "system_seeder"},
        )
        db.add(admin_user)
        await db.commit()
        await db.refresh(admin_user)

        logger.success(f"Created admin user: {AdminDefaults.EMAIL}")
        logger.warning(f"Admin password: {plain_password}")
        logger.warning("SAVE THIS PASSWORD - It will not be shown again!")

        return admin_user, plain_password

    @staticmethod
    async def assign_admin_role(db: AsyncSession, user: User):
        """
        Assign admin role to a user (idempotent).
        Prevents duplicate role assignments using DB unique constraint.
        """
        # Get admin role
        query = select(Role).where(Role.name == RoleType.ADMIN)
        result = await db.execute(query)
        admin_role = result.scalar_one_or_none()

        if not admin_role:
            logger.error("Admin role not found! Run permission seeder first.")
            raise ValueError("Admin role not found")

        # Use ensure_relationship to prevent duplicates
        user_role = await BaseSeeder.ensure_relationship(
            db=db,
            parent_instance=user.id,
            child_instance=admin_role.id,
            relationship_table=UserRole,
            parent_fk="user_id",
            child_fk="role_id",
            additional_fields={
                "assigned_by": user.id,  # Self-assigned
                "metadata_": {"assigned_by": "system_seeder"},
            },
        )

        return user_role

    @staticmethod
    async def assign_default_user_role(db: AsyncSession, user: User):
        """
        Assign default 'user' role to a newly registered user (idempotent).
        Prevents duplicate role assignments using DB unique constraint.
        """
        # Get user role
        query = select(Role).where(Role.name == RoleType.USER)
        result = await db.execute(query)
        user_role = result.scalar_one_or_none()

        if not user_role:
            logger.error("User role not found! Run permission seeder first.")
            raise ValueError("User role not found")

        # Use ensure_relationship to prevent duplicates
        assignment = await BaseSeeder.ensure_relationship(
            db=db,
            parent_instance=user.id,
            child_instance=user_role.id,
            relationship_table=UserRole,
            parent_fk="user_id",
            child_fk="role_id",
            additional_fields={
                "assigned_by": user.id,  # Self-assigned for registration
                "metadata_": {"assigned_on": "registration"},
            },
        )

        logger.info(f"Assigned default user role to user {user.id}")
        return assignment

    @staticmethod
    async def seed_partner_and_associate(db: AsyncSession) -> dict:
        """Seed Partner and Associate demo users and assign roles."""
        from modules.auth.utilities.constants import RoleType

        demo_users = [
            {"email": "partner@example.com", "full_name": "Partner Demo", "role": RoleType.PARTNER},
            {
                "email": "associate@example.com",
                "full_name": "Associate Demo",
                "role": RoleType.ASSOCIATE,
            },
        ]

        created = {}

        for u in demo_users:
            query = select(User).where(User.email == u["email"])
            result = await db.execute(query)
            user = result.scalar_one_or_none()

            if not user:
                # create with a default password (dev only)
                pwd = AuthSeeder.generate_secure_password(12)
                user = User(
                    email=u["email"],
                    full_name=u["full_name"],
                    hashed_password=get_password_hash(pwd),
                    is_active=True,
                    metadata_={"seeded": True},
                )
                db.add(user)
                await db.commit()
                await db.refresh(user)
                created[u["email"]] = pwd
            else:
                created[u["email"]] = "*** already exists ***"

            # assign role - look up role model by name
            from modules.auth.models.auth_model import Role

            rquery = select(Role).where(Role.name == u["role"])
            rres = await db.execute(rquery)
            role_model = rres.scalar_one_or_none()
            if role_model:
                await AuthSeeder.ensure_relationship(
                    db=db,
                    parent_instance=user.id,
                    child_instance=role_model.id,
                    relationship_table=UserRole,
                    parent_fk="user_id",
                    child_fk="role_id",
                    additional_fields={"assigned_by": user.id, "metadata_": {"seeded": True}},
                )

        logger.success("Seeded partner and associate demo users")
        return created


async def seed_admin_account(db: AsyncSession) -> Dict[str, str]:
    """
    Seed the admin account and return credentials.
    Returns dict with email and password (if newly created).
    """
    logger.info("=" * 60)
    logger.info("Seeding admin account...")
    logger.info("=" * 60)

    try:
        # Create admin user
        admin_user, password = await AuthSeeder.seed_admin_user(db)

        # Assign admin role
        await AuthSeeder.assign_admin_role(db, admin_user)

        credentials = {
            "email": admin_user.email,
            "password": password if password else "*** Already exists ***",
        }

        logger.success("=" * 60)
        logger.success("Admin account seeding completed!")
        logger.success(f"Email: {credentials['email']}")
        if password:
            logger.success(f"Password: {credentials['password']}")
        logger.success("=" * 60)

        return credentials

    except Exception as e:
        logger.error(f"Error seeding admin account: {str(e)}")
        await db.rollback()
        raise
