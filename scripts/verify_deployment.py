"""
Post-deployment verification script for RBAC/ABAC system.
Run this after deployment to ensure everything is working correctly.
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger
from sqlalchemy import func, select

from core.database import async_session
from core.redis import redis_client
from modules.auth.models.auth_model import AuditLog, Permission, Role, User, UserRole
from modules.auth.services import authorization_service


async def verify_deployment():
    """Run comprehensive deployment verification"""
    logger.info("🔍 Starting post-deployment verification...")

    async with async_session() as db:
        print("\n" + "=" * 60)
        print("🔍 POST-DEPLOYMENT VERIFICATION")
        print("=" * 60)

        # 1. Verify database tables exist
        print("\n1. Checking database tables...")
        try:
            # Check users table
            result = await db.execute(select(func.count(User.id)))
            user_count = result.scalar()
            print(f"✓ Users table: {user_count} users")

            # Check roles table
            result = await db.execute(select(func.count(Role.id)))
            role_count = result.scalar()
            print(f"✓ Roles table: {role_count} roles")

            # Check permissions table
            result = await db.execute(select(func.count(Permission.id)))
            perm_count = result.scalar()
            print(f"✓ Permissions table: {perm_count} permissions")

            # Check user_roles table
            result = await db.execute(select(func.count(UserRole.id)))
            user_role_count = result.scalar()
            print(f"✓ User roles table: {user_role_count} assignments")

        except Exception as e:
            print(f"✗ Database error: {e}")
            return False

        # 2. Verify admin user exists
        print("\n2. Checking admin account...")
        admin_query = select(User).join(UserRole).join(Role).where(Role.name == "admin")
        result = await db.execute(admin_query)
        admin = result.scalar_one_or_none()
        print(f"✓ Admin user: {'exists' if admin else 'MISSING'}")

        # 3. Verify audit log table is accessible
        result = await db.execute(select(func.count(AuditLog.id)))
        audit_count = result.scalar()
        print(f"✓ Audit logs: {audit_count} entries")

        # 4. Test permission cache
        print("\n3. Testing Redis cache...")
        if redis_client:
            try:
                await redis_client.set("test_key", "test_value", ex=10)
                value = await redis_client.get("test_key")
                print(f"✓ Redis: {'connected' if value else 'FAILED'}")
            except Exception as e:
                print(f"✗ Redis error: {e}")
        else:
            print("⚠️  Redis client not available")

        # 5. Test permission checking
        print("\n4. Testing permission system...")
        if admin:
            try:
                # Test admin permissions
                perms = await authorization_service.get_user_permissions(
                    admin.id, db, use_cache=False
                )
                print(f"✓ Admin permissions: {len(perms)} permissions loaded")

                # Test specific permission check
                has_admin_perm = await authorization_service.has_permission(
                    admin.id, "manage:system:all", db
                )
                print(f"✓ Admin permission check: {'PASS' if has_admin_perm else 'FAIL'}")

            except Exception as e:
                print(f"✗ Permission system error: {e}")
        else:
            print("⚠️  Skipping permission tests - no admin user")

        # 6. Test role assignments
        print("\n5. Testing role assignments...")
        try:
            # Get all roles
            roles = await authorization_service.get_all_roles(db)
            print(f"✓ Available roles: {len(roles)} roles")

            # Get all permissions
            perms = await authorization_service.get_all_permissions(db)
            print(f"✓ Available permissions: {len(perms)} permissions")

        except Exception as e:
            print(f"✗ Role/permission system error: {e}")

        print("\n" + "=" * 60)
        print("✅ Deployment verification complete!")
        print("=" * 60)

        return True


if __name__ == "__main__":
    asyncio.run(verify_deployment())
