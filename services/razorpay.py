from datetime import datetime, timedelta

import razorpay
from convoboost.settings import RAZORPAY_API_KEY, RAZORPAY_API_SECRET

class RazorpayService:
    def __init__(self):
        self.api_key = RAZORPAY_API_KEY
        self.api_secret = RAZORPAY_API_SECRET
        self.client = razorpay.Client(auth=(self.api_key, self.api_secret))
    
    def create_subscription(self, rzp_plan_id, subscription_name):
        response = self.client.subscription.create({
            'plan_id': rzp_plan_id,
            'customer_notify': 1,
            'quantity': 1,
            'total_count': 24,
            "expire_by":int((datetime.now() + timedelta(days=1)).timestamp()),
            'notes': {'reason': subscription_name}
            })

        return {
            'id': response['id'], 
            'url': response["short_url"]
        }