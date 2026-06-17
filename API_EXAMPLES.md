# ConvoBoost API Examples

This document provides comprehensive examples for all API endpoints in the ConvoBoost Instagram DM Automation platform.

## Base URL
```
Development: http://localhost:8000/api/v1/
Production: https://yourdomain.com/api/v1/
```

## Authentication

All authenticated requests require a Bearer token in the Authorization header:
```http
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

---

## 🔐 Authentication Endpoints

### Register User
```http
POST /api/v1/auth/register/
Content-Type: application/json

{
  "username": "influencer123",
  "email": "user@example.com",
  "first_name": "John",
  "last_name": "Doe",
  "password": "securepassword123",
  "password_confirm": "securepassword123"
}
```

**Response (201 Created):**
```json
{
  "id": 1,
  "username": "influencer123",
  "email": "user@example.com",
  "first_name": "John",
  "last_name": "Doe",
  "date_joined": "2024-01-15T10:30:00Z"
}
```

### Login User
```http
POST /api/v1/auth/login/
Content-Type: application/json

{
  "username": "influencer123",
  "password": "securepassword123"
}
```

**Response (200 OK):**
```json
{
  "access": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJ0b2tlbl90eXBlIjoiYWNjZXNzIiwiZXhwIjoxNjczODc4ODAwLCJpYXQiOjE2NzM4NzUyMDAsImp0aSI6IjEyMzQ1Njc4OTAiLCJ1c2VyX2lkIjoxfQ.signature",
  "refresh": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJ0b2tlbl90eXBlIjoicmVmcmVzaCIsImV4cCI6MTY3Mzk2MTYwMCwiaWF0IjoxNjczODc1MjAwLCJqdGkiOiIwOTg3NjU0MzIxIiwidXNlcl9pZCI6MX0.signature",
  "user": {
    "id": 1,
    "username": "influencer123",
    "email": "user@example.com"
  }
}
```

### Refresh Token
```http
POST /api/v1/auth/refresh/
Content-Type: application/json

{
  "refresh": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9..."
}
```

**Response (200 OK):**
```json
{
  "access": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9..."
}
```

### Verify Token
```http
POST /api/v1/auth/verify/
Content-Type: application/json

{
  "token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9..."
}
```

**Response (200 OK):**
```json
{}
```

---

## 📱 Instagram Integration

### Connect Instagram Account
```http
POST /api/v1/instagram/connect/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "oauth_url": "https://api.instagram.com/oauth/authorize?client_id=YOUR_APP_ID&redirect_uri=YOUR_REDIRECT_URI&scope=user_profile,user_media&response_type=code",
  "message": "Redirect user to this URL to connect Instagram account"
}
```

### Instagram OAuth Callback
```http
POST /api/v1/instagram/callback/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "code": "AQBxyz123abc456def789..."
}
```

**Response (200 OK):**
```json
{
  "message": "Instagram account connected successfully",
  "account_id": "instagram_account_123"
}
```

### Disconnect Instagram Account
```http
DELETE /api/v1/instagram/disconnect/1/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "message": "Instagram account disconnected successfully"
}
```

### Instagram Webhook (Verification)
```http
GET /api/v1/webhooks/instagram/?hub.mode=subscribe&hub.challenge=1234567890&hub.verify_token=your_verify_token
```

**Response (200 OK):**
```
1234567890
```

### Instagram Webhook (Event Processing)
```http
POST /api/v1/webhooks/instagram/
Content-Type: application/json

{
  "object": "instagram",
  "entry": [
    {
      "id": "17841400008460056",
      "time": 1673875200,
      "messaging": [
        {
          "sender": {
            "id": "1234567890123456"
          },
          "recipient": {
            "id": "17841400008460056"
          },
          "timestamp": 1673875200,
          "message": {
            "mid": "m_message_id_123",
            "text": "Hello! I'm interested in your product. What are the prices?"
          }
        }
      ]
    }
  ]
}
```

**Response (200 OK):**
```json
{
  "status": "ok"
}
```

---

## 📋 Subscription Plans

### List Subscription Plans
```http
GET /api/v1/subscription-plans/
```

**Response (200 OK):**
```json
{
  "count": 5,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "name": "Free",
      "price_inr": "0.00",
      "max_automations": 2,
      "max_messages_per_month": 100,
      "is_active": true
    },
    {
      "id": 2,
      "name": "Starter",
      "price_inr": "499.00",
      "max_automations": 5,
      "max_messages_per_month": 1000,
      "is_active": true
    },
    {
      "id": 3,
      "name": "Professional",
      "price_inr": "1499.00",
      "max_automations": 20,
      "max_messages_per_month": 5000,
      "is_active": true
    },
    {
      "id": 4,
      "name": "Business",
      "price_inr": "4999.00",
      "max_automations": 100,
      "max_messages_per_month": 25000,
      "is_active": true
    },
    {
      "id": 5,
      "name": "Enterprise",
      "price_inr": "9999.00",
      "max_automations": 500,
      "max_messages_per_month": 100000,
      "is_active": true
    }
  ]
}
```

---

## 👤 User Profiles

### Get User Profile
```http
GET /api/v1/user-profiles/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "user": {
        "id": 1,
        "username": "influencer123",
        "email": "user@example.com",
        "first_name": "John",
        "last_name": "Doe",
        "date_joined": "2024-01-15T10:30:00Z"
      },
      "subscription_plan": {
        "id": 2,
        "name": "Starter",
        "price_inr": "499.00",
        "max_automations": 5,
        "max_messages_per_month": 1000,
        "is_active": true
      },
      "payment_gateway_customer_id": "cust_123456789"
    }
  ]
}
```

### Update User Profile
```http
PUT /api/v1/user-profiles/1/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "subscription_plan": 3,
  "payment_gateway_customer_id": "cust_987654321"
}
```

---

## 📱 Instagram Accounts

### List Instagram Accounts
```http
GET /api/v1/instagram-accounts/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "count": 2,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "instagram_username": "mystore_official",
      "is_active": true,
      "created_at": "2024-01-15T10:00:00Z",
      "updated_at": "2024-01-15T10:00:00Z"
    },
    {
      "id": 2,
      "instagram_username": "mystore_backup",
      "is_active": false,
      "created_at": "2024-01-16T14:30:00Z",
      "updated_at": "2024-01-16T14:30:00Z"
    }
  ]
}
```

### Toggle Instagram Account Status
```http
POST /api/v1/instagram-accounts/1/toggle_status/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "message": "Account deactivated",
  "is_active": false
}
```

---

## 🤖 Automations

### List Automations
```http
GET /api/v1/automations/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "count": 3,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "name": "Welcome Message Flow",
      "description": "Greet new customers and provide basic information",
      "is_enabled": true,
      "instagram_account": {
        "id": 1,
        "instagram_username": "mystore_official",
        "is_active": true,
        "created_at": "2024-01-15T10:00:00Z",
        "updated_at": "2024-01-15T10:00:00Z"
      },
      "triggers": [
        {
          "id": 1,
          "trigger_type": "KEYWORD",
          "configuration": {
            "keywords": ["hello", "hi", "hey", "start"],
            "match_type": "contains"
          }
        }
      ],
      "actions": [
        {
          "id": 1,
          "action_type": "SEND_MESSAGE",
          "order": 0,
          "configuration": {
            "text": "Hello! 👋 Welcome to our store. Thanks for reaching out! How can I help you today?"
          }
        },
        {
          "id": 2,
          "action_type": "ADD_TAG",
          "order": 1,
          "configuration": {
            "tag": "greeted"
          }
        }
      ],
      "created_at": "2024-01-15T10:00:00Z",
      "updated_at": "2024-01-15T10:00:00Z"
    }
  ]
}
```

### Create Automation
```http
POST /api/v1/automations/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "instagram_account": 1,
  "name": "Price Inquiry Response",
  "description": "Auto-respond to price questions with catalog info",
  "is_enabled": true,
  "triggers_data": [
    {
      "trigger_type": "KEYWORD",
      "configuration": {
        "keywords": ["price", "cost", "how much", "rates", "pricing"],
        "match_type": "contains"
      }
    }
  ],
  "actions_data": [
    {
      "action_type": "SEND_MESSAGE",
      "order": 0,
      "configuration": {
        "text": "Thanks for your interest! 💰 Our prices start from ₹499. Would you like to see our full product catalog?"
      }
    },
    {
      "action_type": "WAIT",
      "order": 1,
      "configuration": {
        "duration": 5,
        "unit": "minutes"
      }
    },
    {
      "action_type": "SEND_MESSAGE",
      "order": 2,
      "configuration": {
        "text": "Still interested? Feel free to ask any specific questions about our products! 😊"
      }
    },
    {
      "action_type": "ADD_TAG",
      "order": 3,
      "configuration": {
        "tag": "price_inquiry"
      }
    }
  ]
}
```

**Response (201 Created):**
```json
{
  "id": 2,
  "name": "Price Inquiry Response",
  "description": "Auto-respond to price questions with catalog info",
  "is_enabled": true,
  "instagram_account": {
    "id": 1,
    "instagram_username": "mystore_official"
  },
  "triggers": [
    {
      "id": 2,
      "trigger_type": "KEYWORD",
      "configuration": {
        "keywords": ["price", "cost", "how much", "rates", "pricing"],
        "match_type": "contains"
      }
    }
  ],
  "actions": [
    {
      "id": 3,
      "action_type": "SEND_MESSAGE",
      "order": 0,
      "configuration": {
        "text": "Thanks for your interest! 💰 Our prices start from ₹499..."
      }
    }
  ],
  "created_at": "2024-01-15T11:00:00Z",
  "updated_at": "2024-01-15T11:00:00Z"
}
```

### Update Automation
```http
PUT /api/v1/automations/1/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "name": "Updated Welcome Flow",
  "description": "Enhanced welcome message with emoji",
  "is_enabled": true
}
```

### Toggle Automation
```http
POST /api/v1/automations/1/toggle/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "message": "Automation disabled",
  "is_enabled": false
}
```

### Test Automation
```http
POST /api/v1/automations/1/test/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "message": "Test completed for automation: Welcome Message Flow",
  "test_results": {
    "triggers_tested": 1,
    "actions_tested": 2,
    "status": "success"
  }
}
```

---

## 🎯 Triggers

### List Triggers
```http
GET /api/v1/triggers/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

### Create Trigger
```http
POST /api/v1/triggers/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "automation": 1,
  "trigger_type": "FIRST_MESSAGE",
  "configuration": {}
}
```

**Response (201 Created):**
```json
{
  "id": 3,
  "automation": 1,
  "trigger_type": "FIRST_MESSAGE",
  "configuration": {}
}
```

### Story Reply Trigger
```http
POST /api/v1/triggers/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "automation": 1,
  "trigger_type": "STORY_REPLY",
  "configuration": {
    "story_types": ["photo", "video"]
  }
}
```

---

## ⚡ Actions

### List Actions
```http
GET /api/v1/actions/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

### Create Message Action
```http
POST /api/v1/actions/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "automation": 1,
  "action_type": "SEND_MESSAGE",
  "order": 0,
  "configuration": {
    "text": "Welcome to our store! 🛍️ How can we help you today?"
  }
}
```

### Create Tag Action
```http
POST /api/v1/actions/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "automation": 1,
  "action_type": "ADD_TAG",
  "order": 1,
  "configuration": {
    "tag": "new_customer"
  }
}
```

### Create Wait Action
```http
POST /api/v1/actions/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
Content-Type: application/json

{
  "automation": 1,
  "action_type": "WAIT",
  "order": 2,
  "configuration": {
    "duration": 30,
    "unit": "minutes"
  }
}
```

---

## 💬 Conversation Participants

### List Conversation Participants
```http
GET /api/v1/conversation-participants/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "count": 15,
  "next": "http://localhost:8000/api/v1/conversation-participants/?page=2",
  "previous": null,
  "results": [
    {
      "id": 1,
      "psid": "1234567890123456",
      "first_name": "Sarah",
      "last_name": "Johnson",
      "custom_fields": {
        "tags": ["interested", "potential_customer", "greeted"],
        "source": "instagram_story",
        "last_interaction": "2024-01-15T14:30:00Z"
      },
      "instagram_account": {
        "id": 1,
        "instagram_username": "mystore_official"
      },
      "message_count": 5
    },
    {
      "id": 2,
      "psid": "6543210987654321",
      "first_name": "Mike",
      "last_name": "Chen",
      "custom_fields": {
        "tags": ["price_inquiry", "following"],
        "source": "direct_message"
      },
      "instagram_account": {
        "id": 1,
        "instagram_username": "mystore_official"
      },
      "message_count": 3
    }
  ]
}
```

### Get Specific Participant
```http
GET /api/v1/conversation-participants/1/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

---

## 📨 Message Logs

### List Message Logs
```http
GET /api/v1/message-logs/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

### Filter Message Logs
```http
GET /api/v1/message-logs/?participant=1&direction=INBOUND&timestamp__gte=2024-01-15T00:00:00Z
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "count": 3,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "direction": "INBOUND",
      "message_text": "Hi! What are your store hours?",
      "timestamp": "2024-01-15T14:30:00Z",
      "participant": {
        "id": 1,
        "psid": "1234567890123456",
        "first_name": "Sarah",
        "last_name": "Johnson"
      },
      "raw_data": {
        "sender": {"id": "1234567890123456"},
        "recipient": {"id": "17841400008460056"},
        "message": {
          "mid": "m_message_id_123",
          "text": "Hi! What are your store hours?"
        }
      }
    },
    {
      "id": 2,
      "direction": "OUTBOUND",
      "message_text": "Hello! 👋 We're open Monday-Friday 9AM-6PM. How can I help you?",
      "timestamp": "2024-01-15T14:31:00Z",
      "participant": {
        "id": 1,
        "psid": "1234567890123456",
        "first_name": "Sarah",
        "last_name": "Johnson"
      },
      "raw_data": {
        "message_id": "sent_message_123"
      }
    }
  ]
}
```

---

## 📊 Analytics & Dashboard

### Dashboard Statistics
```http
GET /api/v1/dashboard/stats/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "total_automations": 5,
  "active_automations": 3,
  "total_messages_today": 25,
  "total_participants": 150,
  "connected_accounts": 2,
  "subscription_plan": "Starter",
  "usage_stats": {
    "messages_this_month": 450,
    "max_messages_per_month": 1000,
    "usage_percentage": 45.0
  }
}
```

### Message Analytics
```http
GET /api/v1/analytics/messages/?days=30
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "total_messages": 756,
  "inbound_messages": 423,
  "outbound_messages": 333,
  "unique_participants": 89,
  "active_automations": 3,
  "response_rate": 78.72
}
```

---

## 🔄 Automation States

### List Automation States
```http
GET /api/v1/automation-states/
Authorization: Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...
```

**Response (200 OK):**
```json
{
  "count": 25,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "participant": "Participant 1234567890123456 on mystore_official",
      "automation": "'Welcome Message Flow' on mystore_official",
      "current_step_order": 2,
      "status": "ACTIVE",
      "scheduled_until": null,
      "updated_at": "2024-01-15T14:35:00Z"
    },
    {
      "id": 2,
      "participant": "Participant 6543210987654321 on mystore_official",
      "automation": "'Price Inquiry Response' on mystore_official",
      "current_step_order": 1,
      "status": "PAUSED",
      "scheduled_until": "2024-01-15T15:00:00Z",
      "updated_at": "2024-01-15T14:30:00Z"
    }
  ]
}
```

---

## 🚨 Error Responses

### Authentication Error (401 Unauthorized)
```json
{
  "detail": "Given token not valid for any token type",
  "code": "token_not_valid",
  "messages": [
    {
      "token_class": "AccessToken",
      "token_type": "access",
      "message": "Token is invalid or expired"
    }
  ]
}
```

### Validation Error (400 Bad Request)
```json
{
  "username": ["This field is required."],
  "password": ["This field may not be blank."],
  "email": ["Enter a valid email address."]
}
```

### Permission Error (403 Forbidden)
```json
{
  "detail": "You do not have permission to perform this action."
}
```

### Not Found Error (404 Not Found)
```json
{
  "detail": "Not found."
}
```

### Server Error (500 Internal Server Error)
```json
{
  "detail": "A server error occurred."
}
```

---

## 📝 Additional Notes

### Pagination
Most list endpoints support pagination:
```http
GET /api/v1/automations/?page=2&page_size=50
```

### Filtering
Many endpoints support filtering:
```http
GET /api/v1/automations/?search=welcome&is_enabled=true
GET /api/v1/message-logs/?direction=INBOUND&timestamp__gte=2024-01-01
```

### Ordering
Use ordering parameters:
```http
GET /api/v1/message-logs/?ordering=-timestamp
GET /api/v1/automations/?ordering=name
```

### Field Selection
Some endpoints support field selection:
```http
GET /api/v1/automations/?fields=id,name,is_enabled
```

---

## 🔧 Development Testing

### Using curl
```bash
# Login
curl -X POST http://localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","password":"testpass123"}'

# Use token
curl -X GET http://localhost:8000/api/v1/automations/ \
  -H "Authorization: Bearer your_access_token_here"
```

### Using Python requests
```python
import requests

# Login
login_data = {
    "username": "testuser",
    "password": "testpass123"
}
response = requests.post("http://localhost:8000/api/v1/auth/login/", json=login_data)
token = response.json()["access"]

# Make authenticated request
headers = {"Authorization": f"Bearer {token}"}
automations = requests.get("http://localhost:8000/api/v1/automations/", headers=headers)
print(automations.json())
```

---

For interactive API documentation with the ability to test endpoints directly, visit `/api/docs/` in your browser after starting the development server.