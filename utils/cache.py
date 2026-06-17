"""
Redis caching utilities for improved performance.
"""
from django.core.cache import cache
from django.conf import settings
import logging

logger = logging.getLogger(__name__)

# Cache key prefixes
SUBSCRIPTION_PREFIX = "subscription:"
AUTOMATION_PREFIX = "automation:"
INSTAGRAM_ACCOUNT_PREFIX = "instagram_account:"

# Cache TTL (Time To Live) in seconds
SUBSCRIPTION_TTL = 300  # 5 minutes
AUTOMATION_TTL = 600  # 10 minutes
ACCOUNT_TTL = 600  # 10 minutes


def get_active_subscription_cached(instagram_account_id):
    """
    Get active subscription for Instagram account with caching.

    Args:
        instagram_account_id: ID of the Instagram account

    Returns:
        Subscription object or None
    """
    cache_key = f"{SUBSCRIPTION_PREFIX}{instagram_account_id}"

    # Try to get from cache first
    subscription = cache.get(cache_key)

    if subscription is None:
        # Cache miss - fetch from database
        from subscription.utils import get_active_subscription
        from automations.models import InstagramAccount

        try:
            instagram_account = InstagramAccount.objects.get(id=instagram_account_id)
            subscription = get_active_subscription(instagram_account=instagram_account)

            # Cache the result (even if None to prevent repeated lookups)
            cache.set(cache_key, subscription, SUBSCRIPTION_TTL)
            logger.debug(f"Cached subscription for Instagram account {instagram_account_id}")
        except InstagramAccount.DoesNotExist:
            logger.warning(f"Instagram account {instagram_account_id} not found")
            return None

    return subscription


def invalidate_subscription_cache(instagram_account_id):
    """
    Invalidate cached subscription data for an Instagram account.

    Args:
        instagram_account_id: ID of the Instagram account
    """
    cache_key = f"{SUBSCRIPTION_PREFIX}{instagram_account_id}"
    cache.delete(cache_key)
    logger.info(f"Invalidated subscription cache for Instagram account {instagram_account_id}")


def get_automation_cached(automation_id):
    """
    Get automation configuration with caching.

    Args:
        automation_id: ID of the automation

    Returns:
        Automation object or None
    """
    cache_key = f"{AUTOMATION_PREFIX}{automation_id}"

    # Try to get from cache first
    automation = cache.get(cache_key)

    if automation is None:
        # Cache miss - fetch from database with prefetch
        from automations.models import Automation, Trigger, Action
        from django.db.models import Prefetch

        try:
            automation = Automation.objects.prefetch_related(
                Prefetch('triggers', queryset=Trigger.objects.order_by('id')),
                Prefetch('actions', queryset=Action.objects.order_by('order'))
            ).get(id=automation_id)

            # Cache the result
            cache.set(cache_key, automation, AUTOMATION_TTL)
            logger.debug(f"Cached automation {automation_id}")
        except Automation.DoesNotExist:
            logger.warning(f"Automation {automation_id} not found")
            return None

    return automation


def invalidate_automation_cache(automation_id):
    """
    Invalidate cached automation data.

    Args:
        automation_id: ID of the automation
    """
    cache_key = f"{AUTOMATION_PREFIX}{automation_id}"
    cache.delete(cache_key)
    logger.info(f"Invalidated automation cache for {automation_id}")


def get_instagram_account_cached(instagram_page_id):
    """
    Get Instagram account by page ID with caching.

    Args:
        instagram_page_id: Instagram page ID

    Returns:
        InstagramAccount object or None
    """
    cache_key = f"{INSTAGRAM_ACCOUNT_PREFIX}{instagram_page_id}"

    # Try to get from cache first
    account = cache.get(cache_key)

    if account is None:
        # Cache miss - fetch from database
        from automations.models import InstagramAccount

        try:
            account = InstagramAccount.objects.select_related('facebook_page').get(
                instagram_page_id=instagram_page_id,
                is_active=True
            )

            # Cache the result
            cache.set(cache_key, account, ACCOUNT_TTL)
            logger.debug(f"Cached Instagram account {instagram_page_id}")
        except InstagramAccount.DoesNotExist:
            logger.warning(f"Instagram account with page ID {instagram_page_id} not found")
            return None

    return account


def invalidate_instagram_account_cache(instagram_page_id):
    """
    Invalidate cached Instagram account data.

    Args:
        instagram_page_id: Instagram page ID
    """
    cache_key = f"{INSTAGRAM_ACCOUNT_PREFIX}{instagram_page_id}"
    cache.delete(cache_key)
    logger.info(f"Invalidated Instagram account cache for {instagram_page_id}")


def warm_cache_for_account(instagram_account_id):
    """
    Pre-populate cache with commonly accessed data for an Instagram account.

    Args:
        instagram_account_id: ID of the Instagram account
    """
    from automations.models import InstagramAccount, Automation

    try:
        # Warm subscription cache
        get_active_subscription_cached(instagram_account_id)

        # Warm Instagram account cache
        account = InstagramAccount.objects.get(id=instagram_account_id)
        get_instagram_account_cached(account.instagram_page_id)

        # Warm automation cache for active automations
        automations = Automation.objects.filter(
            instagram_account_id=instagram_account_id,
            is_enabled=True
        )

        for automation in automations:
            get_automation_cached(automation.id)

        logger.info(f"Warmed cache for Instagram account {instagram_account_id}")
    except Exception as e:
        logger.error(f"Error warming cache for Instagram account {instagram_account_id}: {str(e)}")
