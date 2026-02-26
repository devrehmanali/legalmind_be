"""
Enforcement audit script to verify permission policies are correctly applied.
Run this to generate a report of all endpoints and their required permissions.
"""

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from loguru import logger

# Configure logging
logger.remove()
logger.add(
    sys.stderr,
    format="<level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
)


class EndpointAudit:
    """Audit enforcement of policies across all endpoints."""

    def __init__(self):
        self.endpoints: List[Dict] = []
        self.summary = {
            "total_endpoints": 0,
            "protected_endpoints": 0,
            "unprotected_endpoints": 0,
            "with_required_permission": 0,
            "without_required_permission": 0,
            "by_module": {},
        }

    def add_endpoint(
        self,
        module: str,
        endpoint: str,
        method: str,
        protected: bool,
        required_permission: Optional[str] = None,
        resource_type: Optional[str] = None,
        scope: str = "unknown",
    ):
        """Add an endpoint to the audit."""
        endpoint_info = {
            "module": module,
            "endpoint": endpoint,
            "method": method,
            "protected": protected,
            "required_permission": required_permission,
            "resource_type": resource_type,
            "scope": scope,
            "status": self._get_status(protected, required_permission),
        }
        self.endpoints.append(endpoint_info)
        self._update_summary(module, protected, required_permission)

    def _get_status(self, protected: bool, required_permission: Optional[str]) -> str:
        """Determine endpoint protection status."""
        if not protected:
            return "⚠️  UNPROTECTED"
        if required_permission:
            return "✅ PROTECTED (with permission)"
        return "⚠️  PROTECTED (without permission)"

    def _update_summary(self, module: str, protected: bool, required_permission: Optional[str]):
        """Update summary statistics."""
        self.summary["total_endpoints"] += 1

        if protected:
            self.summary["protected_endpoints"] += 1
        else:
            self.summary["unprotected_endpoints"] += 1

        if required_permission:
            self.summary["with_required_permission"] += 1
        else:
            self.summary["without_required_permission"] += 1

        if module not in self.summary["by_module"]:
            self.summary["by_module"][module] = {
                "total": 0,
                "protected": 0,
                "with_permission": 0,
            }

        self.summary["by_module"][module]["total"] += 1
        if protected:
            self.summary["by_module"][module]["protected"] += 1
        if required_permission:
            self.summary["by_module"][module]["with_permission"] += 1

    def generate_report(self) -> str:
        """Generate formatted audit report."""
        report = []
        report.append("=" * 100)
        report.append("AUTHORIZATION ENFORCEMENT AUDIT REPORT")
        report.append(f"Generated: {datetime.now().isoformat()}")
        report.append("=" * 100)
        report.append("")

        # Summary statistics
        report.append("SUMMARY")
        report.append("-" * 100)
        report.append(f"Total Endpoints:              {self.summary['total_endpoints']}")
        report.append(f"Protected Endpoints:          {self.summary['protected_endpoints']}")
        report.append(f"Unprotected Endpoints:        {self.summary['unprotected_endpoints']}")
        report.append(f"With Required Permission:     {self.summary['with_required_permission']}")
        report.append(
            f"Without Required Permission:  {self.summary['without_required_permission']}"
        )
        report.append("")

        # Module breakdown
        report.append("BY MODULE")
        report.append("-" * 100)
        for module, stats in sorted(self.summary["by_module"].items()):
            pct_protected = (stats["protected"] / stats["total"] * 100) if stats["total"] > 0 else 0
            pct_permission = (
                (stats["with_permission"] / stats["total"] * 100) if stats["total"] > 0 else 0
            )
            report.append(
                f"{module:20} | Total: {stats['total']:3} | Protected: {stats['protected']:3} ({pct_protected:5.1f}%) | "
                f"Permission: {stats['with_permission']:3} ({pct_permission:5.1f}%)"
            )
        report.append("")

        # Detailed endpoint listing
        report.append("ENDPOINT DETAILS")
        report.append("-" * 100)
        report.append(
            f"{'Module':<15} | {'Method':<6} | {'Endpoint':<50} | {'Status':<25} | {'Permission':<25}"
        )
        report.append("-" * 100)

        for ep in sorted(self.endpoints, key=lambda x: (x["module"], x["method"], x["endpoint"])):
            perm_display = ep["required_permission"] or "NOT SET"
            report.append(
                f"{ep['module']:<15} | {ep['method']:<6} | {ep['endpoint']:<50} | "
                f"{ep['status']:<25} | {perm_display:<25}"
            )

        report.append("=" * 100)
        return "\n".join(report)

    def save_report(self, filepath: Optional[str] = None):
        """Save audit report to file."""
        if filepath is None:
            filepath = "enforcement_audit_report.txt"

        report_text = self.generate_report()
        report_json = {
            "timestamp": datetime.now().isoformat(),
            "summary": self.summary,
            "endpoints": self.endpoints,
        }

        # Save text report
        Path(filepath).write_text(report_text)
        logger.info(f"Report saved to {filepath}")

        # Save JSON report
        json_filepath = filepath.replace(".txt", ".json")
        Path(json_filepath).write_text(json.dumps(report_json, indent=2))
        logger.info(f"JSON report saved to {json_filepath}")

        return filepath


async def run_audit():
    """
    Run the enforcement audit by scanning all route files.
    This is a template - in practice, you'd scan actual route files.
    """
    audit = EndpointAudit()

    # Auth Module
    audit.add_endpoint("auth", "GET /users", "GET", True, "read:user:all", "user", "all")
    audit.add_endpoint("auth", "GET /users/{id}", "GET", True, "read:user:all", "user", "all")
    audit.add_endpoint(
        "auth", "POST /users/{id}/approve", "POST", True, "manage:user:all", "user", "all"
    )
    audit.add_endpoint("auth", "GET /roles", "GET", True, "read:role:all", "role", "all")
    audit.add_endpoint("auth", "POST /roles", "POST", True, "manage:role:all", "role", "all")
    audit.add_endpoint(
        "auth",
        "POST /roles/{id}/permissions/{perm_id}",
        "POST",
        True,
        "manage:role:all",
        "role",
        "all",
    )

    # History Module
    audit.add_endpoint(
        "history",
        "GET /conversations",
        "GET",
        True,
        "read:conversation:owned",
        "conversation",
        "owned",
    )
    audit.add_endpoint(
        "history",
        "POST /conversations",
        "POST",
        True,
        "create:conversation",
        "conversation",
        "owned",
    )
    audit.add_endpoint(
        "history",
        "GET /conversations/{id}",
        "GET",
        True,
        "read:conversation:owned",
        "conversation",
        "owned",
    )
    audit.add_endpoint(
        "history",
        "PUT /conversations/{id}/title",
        "PUT",
        True,
        "update:conversation:owned",
        "conversation",
        "owned",
    )
    audit.add_endpoint(
        "history",
        "DELETE /conversations/{id}",
        "DELETE",
        True,
        "delete:conversation:owned",
        "conversation",
        "owned",
    )
    audit.add_endpoint(
        "history",
        "POST /conversations/quran-search",
        "POST",
        True,
        "create:conversation",
        "conversation",
        "owned",
    )
    audit.add_endpoint(
        "history",
        "POST /conversations/hadith-search",
        "POST",
        True,
        "create:conversation",
        "conversation",
        "owned",
    )

    # Chat Module
    audit.add_endpoint("chat", "POST /", "POST", True, "create:message", "chat", "owned")

    # Research Module
    audit.add_endpoint("research", "POST /quran", "POST", True, "read:audit:all", "research", "all")
    audit.add_endpoint(
        "research", "POST /hadith", "POST", True, "read:audit:all", "research", "all"
    )

    # Agent Module
    audit.add_endpoint("agent", "POST /quran", "POST", True, "read:audit:all", "agent", "all")
    audit.add_endpoint("agent", "POST /hadith", "POST", True, "read:audit:all", "agent", "all")
    audit.add_endpoint("agent", "GET /modes", "GET", False, None, "agent", "public")
    audit.add_endpoint("agent", "GET /scholars", "GET", False, None, "agent", "public")

    # Generate and print report
    logger.info(audit.generate_report())

    # Save report
    audit.save_report("enforcement_audit_report.txt")

    # Print summary
    logger.info("\n✅ Audit complete!")
    logger.info(
        f"   Protected: {audit.summary['protected_endpoints']}/{audit.summary['total_endpoints']}"
    )
    logger.info(
        f"   With Permissions: {audit.summary['with_required_permission']}/{audit.summary['total_endpoints']}"
    )


if __name__ == "__main__":
    asyncio.run(run_audit())
