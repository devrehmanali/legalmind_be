"""
Seeders for permissions and roles.
Implements upsert logic for idempotent initialization.
"""

from typing import Dict, List, Tuple

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from modules.auth.models.auth_model import Permission, Role, RolePermission
from modules.auth.utilities.constants import Permissions, RoleDefinitions

from .base_seeder import BaseSeeder


class PermissionSeeder(BaseSeeder):
    """Seed permissions into the database"""

    @staticmethod
    async def seed_all_permissions(db: AsyncSession) -> Dict[str, Permission]:
        """
        Seed all defined permissions.
        Returns dict mapping permission strings to Permission instances.
        """
        logger.info("Seeding permissions...")

        all_perms = Permissions.all_permissions()
        permission_map = {}

        for perm_tuple in all_perms:
            resource, action, scope, description = perm_tuple
            perm_string = Permissions.get_permission_string(perm_tuple)

            permission = await BaseSeeder.upsert_single(
                db=db,
                model=Permission,
                unique_fields={"resource": resource, "action": action, "scope": scope},
                update_fields={"description": description, "is_system": True},
            )
            # store primitive id to avoid ORM attribute access later
            pid = (
                permission.__dict__.get("id")
                if hasattr(permission, "__dict__")
                else getattr(permission, "id")
            )
            permission_map[perm_string] = pid

        logger.success(f"Seeded {len(permission_map)} permissions")
        return permission_map


class RoleSeeder(BaseSeeder):
    """Seed roles and role-permission mappings"""

    @staticmethod
    async def seed_all_roles(
        db: AsyncSession, permission_map: Dict[str, Permission]
    ) -> Dict[str, Role]:
        """
        Seed all defined roles and assign permissions.
        Returns dict mapping role names to Role instances.
        """
        logger.info("Seeding roles...")

        all_roles = RoleDefinitions.all_roles()
        role_map = {}

        for role_def in all_roles:
            # Extract role data
            name = role_def["name"]
            display_name = role_def["display_name"]
            description = role_def["description"]
            priority = role_def["priority"]
            is_system = role_def["is_system"]
            permissions = role_def["permissions"]

            role = await BaseSeeder.upsert_single(
                db=db,
                model=Role,
                unique_fields={"name": name},
                update_fields={
                    "display_name": display_name,
                    "description": description,
                    "priority": priority,
                    "is_system": is_system,
                    "is_active": True,
                },
            )
            role_map[name] = role
            # extract primitive id without triggering lazy loads
            role_id = role.id
            #           (
            #                 role.__dict__.get("id")
            #                 if hasattr(role, "__dict__") and "id" in role.__dict__
            #                 else getattr(role, "id")
            #             )
            # Assign permissions to role (use primitive id)
            await RoleSeeder._assign_permissions_to_role(db, role_id, permissions, permission_map)

        logger.success(f"Seeded {len(role_map)} roles")
        return role_map

    @staticmethod
    async def _assign_permissions_to_role(
        db: AsyncSession,
        role_id: int,
        permissions: List[Tuple],
        permission_map: Dict[str, Permission],
    ):
        """Assign permissions to a role (idempotent)"""
        for perm_tuple in permissions:
            perm_string = Permissions.get_permission_string(perm_tuple)
            permission = permission_map.get(perm_string)

            if not permission:
                logger.warning(f"Permission not found: {perm_string}")
                continue

            await BaseSeeder.ensure_relationship(
                db=db,
                parent_instance=role_id,
                child_instance=permission,
                relationship_table=RolePermission,
                parent_fk="role_id",
                child_fk="permission_id",
            )


async def seed_permissions_and_roles(db: AsyncSession):
    """
    Main seeder function to initialize all permissions and roles.
    Call this on application startup.
    """
    logger.info("=" * 60)
    logger.info("Starting permission and role seeding...")
    logger.info("=" * 60)

    try:
        # Step 1: Seed permissions
        permission_map = await PermissionSeeder.seed_all_permissions(db)

        # Step 2: Seed roles and assign permissions
        role_map = await RoleSeeder.seed_all_roles(db, permission_map)

        logger.success("=" * 60)
        logger.success("Permission and role seeding completed successfully!")
        logger.success(f"Total permissions: {len(permission_map)}")
        logger.success(f"Total roles: {len(role_map)}")
        logger.success("=" * 60)

        return permission_map, role_map

    except Exception as e:
        logger.error(f"Error during seeding: {str(e)}")
        await db.rollback()
        raise
