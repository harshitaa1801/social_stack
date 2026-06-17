import requests
from .meta_base import BaseSocialApiClient
from constants import meta as constants
import os
from django.conf import settings

class InstagramApiClient(BaseSocialApiClient):
    BASE_URL = constants.INSTAGRAM_GRAPH_API_URL
    SUBSCRIBED_FIELDS = 'messages,comments'

    def get_user_info(self, fields='id,user_id,username,name,account_type'):
        """
        Get Instagram user information.
        
        Args:
            fields (str): Comma-separated list of fields to retrieve
            
        Returns:
            dict: User information
        """
        endpoint = "me"
        params = {'fields': fields}
        return self._make_request('GET', endpoint, params=params)
    


class InstagramApiClientNoAuth:
    @staticmethod
    def exchange_code_for_token(auth_code, redirect_uri):
        """
        Static method to exchange an authorization code for a short-lived access token.
        This call does NOT use an existing access token.
        """
        # Get app credentials from Facebook (Instagram uses Facebook app credentials)
        app_id = getattr(settings, 'INSTAGRAM_APP_ID', None) or os.getenv('INSTAGRAM_APP_ID')
        app_secret = getattr(settings, 'INSTAGRAM_APP_SECRET', None) or os.getenv('INSTAGRAM_APP_SECRET')
        
        if not app_id or not app_secret:
            raise ValueError("INSTAGRAM_APP_ID and INSTAGRAM_APP_SECRET must be configured")
        
        # Use Facebook Graph API for token exchange (Instagram uses Facebook OAuth)
        url = f"{constants.INSTAGRAM_API_URL}oauth/access_token"
        data = {
            'client_id': app_id,
            'client_secret': app_secret,
            'grant_type':'authorization_code',
            'code': auth_code,
            'redirect_uri': redirect_uri
        }
        
        import requests
        import logging
        logger = logging.getLogger(__name__)

        response = requests.post(url, data=data, timeout=30)  # CRITICAL: Add timeout
        logger.debug(f"Token exchange response status: {response.status_code}")
        response.raise_for_status()
        result = response.json()
        
        if 'error' in result:
            raise ValueError(f"Token exchange error: {result['error']['message']}")
            
        return result.get('access_token')
    
    @staticmethod
    def get_long_lived_token(short_lived_token):
        """
        Static method to exchange a short-lived token for a long-lived token (60 days).
        This call does NOT use an existing access token.
        """
        app_secret = getattr(settings, 'INSTAGRAM_APP_SECRET', None) or os.getenv('INSTAGRAM_APP_SECRET')
        
        if not app_secret:
            raise ValueError("INSTAGRAM_APP_SECRET must be configured")
        
        endpoint = "access_token"
        params = {
            'grant_type': 'ig_exchange_token',
            'client_secret': app_secret,
            'access_token': short_lived_token
        }
        
        import logging
        logger = logging.getLogger(__name__)

        url = f"{constants.INSTAGRAM_GRAPH_API_URL}{endpoint}"
        response = requests.get(url, params=params, timeout=30)  # CRITICAL: Add timeout
        logger.debug(f"Long-lived token exchange response status: {response.status_code}")
        response.raise_for_status()
        result = response.json()
        
        if 'error' in result:
            raise ValueError(f"Long-lived token exchange error: {result['error']['message']}")
            
        return result.get('access_token')