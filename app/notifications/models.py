from django.conf import settings
from django.db import models
from django.utils import timezone


class Pairing(models.Model):
    chat_id = models.BigIntegerField(primary_key=True)
    digest = models.CharField(max_length=64, unique=True)
    expires = models.DateTimeField()


class Subscription(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    chat_id = models.BigIntegerField(unique=True)


class Delivery(models.Model):
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE)
    event = models.CharField(max_length=80)
    text = models.TextField()
    admin_only = models.BooleanField(default=False)
    due = models.DateTimeField(default=timezone.now, db_index=True, null=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    message_id = models.BigIntegerField(null=True)
    sent_at = models.DateTimeField(null=True)

    class Meta:
        unique_together = ("subscription", "event")
