from django.db.models import Q
from django.db.models.signals import post_save
from django.dispatch import receiver

from orders.models import Order
from transactions.models import Payment, ProductTransaction
from .models import Delivery, Subscription
from .reports import money


@receiver(post_save, sender=ProductTransaction)
@receiver(post_save, sender=Payment)
@receiver(post_save, sender=Order)
def queue_event(sender, instance, created, raw, **kwargs):
    if raw or not created:
        return
    owner = instance.user if sender is Order else instance.client.user
    recipients = list(Subscription.objects.filter(user__is_active=True).filter(
        Q(user=owner) | Q(user__is_staff=True) | Q(user__role="admin")
    ))
    if not recipients:
        return
    if sender is Order:
        text = (f"🛒 Yangi buyurtma #{instance.pk}\n{instance.product.name} • {instance.color.name}"
                f"\nSoni: {instance.count}\nO‘lchamlar: {instance.sizes[:500]}")
    elif sender is Payment:
        text = f"💳 To‘lov kiritildi #{instance.pk}\nSumma: {money(instance.amount)}"
    else:
        text = (f"📦 Yangi tovar #{instance.pk}\n{instance.product.name} • {instance.color or '-'}"
                f"\nSoni: {instance.quantity}\nSumma: {money(instance.total_amount)}")
    if sender is not Order:
        text += f"\nBalans: {money(instance.client.balance)}"
    text += f"\nMijoz: {owner.username}"
    Delivery.objects.bulk_create([
        Delivery(subscription=s, event=f"{sender._meta.label}:{instance.pk}",
                 text=text, admin_only=s.user_id != owner.pk)
        for s in recipients
    ], ignore_conflicts=True)
