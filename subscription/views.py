import os
from django.shortcuts import render
from django.utils import timezone
from datetime import timedelta
from rest_framework import viewsets, status as http_status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.decorators import action, api_view, permission_classes

from services.phonepe import create_payment_order
from subscription.serializers import SubscriptionPlanSerializer, SubscriptionSerializer
from subscription.models import Payment, SubscriptionPlan, Subscription
from subscription.utils import handle_recurring_payment, handle_subscription_setup
from automations.models import UserProfile

# Create your views here.

class SubscriptionPlanViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for SubscriptionPlan model - read only for customers."""
    
    queryset = SubscriptionPlan.objects.filter(is_active=True)
    serializer_class = SubscriptionPlanSerializer
    permission_classes = [AllowAny]  # Public info



class PaymentView(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]

    def create(self, request):
        from services.phonepe import create_subscription
        from services.razorpay import RazorpayService

        plan_id = request.data.get('plan_id')

        plan = SubscriptionPlan.objects.filter(id=plan_id, is_active=True).first()
        if not plan:
            return Response({"error": "Invalid plan_id"}, status=400)
        
        amount = plan.monthly_price

        if not amount:
            return Response({"error": "Phone number is required"}, status=400)
        
        print("Creating subscription for amount: ", amount)
        pg_client = RazorpayService()
        plan_id = "plan_RQAdFxYcCdy0uG"
        payment_info = pg_client.create_subscription(plan_id, plan.name)

        Payment.objects.create(
            user=request.user,
            plan=plan,
            pg_custom_order_id=payment_info['id'],
            amount=amount,
            status=Payment.PaymentStatus.INITIATED
        )

        return Response(
            {
                "subscription": payment_info
            }
        )
    

    @action(detail=False, methods=["get"], url_path="status")
    def status(self, request):
        payment_id = request.query_params.get("payment_id")
        if not payment_id:
            return Response({"error": "payment_id is required"}, status=400)

        payment = Payment.objects.filter(id=payment_id, user=request.user).first()
        if not payment:
            return Response({"error": "Payment not found"}, status=404)
        
        status_info = {
            "payment_id": payment.id,
            "status": payment.status,
            "amount": payment.amount,
            "plan": payment.plan.name if payment.plan else None,
        }
        return Response(status_info)




class PaymentWebhookViewSet(APIView):
    def post(self, request):
        import logging
        logger = logging.getLogger(__name__)

        # Handle webhook from PhonePe
        logger.info(f"Received payment webhook for event: {request.data.get('event')}")

        # Authenticating the webhook
        auth_header = request.headers.get("Authorization")
        if auth_header != f"SHA256({os.getenv('PHONEPE_WEBHOOK_USERNAME')}:{os.getenv('PHONEPE_WEBHOOK_PASSWORD')})":
            return Response({"error": "Unauthorized"}, status=401)

        event_data = request.data

        event_type = event_data.get("event")
        if event_type == "subscription.setup.order.completed":
            # Handle subscription setup completed
            logger.info("Processing subscription setup completed webhook")
            handle_subscription_setup(event_data.get("payload", {}))


        elif event_type == "subscription.redemption.order.completed":
            # Handle subscription redemption completed
            logger.info("Processing subscription redemption completed webhook")
            handle_recurring_payment(event_data.get("payload", {}))

        return Response({"status": "success"})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def start_pro_trial(request):
    """
    Start a 7-day free trial for PRO plan for a specific Instagram account.

    POST /api/v1/subscription/start-trial/
    Body: { "instagram_account_id": 123 }
    """
    from automations.models import InstagramAccount

    instagram_account_id = request.data.get('instagram_account_id')

    if not instagram_account_id:
        return Response({
            'error': 'instagram_account_id is required'
        }, status=http_status.HTTP_400_BAD_REQUEST)

    # Verify Instagram account exists and belongs to user
    try:
        instagram_account = InstagramAccount.objects.get(
            id=instagram_account_id,
            user_profiles__user=request.user
        )
    except InstagramAccount.DoesNotExist:
        return Response({
            'error': 'Instagram account not found or you do not have permission to access it'
        }, status=http_status.HTTP_404_NOT_FOUND)

    # Check if Instagram account already has an active subscription
    from subscription.utils import get_active_subscription
    active_sub = get_active_subscription(instagram_account=instagram_account)

    if active_sub:
        # Check if already on PRO plan
        if active_sub.plan.name in ['PRO', 'PRO_TIER', 'PREMIUM']:
            return Response({
                'error': 'This Instagram account is already on PRO plan',
                'subscription': SubscriptionSerializer(active_sub).data
            }, status=http_status.HTTP_400_BAD_REQUEST)

        # Check if already used trial
        if active_sub.is_free_trial or Subscription.objects.filter(
            instagram_account=instagram_account,
            is_free_trial=True
        ).exists():
            return Response({
                'error': 'Trial already used for this Instagram account. Please upgrade to PRO plan.',
                'upgrade_required': True
            }, status=http_status.HTTP_400_BAD_REQUEST)

    # Get PRO plan
    try:
        pro_plan = SubscriptionPlan.objects.get(name='PRO')
    except SubscriptionPlan.DoesNotExist:
        return Response({
            'error': 'PRO plan not found. Please contact support.'
        }, status=http_status.HTTP_404_NOT_FOUND)

    # Create trial subscription
    trial_start = timezone.now().date()
    trial_end = trial_start + timedelta(days=7)

    trial_subscription = Subscription.objects.create(
        instagram_account=instagram_account,
        user=request.user,  # Keep for backward compatibility
        plan=pro_plan,
        status=Subscription.SubscriptionStatus.TRIALING,
        current_period_start=trial_start,
        current_period_end=trial_end,
        is_free_trial=True
    )

    return Response({
        'message': f'PRO trial started successfully for @{instagram_account.instagram_username}!',
        'subscription': SubscriptionSerializer(trial_subscription).data,
        'trial_days_remaining': trial_subscription.days_remaining(),
        'trial_end_date': trial_end.isoformat()
    }, status=http_status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def check_trial_eligibility(request):
    """
    Check if an Instagram account is eligible for PRO trial.

    GET /api/v1/subscription/trial-eligibility/?instagram_account_id=123
    """
    from automations.models import InstagramAccount

    instagram_account_id = request.query_params.get('instagram_account_id')

    if not instagram_account_id:
        return Response({
            'error': 'instagram_account_id is required'
        }, status=http_status.HTTP_400_BAD_REQUEST)

    # Verify Instagram account exists and belongs to user
    try:
        instagram_account = InstagramAccount.objects.get(
            id=instagram_account_id,
            user_profiles__user=request.user
        )
    except InstagramAccount.DoesNotExist:
        return Response({
            'error': 'Instagram account not found or you do not have permission to access it'
        }, status=http_status.HTTP_404_NOT_FOUND)

    # Check if Instagram account has ever used trial
    has_used_trial = Subscription.objects.filter(
        instagram_account=instagram_account,
        is_free_trial=True
    ).exists()

    # Check current subscription
    from subscription.utils import get_active_subscription
    active_sub = get_active_subscription(instagram_account=instagram_account)

    is_on_pro = False
    if active_sub and active_sub.plan.name in ['PRO', 'PRO_TIER', 'PREMIUM']:
        is_on_pro = True

    is_eligible = not has_used_trial and not is_on_pro

    return Response({
        'is_eligible': is_eligible,
        'has_used_trial': has_used_trial,
        'is_on_pro_plan': is_on_pro,
        'instagram_username': instagram_account.instagram_username,
        'message': 'Eligible for trial' if is_eligible else 'Not eligible for trial'
    })