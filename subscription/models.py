from django.db import models
from django.utils import timezone

# Create your models here.
class SubscriptionFeature(models.Model):
    """
    Defines individual features that can be part of a subscription plan.
    This allows for more granular control over what each plan includes.
    """
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return self.name
    
    class Meta:
        db_table = 'subscription_feature'


class SubscriptionPlan(models.Model):
    """
    Defines the different subscription tiers you offer (e.g., Free, Pro, Business).
    """
    name = models.CharField(max_length=100, unique=True)
    display_name = models.CharField(max_length=150)
    monthly_price = models.IntegerField(default=0)
    features = models.ManyToManyField(SubscriptionFeature, blank=True, related_name='subscription_plans')
    num_of_account = models.IntegerField(default=1, help_text="Number of Instagram accounts allowed.")
    

    # max_automations = models.PositiveIntegerField(default=5, help_text="Maximum number of automations allowed.")
    # max_messages_per_month = models.PositiveIntegerField(default=1000, help_text="Monthly message limit.")
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} - ₹{self.monthly_price}/month"
    
    class Meta:
        db_table = 'subscription_plan'


class Subscription(models.Model):
    """
    Represents an Instagram account's subscription to a particular plan.
    Each Instagram account can have its own subscription.
    This model tracks the start and end dates of the subscription.
    """

    class SubscriptionStatus(models.TextChoices):
        TRIALING = 'TRIALING', 'Trialing'
        ACTIVE = 'ACTIVE', 'Active'
        PAST_DUE = 'PAST_DUE', 'Past Due' # Payment failed, in grace period
        CANCELED = 'CANCELED', 'Canceled' # Access revoked
        UNPAID = 'UNPAID', 'Unpaid'       # Final payment failed, access revoked

    # Primary relationship: Subscription belongs to Instagram account
    instagram_account = models.ForeignKey('automations.InstagramAccount', on_delete=models.CASCADE, related_name='subscriptions')

    # Keep user for backward compatibility and payment tracking (nullable)
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='subscriptions', null=True, blank=True)

    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.CASCADE, related_name='subscriptions')
    pg_subscription_id = models.CharField(max_length=255, unique=True, null=True)
    custom_subscription_id = models.CharField(max_length=255, unique=True, null=True)

    status = models.CharField(
        max_length=20,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.TRIALING
    )

    # The start and end of the current billing period, managed via webhooks
    current_period_start = models.DateField()
    current_period_end = models.DateField()

    # Set to true if the user cancels but their plan is valid until the period ends.
    cancel_at_period_end = models.BooleanField(default=False)
    
    # Timestamp for when the subscription was definitively canceled.
    canceled_at = models.DateTimeField(null=True, blank=True)

    is_free_trial = models.BooleanField(default=False)
    remarks = models.JSONField(default=dict)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_active(self):
        """
        Property to get the calculated active status.
        """
        now = timezone.now().date()
        
        # Check if subscription has started
        has_started = self.current_period_start <= now
        
        # Check if subscription has not expired
        has_not_expired = self.current_period_end > now
        
        # Return True only if all conditions are met
        return has_started and has_not_expired

    def days_remaining(self):
        """
        Calculate how many days are remaining in the subscription.
        Returns None if subscription has no end date.
        Returns 0 if expired.
        """
        now = timezone.now().date()
        if now > self.current_period_end:
            return 0
        
        remaining = self.current_period_end - now
        return remaining.days

    def __str__(self):
        if self.instagram_account:
            return f"{self.instagram_account.instagram_username} - {self.plan.name}"
        elif self.user:
            return f"{self.user.username} - {self.plan.name}"
        return f"Subscription {self.id} - {self.plan.name}"
    
    class Meta:
        db_table = 'subscription'



class Payment(models.Model):
    """
    Logs every individual payment transaction from the payment gateway.
    """
    class PaymentStatus(models.TextChoices):
        INITIATED = 'INITIATED', 'Initiated'
        PAID = 'PAID', 'Paid'
        FAILED = 'FAILED', 'Failed'

    user = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, related_name='payments')
    subscription = models.ForeignKey(Subscription, on_delete=models.SET_NULL, null=True, blank=True, related_name='payments')

    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.SET_NULL, null=True, related_name='payments')    

    # ID of the charge/payment intent from the payment provider (e.g., Stripe's pi_xxxx)
    pg_transaction_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    pg_custom_order_id = models.CharField(max_length=255)  # Custom Order ID from payment gateway
    
    amount = models.IntegerField() # Store amount in the smallest currency unit, e.g., paise/cents
    currency = models.CharField(max_length=3, default='inr')
    
    status = models.CharField(max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.INITIATED)
    
    paid_at = models.DateTimeField(null=True, blank=True) # Timestamped on success webhook
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Payment {self.id} for {self.user.username} - {self.status}"
    
    class Meta:
        db_table = 'payment'