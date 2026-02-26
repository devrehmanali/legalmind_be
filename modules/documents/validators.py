"""Document API validators and constraints."""

from typing import Optional

ALLOWED_CONTENT_TYPES = {
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
}

MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
MIN_FILE_SIZE = 1024  # 1KB


class DocumentValidator:
    """Validator for document uploads."""

    @staticmethod
    def validate_content_type(content_type: Optional[str]) -> bool:
        """Check if content type is allowed."""
        if not content_type:
            return False
        return content_type in ALLOWED_CONTENT_TYPES

    @staticmethod
    def validate_file_size(size: Optional[int]) -> bool:
        """Check if file size is within limits."""
        if not size:
            return False
        return MIN_FILE_SIZE <= size <= MAX_FILE_SIZE

    @staticmethod
    def validate_filename(filename: str) -> bool:
        """Check if filename is valid."""
        if not filename or len(filename) > 512:
            return False
        # Disallow path traversal
        return ".." not in filename and "/" not in filename and "\\" not in filename

    @staticmethod
    def validate_document_upload(
        filename: str,
        content_type: Optional[str],
        size: Optional[int],
    ) -> tuple[bool, Optional[str]]:
        """
        Validate complete document upload.

        Returns:
            (is_valid, error_message)
        """
        if not DocumentValidator.validate_filename(filename):
            return False, "Invalid filename"

        if not DocumentValidator.validate_content_type(content_type):
            return (
                False,
                f"Content type not allowed. Allowed types: {', '.join(ALLOWED_CONTENT_TYPES.keys())}",
            )

        if not DocumentValidator.validate_file_size(size):
            return (
                False,
                f"File size must be between {MIN_FILE_SIZE / 1024:.0f}KB and {MAX_FILE_SIZE / 1024 / 1024:.0f}MB",
            )

        return True, None
