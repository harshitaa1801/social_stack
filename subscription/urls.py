from django.urls import path, include
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register(r'subscription-plans', views.SubscriptionPlanViewSet)
router.register(r'payments', views.PaymentView, basename='payment')


urlpatterns = [
    path('', include(router.urls)),
    path('start-trial/', views.start_pro_trial, name='start-trial'),
    path('trial-eligibility/', views.check_trial_eligibility, name='trial-eligibility'),
]