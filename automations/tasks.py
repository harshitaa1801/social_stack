import json
from celery import shared_task
from django.utils import timezone
from django.conf import settings
import requests
import logging
import random
from celery.exceptions import Retry
from celery import group, chain
import time
from django.db import transaction

from automations.utils import validate_user_response, apply_default_action_ordering

from .models import (
    AutomationState, MessageLog, ConversationParticipant, 
    Automation, Action, Trigger
)
from utils.instagram import is_user_following_business_account, send_instagram_message, send_comment_reply, send_instagram_message_with_buttons

logger = logging.getLogger(__name__)


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={'max_retries': 3, 'countdown': 60})
def process_instagram_webhook(self, webhook_data):
    """
    Process webhook and batch sub-tasks for better performance.
    """

    logger.info("Processing Instagram webhook data")
    try:
        entry = webhook_data.get('entry', [])
        
        # Collect all tasks to execute in parallel
        message_tasks = []
        comment_tasks = []
        
        for entry_item in entry:
            # Process messaging events
            messaging = entry_item.get('messaging', [])
            for message_event in messaging:
                if not message_event.get('message', {}).get('is_echo'):
                    sender_id = message_event.get('sender', {}).get('id')
                    recipient_id = message_event.get('recipient', {}).get('id')
                    message_text = message_event.get('message', {}).get('text', '') or message_event.get('postback', {}).get('title', '')

                    if sender_id and recipient_id and message_text:
                        logger.debug(f"Processing message from sender {sender_id} to recipient {recipient_id}")
                        # Process the message
                        message_tasks.append(process_incoming_message.s(sender_id, recipient_id, message_text, message_event))
            
            # Process comment events
            changes = entry_item.get('changes', [])
            for change in changes:
                if change.get('field') == 'comments':
                    comment_data = change.get('value', {})
                    
                    if comment_data:
                        commenter_id = comment_data.get('from', {}).get('id')
                        page_id = entry_item.get('id')
                        
                        # Skip if this comment is from the page itself (i.e., a reply we sent)
                        if str(commenter_id) == str(page_id):
                            logger.debug(f"Skipping webhook processing for outgoing comment reply from page {page_id}")
                            continue
                        
                        comment_tasks.append(process_incoming_comment.s(entry_item.get('id'), comment_data, change))
        
        # Execute all message and comment tasks in parallel groups
        if message_tasks or comment_tasks:
            job = group(message_tasks + comment_tasks)
            result = job.apply_async()
            
            return {
                'status': 'success',
                'processed_entries': len(entry),
                'message_tasks': len(message_tasks),
                'comment_tasks': len(comment_tasks),
                'job_id': result.id
            }
        
        return {'status': 'success', 'processed_entries': len(entry)}
        
    except Exception as e:
        logger.error(f"Error processing webhook (attempt {self.request.retries + 1}): {str(e)}")
        return {'status': 'error', 'message': str(e)}


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={'max_retries': 3, 'countdown': 30})
def process_incoming_message(self, sender_psid, page_id, message_text, raw_event):
    """
    Optimized message processing with bulk operations and reduced task nesting.
    """
    try:
        from .models import InstagramAccount
        
        instagram_account = InstagramAccount.objects.filter(
            instagram_page_id=page_id,
            is_active=True
        ).first()

        logger.debug(f"Found Instagram account: {instagram_account.id if instagram_account else 'None'}")

        if not instagram_account:
            logger.warning(f"No active Instagram account found for page_id: {page_id}")
            return {'status': 'error', 'message': 'Instagram account not found'}

        postback_data = raw_event.get('postback', {})
        participant_type_to_check = 'COMMENT' if postback_data.get('payload', '').startswith('check_follow_comment') else 'INSTA_DM'

        # Batch database operations
        participant, created = ConversationParticipant.objects.get_or_create(
            instagram_account=instagram_account,
            psid=sender_psid,
            participant_type=participant_type_to_check,
            defaults={
                'first_name': raw_event.get('sender', {}).get('first_name', ''),
                'last_name': raw_event.get('sender', {}).get('last_name', ''),
            }
        )
        
        # Log message and check automation in same transaction
        from django.db import transaction
        
        with transaction.atomic():
            # Log the message
            MessageLog.objects.create(
                participant=participant,
                direction='INBOUND',
                message_type='INSTA_DM',
                message_text=message_text,
                raw_data=raw_event
            )
            
            # Check for active automation
            active_automation_state = AutomationState.objects.select_related('automation').filter(
                participant=participant,
                automation__automation_type=participant_type_to_check,
                status='ACTIVE'
            ).order_by('-id').first()
        
        if active_automation_state:
            # Continue existing automation with user response validation
            continue_automation_with_response(active_automation_state.id, message_text)
        else:
            # Check for new automation triggers (only if not in active automation)
            check_dm_automation_triggers(participant.id, message_text)
        
        return {'status': 'success', 'participant_id': participant.id}
        
    except Exception as e:
        logger.error(f"Error processing message (attempt {self.request.retries + 1}): {str(e)}")
        return {'status': 'error', 'message': str(e)}


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={'max_retries': 3, 'countdown': 30})
def process_incoming_comment(self, page_id, comment_data, raw_event):
    """
    Process an individual incoming comment and trigger automations.
    Uses transaction locking to prevent race conditions.
    """
    try:
        # Find the Instagram account
        from .models import InstagramAccount

        instagram_account = InstagramAccount.objects.filter(
            instagram_page_id=page_id,
            is_active=True
        ).first()

        logger.debug(f"Found Instagram account: {instagram_account.id if instagram_account else 'None'}")

        if not instagram_account:
            logger.warning(f"No active Instagram account found for page_id: {page_id}")
            return {'status': 'error', 'message': 'Instagram account not found'}
        
        # Extract comment details
        comment_id = comment_data.get('id')
        comment_text = comment_data.get('text', '')
        commenter_data = comment_data.get('from', {})
        commenter_id = commenter_data.get('id')
        commenter_username = commenter_data.get('username')
        media_data = comment_data.get('media', {})
        media_id = media_data.get('id')

        if not all([comment_id, commenter_id, comment_text]):
            logger.warning(f"Incomplete comment data: {comment_data}")
            return {'status': 'error', 'message': 'Incomplete comment data'}

        # Use transaction with select_for_update to prevent race conditions
        with transaction.atomic():
            # Check if this comment was already processed (duplicate webhook)
            # Lock the row to prevent concurrent processing
            existing_log = MessageLog.objects.select_for_update().filter(
                external_id=comment_id,
                message_type='COMMENT',
                direction='INBOUND'
            ).first()

            if existing_log:
                # Check if automation was already triggered for this comment
                automation_triggered = AutomationState.objects.filter(
                participant=existing_log.participant,
                created_at__gte=existing_log.timestamp
                         ).exists()

                if automation_triggered:
                    logger.info(f"Comment {comment_id} already successfully processed with automation, skipping duplicate webhook")
                    return {'status': 'ignored', 'reason': 'Duplicate comment webhook - automation already triggered'}
                else:
                    # Comment was logged but automation failed - allow retry
                    logger.info(f"Comment {comment_id} was logged but automation not triggered, allowing retry")
                    participant = existing_log.participant


        # CRITICAL: Check if this comment is from the page itself (outgoing reply)
        # If the commenter_id matches the page_id, this is an outgoing comment reply, not an incoming comment
        if str(commenter_id) == str(page_id):
            logger.info(f"Ignoring outgoing comment reply from page {page_id}: {comment_text}")
            return {'status': 'ignored', 'reason': 'Outgoing comment reply from page itself'}

        # Additional check: Look for existing outbound comment replies with same text to prevent duplicates
        recent_outbound_reply = MessageLog.objects.filter(
            participant__instagram_account=instagram_account,
            direction='OUTBOUND',
            message_type='COMMENT_REPLY',
            message_text=comment_text,
            timestamp__gte=timezone.now() - timezone.timedelta(minutes=5)  # Within last 5 minutes
        ).first()

        if recent_outbound_reply:
            logger.info(f"Ignoring potential echo of recent outbound comment reply: {comment_text}")
            return {'status': 'ignored', 'reason': 'Potential echo of recent outbound reply'}

        # Get or create conversation participant for comment (only if not already set from duplicate check)
        if 'participant' not in locals():
            participant, created = ConversationParticipant.objects.get_or_create(
                instagram_account=instagram_account,
                psid=commenter_id,
                participant_type='COMMENT',
                defaults={
                    'instagram_username': commenter_username,
                }
            )

            logger.debug(f"Comment participant: {participant.id}")

            # Log the comment in MessageLog
            MessageLog.objects.create(
                participant=participant,
                direction='INBOUND',
                message_type='COMMENT',
                message_text=comment_text,
                external_id=comment_id,
                raw_data=raw_event
            )

        # Trigger automation outside the transaction lock to avoid long locks
        check_comment_automation_triggers(participant.id, comment_text, media_id)
        
        return {'status': 'success', 'participant_id': participant.id, 'comment_id': comment_id}
        
    except Exception as e:
        logger.error(f"Error processing incoming comment: {str(e)}")
        return {'status': 'error', 'message': str(e)}


def continue_automation_with_response(automation_state_id, user_response):
    """
    Continue automation based on user response to previous action.
    """
    try:
        automation_state = AutomationState.objects.get(id=automation_state_id)
        
        if automation_state.status != 'ACTIVE':
            return {'status': 'skipped', 'reason': 'Automation not active'}
        
        # Get the previous action (the one user is responding to)
        previous_action = Action.objects.filter(
            automation=automation_state.automation,
            order=automation_state.current_step_order - 1
        ).first()
        
        if previous_action:
            # Validate user response for the previous action
            validation_result = validate_user_response(previous_action, user_response, automation_state.participant)

            logger.debug(f"Validation result: {validation_result['valid']}")

            if validation_result['valid']:
                # Response is valid, proceed to next step
                execute_automation_step.delay(automation_state_id)
            else:
                # Response is invalid, handle accordingly
                handle_invalid_response(automation_state_id, previous_action.id, validation_result['message'])
        else:
            # No previous action, just continue to next step
            execute_automation_step.delay(automation_state_id)
        
        return {'status': 'success', 'validation_completed': True}
        
    except Exception as e:
        logger.error(f"Error continuing automation with response: {str(e)}")
        return {'status': 'error', 'message': str(e)}


def handle_invalid_response(automation_state_id, action_id, error_message):
    """
    Handle invalid user response by sending clarification message.
    """
    try:
        automation_state = AutomationState.objects.get(id=automation_state_id)
        participant = automation_state.participant
        
        # Send clarification message
        clarification_message = f"{error_message}. Please try again."
        
        success = send_instagram_message(
            recipient_id=participant.psid,
            message_text=clarification_message,
            instagram_account=participant.instagram_account
        )
        
        # Log the clarification message
        MessageLog.objects.create(
            participant=participant,
            direction='OUTBOUND',
            message_text=clarification_message,
            raw_data={
                'action_type': 'CLARIFICATION',
                'original_action_id': action_id,
                'success': success
            }
        )
                
        return {'status': 'success', 'clarification_sent': True}
        
    except Exception as e:
        logger.error(f"Error handling invalid response: {str(e)}")
        return {'status': 'error', 'message': str(e)}


def start_automation(participant_id, automation_id):
    """
    Start an automation for a specific participant.
    """
    try:
        participant = ConversationParticipant.objects.get(id=participant_id)
        automation = Automation.objects.get(id=automation_id)

        logger.info(f"Starting automation '{automation.name}' for participant {participant.id}")

        # Check if participant already has an active automation state for this automation
        existing_state = AutomationState.objects.filter(
            participant=participant,
            automation=automation,
            status='ACTIVE'
        ).first()
        
        if existing_state:
            # Existing automation state found, marking it completed
            existing_state.status='COMPLETED'
            existing_state.updated_at=timezone.now()
            existing_state.save()
        
        # Apply default action ordering to ensure consistent ordering
        actions = automation.actions.all().order_by('order')
        actions_data = [
            {
                'action_type': action.action_type,
                'order': action.order,
                'configuration': action.configuration
            }
            for action in actions
        ]
        
        # Re-order actions based on automation type to ensure consistency
        ordered_actions_data = apply_default_action_ordering(automation.automation_type, actions_data)
        
        # Update action orders if they changed
        for i, action_data in enumerate(ordered_actions_data):
            action = actions.filter(action_type=action_data['action_type']).first()
            if action and action.order != action_data['order']:
                action.order = action_data['order']
                action.save()
        
        # Create automation state
        automation_state = AutomationState.objects.create(
            participant=participant,
            automation=automation,
            current_step_order=0,  # Start from first step (usually COMMENT_REPLY for comment automations)
            status='ACTIVE'
        )

        logger.info(f"Created automation state: {automation_state.id}")

        # Execute the automation
        execute_automation_step.delay(automation_state.id)
        
        return {'status': 'success', 'automation_state_id': automation_state.id}
        
    except Exception as e:
        logger.error(f"Error starting automation: {str(e)}")
        return {'status': 'error', 'message': str(e)}


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={'max_retries': 3, 'countdown': 30})
def execute_automation_step(self, automation_state_id):
    """
    Execute the next step in an automation.
    """
    try:
        logger.debug(f"Executing automation step for state ID: {automation_state_id}")
        automation_state = AutomationState.objects.get(id=automation_state_id)
        
        if automation_state.status != 'ACTIVE':
            return {'status': 'skipped', 'reason': 'Automation not active'}
        
        # Get the next action to execute
        next_action = Action.objects.filter(
            automation=automation_state.automation,
            order=automation_state.current_step_order
        ).first()

        logger.debug(f"Next action to execute: {next_action.action_type if next_action else 'None'}")

        if not next_action:
            # No more actions, mark as completed
            automation_state.status = 'COMPLETED'
            automation_state.save()
            return {'status': 'completed', 'message': 'Automation completed'}
        

        if next_action.action_type == 'ASK_TO_FOLLOW':
            if is_user_following_business_account(automation_state.participant.psid, automation_state.automation.instagram_account):
                # User is already following, skip this action
                automation_state.current_step_order += 1
                automation_state.save()
                return execute_automation_step.delay(automation_state_id)

        # Execute the action
        success = execute_action(next_action, automation_state.participant)
        
        if success:
            # Move to next step
            automation_state.current_step_order += 1
            
            # Check if this was the last action
            total_actions = automation_state.automation.actions.count()
            if automation_state.current_step_order >= total_actions:
                # This was the last action, mark as completed
                automation_state.status = 'COMPLETED'
                automation_state.save()
                return {'status': 'completed', 'message': 'Automation completed after last action'}
            else:
                # Save the updated step order
                automation_state.save()
                
                # Handle different action types for next step scheduling
                if next_action.action_type == 'WAIT':
                    # For WAIT actions, schedule next step after delay
                    schedule_next_step(automation_state_id, json.loads(next_action.configuration))
                elif next_action.action_type == 'COMMENT_REPLY' and automation_state.current_step_order == 1:
                    # Only auto-continue after COMMENT_REPLY if it was step 0 (first step)
                    # This ensures COMMENT_REPLY executes immediately with next action
                    execute_automation_step.delay(automation_state_id)
                # For all other actions (SEND_MESSAGE, ASK_EMAIL, ASK_TO_FOLLOW, FOLLOWUP_MESSAGE, ADD_TAG)
                # Wait for user response - the next step will be triggered by continue_automation_with_response
        
        return {'status': 'success', 'executed_action': next_action.action_type}
        
    except Exception as e:
        logger.error(f"Error executing automation step: {str(e)}")
        return {'status': 'error', 'message': str(e)}


def execute_action(action, participant):
    """
    Execute a specific action.
    """
    try:
        if isinstance(action.configuration, str):
            # If configuration is a string, parse it as JSON
            try:
                action_configuration = json.loads(action.configuration)
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON in action configuration: {action.configuration}")
                return False
        else:
            # If already a dict, use it directly
            action_configuration = action.configuration

        if action.action_type in ['SEND_MESSAGE', 'ASK_EMAIL', 'ASK_TO_FOLLOW', 'FOLLOWUP_MESSAGE']:
            
            message_text = action_configuration.get('text', '')
            buttons = action_configuration.get('buttons', [])
            in_reply_to = None
            recipient_id = participant.psid
            recipient_key = 'id'

            if participant.participant_type == 'COMMENT':
                
                # For comment participants, reply to the latest comment
                latest_comment = MessageLog.objects.filter(
                    participant=participant,
                    direction='INBOUND'
                ).order_by('-timestamp').first()
                if latest_comment and latest_comment.message_type == 'COMMENT':
                    recipient_id = latest_comment.external_id  # For comments, recipient is the comment ID
                    in_reply_to = latest_comment
                    recipient_key = 'comment_id'


            if message_text:
                if buttons:
                    logger.debug("Sending message with buttons")
                    # Send message with buttons using template format
                    success = send_instagram_message_with_buttons(
                        recipient_id=recipient_id,
                        message_text=message_text,
                        buttons=buttons,
                        instagram_account=participant.instagram_account,
                        recipient_key=recipient_key
                    )
                else:
                    logger.debug("Sending message without buttons")
                    # Use the existing Instagram messaging utility function
                    success = send_instagram_message(
                        recipient_id=recipient_id,
                        message_text=message_text,
                        instagram_account=participant.instagram_account,
                        recipient_key=recipient_key
                    )
                
                # Log the message (even for comment participants, responses go as DMs)
                MessageLog.objects.create(
                    participant=participant,
                    direction='OUTBOUND',
                    message_type='INSTA_DM',
                    message_text=message_text,
                    raw_data={
                        'action_type': action.action_type,
                        'success': success,
                        'task_execution': True,
                        'triggered_by': participant.participant_type,  # Track if triggered by comment or INSTA_DM
                        'action_id': action.id,
                        'automation_id': action.automation.id if hasattr(action, 'automation') else None,
                        'has_buttons': bool(buttons)
                    },
                    in_reply_to=in_reply_to
                )
                return success
        
        elif action.action_type == 'COMMENT_REPLY':
            reply_texts = action_configuration.get('text', [])
            
            # Handle case when message_texts is not an array
            if isinstance(reply_texts, str):
                reply_text = reply_texts
            elif isinstance(reply_texts, list) and reply_texts:
                reply_text = random.choice(reply_texts)
            else:
                reply_text = ''

            if reply_text:
                # Get the latest comment from this participant
                latest_comment = MessageLog.objects.filter(
                    participant=participant,
                    message_type='COMMENT',
                    direction='INBOUND'
                ).order_by('-timestamp').first()
                
                if not latest_comment:
                    logger.error(f"No comment found for participant {participant.id}")
                    return False
                
                # Send comment reply using utility function
                success = send_comment_reply(
                    comment_id=latest_comment.external_id,
                    reply_text=reply_text,
                    instagram_account=participant.instagram_account
                )
                
                # Log the comment reply
                MessageLog.objects.create(
                    participant=participant,
                    direction='OUTBOUND',
                    message_type='COMMENT_REPLY',
                    message_text=reply_text,
                    in_reply_to=latest_comment,
                    raw_data={
                        'action_type': action.action_type,
                        'success': success,
                        'task_execution': True,
                        'triggered_by': participant.participant_type,
                        'action_id': action.id,
                        'automation_id': action.automation.id if hasattr(action, 'automation') else None,
                        'response_method': 'comment_reply'
                    }
                )
                return success
        
        elif action.action_type == 'ADD_TAG':
            tag_name = action_configuration.get('tag', '')
            if tag_name:
                # Add tag to participant
                if 'tags' not in participant.custom_fields:
                    participant.custom_fields['tags'] = []
                
                if tag_name not in participant.custom_fields['tags']:
                    participant.custom_fields['tags'].append(tag_name)
                    participant.save()
                return True
        
        elif action.action_type == 'WAIT':
            # WAIT actions are handled in the scheduling logic
            return True
        
        return False
        
    except Exception as e:
        logger.error(f"Error executing action: {str(e)}")
        return False


def schedule_next_step(automation_state_id, wait_config):
    """
    Schedule the next automation step after a wait period.
    """
    duration = wait_config.get('duration', 5)
    unit = wait_config.get('unit', 'minutes')
    
    # Convert to seconds
    if unit == 'seconds':
        delay_seconds = duration
    elif unit == 'minutes':
        delay_seconds = duration * 60
    elif unit == 'hours':
        delay_seconds = duration * 3600
    elif unit == 'days':
        delay_seconds = duration * 86400
    else:
        delay_seconds = 300  # Default to 5 minutes
    
    # Schedule the next step
    execute_automation_step.apply_async(
        args=[automation_state_id],
        countdown=delay_seconds
    )


@shared_task
def cleanup_old_logs():
    """
    Cleanup old message logs to save database space.
    Run this task periodically (e.g., daily).
    """
    try:
        # Delete logs older than 90 days
        cutoff_date = timezone.now() - timezone.timedelta(days=90)
        
        deleted_count = MessageLog.objects.filter(
            timestamp__lt=cutoff_date
        ).delete()[0]
        
        logger.info(f"Cleaned up {deleted_count} old message logs")
        return {'status': 'success', 'deleted_count': deleted_count}
        
    except Exception as e:
        logger.error(f"Error cleaning up logs: {str(e)}")
        return {'status': 'error', 'message': str(e)}


def check_dm_automation_triggers(participant_id, message_text):
    """
    Check if the incoming message triggers any automations.
    """
    try:
        participant = ConversationParticipant.objects.get(id=participant_id)

        logger.debug(f"Checking automation triggers for participant: {participant.id}")

        # Get all active automations for this Instagram account
        automations = Automation.objects.filter(
            instagram_account=participant.instagram_account,
            automation_type='INSTA_DM',
            is_enabled=True
        ).prefetch_related('triggers', 'actions')

        logger.debug(f"Found {automations.count()} active automations")

        for automation in automations:
            logger.debug(f"Checking automation: {automation.name}")

            for trigger in automation.triggers.all():
                logger.debug(f"Checking trigger {trigger.trigger_type} for automation {automation.name}")
                if should_trigger_automation(trigger, message_text, participant):

                    logger.info(f"Trigger matched for automation '{automation.name}' with trigger {trigger.trigger_type}")
                    # Start or continue the automation
                    start_automation(participant.id, automation.id)
                    break  # Only trigger the first matching automation per message
        
        return {'status': 'success', 'checked_automations': automations.count()}
        
    except Exception as e:
        logger.error(f"Error checking automation triggers: {str(e)}")
        return {'status': 'error', 'message': str(e)}


def check_comment_automation_triggers(participant_id, comment_text, media_id):
    """
    Check if the incoming comment triggers any comment-based automations.
    Priority system:
    1. First priority: automations with target_scope='SPECIFIC' and media_id in target_ids
    2. Second priority: automations with target_scope='ALL'
    """
    try:
        participant = ConversationParticipant.objects.get(id=participant_id)

        logger.debug(f"Checking comment automation triggers for participant: {participant.id}")
        logger.debug(f"Media ID: {media_id}")

        # Get all active COMMENT automations for this Instagram account
        all_automations = Automation.objects.filter(
            instagram_account=participant.instagram_account,
            automation_type='COMMENT',
            is_enabled=True
        ).prefetch_related('triggers', 'actions')

        logger.debug(f"Found {all_automations.count()} comment automations")

        # Priority 1: Specific automations that target this media_id
        specific_automations = all_automations.filter(
            target_scope="SPECIFIC",
            target_ids__contains=[media_id]
        )

        logger.debug(f"Specific automations for media {media_id}: {specific_automations.count()}")

        # Check specific automations first (highest priority)
        triggered_automation = None
        for automation in specific_automations:
            logger.debug(f"Checking specific comment automation: {automation.name}")

            for trigger in automation.triggers.all():
                logger.debug(f"Checking trigger {trigger.trigger_type} for automation {automation.name}")
                if should_trigger_automation(trigger, comment_text, participant):
                    logger.info(f"Trigger matched for specific automation '{automation.name}' with trigger {trigger.trigger_type}")
                    triggered_automation = automation
                    break
            
            if triggered_automation:
                break
        
        # If no specific automation triggered, check general automations
        if not triggered_automation:
            # Priority 2: General automations that apply to all posts
            general_automations = all_automations.filter(target_scope="ALL")
            logger.debug(f"General automations: {general_automations.count()}")

            for automation in general_automations:
                logger.debug(f"Checking general comment automation: {automation.name}")

                for trigger in automation.triggers.all():
                    logger.debug(f"Checking trigger {trigger.trigger_type} for automation {automation.name}")
                    if should_trigger_automation(trigger, comment_text, participant):
                        logger.info(f"Trigger matched for general automation '{automation.name}' with trigger {trigger.trigger_type}")
                        triggered_automation = automation
                        break
                
                if triggered_automation:
                    break
        
        # Start the automation if one was triggered
        if triggered_automation:
            start_automation(participant.id, triggered_automation.id)
            return {'status': 'success', 'triggered_automation': triggered_automation.name, 'checked_automations': all_automations.count()}
        else:
            return {'status': 'success', 'triggered_automation': None, 'checked_automations': all_automations.count()}
        
    except Exception as e:
        logger.error(f"Error checking comment automation triggers: {str(e)}")
        return {'status': 'error', 'message': str(e)}


def should_trigger_automation(trigger:Trigger, message_text, participant):
    """
    Check if a specific trigger should fire based on the message content.
    """
    logger.debug(f"Checking trigger {trigger.trigger_type}")

    if trigger.trigger_type == 'KEYWORD':
        if isinstance(trigger.configuration, str):
            # If configuration is a string, parse it as JSON
            try:
                trigger_configuration = json.loads(trigger.configuration)
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON in trigger configuration for trigger {trigger.id}")
                return False
        else:
            # If already a dict, use it directly
            trigger_configuration = trigger.configuration

        keywords = trigger_configuration.get('keywords', [])
        match_type = trigger_configuration.get('match_type', 'contains')

        logger.debug(f"Keywords: {len(keywords)} keywords, Match type: {match_type}")
        message_lower = message_text.lower()
        
        for keyword in keywords:
            keyword_lower = keyword.lower()
            
            if match_type == 'exact' and message_lower == keyword_lower:
                return True
            elif match_type == 'contains' and keyword_lower in message_lower:
                return True
            elif match_type == 'starts_with' and message_lower.startswith(keyword_lower):
                return True

    elif trigger.trigger_type == 'ANY_MESSAGE':
        # Any message triggers always match, but add safeguard to prevent loops
        # Don't trigger if there's already an active automation of the same type for this participant
        # existing_active_automation = AutomationState.objects.filter(
        #     participant=participant,
        #     automation__automation_type=trigger.automation.automation_type,
        #     status='ACTIVE'
        # ).first()
        
        # if existing_active_automation:
        #     print(f"Skipping ANY_MESSAGE trigger - participant already has active {trigger.automation.automation_type} automation")
        #     return False
            
        return True
    
    elif trigger.trigger_type == 'FIRST_MESSAGE':
        # Check if this is the first message from this participant
        message_count = MessageLog.objects.filter(
            participant=participant,
            direction='INBOUND'
        ).count()
        return message_count == 1
    
    elif trigger.trigger_type == 'STORY_REPLY':
        # Story reply triggers always match when the event type matches
        return True
    
    return False


@shared_task(bind=True, autoretry_for=(Exception,), retry_kwargs={'max_retries': 3, 'countdown': 30})
def subscribe_to_webhook_task(self, encrypted_access_token):
    """
    Subscribe the Instagram account to webhook events.
    """
    try:
        from .models import InstagramAccount
        from automations.utils import decrypt_data
        
        access_token = decrypt_data(encrypted_access_token)
        
        # Get the Instagram account associated with this access token
        instagram_account = InstagramAccount.objects.filter(
            page_access_token=encrypted_access_token,
            is_active=True
        ).first()
        
        if not instagram_account:
            logger.warning("No active Instagram account found for the provided access token")
            return {'status': 'error', 'message': 'Instagram account not found'}
        
        # Subscribe to webhook events using the utility function
        from services.facebook import FacebookApiClient
        from services.instagram import InstagramApiClient
        
        if instagram_account.login_type == 'facebook':
            fb_service = FacebookApiClient(access_token=access_token)
        else:
            fb_service = InstagramApiClient(access_token=access_token)

        success = fb_service.subscribe_to_webhook()
        
        if success:
            logger.info(f"Successfully subscribed to webhook for Instagram account ID: {instagram_account.id}")
            return {'status': 'success', 'subscribed': True}
        else:
            logger.error(f"Failed to subscribe to webhook for Instagram account ID: {instagram_account.id}")
            return {'status': 'error', 'message': 'Subscription failed'}
        
    except Exception as e:
        logger.error(f"Error subscribing to webhook: {str(e)}")
        return {'status': 'error', 'message': str(e)}
