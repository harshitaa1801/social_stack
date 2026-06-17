"""
Subscription plan validators for enforcing feature limits
"""
from rest_framework.exceptions import ValidationError


def validate_automation_limits(instagram_account, automation_data):
    """
    Validate automation creation/update based on Instagram account's subscription plan.

    FREE plan limits:
    - Comment automation: 1 specific reel only (no "any post")
    - DM automation: basic only (no ask_to_follow, no ask_email)

    PRO plan: No limits
    """
    from .utils import get_active_subscription

    # Get Instagram account's subscription plan
    try:
        subscription = get_active_subscription(instagram_account=instagram_account)

        if not subscription:
            raise ValidationError({
                'subscription': 'No active subscription found. Please subscribe to a plan.'
            })

        plan_name = subscription.plan.name
    except Exception as e:
        # If subscription lookup fails, default to FREE restrictions
        plan_name = 'FREE_TIER'

    # PRO plan has no restrictions
    if plan_name in ['PRO', 'PRO_TIER', 'PREMIUM']:
        return True

    # FREE plan restrictions
    automation_type = automation_data.get('automation_type')

    # Validate COMMENT automation
    if automation_type == 'COMMENT':
        # Check target scope
        target_scope = automation_data.get('target_scope')
        target_ids = automation_data.get('target_ids', [])

        # Block "any post" option
        if not target_scope or target_scope == 'ALL':
            raise ValidationError({
                'target_scope': 'FREE plan requires specific reel selection. Upgrade to PRO to automate any post.',
                'upgrade_required': True
            })

        # Enforce 1 reel limit
        if target_scope == 'SPECIFIC':
            if not target_ids or len(target_ids) == 0:
                raise ValidationError({
                    'target_ids': 'Please select at least one specific reel.'
                })

            if len(target_ids) > 1:
                raise ValidationError({
                    'target_ids': f'FREE plan allows only 1 specific reel. You selected {len(target_ids)}. Upgrade to PRO for multiple reels.',
                    'upgrade_required': True
                })

    # Validate actions for both COMMENT and INSTA_DM automation
    actions_data = automation_data.get('actions_data', [])

    for action in actions_data:
        action_type = action.get('action_type')

        # Block premium actions
        if action_type in ['ASK_TO_FOLLOW', 'ASK_EMAIL']:
            raise ValidationError({
                'actions': f'{action_type} is not available on FREE plan. Upgrade to PRO to unlock this feature.',
                'upgrade_required': True
            })

    return True


def get_plan_features(plan_name):
    """
    Get feature availability based on plan name.
    Returns dict of feature: is_allowed
    """
    # PRO plan gets everything
    if plan_name in ['PRO', 'PRO_TIER', 'PREMIUM']:
        return {
            'dm_automation': True,
            'comment_automation': True,
            'ask_to_follow': True,
            'ask_email': True,
            'any_post_automation': True,
            'multiple_reel_automation': True,
        }

    # FREE plan has limited features
    return {
        'dm_automation': True,
        'comment_automation': True,
        'ask_to_follow': False,
        'ask_email': False,
        'any_post_automation': False,
        'multiple_reel_automation': False,
    }
