from rest_framework import serializers
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from automations.models import (
    UserProfile, InstagramAccount, Automation,
    Trigger, Action, AutomationState, ConversationParticipant, MessageLog
)
from subscription.models import SubscriptionPlan, Subscription, SubscriptionFeature
from automations.utils import apply_default_action_ordering
from subscription.serializers import SubscriptionFeatureSerializer, SubscriptionSerializer


class UserSerializer(serializers.ModelSerializer):
    """Serializer for User model."""
    
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'date_joined']
        read_only_fields = ['id', 'date_joined']


class RegisterSerializer(serializers.ModelSerializer):
    """Serializer for user registration."""
    
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name', 'password', 'password_confirm']
    
    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError("Password fields didn't match.")
        return attrs
    
    def create(self, validated_data):
        validated_data.pop('password_confirm', None)
        user = User.objects.create_user(**validated_data)
        # Create UserProfile
        UserProfile.objects.create(user=user)
        return user



class UserProfileSerializer(serializers.ModelSerializer):
    """Serializer for UserProfile model - basic user info only.

    Note: Subscription data is now linked to InstagramAccount, not UserProfile.
    Use InstagramAccountSerializer to get subscription information.
    """

    user = UserSerializer(read_only=True)

    class Meta:
        model = UserProfile
        fields = '__all__'


class InstagramAccountSerializer(serializers.ModelSerializer):
    """Serializer for InstagramAccount model."""

    active_subscription = serializers.SerializerMethodField()
    subscription_features = serializers.SerializerMethodField()

    class Meta:
        model = InstagramAccount
        fields = ['id', 'instagram_username', 'profile_picture_url', 'instagram_page_id',
                 'is_active', 'created_at', 'updated_at', 'active_subscription', 'subscription_features']
        read_only_fields = ['id', 'created_at', 'updated_at']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._cached_subscription = None
        self._subscription_fetched = False

    def _get_cached_subscription(self, obj):
        """Get the Instagram account's active subscription with caching."""
        if not self._subscription_fetched:
            from subscription.utils import get_active_subscription
            self._cached_subscription = get_active_subscription(instagram_account=obj)
            self._subscription_fetched = True
        return self._cached_subscription

    def get_active_subscription(self, obj):
        """Get the Instagram account's active subscription details."""
        subscription = self._get_cached_subscription(obj)
        if subscription:
            return SubscriptionSerializer(subscription).data
        return None

    def get_subscription_features(self, obj):
        """Get features with plan-based logic for this Instagram account."""
        from subscription.validators import get_plan_features

        subscription = self._get_cached_subscription(obj)
        plan_name = subscription.plan.name if subscription else 'FREE_TIER'

        plan_features_map = get_plan_features(plan_name)

        core_features = SubscriptionFeature.objects.filter(
            name__in=['dm_automation', 'comment_automation', 'ask_to_follow', 'ask_email']
        )

        features_data = []
        for feature in core_features:
            feature_data = SubscriptionFeatureSerializer(feature).data
            feature_data['is_allowed'] = plan_features_map.get(feature.name, False)
            features_data.append(feature_data)

        return features_data


class TriggerSerializer(serializers.ModelSerializer):
    """Serializer for Trigger model."""
    
    class Meta:
        model = Trigger
        fields = '__all__'
        extra_kwargs = {
            'automation': {'required': False}
        }


class ActionSerializer(serializers.ModelSerializer):
    """Serializer for Action model."""
    
    class Meta:
        model = Action
        fields = '__all__'
        extra_kwargs = {
            'automation': {'required': False}
        }


class AutomationSerializer(serializers.ModelSerializer):
    """Serializer for Automation model."""
    
    instagram_account = InstagramAccountSerializer(read_only=True)
    triggers = TriggerSerializer(many=True, read_only=True)
    actions = ActionSerializer(many=True, read_only=True)
    
    class Meta:
        model = Automation
        fields = '__all__'
        read_only_fields = ['created_at', 'updated_at']


class AutomationCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating and updating automations with nested objects."""
    
    instagram_account_id = serializers.IntegerField(write_only=True, required=True)
    triggers_data = serializers.ListField(
        child=serializers.DictField(),
        write_only=True,
        required=False,
        allow_empty=True
    )
    actions_data = serializers.ListField(
        child=serializers.DictField(),
        write_only=True,
        required=False,
        allow_empty=True
    )
    
    class Meta:
        model = Automation
        fields = [
            'id', 'name', 'automation_type', 'description', 'is_enabled',
            'instagram_account_id', 'triggers_data', 'actions_data',
            'target_scope', 'target_ids'
        ]
    
    def validate_instagram_account_id(self, value):
        """Validate that the instagram account exists and belongs to the user."""
        request = self.context.get('request')
        if not request:
            raise serializers.ValidationError("Request context is required")
        
        if not value:
            raise serializers.ValidationError("Instagram account ID is required")
        try:
            InstagramAccount.objects.get(
                id=value,
                user_profiles__user=request.user
            )
        except InstagramAccount.DoesNotExist:
            raise serializers.ValidationError(
                "Instagram account not found or you do not have permission to access it"
            )
        
        return value
    
    def create(self, validated_data):
        triggers_data = validated_data.pop('triggers_data', [])
        actions_data = validated_data.pop('actions_data', [])
        instagram_account_id = validated_data.pop('instagram_account_id')
        automation_type = validated_data.get('automation_type')
        
        # Get the Instagram account instance
        instagram_account = InstagramAccount.objects.get(id=instagram_account_id)
        
        automation = Automation.objects.create(instagram_account=instagram_account, **validated_data)
        
        # Apply default ordering to actions based on automation type
        ordered_actions_data = apply_default_action_ordering(automation_type, actions_data)
        
        # Create triggers
        for trigger_data in triggers_data:
            # Remove 'automation' key if it exists to avoid conflict
            trigger_data.pop('automation', None)
            Trigger.objects.create(automation=automation, **trigger_data)
        
        # Create actions with proper ordering
        for action_data in ordered_actions_data:
            # Remove 'automation' key if it exists to avoid conflict
            action_data.pop('automation', None)
            Action.objects.create(automation=automation, **action_data)
        
        return automation


class AutomationStateSerializer(serializers.ModelSerializer):
    """Serializer for AutomationState model."""
    
    participant = serializers.StringRelatedField(read_only=True)
    automation = serializers.StringRelatedField(read_only=True)
    
    class Meta:
        model = AutomationState
        fields = '__all__'
        read_only_fields = ['updated_at']


class ConversationParticipantSerializer(serializers.ModelSerializer):
    """Serializer for ConversationParticipant model."""
    
    instagram_account = InstagramAccountSerializer(read_only=True)
    message_count = serializers.SerializerMethodField()
    
    class Meta:
        model = ConversationParticipant
        fields = '__all__'
    
    def get_message_count(self, obj):
        return obj.messages.count()


class MessageLogSerializer(serializers.ModelSerializer):
    """Serializer for MessageLog model."""
    
    participant = ConversationParticipantSerializer(read_only=True)
    
    class Meta:
        model = MessageLog
        fields = '__all__'
        read_only_fields = ['timestamp']


class MessageAnalyticsSerializer(serializers.Serializer):
    """Serializer for message analytics data."""
    
    total_messages = serializers.IntegerField()
    inbound_messages = serializers.IntegerField()
    outbound_messages = serializers.IntegerField()
    unique_participants = serializers.IntegerField()
    active_automations = serializers.IntegerField()
    response_rate = serializers.FloatField()


class DashboardStatsSerializer(serializers.Serializer):
    """Serializer for dashboard statistics."""
    
    total_automations = serializers.IntegerField()
    active_automations = serializers.IntegerField()
    total_messages_today = serializers.IntegerField()
    total_participants = serializers.IntegerField()
    connected_accounts = serializers.IntegerField()
    subscription_plan = serializers.CharField()
    usage_stats = serializers.DictField()