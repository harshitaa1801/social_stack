#!/bin/bash

set -e

# Wait for database connection to be ready
echo "Waiting for database connection..."
python -c "
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'convoboost.settings')
django.setup()
from django.db import connection
connection.ensure_connection()
print('Database connection successful!')
"

# Start the application based on the command argument
if [ "$1" = "worker" ]; then
  echo "Starting Celery worker (skipping migrations)..."
  exec celery -A convoboost worker \
    --loglevel=info \
    --concurrency=4 \
    --max-tasks-per-child=1000 \
    --prefetch-multiplier=1 \
    --pool=prefork \
    --time-limit=1800 \
    --soft-time-limit=1500
else
  # Only run migrations and collectstatic for web service
  echo "Running database migrations..."
  python manage.py migrate --noinput

  echo "Collecting static files..."
  python manage.py collectstatic --noinput

  echo "Starting Django application with Gunicorn..."
  exec gunicorn convoboost.wsgi:application --bind 0.0.0.0:8000 --workers 4 --timeout 120 --access-logfile "-" --error-logfile "-"
fi
