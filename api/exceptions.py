from rest_framework.exceptions import APIException


class PlanLimitExceeded(APIException):
    status_code = 400
    default_detail = "Plan limit exceeded."
    default_code = "plan_limit"

    def __init__(self, detail=None):
        if detail is not None:
            self.detail = detail
        else:
            self.detail = {"error": self.default_detail, "display_error": True}


class NoActiveSubscription(APIException):
    status_code = 403
    default_detail = "No active subscription found."
    default_code = "no_subscription"

    def __init__(self, detail=None):
        if detail is not None:
            self.detail = detail
        else:
            self.detail = {"error": self.default_detail, "display_error": True}


class AccountLimitExceeded(APIException):
    status_code = 400
    default_detail = "Account limit exceeded for your current plan."
    default_code = "account_limit"

    def __init__(self, detail=None):
        if detail is not None:
            self.detail = detail
        else:
            self.detail = {"error": self.default_detail, "display_error": True}
