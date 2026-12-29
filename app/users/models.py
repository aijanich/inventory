from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models import Sum


class CustomUserManager(UserManager):
    def create_user(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", "client")
        return super().create_user(username, email=email, password=password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # Django's createsuperuser management command uses this path.
        # Ensure our required "role" field is set sensibly for superusers.
        extra_fields.setdefault("role", "admin")
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return super().create_superuser(username, email=email, password=password, **extra_fields)


class User(AbstractUser):
    ROLE_CHOICES = (
        ("admin", "Admin"),
        ("client", "Client"),
    )

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="client")

    objects = CustomUserManager()

    def __str__(self):
        return self.username


class ClientProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile"
    )
    phone = models.CharField(max_length=20)
    address = models.TextField()

    class Meta:
        db_table = "clients_clientprofile"

    def __str__(self):
        return self.user.username

    @property
    def total_products(self):
        return self.transactions.aggregate(
            total=Sum("total_amount")
        )["total"] or 0

    @property
    def total_payments(self):
        return self.payments.aggregate(
            total=Sum("amount")
        )["total"] or 0

    @property
    def balance(self):
        return self.total_products - self.total_payments
