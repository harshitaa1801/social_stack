import requests
import json


class BaseSocialApiClient:
    BASE_URL = None
    SUBSCRIBED_FIELDS = None

    def __init__(self, access_token):
        self.access_token = access_token

    def _make_request(self, method, endpoint, params=None, data=None):
        if params is None:
            params = {}
        if self.access_token:
            params['access_token'] = self.access_token

        url = f"{self.BASE_URL}{endpoint}"

        # CRITICAL FIX: Add timeout to prevent workers hanging forever
        # 30 seconds is reasonable for Instagram/Facebook API
        timeout = 30

        # For POST requests with data, send as JSON
        if method.upper() == 'POST' and data is not None:
            headers = {'Content-Type': 'application/json'}
            response = requests.request(method, url, params=params, json=data, headers=headers, timeout=timeout)
        else:
            response = requests.request(method, url, params=params, data=data, timeout=timeout)

        print(response.text)
        response.raise_for_status() # Raise an exception for bad status codes
        return response.json()


    def send_message(self, recipient_id, message, recipient_key='id'):
        """
        Send a text message to a user.
        
        Args:
            recipient_id (str): The user ID to send the message to
            message (str): The message text
            recipient_key (str): The key to use for recipient (default: 'id')
            
        Returns:
            dict: Response from API
        """
        endpoint = "me/messages"
        data = {
            "recipient": {recipient_key: recipient_id},
            "message": {"text": message},
            "messaging_type": "RESPONSE"
        }
        print("data in send message", data)
        return self._make_request('POST', endpoint, data=data)


    def send_message_with_buttons(self, recipient_id, message, buttons, recipient_key='id'):
        """
        Send a message with buttons to a user.
        
        Args:
            recipient_id (str): The user ID to send the message to
            message (str): The message text
            buttons (list): A list of button dicts, each with 'type', 'title', and 'url' keys
            recipient_key (str): The key to use for recipient (default: 'id')
            
        Returns:
            dict: Response from API
        """
        endpoint = "me/messages"
        button_payload = []
        for button in buttons:
            if button.get('type', 'web_url')=='web_url':
                button_payload.append({
                    "type": "web_url",
                    "url": button.get('url', ''),
                    "title": button.get('title', '')
                })
            elif button.get('type')=='postback':
                button_payload.append({
                    "type": "postback",
                    "title": button.get('title', ''),
                    "payload": button.get('payload', '')
                })

        data = {
            "recipient": {recipient_key: recipient_id},
            "message": {
                "attachment": {
                    "type": "template",
                    "payload": {
                        "template_type": "button",
                        "text": message,
                        "buttons": button_payload
                    }
                }
            },
            "messaging_type": "RESPONSE"
        }
        print("data in send message with buttons: ", data)
        return self._make_request('POST', endpoint, data=data)


    def reply_to_comment(self, comment_id, message):
        """
        Reply to a comment.
        
        Args:
            comment_id (str): The comment ID to reply to
            message (str): The reply message text
            
        Returns:
            dict: Response from API
        """
        endpoint = f"{comment_id}/replies"
        data = {
            "message": message
        }
        return self._make_request('POST', endpoint, data=data)
    

    def subscribe_to_webhook(self):
        """
        Subscribe to Instagram webhooks.
        
        Args:
            webhooks (str): Comma-separated list of webhook fields
            
        Returns:
            dict: Response from Instagram API
        """
        endpoint = "me/subscribed_apps"
        data = {
            'subscribed_fields': self.SUBSCRIBED_FIELDS
        }
        return self._make_request('POST', endpoint, data=data)
    
    def get_instagram_posts(self, page_id, after):
        """
        Get Instagram posts for a given page ID.
        
        Args:
            page_id (str): The Facebook Page ID linked to the Instagram account 
        Returns:
            dict: Response from API
        """

        endpoint = f"{page_id}/media"
        params = {
            'fields': 'id,caption,media_type,media_url,timestamp,like_count,comments_count,thumbnail_url,username',
            'limit': 20,
            'after': after
        }

        return self._make_request('GET', endpoint, params=params)


    def is_user_following_business_account(self, ig_user_id):
        """
        Check if a user is following the business Instagram account.
        
        Args:
            ig_user_id (str): The Instagram User ID to check
        Returns:
            bool: True if following, False otherwise
        """

        endpoint = f"{ig_user_id}"

        params = {
            'fields': 'is_user_follow_business'
        }

        response = self._make_request('GET', endpoint, params=params)
        return response.get('is_user_follow_business', False)