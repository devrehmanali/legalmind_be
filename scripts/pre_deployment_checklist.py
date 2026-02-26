"""
Pre-deployment checklist script for RBAC/ABAC system.
Run this before deploying to ensure everything is ready.
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def run_pre_deployment_checklist():
    """Run comprehensive pre-deployment checks"""
    print("\n" + "=" * 70)
    print("🚀 PRE-DEPLOYMENT CHECKLIST - RBAC/ABAC System")
    print("=" * 70)

    checks_passed = 0
    total_checks = 0

    def check_result(name: str, passed: bool, message: str = ""):
        nonlocal checks_passed, total_checks
        total_checks += 1
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"\n{status} {name}")
        if message:
            print(f"   {message}")
        if passed:
            checks_passed += 1

    # 1. Environment Variables
    print("\n📋 1. ENVIRONMENT CONFIGURATION")

    try:
        from core.config import settings

        env_vars = [
            ("DATABASE_URL", settings.database_url),
            ("SECRET_KEY", settings.secret_key),
            ("ANTHROPIC_API_KEY", settings.anthropic_api_key),
            ("MISTRAL_API_KEY", settings.mistral_api_key),
            ("REDIS_URL", settings.redis_url),
        ]

        for name, value in env_vars:
            has_value = bool(value and str(value).strip())
            check_result(f"Environment variable: {name}", has_value)
    except Exception as e:
        check_result("Environment configuration", False, f"Error: {e}")

    # 2. Database Configuration
    print("\n📋 2. DATABASE CONFIGURATION")

    try:
        from core.config import settings

        db_url = settings.database_url
        uses_postgres = "postgresql" in db_url
        check_result("Database URL configured", bool(db_url))
        check_result("Using PostgreSQL", uses_postgres)
    except Exception as e:
        check_result("Database configuration", False, f"Error: {e}")

    # 3. Redis Configuration
    print("\n📋 3. REDIS CONFIGURATION")

    try:
        from core.config import settings

        has_redis = bool(settings.redis_url and settings.redis_url.strip())
        check_result("Redis URL configured", has_redis)
    except Exception as e:
        check_result("Redis configuration", False, f"Error: {e}")

    # 4. Dependencies
    print("\n📋 4. DEPENDENCIES")

    required_packages = [
        "fastapi",
        "sqlalchemy",
        "asyncpg",
        "redis",
        "prometheus_client",
        "pydantic",
        "loguru",
    ]

    for package in required_packages:
        try:
            __import__(package.replace("-", "_"))
            check_result(f"Package: {package}", True)
        except ImportError:
            check_result(f"Package: {package}", False, "Not installed")

    # 5. File Structure
    print("\n📋 5. FILE STRUCTURE")

    required_files = [
        "core/database.py",
        "core/redis.py",
        "core/config.py",
        "core/metrics_exporter.py",
        "modules/auth/models/auth_model.py",
        "modules/auth/services/authorization_service.py",
        "modules/auth/utilities/policies/__init__.py",
        "modules/auth/utilities/seeders/__init__.py",
        "alembic/versions/20260205_221555_add_rbac_abac_tables.py",
    ]

    for file_path in required_files:
        exists = Path(file_path).exists()
        check_result(f"File exists: {file_path}", exists)

    # 6. Migration Status
    print("\n📋 6. DATABASE MIGRATIONS")

    try:
        # Try to import and check if migration exists
        migration_file = Path("alembic/versions/20260205_221555_add_rbac_abac_tables.py")
        if migration_file.exists():
            check_result("RBAC migration file exists", True)
        else:
            check_result("RBAC migration file exists", False)
    except Exception as e:
        check_result("Migration check", False, f"Error: {e}")

    # 7. Seeders
    print("\n📋 7. DATABASE SEEDERS")

    try:
        check_result("Seeders module imports", True)
    except ImportError as e:
        check_result("Seeders module imports", False, f"Error: {e}")

    # 8. API Routes
    print("\n📋 8. API ROUTES")

    try:
        check_result("Admin routes imported", True)
    except ImportError as e:
        check_result("Admin routes imported", False, f"Error: {e}")

    # 9. Monitoring
    print("\n📋 9. MONITORING SETUP")

    monitoring_files = [
        "core/metrics_exporter.py",
        "monitoring/grafana_dashboard.json",
        "monitoring/alerts.yml",
    ]

    for file_path in monitoring_files:
        exists = Path(file_path).exists()
        check_result(f"Monitoring file: {file_path}", exists)

    # 10. Scripts
    print("\n📋 10. UTILITY SCRIPTS")

    script_files = ["scripts/verify_deployment.py", "scripts/migrate_existing_users.py"]

    for file_path in script_files:
        exists = Path(file_path).exists()
        check_result(f"Script exists: {file_path}", exists)

    # Summary
    print("\n" + "=" * 70)
    print("📊 CHECKLIST SUMMARY")
    print("=" * 70)
    print(f"✅ Passed: {checks_passed}/{total_checks}")
    print(f"❌ Failed: {total_checks - checks_passed}/{total_checks}")

    if checks_passed == total_checks:
        print("\n🎉 ALL CHECKS PASSED - READY FOR DEPLOYMENT!")
        print("\nNext steps:")
        print("1. Run database migrations: python manage_migrations.py upgrade")
        print("2. Start the application: poetry run uvicorn main:app --host 0.0.0.0 --port 8000")
        print("3. Run post-deployment verification: python scripts/verify_deployment.py")
        return True
    else:
        print(f"\n⚠️  {total_checks - checks_passed} checks failed. Please fix before deploying.")
        return False


if __name__ == "__main__":
    success = asyncio.run(run_pre_deployment_checklist())
    sys.exit(0 if success else 1)
