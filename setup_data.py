#!/usr/bin/env python
"""
Setup script to create initial data for ConvoBoost.
Run this after migrations to set up default subscription plans.
"""

import os
import sys
import django

# Setup Django environment
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'convoboost.settings')
django.setup()

from subscription.models import SubscriptionPlan


def create_subscription_plans():
    """Create default subscription plans."""
    
    # Free Plan
    free_plan, created = SubscriptionPlan.objects.get_or_create(
        name='Free',
        defaults={
            'price_inr': 0.00,
            'max_automations': 2,
            'max_messages_per_month': 100,
            'is_active': True
        }
    )
    if created:
        print("✅ Created Free plan")
    else:
        print("✅ Free plan already exists")
    
    # Starter Plan
    starter_plan, created = SubscriptionPlan.objects.get_or_create(
        name='Starter',
        defaults={
            'price_inr': 499.00,
            'max_automations': 5,
            'max_messages_per_month': 1000,
            'is_active': True
        }
    )
    if created:
        print("✅ Created Starter plan")
    else:
        print("✅ Starter plan already exists")
    
    # Professional Plan
    pro_plan, created = SubscriptionPlan.objects.get_or_create(
        name='Professional',
        defaults={
            'price_inr': 1499.00,
            'max_automations': 20,
            'max_messages_per_month': 5000,
            'is_active': True
        }
    )
    if created:
        print("✅ Created Professional plan")
    else:
        print("✅ Professional plan already exists")
    
    # Business Plan
    business_plan, created = SubscriptionPlan.objects.get_or_create(
        name='Business',
        defaults={
            'price_inr': 4999.00,
            'max_automations': 100,
            'max_messages_per_month': 25000,
            'is_active': True
        }
    )
    if created:
        print("✅ Created Business plan")
    else:
        print("✅ Business plan already exists")
    
    # Enterprise Plan
    enterprise_plan, created = SubscriptionPlan.objects.get_or_create(
        name='Enterprise',
        defaults={
            'price_inr': 9999.00,
            'max_automations': 500,
            'max_messages_per_month': 100000,
            'is_active': True
        }
    )
    if created:
        print("✅ Created Enterprise plan")
    else:
        print("✅ Enterprise plan already exists")


def main():
    """Main setup function."""
    print("🚀 Setting up ConvoBoost initial data...")
    print()
    
    # Create subscription plans
    print("📋 Creating subscription plans...")
    create_subscription_plans()
    print()
    
    print("✅ Setup completed successfully!")
    print()
    print("Next steps:")
    print("1. Create a superuser: python manage.py createsuperuser")
    print("2. Start the development server: python manage.py runserver")
    print("3. Visit the admin panel: http://localhost:8000/admin/")
    print("4. Check API documentation: http://localhost:8000/api/docs/")


if __name__ == '__main__':
    main()