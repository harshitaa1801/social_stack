import requests
from .meta_base import BaseSocialApiClient
from constants import meta as constants
import os
from django.conf import settings


class FacebookApiClient(BaseSocialApiClient):
    BASE_URL = constants.FACEBOOK_GRAPH_API_URL
    SUBSCRIBED_FIELDS = 'feed'

    def get_user_info(self, fields='id,name,email'):
        """
        Get user information.
        
        Args:
            fields (str): Comma-separated list of fields to retrieve
            
        Returns:
            dict: User information
        """
        endpoint = "me"
        params = {'fields': fields}
        return self._make_request('GET', endpoint, params=params)

    def get_pages(self):
        """
        Get Facebook pages managed by the user.
        
        Returns:
            dict: Pages data
        """
        endpoint = "me/accounts"
        params = {
            'fields': 'id,name,instagram_business_account{id,username,profile_picture_url,has_profile_pic},access_token',
        }

        return self._make_request('GET', endpoint, params=params)
    

    def get_instagram_pages(self, fb_page_id, access_token):
        """
        Get Instagram business accounts connected to a Facebook page.
        
        Args:
            fb_page_id (str): The Facebook page ID
            access_token (str): The access token with required permissions
            
        Returns:
            dict: Instagram business accounts data
        """
        endpoint = f"{fb_page_id}/instagram_accounts"
        params = {
            'fields': 'id,username,profile_picture_url,has_profile_pic',
            'access_token': access_token
        }
        return self._make_request('GET', endpoint, params=params)
    

class FacebookApiClientNoAuth:
    @staticmethod
    def get_access_token(code, redirect_uri):
        """
        Static method to exchange an authorization code for an access token.
        This call does NOT use an existing access token.
        """
        endpoint = "oauth/access_token"
        url = f"{FacebookApiClient.BASE_URL}{endpoint}"

        app_id = getattr(settings, 'FACEBOOK_APP_ID', None) or os.getenv('FACEBOOK_APP_ID')
        app_secret = getattr(settings, 'FACEBOOK_APP_SECRET', None) or os.getenv('FACEBOOK_APP_SECRET')
        
        if not app_id or not app_secret:
            raise ValueError("FACEBOOK_APP_ID and FACEBOOK_APP_SECRET must be configured")

        # These parameters are typically sent in the request body (data) for POST
        payload = {
            'client_id': app_id,
            'client_secret': app_secret,
            'redirect_uri': redirect_uri,
            'code': code
        }

        response = requests.post(url, data=payload, timeout=30)  # CRITICAL: Add timeout
        print(response.text)
        response.raise_for_status()
        return response.json().get('access_token')
