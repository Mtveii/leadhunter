

class BillingProvider:
    async def check_quota(self, user_id: int, operation: str) -> bool:
        return True
