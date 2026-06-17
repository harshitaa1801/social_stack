import os
from phonepe.sdk.pg.payments.v2.standard_checkout_client import StandardCheckoutClient
from phonepe.sdk.pg.env import Env
from phonepe.sdk.pg.common.models.request.meta_info import MetaInfo
from phonepe.sdk.pg.payments.v2.models.request.standard_checkout_pay_request import StandardCheckoutPayRequest
from phonepe.sdk.pg.subscription.v2.subscription_client import SubscriptionClient
from phonepe.sdk.pg.common.models.request.pg_payment_request import PgPaymentRequest
from phonepe.sdk.pg.subscription.v2.models.request.amount_type import AmountType
from phonepe.sdk.pg.subscription.v2.models.request.auth_workflow_type import AuthWorkflowType
from phonepe.sdk.pg.subscription.v2.models.request.frequency import Frequency

from uuid import uuid4
from django.utils import timezone
import time


client_secret = os.getenv("PHONEPE_CLIENT_SECRET")
client_id = os.getenv("PHONEPE_CLIENT_ID")
client_version = os.getenv("PHONEPE_CLIENT_VERSION")

env = Env.SANDBOX
should_publish_events = False
client = StandardCheckoutClient.get_instance(client_id=client_id,
                                                    client_secret=client_secret,
                                                    client_version=client_version,
                                                    env=env,
                                                    should_publish_events=should_publish_events)

subscription_client = SubscriptionClient.get_instance(client_id=client_id,
                                                      client_secret=client_secret,
                                                      client_version=client_version,
                                                      env=env,
                                                      should_publish_events=should_publish_events)


def create_payment_order(amount):
    unique_order_id = str(uuid4())
    ui_redirect_url = "https://convoboost.in/payment/success"
    # meta_info = MetaInfo(phone_number=phone_number)
    standard_pay_request = StandardCheckoutPayRequest.build_request(merchant_order_id=unique_order_id,
                                                                    amount=amount,
                                                                    redirect_url=ui_redirect_url,
                                                                    # meta_info=meta_info
                                                                    )
    standard_pay_response = client.pay(standard_pay_request)
    print("Standard pay response: ", standard_pay_response)
    checkout_page_url = standard_pay_response.redirect_url

    return {
        "order_id": unique_order_id,
        "checkout_page_url": checkout_page_url
    }




def create_subscription(amount: int):
    merchant_order_id = str(uuid4())
    merchant_subscription_id = str(uuid4())
    auth_workflow_type = AuthWorkflowType.TRANSACTION
    amount_type = AmountType.FIXED
    frequency = Frequency.MONTHLY
    merchant_callback_scheme = "https://convoboost.in/payment_callback"

    setup_request = PgPaymentRequest.build_subscription_setup_upi_intent(
        merchant_order_id=merchant_order_id,
        merchant_subscription_id=merchant_subscription_id,
        amount=amount,
        # device_os=device_os,
        merchant_callback_scheme=merchant_callback_scheme,
        target_app="PHONEPE",
        auth_workflow_type=auth_workflow_type,
        subscription_expire_at=int(time.time() * 1000) + 1000000,
        amount_type=amount_type,
        frequency=frequency,
        order_expire_at=int(time.time() * 1000) + 1000000,
        max_amount=amount
    )
    
    setup_response = subscription_client.setup(setup_request)
    intent_url = setup_response.intent_url

    return {
        "order_id": setup_response.order_id,
        "intent_url": intent_url,
        "merchant_order_id": merchant_order_id
    }



