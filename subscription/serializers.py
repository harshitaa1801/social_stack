from rest_framework import serializers
from subscription.models import Subscription, SubscriptionFeature, SubscriptionPlan


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    """Serializer for SubscriptionPlan model."""
    
    class Meta:
        model = SubscriptionPlan
        fields = '__all__'

class SubscriptionFeatureSerializer(serializers.ModelSerializer):
    """Serializer for SubscriptionFeature model."""
    
    class Meta:
        model = SubscriptionFeature
        fields = ['id', 'name', 'description']


class SubscriptionSerializer(serializers.ModelSerializer):
    """Serializer for Subscription model."""
    
    plan = SubscriptionPlanSerializer(read_only=True)
    is_active = serializers.ReadOnlyField()
    days_remaining = serializers.ReadOnlyField()
    
    class Meta:
        model = Subscription
        fields = ['id', 'plan', 'current_period_start', 'current_period_end', 'is_free_trial', 
                 'is_active', 'days_remaining', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']

