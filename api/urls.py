from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)

from . import views

router = DefaultRouter()
router.register(r'profile', views.UserProfileViewSet)
router.register(r'instagram-accounts', views.InstagramAccountViewSet)
router.register(r'automations', views.AutomationViewSet)
router.register(r'triggers', views.TriggerViewSet)
router.register(r'actions', views.ActionViewSet)
router.register(r'automation-states', views.AutomationStateViewSet)
router.register(r'conversation-participants', views.ConversationParticipantViewSet)
router.register(r'message-logs', views.MessageLogViewSet)

urlpatterns = [
    # Authentication endpoints
    path('auth/login/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/verify/', TokenVerifyView.as_view(), name='token_verify'),
    path('auth/register/', views.RegisterView.as_view(), name='register'),

    path('auth/facebook/', views.FacebookLoginApiView.as_view(), name='facebook_login'),
    path('auth/instagram/', views.InstagramLoginApiView.as_view(), name='instagram_login'),
    path('instagram/posts/', views.InstagramPostsView.as_view(), name='instagram_posts'),

    # Instagram OAuth endpoints
    path('instagram/connect/', views.InstagramConnectView.as_view(), name='instagram_connect'),
    path('instagram/callback/', views.InstagramCallbackView.as_view(), name='instagram_callback'),
    path('instagram/disconnect/<int:account_id>/', views.InstagramDisconnectView.as_view(), name='instagram_disconnect'),
    
    # Webhook endpoints
    path('webhooks/instagram/', views.InstagramWebhookView.as_view(), name='instagram_webhook'),
    
    # Include router URLs
    path('', include(router.urls)),
]