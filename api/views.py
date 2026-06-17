import os
import json
import logging
from urllib.parse import unquote

# Initialize logger
logger = logging.getLogger(__name__)
from django.shortcuts import render
from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.utils import timezone
from datetime import datetime, timedelta
from rest_framework import viewsets, status, permissions, generics
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny
from drf_spectacular.utils import extend_schema, OpenApiParameter
from drf_spectacular.types import OpenApiTypes
from rest_framework.exceptions import ValidationError, PermissionDenied
from django.db.models import Prefetch
from api.exceptions import PlanLimitExceeded, NoActiveSubscription, AccountLimitExceeded

from automations.models import (
    FacebookPage, UserProfile, InstagramAccount, Automation,
    Trigger, Action, AutomationState, ConversationParticipant, MessageLog
)
from automations.tasks import process_instagram_webhook, subscribe_to_webhook_task
from convoboost.settings import META_WEBHOOK_VERIFY_TOKEN
from services.facebook import FacebookApiClientNoAuth
from services.instagram import InstagramApiClientNoAuth
from subscription.models import SubscriptionPlan
from subscription.utils import get_active_subscription
from .serializers import (
    UserSerializer, RegisterSerializer,
    UserProfileSerializer, InstagramAccountSerializer, AutomationSerializer,
    AutomationCreateSerializer, TriggerSerializer, ActionSerializer,
    AutomationStateSerializer, ConversationParticipantSerializer,
    MessageLogSerializer, MessageAnalyticsSerializer, DashboardStatsSerializer
)
from automations.utils import apply_default_action_ordering, encrypt_data
from django.db import transaction


# ==============================================================================
# AUTHENTICATION VIEWS
# ==============================================================================

class RegisterView(generics.CreateAPIView):
    """User registration endpoint."""
    
    queryset = User.objects.all()
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer


# ==============================================================================
# MODEL VIEWSETS
# ==============================================================================

class UserProfileViewSet(viewsets.ModelViewSet):
    """ViewSet for UserProfile model."""
    
    queryset = UserProfile.objects.all()  # This will be filtered in get_queryset
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return UserProfile.objects.filter(user=self.request.user).select_related(
            'user'
        ).prefetch_related(
            'user__subscriptions__plan__features'
        )


class InstagramAccountViewSet(viewsets.ModelViewSet):
    """ViewSet for InstagramAccount model."""
    
    queryset = InstagramAccount.objects.all()  # This will be filtered in get_queryset
    serializer_class = InstagramAccountSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return InstagramAccount.objects.filter(
            user_profiles__user=self.request.user,
            is_active=True
        ).order_by('id')
    
    @action(detail=True, methods=['post'])
    def toggle_status(self, request, pk=None):
        """Toggle active status of Instagram account."""
        account = self.get_object()
        account.is_active = not account.is_active
        account.save()
        
        return Response({
            'message': f'Account {"activated" if account.is_active else "deactivated"}',
            'is_active': account.is_active
        })


class AutomationViewSet(viewsets.ModelViewSet):
    """ViewSet for Automation model."""
    
    queryset = Automation.objects.all()  # This will be filtered in get_queryset
    permission_classes = [IsAuthenticated]
    
    def get_serializer_class(self):
        if self.action in ['create', 'update', 'partial_update']:
            return AutomationCreateSerializer
        return AutomationSerializer
    
    def get_queryset(self):
        # Optimize prefetching with Prefetch objects to avoid N+1 queries
        queryset = Automation.objects.filter(
            instagram_account__user_profiles__user=self.request.user
        ).select_related('instagram_account').prefetch_related(
            Prefetch('triggers', queryset=Trigger.objects.order_by('id')),
            Prefetch('actions', queryset=Action.objects.order_by('order'))
        )

        # For list and retrieve actions, filter by instagram_account_id query parameter
        if self.action in ['list', 'retrieve']:
            instagram_account_id = self.request.query_params.get('instagram_account_id')
            if not instagram_account_id:
                raise ValidationError({'instagram_account_id': 'This query parameter is required'})
            
            # Verify that the instagram account belongs to the request user
            if not InstagramAccount.objects.filter(
                id=instagram_account_id,
                user_profiles__user=self.request.user
            ).exists():
                raise PermissionDenied({'detail': 'Instagram account not found or access denied'})
            
            queryset = queryset.filter(instagram_account_id=instagram_account_id).order_by('-is_enabled', 'id')
        
        return queryset
    
    
    def create(self, request, *args, **kwargs):
        """Create automation with Instagram account validation."""
        from subscription.validators import validate_automation_limits

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Get Instagram account for subscription validation
        instagram_account_id = serializer.validated_data.get('instagram_account_id')
        instagram_account = InstagramAccount.objects.get(id=instagram_account_id)

        # Validate subscription limits before creating
        validate_automation_limits(instagram_account, serializer.validated_data)

        # The serializer already validates and handles the instagram_account_id
        automation = serializer.save()

        return Response(
            AutomationSerializer(automation).data,
            status=status.HTTP_201_CREATED
        )
    
    def update(self, request, *args, **kwargs):
        """Update automation with nested triggers and actions."""
        from subscription.validators import validate_automation_limits

        partial = kwargs.pop('partial', False)
        instance = self.get_object()

        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        # Get Instagram account for subscription validation (from instance if not provided)
        instagram_account_id = serializer.validated_data.get('instagram_account_id')
        if instagram_account_id:
            instagram_account = InstagramAccount.objects.get(id=instagram_account_id)
        else:
            instagram_account = instance.instagram_account

        # Validate subscription limits before updating
        validate_automation_limits(instagram_account, serializer.validated_data)

        # Handle the update manually since we need to update nested objects
        validated_data = serializer.validated_data
        triggers_data = validated_data.pop('triggers_data', None)
        actions_data = validated_data.pop('actions_data', None)
        instagram_account_id = validated_data.pop('instagram_account_id', None)
        
        # Update the automation instance
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        
        # Update instagram_account if provided
        if instagram_account_id:
            instagram_account = InstagramAccount.objects.get(
                id=instagram_account_id,
                user_profiles__user=request.user
            )
            instance.instagram_account = instagram_account
            
        instance.save()
        
        # Update triggers if provided
        if triggers_data is not None:
            # Delete existing triggers
            instance.triggers.all().delete()
            # Create new triggers
            for trigger_data in triggers_data:
                # Remove 'automation' key if it exists to avoid conflict
                trigger_data.pop('automation', None)
                Trigger.objects.create(automation=instance, **trigger_data)
        
        # Update actions if provided
        if actions_data is not None:
            # Delete existing actions
            instance.actions.all().delete()
            # Apply default ordering to actions
            automation_type = instance.automation_type
            ordered_actions_data = apply_default_action_ordering(automation_type, actions_data)
            # Create new actions
            for action_data in ordered_actions_data:
                # Remove 'automation' key if it exists to avoid conflict
                action_data.pop('automation', None)
                Action.objects.create(automation=instance, **action_data)
        
        # Return the updated instance
        if getattr(instance, '_prefetched_objects_cache', None):
            instance._prefetched_objects_cache = {}
        
        return Response(AutomationSerializer(instance).data)
    
    def partial_update(self, request, *args, **kwargs):
        """Handle PATCH requests."""
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)
    
    @action(detail=True, methods=['post'])
    def toggle(self, request, pk=None):
        """Toggle automation enabled status."""
        # Validate instagram_account_id from POST data
        instagram_account_id = request.data.get('instagram_account_id')
        if not instagram_account_id:
            return Response(
                {'error': 'instagram_account_id is required in request body'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        automation = self.get_object()
        
        # Verify that the provided instagram_account_id matches the automation's account
        if str(automation.instagram_account.id) != str(instagram_account_id):
            raise PermissionDenied('Access Denied')
        
        # Verify that the instagram account belongs to the request user
        if not InstagramAccount.objects.filter(
            id=instagram_account_id,
            user_profiles__user=request.user
        ).exists():
            raise PermissionDenied({'detail': 'Instagram account not found or access denied'})
        
        automation.is_enabled = not automation.is_enabled
        automation.save()
        
        return Response({
            'message': f'Automation {"enabled" if automation.is_enabled else "disabled"}',
            'is_enabled': automation.is_enabled
        })
    
    @action(detail=True, methods=['post'])
    def test(self, request, pk=None):
        """Test automation with sample data."""
        automation = self.get_object()
        
        # Here you would implement automation testing logic
        # For now, return a simple response
        
        return Response({
            'message': f'Test initiated for automation: {automation.name}',
            'test_id': f'test_{automation.id}_{timezone.now().timestamp()}'
        })


class TriggerViewSet(viewsets.ModelViewSet):
    """ViewSet for Trigger model."""
    
    queryset = Trigger.objects.all()  # This will be filtered in get_queryset
    serializer_class = TriggerSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return Trigger.objects.filter(
            automation__instagram_account__user_profiles__user=self.request.user
        )


class ActionViewSet(viewsets.ModelViewSet):
    """ViewSet for Action model."""
    
    queryset = Action.objects.all()  # This will be filtered in get_queryset
    serializer_class = ActionSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return Action.objects.filter(
            automation__instagram_account__user_profiles__user=self.request.user
        )


class AutomationStateViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for AutomationState model - read only."""
    
    queryset = AutomationState.objects.all()  # This will be filtered in get_queryset
    serializer_class = AutomationStateSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return AutomationState.objects.filter(
            automation__instagram_account__user_profiles__user=self.request.user
        )


class ConversationParticipantViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for ConversationParticipant model - read only."""
    
    queryset = ConversationParticipant.objects.all()  # This will be filtered in get_queryset
    serializer_class = ConversationParticipantSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return ConversationParticipant.objects.filter(
            instagram_account__user_profiles__user=self.request.user
        )


class MessageLogViewSet(viewsets.ReadOnlyModelViewSet):
    """ViewSet for MessageLog model - read only."""
    
    queryset = MessageLog.objects.all()  # This will be filtered in get_queryset
    serializer_class = MessageLogSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        return MessageLog.objects.filter(
            participant__instagram_account__user_profiles__user=self.request.user
        )


# ==============================================================================
# INSTAGRAM INTEGRATION VIEWS
# ==============================================================================

class InstagramConnectView(APIView):
    """Initiate Instagram account connection."""
    
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        """Generate Instagram OAuth URL."""
        # This would generate the actual OAuth URL
        # For now, return a placeholder
        
        oauth_url = "https://api.instagram.com/oauth/authorize?client_id=YOUR_APP_ID&redirect_uri=YOUR_REDIRECT_URI&scope=user_profile,user_media&response_type=code"
        
        return Response({
            'oauth_url': oauth_url,
            'message': 'Redirect user to this URL to connect Instagram account'
        })


class InstagramCallbackView(APIView):
    """Handle Instagram OAuth callback."""
    
    permission_classes = [IsAuthenticated]
    
    def post(self, request):
        """Process Instagram OAuth callback."""
        code = request.data.get('code')
        
        if not code:
            return Response(
                {'error': 'Authorization code is required'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Here you would exchange the code for access token
        # and create the InstagramAccount record
        
        return Response({
            'message': 'Instagram account connected successfully',
            'account_id': 'placeholder_id'
        })


class InstagramDisconnectView(APIView):
    """Disconnect Instagram account."""
    
    permission_classes = [IsAuthenticated]
    
    def delete(self, request, account_id):
        """Disconnect and remove Instagram account."""
        try:
            account = InstagramAccount.objects.get(
                id=account_id,
                user_profiles__user=request.user
            )
            account.delete()
            
            return Response({
                'message': 'Instagram account disconnected successfully'
            })
        except InstagramAccount.DoesNotExist:
            return Response(
                {'error': 'Instagram account not found'},
                status=status.HTTP_404_NOT_FOUND
            )


# ==============================================================================
# WEBHOOK VIEWS
# ==============================================================================

class InstagramWebhookView(APIView):
    """Handle Instagram webhook events."""
    
    permission_classes = [AllowAny]  # Webhooks don't use regular auth
    authentication_classes = []
    
    def get(self, request):
        """Webhook verification."""
        mode = request.GET.get('hub.mode')
        verify_token = request.GET.get('hub.verify_token')
        challenge = request.GET.get('hub.challenge')
        
        if verify_token:
            # URL decode the verify token to handle encoded characters like %40 for @
            verify_token = unquote(verify_token)
        
        # Verify the webhook (you'd check against your stored verify token)
        if mode and mode=='subscribe' and verify_token == META_WEBHOOK_VERIFY_TOKEN:
            return Response(int(challenge), content_type='text/plain')
        
        return Response('Forbidden', status=status.HTTP_403_FORBIDDEN)
    
    def post(self, request):
        """Process webhook event."""
        try:
            webhook_data = request.data
            logger.info(f"Received webhook event with {len(webhook_data.get('entry', []))} entries")


            # Process each entry in the webhook            
            process_instagram_webhook.delay(webhook_data)
            
            return Response({'status': 'ok'})
            
        except Exception as e:
            logging.error(f"Webhook processing error: {str(e)}")
            return Response({'status': 'error', 'message': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    

# ==============================================================================
# ANALYTICS & DASHBOARD VIEWS
# ==============================================================================


# your_app/views.py
from django.conf import settings
from django.contrib.auth.models import User
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken # Using Simple JWT for auth
import requests
import base64
from cryptography.fernet import Fernet
from rest_framework.exceptions import ValidationError
from rest_framework.exceptions import NotFound


# ==============================================================================
# NEW LOGIN API VIEWS USING SERVICE CLASSES
# ==============================================================================

class FacebookLoginApiView(APIView):
    """Facebook login using FacebookApiClient service."""
    
    permission_classes = [AllowAny]
    authentication_classes = []
    
    @transaction.atomic()
    def post(self, request, *args, **kwargs):
        from services.facebook import FacebookApiClient
        from automations.utils import encrypt_data
        from automations.tasks import subscribe_to_webhook_task
        from rest_framework_simplejwt.tokens import RefreshToken
        
        auth_code = request.data.get('access_token')
        redirect_uri = request.data.get('redirect_uri', 'https://app.convoboost.in/login')
        user_id = request.data.get('user_id')
        state = request.data.get('state', 'login')      # login/add_account
        
        if not auth_code:
            return Response({'error': 'Authorization code is required'}, status=status.HTTP_400_BAD_REQUEST)
        user_created = None

        try:
            # Initialize Facebook API client without access token for initial auth
            
            # Exchange code for access token
            access_token = FacebookApiClientNoAuth().get_access_token(auth_code, redirect_uri)
            logger.info("Successfully obtained access token after Facebook login")
            # Update client with access token
            fb_client = FacebookApiClient(access_token=access_token)

            # Get user info
            user_info = fb_client.get_user_info(fields='id,name,email')
            logger.info(f"Retrieved user info for Facebook user ID: {user_info.get('id')}")
            app_user_id = user_info.get('id')
            
            # Create or get user
            if state == 'add_account' and user_id:
                try:
                    user = User.objects.get(id=user_id)
                except User.DoesNotExist:
                    return Response({'error': 'User not found with provided user_id'}, status=status.HTTP_404_NOT_FOUND)
                
                user_profile = UserProfile.objects.filter(user=user).first()
                if not user_profile:
                    return Response({'error': 'UserProfile not found for the provided user_id'}, status=status.HTTP_404_NOT_FOUND)
            else:
                user, user_created = User.objects.get_or_create(
                    username=app_user_id,
                    defaults={
                        'first_name': user_info.get('name', ''),
                        'email': user_info.get('email', f"{app_user_id}@instagram.com"),
                    }
                )
            
                # Create or get user profile
                user_profile, _ = UserProfile.objects.get_or_create(
                    user=user,
                    instagram_user_id=app_user_id
                    )
                logger.info(f"New user created: {user.username}")    
            
            # Get pages managed by user
            pages_data = fb_client.get_pages()
            pages_list = pages_data.get('data', [])

            # Note: Account limits are now enforced per Instagram account subscription
            # Each Instagram account will get its own FREE_TIER subscription upon creation
                

            synced_accounts = []
            for page in pages_data.get('data', []):
                # Create Facebook page account (you might need a separate model for this)
                # For now, using InstagramAccount model

                access_token = page.get('access_token')
                page_encrypted_token = encrypt_data(access_token)
                fb_page_id = page.get('id')
                instagram_account = page.get('instagram_business_account')

                fb_page, created = FacebookPage.objects.update_or_create(
                    page_id= fb_page_id,
                    defaults={
                        'user_profile': user_profile,
                        'page_name': page.get('name', ''),
                        'access_token': page_encrypted_token,
                        'username': page.get('username', ''),
                        'category': page.get('category', ''),
                        'is_active': True
                    }
                )

                if instagram_account:
                    instagram_page_id = instagram_account.get('id')
                    logger.info(f"Processing Instagram account: {instagram_page_id}")
                    instagram_username = instagram_account.get('username')
                    profile_picture_url = instagram_account.get('profile_picture_url')

                    account, account_created = InstagramAccount.objects.update_or_create(
                        instagram_page_id= instagram_page_id,
                        defaults={
                            'facebook_page': fb_page,
                            'instagram_username': instagram_username,
                            'page_access_token': page_encrypted_token,
                            'login_type': 'facebook',
                            'profile_picture_url': profile_picture_url,
                            'extras': {"category": page.get('category', '')},
                            'is_active': True
                        }
                    )
                    user_profile.instagram_accounts.add(account)
                    user_profile.save()

                    # Create FREE_TIER subscription for new Instagram accounts
                    if account_created:
                        from subscription.models import Subscription
                        from django.utils import timezone
                        from datetime import timedelta

                        free_plan = SubscriptionPlan.objects.filter(name='FREE_TIER').first()
                        if free_plan:
                            Subscription.objects.create(
                                instagram_account=account,
                                user=user,
                                plan=free_plan,
                                status='ACTIVE',
                                current_period_start=timezone.now().date(),
                                current_period_end=(timezone.now() + timedelta(days=99*365)).date(),  # Effectively no end date
                            )
                            logger.info(f"Created FREE_TIER subscription for Instagram account: {instagram_username}")
                    synced_accounts.append({
                        'id': account.id,
                        'username': account.instagram_username,
                        'profile_picture_url': account.profile_picture_url,
                    })

                    # Subscribe to webhooks
                    try:
                        subscribe_to_webhook_task.delay(page_encrypted_token)
                    except Exception as e:
                        logger.error(f"Webhook subscription error: {str(e)}")            

            # Generate JWT tokens
            refresh = RefreshToken.for_user(user)
            
            return Response({
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'user_id': user.id,
                'first_name': user.first_name,
                'email': user.email,
                'instagram_accounts': synced_accounts,
                'message': 'Successfully logged in with Facebook.'
            }, status=status.HTTP_200_OK)
            
        except (AccountLimitExceeded, NoActiveSubscription) as e:
            # Let these exceptions propagate to DRF's exception handler
            # which will preserve the JSON structure
            raise e
        except Exception as e:
            logger.error(f"Facebook login error: {str(e)}")
            # Transaction will automatically rollback when exception is raised within atomic block
            raise ValidationError({'error': f'Facebook login failed: {str(e)}'})


class InstagramLoginApiView(APIView):
    """Instagram login using InstagramApiClient service."""
    
    permission_classes = [AllowAny]
    authentication_classes = []
    
    def post(self, request, *args, **kwargs):
        from services.instagram import InstagramApiClient
        from automations.utils import encrypt_data
        from automations.tasks import subscribe_to_webhook_task
        from rest_framework_simplejwt.tokens import RefreshToken
        
        access_token = request.data.get('access_token')  # For direct token login
        redirect_uri = request.data.get('redirect_uri', 'https://app.convoboost.in/login')
        user_id = request.data.get('user_id')
        state = request.data.get('state', 'login')      # login/add_account
        
        if not access_token:
            return Response({'error': 'Authorization code or access token is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            
            if access_token:
                # Exchange code for short-lived token
                short_lived_token = InstagramApiClientNoAuth().exchange_code_for_token(access_token, redirect_uri)
                # Exchange for long-lived token
                long_lived_token = InstagramApiClientNoAuth().get_long_lived_token(short_lived_token)
            
            # Initialize Instagram API client
            ig_client = InstagramApiClient(access_token=long_lived_token)

            # Get user info
            user_info = ig_client.get_user_info()
            
            page_id = user_info.get('user_id')
            app_user_id = user_info.get('id')
            
            # Create or get user
            if state == 'add_account' and user_id:
                try:
                    user = User.objects.get(id=user_id)
                except User.DoesNotExist:
                    return Response({'error': 'User not found with provided user_id'}, status=status.HTTP_404_NOT_FOUND)
                
                user_profile = UserProfile.objects.filter(user=user).first()
                if not user_profile:
                    return Response({'error': 'UserProfile not found for the provided user_id'}, status=status.HTTP_404_NOT_FOUND)
            else:
                user, _ = User.objects.get_or_create(
                    username=app_user_id,
                    defaults={
                        'first_name': user_info.get('name', ''),
                        'email': f"{app_user_id}@instagram.com",
                    }
                )
            
                # Create or get user profile
                user_profile, _ = UserProfile.objects.get_or_create(
                    user=user,
                    instagram_user_id=app_user_id
                    )
            
            # Store encrypted access token
            encrypted_token = encrypt_data(long_lived_token)
            
            # Create or update Instagram account
            ig_account, created = InstagramAccount.objects.update_or_create(
                instagram_page_id= page_id,
                defaults={
                    'instagram_username': user_info.get('username'),
                    'page_access_token': encrypted_token,
                    'login_type': 'instagram',
                    'extras': {"account_type": user_info.get('account_type')},
                    'is_active': True
                }
            )
            user_profile.instagram_accounts.add(ig_account)
            user_profile.save()
            
            # Subscribe to webhooks
            try:
                subscribe_to_webhook_task.delay(encrypted_token)
            except Exception as e:
                logger.error(f"Webhook subscription error: {str(e)}")
            
            # Generate JWT tokens
            refresh = RefreshToken.for_user(user)
            
            return Response({
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'user_id': user.id,
                'first_name': user.first_name,
                'email': user.email,
                'instagram_accounts': [{
                    'id': ig_account.id,
                    'username': ig_account.instagram_username,
                }],
                'message': 'Successfully logged in with Instagram.'
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Instagram login error: {str(e)}")
            return Response({'error': f'Instagram login failed: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)


class InstagramPostsView(APIView):
    """Fetch Instagram posts for a connected account."""
    
    permission_classes = [IsAuthenticated]
    
    def get(self, request):
        """Get Instagram posts for the specified account."""
        try:
            instagram_account_id = request.query_params.get('instagram_account_id')
            after = request.query_params.get('after', None)

            if not instagram_account_id:
                return Response({'error': 'instagram_account_id query parameter is required'}, status=status.HTTP_400_BAD_REQUEST)

            account = InstagramAccount.objects.get(
                id=instagram_account_id,
                user_profiles__user=request.user,
                is_active=True
            )
        except InstagramAccount.DoesNotExist:
            return Response({'error': 'Instagram account not found'}, status=status.HTTP_404_NOT_FOUND)
        
        from services.instagram import InstagramApiClient
        from services.facebook import FacebookApiClient
        from automations.utils import decrypt_data
        
        try:
            access_token = decrypt_data(account.page_access_token)
            if account.login_type == 'facebook':
                client = FacebookApiClient(access_token=access_token)
            elif account.login_type == 'instagram':
                client = InstagramApiClient(access_token=access_token)
            
            posts_data = client.get_instagram_posts(page_id=account.instagram_page_id, after=after)
            
            return Response({
                'posts': posts_data.get('data', []),
                'after': posts_data.get('paging', {}).get('cursors', {}).get('after', None),
                'message': 'Instagram posts fetched successfully'
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f"Error fetching Instagram posts: {str(e)}")
            return Response({'error': f'Failed to fetch posts: {str(e)}'}, status=status.HTTP_400_BAD_REQUEST)