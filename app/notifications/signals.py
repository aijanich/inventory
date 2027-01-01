from uuid import uuid4

from django.db.models import Q
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from orders.models import Order
from products.models import Product
from transactions.models import Payment, ProductTransaction
from .models import Delivery, Subscription
from .reports import money


@receiver(pre_save, sender=Payment)
@receiver(pre_save, sender=ProductTransaction)
@receiver(pre_save, sender=Product)
def detect_edit(sender, instance, raw, update_fields, using, **kwargs):
    if raw or instance._state.adding:
        return
    fields = [field.attname for field in sender._meta.concrete_fields
              if not field.primary_key and not getattr(field, "auto_now", False)
              and (update_fields is None or field.name in update_fields or field.attname in update_fields)]
    previous = sender.objects.using(using).filter(pk=instance.pk).values(*fields).first()
    instance._notify_edit = previous is not None and any(
        previous[name] != getattr(instance, name) for name in fields
    )


@receiver(post_save, sender=Product)
@receiver(post_save, sender=ProductTransaction)
@receiver(post_save, sender=Payment)
@receiver(post_save, sender=Order)
def queue_event(sender, instance, created, raw, **kwargs):
    if raw or (created and sender is Product):
        return
    if not created and sender is not Order and not getattr(instance, "_notify_edit", False):
        return
    owner = instance.user if sender is Order else (instance.client.user if instance.client_id else None)
    recipients = list(Subscription.objects.filter(user__is_active=True).filter(
        Q(user=owner) | Q(user__is_staff=True) | Q(user__role="admin")
    ))
    event = f"{sender._meta.label}:{instance.pk}"
    if not created:
        # A previous customer must not receive queued updates after reassignment.
        outdated = Delivery.objects.filter(
            Q(event=event) | Q(event__startswith=f"{event}:edit:")
        ).exclude(subscription__in=recipients)
        if sender is not Order:
            outdated = outdated.filter(due__isnull=False)
            event = f"{event}:edit:{uuid4().hex[:20]}"
        outdated.delete()
    if not recipients:
        return
    if sender is Order:
        title = "Yangi buyurtma" if created else "Buyurtma yangilandi"
        text = (f"🛒 {title} #{instance.pk}\n{instance.product.name} • {instance.color.name}"
                f"\nSoni: {instance.count}\nO‘lchamlar: {instance.sizes[:500]}")
    elif sender is Payment:
        title = "To‘lov kiritildi" if created else "To‘lov yangilandi"
        text = f"💳 {title} #{instance.pk}\nSumma: {money(instance.amount)}"
    elif sender is Product:
        text = (f"📦 Mahsulot yangilandi #{instance.pk}\n{instance.name} ({instance.code})"
                f"\nNarxi: {money(instance.price)}")
    else:
        title = "Yangi tovar" if created else "Tovar yangilandi"
        text = (f"📦 {title} #{instance.pk}\n{instance.product.name} • {instance.color or '-'}"
                f"\nSoni: {instance.quantity}\nSumma: {money(instance.total_amount)}")
    if sender in (Payment, ProductTransaction):
        text += f"\nBalans: {money(instance.client.balance)}"
    if owner:
        text += f"\nMijoz: {owner.username}"
    if sender is Order:
        for sub in recipients:
            Delivery.objects.update_or_create(
                subscription=sub, event=event,
                defaults={"text": text, "admin_only": sub.user_id != owner.pk,
                          "due": timezone.now(), "attempts": 0},
            )
        return
    Delivery.objects.bulk_create([
        Delivery(subscription=s, event=event,
                 text=text, admin_only=owner is None or s.user_id != owner.pk)
        for s in recipients
    ], ignore_conflicts=True)
