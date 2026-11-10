"""Business time serialization shared by services and API serializers."""
from django.utils import timezone


def model_time(value):
    """Serialize stored UTC time in the configured business timezone."""
    if not value:
        return None
    if timezone.is_naive(value):
        value = timezone.make_aware(value, timezone.get_default_timezone())
    return timezone.localtime(value, timezone.get_default_timezone()).isoformat()
