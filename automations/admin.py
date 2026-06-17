from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from .models import (
    UserProfile, InstagramAccount, Automation,
    Trigger, Action, AutomationState, ConversationParticipant, MessageLog
)
# ==============================================================================
# SUBSCRIPTION & USER MANAGEMENT
# ==============================================================================


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name_plural = 'Profile'

# Extend the User admin to include UserProfile
class ExtendedUserAdmin(UserAdmin):
    inlines = (UserProfileInline,)

# Re-register UserAdmin
admin.site.unregister(User)
admin.site.register(User, ExtendedUserAdmin)

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'payment_gateway_customer_id')
    search_fields = ('user__username', 'user__email', 'payment_gateway_customer_id')

# ==============================================================================
# INSTAGRAM ACCOUNT MANAGEMENT
# ==============================================================================

@admin.register(InstagramAccount)
class InstagramAccountAdmin(admin.ModelAdmin):
    list_display = ('instagram_username', 'get_users', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('instagram_username', 'user_profiles__user__username')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at', 'updated_at')
    
    def get_users(self, obj):
        """Get the usernames of users associated with this Instagram account."""
        users = [profile.user.username for profile in obj.user_profiles.all()]
        return ', '.join(users) if users else 'No users'
    get_users.short_description = 'Users'
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('instagram_username',)
        }),
        ('Connection Details', {
            'fields': ('page_access_token', 'is_active'),
            'description': 'Access tokens are encrypted for security.'
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

# ==============================================================================
# AUTOMATION MANAGEMENT
# ==============================================================================

class TriggerInline(admin.TabularInline):
    model = Trigger
    extra = 1

class ActionInline(admin.TabularInline):
    model = Action
    extra = 1
    ordering = ('order',)

@admin.register(Automation)
class AutomationAdmin(admin.ModelAdmin):
    list_display = ('name', 'instagram_account', 'is_enabled', 'created_at', 'updated_at')
    list_filter = ('is_enabled', 'created_at')
    search_fields = ('name', 'description', 'instagram_account__instagram_username')
    date_hierarchy = 'created_at'
    readonly_fields = ('created_at', 'updated_at')
    inlines = [TriggerInline, ActionInline]
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('instagram_account', 'name', 'description')
        }),
        ('Settings', {
            'fields': ('is_enabled',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

@admin.register(Trigger)
class TriggerAdmin(admin.ModelAdmin):
    list_display = ('automation', 'trigger_type', 'get_configuration_summary')
    list_filter = ('trigger_type', 'automation__instagram_account')
    search_fields = ('automation__name',)
    
    def get_configuration_summary(self, obj):
        config = obj.configuration
        if obj.trigger_type == 'KEYWORD' and 'keywords' in config:
            keywords = config['keywords'][:3]  # Show first 3 keywords
            summary = ', '.join(keywords)
            if len(config['keywords']) > 3:
                summary += f" (+{len(config['keywords']) - 3} more)"
            return summary
        return str(config)[:50]
    get_configuration_summary.short_description = 'Configuration'

@admin.register(Action)
class ActionAdmin(admin.ModelAdmin):
    list_display = ('automation', 'order', 'action_type', 'get_configuration_summary')
    list_filter = ('action_type', 'automation__instagram_account')
    search_fields = ('automation__name',)
    ordering = ('automation', 'order')
    
    def get_configuration_summary(self, obj):
        config = obj.configuration
        if obj.action_type == 'SEND_MESSAGE' and 'text' in config:
            return config['text'][:50] + "..." if len(config['text']) > 50 else config['text']
        return str(config)[:50]
    get_configuration_summary.short_description = 'Configuration'

@admin.register(AutomationState)
class AutomationStateAdmin(admin.ModelAdmin):
    list_display = ('participant', 'automation', 'current_step_order', 'status', 'scheduled_until', 'updated_at')
    list_filter = ('status', 'automation__instagram_account', 'updated_at')
    search_fields = ('participant__psid', 'automation__name')
    date_hierarchy = 'updated_at'
    readonly_fields = ('updated_at',)

# ==============================================================================
# CONVERSATION & MESSAGING
# ==============================================================================

class MessageLogInline(admin.TabularInline):
    model = MessageLog
    extra = 0
    readonly_fields = ('direction', 'message_text', 'timestamp')
    can_delete = False
    
    def has_add_permission(self, request, obj=None):
        return False

@admin.register(ConversationParticipant)
class ConversationParticipantAdmin(admin.ModelAdmin):
    list_display = ('get_full_name', 'psid', 'instagram_account', 'get_message_count')
    list_filter = ('instagram_account',)
    search_fields = ('psid', 'first_name', 'last_name', 'instagram_account__instagram_username')
    readonly_fields = ('psid',)
    inlines = [MessageLogInline]
    
    def get_full_name(self, obj):
        if obj.first_name or obj.last_name:
            return f"{obj.first_name or ''} {obj.last_name or ''}".strip()
        return f"User {obj.psid}"
    get_full_name.short_description = 'Name'
    
    def get_message_count(self, obj):
        return obj.messages.count()
    get_message_count.short_description = 'Messages'

@admin.register(MessageLog)
class MessageLogAdmin(admin.ModelAdmin):
    list_display = ('participant', 'direction', 'get_message_preview', 'timestamp')
    list_filter = ('direction', 'timestamp', 'participant__instagram_account')
    search_fields = ('message_text', 'participant__psid', 'participant__first_name', 'participant__last_name')
    date_hierarchy = 'timestamp'
    readonly_fields = ('timestamp',)
    
    def get_message_preview(self, obj):
        return obj.message_text[:100] + "..." if len(obj.message_text) > 100 else obj.message_text
    get_message_preview.short_description = 'Message Preview'
    
    fieldsets = (
        ('Message Details', {
            'fields': ('participant', 'direction', 'message_text', 'timestamp')
        }),
        ('Raw Data', {
            'fields': ('raw_data',),
            'classes': ('collapse',),
            'description': 'Raw webhook/API data for debugging'
        }),
    )

# ==============================================================================
# ADMIN SITE CUSTOMIZATION
# ==============================================================================

admin.site.site_header = 'ConvoBoost Admin'
admin.site.site_title = 'ConvoBoost'
admin.site.index_title = 'Instagram DM Automation Management'