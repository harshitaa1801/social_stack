# convoboost/automations/models.py

from django.db import models
from django.contrib.auth.models import User
import uuid

# We will use a library like 'django-cryptography' to encrypt sensitive data.
# For now, we'll use a TextField and add a comment as a reminder.

# ==============================================================================
# 1. CORE USER & SUBSCRIPTION MODELS
# These models handle the users of your platform (the influencers) and their
# subscription status.
# ==============================================================================


class UserProfile(models.Model):
    """
    Extends the default Django User model to store application-specific info.
    This represents your customers (the influencers).
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    # subscription_plan = models.ForeignKey(SubscriptionPlan, on_delete=models.SET_NULL, null=True, blank=True)
    # subscription_active_until = models.DateTimeField(null=True, blank=True)
    # You would store customer IDs from your payment gateway (e.g., Stripe, Razorpay) here.
    payment_gateway_customer_id = models.CharField(max_length=255, blank=True, null=True)
    instagram_accounts = models.ManyToManyField('InstagramAccount', blank=True, related_name='user_profiles')
    instagram_user_id = models.CharField(max_length=255, blank=True, null=True, help_text="The Instagram User ID from Meta Graph API.")
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.user.username

# ==============================================================================
# 2. INSTAGRAM CONNECTION MODELS
# These models store the connection details for each Instagram account a user links.
# ==============================================================================

class FacebookPage(models.Model):
    page_id = models.CharField(max_length=255, unique=True)
    page_name = models.CharField(max_length=255)
    username = models.CharField(max_length=255)
    category = models.CharField(max_length=255, blank=True, null=True)
    user_profile = models.ForeignKey(UserProfile, on_delete=models.CASCADE, related_name='facebook_pages')
    access_token = models.TextField(help_text="Encrypted Page Access Token.")

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'automations_facebook_page'  # Keep the same table name for backward compatibility

    def __str__(self):
        return self.page_name

class InstagramAccount(models.Model):
    """
    Represents a single Instagram Business Account connected by a user.
    A user can connect multiple Instagram accounts.
    """
    facebook_page = models.ForeignKey(FacebookPage, on_delete=models.CASCADE, null=True, blank=True, related_name='instagram_accounts')
    instagram_username = models.CharField(max_length=255)
    instagram_page_id = models.CharField(max_length=255, unique=True, help_text="The Page ID associated with this Instagram account.")
    # IMPORTANT: Access tokens are highly sensitive and MUST be encrypted at rest.
    # Using a library like django-cryptography is recommended.
    page_access_token = models.TextField(help_text="Encrypted Page Access Token.")
    login_type = models.CharField(max_length=50, choices=[
        ('facebook', 'Facebook Login'),
        ('instagram', 'Instagram Login'),
    ], default='facebook')
    profile_picture_url = models.URLField(max_length=500, blank=True, null=True)

    extras = models.JSONField(default=dict, help_text="Any additional metadata or settings for this account.")
    is_active = models.BooleanField(default=True, help_text="Is the connection currently active and receiving webhooks?")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.instagram_username}"


# ==============================================================================
# 3. AUTOMATION LOGIC MODELS
# This is the core of your application, defining the triggers and actions.
# ==============================================================================

class Automation(models.Model):
    """
    A container for a specific automation workflow, like a "Welcome Message" flow.
    """

    TARGET_SCOPE_CHOICES = [
        ('ALL', 'All Posts and Reels'),
        ('SPECIFIC', 'Specific Posts or Reels'),
    ]

    instagram_account = models.ForeignKey(InstagramAccount, on_delete=models.CASCADE, related_name='automations')
    name = models.CharField(max_length=255)
    automation_type = models.CharField(max_length=50, choices=[
        ('INSTA_DM', 'Insta DM'),
        ('COMMENT', 'Comment on Post'),
    ])
    target_scope = models.CharField(
        max_length=20,
        choices=TARGET_SCOPE_CHOICES,
        default='ALL',
        help_text="Apply this automation to all content or only specific posts/reels."
    )
    # Use JSONField to store a list of post/reel IDs, e.g., ["179189103...","179189104..."]
    target_ids = models.JSONField(
        default=list,
        blank=True,
        help_text="List of post/reel IDs if scope is 'Specific'."
    )

    description = models.TextField(blank=True, null=True)
    is_enabled = models.BooleanField(default=False, help_text="Master switch for this entire automation.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"'{self.name}' on {self.instagram_account.instagram_username}"

class Trigger(models.Model):
    """
    Defines what event starts an automation.
    For the MVP, we'll focus on keyword-based triggers.
    """
    TRIGGER_TYPE_CHOICES = [
        ('KEYWORD', 'Keyword Match'),
        ('ANY_MESSAGE', 'Any Message from User'),   
    ]

    automation = models.ForeignKey(Automation, on_delete=models.CASCADE, related_name='triggers')
    trigger_type = models.CharField(max_length=50, choices=TRIGGER_TYPE_CHOICES)
    # For KEYWORD triggers, this field will hold the keywords.
    # Use JSONField to store a list of keywords, e.g., ["price", "cost", "how much"].
    configuration = models.JSONField(default=dict, help_text="e.g., {'keywords': ['price', 'hi'], 'match_type': 'exact'}")

    def __str__(self):
        return f"{self.get_trigger_type_display()} for '{self.automation.name}'"

class Action(models.Model):
    """
    Represents a single step within an automation, like sending a message.
    This model can be extended to handle more complex actions later.
    """
    ACTION_TYPE_CHOICES = [
        ('SEND_MESSAGE', 'Send a Message'),
        ('COMMENT_REPLY', 'Reply to Comment'),
        ('ASK_TO_FOLLOW', 'Ask to Follow'),
        ('ASK_EMAIL', 'Ask for Email'),
        ('FOLLOWUP_MESSAGE', 'Follow-up Message'),
        ('ADD_TAG', 'Add a Tag to User'),
        ('WAIT', 'Wait for a period'),
    ]
    automation = models.ForeignKey(Automation, on_delete=models.CASCADE, related_name='actions')
    action_type = models.CharField(max_length=50, choices=ACTION_TYPE_CHOICES)
    # JSONField is very flexible for storing action-specific details.
    # For SEND_MESSAGE: {'text': 'Hello! Thanks for your message.'}
    # For WAIT: {'duration': 5, 'unit': 'minutes'}
    configuration = models.JSONField(default=dict)
    # `order` determines the sequence of actions in the automation.
    order = models.PositiveIntegerField(default=0, help_text="The execution order of the action (0, 1, 2...)")

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f"Step {self.order}: {self.get_action_type_display()} in '{self.automation.name}'"

# ==============================================================================
# 3.5. AUTOMATION STATE TRACKING MODEL
# This new model is the "memory" of the system. It tracks where each user is
# in a given automation flow.
# ==============================================================================

class AutomationState(models.Model):
    """
    Tracks the current position of a participant within a specific automation flow.
    """
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('PAUSED', 'Paused'), # Used for WAIT actions
        ('COMPLETED', 'Completed'),
    ]
    participant = models.ForeignKey('ConversationParticipant', on_delete=models.CASCADE, related_name='automation_states')
    automation = models.ForeignKey(Automation, on_delete=models.CASCADE, related_name='participant_states')
    current_step_order = models.PositiveIntegerField(default=0, help_text="The 'order' of the next Action to be executed.")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE', db_index=True)  # Added index for status filtering
    scheduled_until = models.DateTimeField(null=True, blank=True, help_text="If paused by a WAIT action, this is when it resumes.")
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, db_index=True)  # Added for timestamp-based queries, nullable for migration

    class Meta:
        indexes = [
            models.Index(fields=['participant', 'status'], name='auto_state_part_sts_idx'),
            models.Index(fields=['automation', 'status'], name='auto_state_auto_sts_idx'),
        ]

    def __str__(self):
        return f"{self.participant} is at step {self.current_step_order} in '{self.automation.name}'"


# ==============================================================================
# 4. CONVERSATION & LOGGING MODELS
# These models track the end-users (people DMing the influencer) and log all
# interactions for analytics and debugging.
# ==============================================================================

class ConversationParticipant(models.Model):
    """
    Represents an end-user who is messaging the influencer's Instagram page or commenting on posts.
    """
    PARTICIPANT_TYPE_CHOICES = [
        ('INSTA_DM', 'Direct Message'),
        ('COMMENT', 'Comment'),
    ]

    instagram_account = models.ForeignKey(InstagramAccount, on_delete=models.CASCADE, related_name='participants')
    # This is the Page-Scoped ID (PSID) from the Meta Graph API for DMs, or Instagram User ID for comments.
    psid = models.CharField(max_length=255, db_index=True)  # Added index for frequent lookups
    participant_type = models.CharField(max_length=10, choices=PARTICIPANT_TYPE_CHOICES, default='INSTA_DM')
    instagram_username = models.CharField(max_length=255, blank=True, null=True, help_text="Username for comment participants")
    # You can store additional info you gather here, like name, tags, etc.
    first_name = models.CharField(max_length=255, blank=True, null=True)
    last_name = models.CharField(max_length=255, blank=True, null=True)
    # A JSONField is great for storing custom tags or fields.
    custom_fields = models.JSONField(default=dict)

    class Meta:
        unique_together = ('instagram_account', 'psid', 'participant_type')
        indexes = [
            models.Index(fields=['instagram_account', 'psid'], name='participant_acct_psid_idx'),
        ]

    def __str__(self):
        return f"{self.get_participant_type_display()} Participant {self.psid} on {self.instagram_account.instagram_username}"

class MessageLog(models.Model):
    """
    Logs every single incoming and outgoing message/comment for history and analytics.
    """
    DIRECTION_CHOICES = [
        ('INBOUND', 'Inbound'),   # From user to page
        ('OUTBOUND', 'Outbound'), # From page to user
    ]

    MESSAGE_TYPE_CHOICES = [
        ('INSTA_DM', 'Direct Message'),
        ('COMMENT', 'Comment'),
        ('COMMENT_REPLY', 'Comment Reply'),
    ]

    participant = models.ForeignKey(ConversationParticipant, on_delete=models.CASCADE, related_name='messages')
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES)
    message_type = models.CharField(max_length=15, choices=MESSAGE_TYPE_CHOICES, default='INSTA_DM')
    message_text = models.TextField()

    # Content-specific fields (null for DMs, populated for comments/replies)
    external_id = models.CharField(max_length=255, blank=True, null=True, db_index=True, help_text="External platform ID (comment ID, story ID, etc.)")  # Added index for duplicate detection

    in_reply_to = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='replies')

    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)  # Added index for time-based queries
    # Store the raw webhook event or API response for debugging.
    raw_data = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['external_id', 'message_type', 'direction'], name='msg_external_lookup_idx'),
            models.Index(fields=['participant', 'timestamp'], name='msg_participant_time_idx'),
        ]

    def __str__(self):
        return f"{self.get_message_type_display()} - {self.direction} at {self.timestamp.strftime('%Y-%m-%d %H:%M')}"
