#!/bin/bash
# Release script for Islamic AI Backend

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Get current version
CURRENT_VERSION=$(python -c "from version import __version__; print(__version__)")

echo -e "${GREEN}Current version: ${CURRENT_VERSION}${NC}"
echo ""

# Ask for new version
echo "Enter new version (MAJOR.MINOR.PATCH):"
read NEW_VERSION

# Validate version format
if ! [[ $NEW_VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo -e "${RED}Error: Invalid version format. Use MAJOR.MINOR.PATCH${NC}"
    exit 1
fi

# Confirm
echo -e "${YELLOW}Releasing version ${NEW_VERSION}${NC}"
echo "This will:"
echo "  1. Update version.py"
echo "  2. Commit changes"
echo "  3. Create git tag v${NEW_VERSION}"
echo "  4. Push to origin"
echo ""
read -p "Continue? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Aborted."
    exit 1
fi

# Update version.py
BUILD_DATE=$(date +%Y.%m.%d)
cat > version.py << EOF
__version__ = "${NEW_VERSION}"
__build__ = "${BUILD_DATE}"
EOF

echo -e "${GREEN}✓ Updated version.py${NC}"

# Check if CHANGELOG.md has been updated
if ! grep -q "\[${NEW_VERSION}\]" CHANGELOG.md; then
    echo -e "${YELLOW}⚠ CHANGELOG.md doesn't mention version ${NEW_VERSION}${NC}"
    echo "Please update CHANGELOG.md before continuing"
    read -p "Press enter when ready..."
fi

# Stage changes
git add version.py CHANGELOG.md

# Commit
git commit -m "chore: bump version to ${NEW_VERSION}"
echo -e "${GREEN}✓ Committed changes${NC}"

# Create tag
git tag -a "v${NEW_VERSION}" -m "Release version ${NEW_VERSION}"
echo -e "${GREEN}✓ Created tag v${NEW_VERSION}${NC}"

# Push
echo "Pushing to origin..."
git push origin main
git push origin "v${NEW_VERSION}"

echo -e "${GREEN}✓ Release ${NEW_VERSION} completed!${NC}"
echo ""
echo "GitHub Actions will now:"
echo "  - Run tests"
echo "  - Build Docker image"
echo "  - Push to ghcr.io"
echo "  - Create GitHub release"
echo ""
echo "Monitor: https://github.com/mzm-moazam/islamic_ai_backend/actions"
