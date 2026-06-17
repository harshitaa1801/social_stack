import os
import requests
import logging
from typing import Optional

from django.conf import settings

from automations.models import InstagramAccount

import logging

from services.facebook import FacebookApiClient
from services.instagram import InstagramApiClient
logger = logging.getLogger(__name__)


def send_instagram_message(recipient_id: str, message_text: str, instagram_account: InstagramAccount, recipient_key='id') -> bool:
    """
    Send a message using the Instagram account's access token.
    
    Args:
        recipient_id (str): The PSID of the recipient
        message_text (str): The message text to send
        instagram_account: The InstagramAccount model instance
        recipient_key (str): The key to use for recipient (default: 'id')
    
    Returns:
        bool: True if message sent successfully, False otherwise
    """
    try:
        from automations.utils import decrypt_data

        print('send instagram message called')
        # Use the access token from the Instagram account
        access_token = instagram_account.page_access_token
        decrypted_access_token = decrypt_data(access_token)
        
        if instagram_account.login_type == 'facebook':
            client = FacebookApiClient(access_token=decrypted_access_token)
        else:
            client = InstagramApiClient(access_token=decrypted_access_token)

        response = client.send_message(recipient_id, message_text, recipient_key=recipient_key)
        return True
        
    except Exception as e:
        logging.error(f"Error sending Instagram message: {str(e)}")
        return False




def send_instagram_message_with_buttons(recipient_id, message_text, buttons, instagram_account, recipient_key='id'):
    """
    Send an Instagram message with buttons using the template format.
    
    Args:
        recipient_id (str): The PSID of the recipient
        message_text (str): The message text to send
        buttons (list): List of button dictionaries
        instagram_account: The InstagramAccount model instance
        recipient_key (str): The key to use for recipient (default: 'id')
    
    Returns:
        bool: True if message sent successfully, False otherwise
    """
    try:
        from automations.utils import decrypt_data

        access_token = instagram_account.page_access_token
        decrypted_access_token = decrypt_data(access_token)
        
        if instagram_account.login_type == 'facebook':
            client = FacebookApiClient(access_token=decrypted_access_token)
        else:
            client = InstagramApiClient(access_token=decrypted_access_token)

        response = client.send_message_with_buttons(recipient_id, message_text, buttons, recipient_key=recipient_key)
        return True
            
    except Exception as e:
        logger.error(f"Error sending Instagram message with buttons: {str(e)}")
        return False


def send_comment_reply(comment_id, reply_text, instagram_account: InstagramAccount):
    """
    Send a reply to a specific comment using Instagram Graph API.
    
    Args:
        comment_id (str): The Instagram comment ID to reply to
        reply_text (str): The text content of the reply
        instagram_account: The InstagramAccount model instance
    
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        from automations.utils import decrypt_data

        access_token = decrypt_data(instagram_account.page_access_token)        
        
        if instagram_account.login_type == 'facebook':
            client = FacebookApiClient(access_token=access_token)
        else:
            client = InstagramApiClient(access_token=access_token)
            
        response = client.reply_to_comment(comment_id, reply_text)
        return True
    
    except Exception as e:
        logger.error(f"Error sending comment reply: {str(e)}")
        return False



def is_user_following_business_account(ig_user_id, instagram_account: InstagramAccount) -> Optional[bool]:
    """
    Check if a user is following the business Instagram account.
    
    Args:
        ig_user_id (str): The Instagram User ID to check
        instagram_account: The InstagramAccount model instance
    Returns:
        Optional[bool]: True if following, False if not, None on error
    """
    try:
        from automations.utils import decrypt_data

        access_token = decrypt_data(instagram_account.page_access_token)        
        
        if instagram_account.login_type == 'facebook':
            client = FacebookApiClient(access_token=access_token)
        else:
            client = InstagramApiClient(access_token=access_token)
            
        is_following = client.is_user_following_business_account(ig_user_id)
        return is_following
    
    except Exception as e:
        logger.error(f"Error checking if user is following business account: {str(e)}")
        return None