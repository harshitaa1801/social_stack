"""
Utility functions and constants for automation logic.
"""

from automations.models import Action, ConversationParticipant
from utils.instagram import is_user_following_business_account

import logging
logger = logging.getLogger(__name__)


# Default action ordering for each automation type
AUTOMATION_TYPE_RULES = {
    'INSTA_DM': {
        'default_order': ['ASK_EMAIL', 'ASK_TO_FOLLOW', 'SEND_MESSAGE', 'FOLLOWUP_MESSAGE'],
    },
    'COMMENT': {
        'default_order': ['COMMENT_REPLY', 'ASK_EMAIL', 'ASK_TO_FOLLOW', 'SEND_MESSAGE', 'FOLLOWUP_MESSAGE'],
    }
}

def get_default_action_order(automation_type):
    """
    Get the default action ordering for a given automation type.
    
    Args:
        automation_type (str): The automation type
        
    Returns:
        list: List of action types in default execution order
    """
    return AUTOMATION_TYPE_RULES.get(automation_type, {}).get('default_order', [])

def apply_default_action_ordering(automation_type, actions_data):
    """
    Apply default ordering to actions based on automation type rules.
    
    Args:
        automation_type (str): The automation type
        actions_data (list): List of action data dictionaries
        
    Returns:
        list: Ordered list of action data with assigned order values
    """
    default_order = get_default_action_order(automation_type)
    if not default_order:
        # If no rules defined, assign sequential order as provided
        for index, action_data in enumerate(actions_data):
            action_data['order'] = index
        return actions_data
    
    # Create a mapping of action_type to its default order
    order_mapping = {action_type: index for index, action_type in enumerate(default_order)}
    
    # Sort actions_data based on default ordering
    ordered_actions = []
    for action_data in actions_data:
        action_type = action_data.get('action_type')
        default_order_index = order_mapping.get(action_type, 999)  # Use 999 for unknown types
        action_data['default_priority'] = default_order_index
        ordered_actions.append(action_data)
    
    # Sort by default priority and reassign sequential order numbers
    ordered_actions.sort(key=lambda x: x['default_priority'])
    for index, action_data in enumerate(ordered_actions):
        action_data['order'] = index
        # Remove temporary priority field
        action_data.pop('default_priority', None)
    
    return ordered_actions

# Action configuration templates with validation requirements
ACTION_VALIDATION_RULES = {
    'ASK_TO_FOLLOW': {
        'requires_response': True,
        'validation_type': 'follow_check',
        'expected_responses': ['following', 'followed', 'done', 'yes']
    },
    'ASK_EMAIL': {
        'requires_response': True,
        'validation_type': 'email_format',
        'expected_format': 'email'
    },
    'SEND_MESSAGE': {
        'requires_response': False,
        'validation_type': None
    },
    'FOLLOWUP_MESSAGE': {
        'requires_response': False,
        'validation_type': None
    },
    'WAIT': {
        'requires_response': False,
        'validation_type': None
    },
    'ADD_TAG': {
        'requires_response': False,
        'validation_type': None
    }
}

def get_action_validation_rules(action_type):
    """
    Get validation rules for a specific action type.
    """
    return ACTION_VALIDATION_RULES.get(action_type, {
        'requires_response': False,
        'validation_type': None
    })

def requires_user_response(action_type):
    """
    Check if an action type requires user response before proceeding.
    """
    rules = get_action_validation_rules(action_type)
    return rules.get('requires_response', False)



def validate_user_response(action: Action, user_response, participant: ConversationParticipant):
    """
    Validate user response based on the action type.
    """
    try:
        if not requires_user_response(action.action_type):
            return {'valid': True, 'message': 'No response required'}


        if action.action_type == 'ASK_TO_FOLLOW':
            # Check if user has actually followed
            # For now, check if user response indicates they followed
            follow_keywords = ACTION_VALIDATION_RULES['ASK_TO_FOLLOW']['expected_responses']
            user_response_lower = user_response.lower()
            
            if any(keyword in user_response_lower for keyword in follow_keywords):
                is_actually_following = is_user_following_business_account(participant.psid, participant.instagram_account)
                
                if is_actually_following:
                    return {'valid': True, 'message': 'User is following'}
                else:
                    return {'valid': False, 'message': 'Please make sure you follow our account first'}
            else:
                return {'valid': False, 'message': 'Please follow our account and reply with "following"'}
        
        elif action.action_type == 'ASK_EMAIL':
            # Validate email format
            import re
            email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            
            if re.match(email_pattern, user_response.strip()):
                # Store email in participant's custom fields
                participant.custom_fields['email'] = user_response.strip()
                participant.save()
                return {'valid': True, 'message': 'Email saved successfully'}
            else:
                return {'valid': False, 'message': 'Please provide a valid email address'}
                
        else:
            # Default: accept any response
            return {'valid': True, 'message': 'Response accepted'}
    
    except Exception as e:
        logger.error(f"Error validating user response: {str(e)}")
        return {'valid': False, 'message': 'Error processing your response'}



import base64
from cryptography.fernet import Fernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

def get_encryption_key():
    """
    Retrieves the encryption key from settings.
    Raises an error if it's not configured.
    """
    key = getattr(settings, 'ENCRYPTION_KEY', None)
    if not key:
        raise ImproperlyConfigured(
            "ENCRYPTION_KEY is not set in your settings.py. "
            "Generate one using Fernet.generate_key()."
        )
    return key.encode() # Key must be bytes

def encrypt_data(data_string: str) -> str:
    """Encrypts a string using the application's key."""
    if not data_string:
        return ""
    fernet = Fernet(get_encryption_key())
    encrypted_data = fernet.encrypt(data_string.encode())
    # Use URL-safe base64 encoding for safe database storage
    return base64.urlsafe_b64encode(encrypted_data).decode()

def decrypt_data(encrypted_string: str) -> str:
    """Decrypts a string using the application's key."""
    if not encrypted_string:
        return ""
    fernet = Fernet(get_encryption_key())
    # Decode from URL-safe base64 before decrypting
    decoded_data = base64.urlsafe_b64decode(encrypted_string.encode())
    return fernet.decrypt(decoded_data).decode()