from .models import Payment, Subscription, SubscriptionPlan
from automations.models import UserProfile
from django.utils import timezone
from datetime import timedelta


def get_active_subscription(instagram_account):
    """
    Get active subscription for an Instagram account.

    Args:
        instagram_account: InstagramAccount instance

    Returns:
        Subscription instance or None
    """
    try:
        now = timezone.now().date()

        subscription = Subscription.objects.filter(
            instagram_account=instagram_account,
            current_period_start__lte=now,
            current_period_end__gt=now
        ).select_related('plan').first()

        return subscription
    except Exception as e:
        print("Error occurred while fetching active subscription: ", e)
        return None
    

def handle_subscription_setup(event_payload):
    merchant_order_id = event_payload.get('merchantOrderId')

    try:
        payment = Payment.objects.get(pg_custom_order_id=merchant_order_id)
    except Payment.DoesNotExist:
        print("Payment not found for merchant_order_id: ", merchant_order_id)
        return
    
    if payment.status == Payment.PaymentStatus.PAID:
        print("Payment already marked as PAID for order id: ", merchant_order_id)
        return
    
    subscription = Subscription.objects.create(
        user=payment.user,
        plan=payment.plan,
        current_period_start=timezone.now().date(),
        current_period_end=(timezone.now() + timedelta(days=30)).date(),  # Assuming a 30-day subscription period
        status=Subscription.SubscriptionStatus.ACTIVE,
        pg_subscription_id=event_payload.get('paymentFlow', {}).get('subscriptionId'),
        custom_subscription_id=event_payload.get('paymentFlow', {}).get('merchantSubscriptionId')
    )

    payment.subscription = subscription
    payment.status = Payment.PaymentStatus.PAID
    
    payment_details = event_payload.get('paymentDetails', [])
    if payment_details:
        payment.pg_transaction_id = payment_details[0].get('transactionId')

    payment.paid_at = timezone.now()
    payment.save()


def handle_recurring_payment(event_payload):
    merchant_subscription_id = event_payload.get('paymentFlow', {}).get('merchantSubscriptionId')

    try:
        subscription = Subscription.objects.get(custom_subscription_id=merchant_subscription_id)
    except Subscription.DoesNotExist:
        print("Subscription not found for merchant_subscription_id: ", merchant_subscription_id)
        return
    
    Payment.objects.create(
        user=subscription.user,
        subscription=subscription,
        plan=subscription.plan,
        pg_custom_order_id=event_payload.get('merchantOrderId'),
        pg_transaction_id=event_payload.get('paymentDetails', [])[0].get('transactionId'),
        amount=event_payload.get('paymentDetails', [])[0].get('amount'),
        status=Payment.PaymentStatus.PAID,
        paid_at=timezone.now()
    )

    print("Created payment for recurring subscription: ", merchant_subscription_id)

    subscription.current_period_start = timezone.now().date()
    subscription.current_period_end = (timezone.now() + timedelta(days=30)).date()
    subscription.status = Subscription.SubscriptionStatus.ACTIVE
    subscription.save()

    print("Updated subscription period for: ", merchant_subscription_id)