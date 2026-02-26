from services import email_service


class EmailTokens:
    @staticmethod
    def get_approval_link(user_id: int) -> str:
        token = email_service.generate_approval_token(user_id)
        return f"{token}"

    @staticmethod
    def get_rejection_link(user_id: int) -> str:
        token = email_service.generate_rejection_token(user_id)
        return f"{token}"
