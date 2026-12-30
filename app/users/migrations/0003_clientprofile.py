from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    # Existing installations already created this table in the former app.
    replaces = [("clients", "0001_initial"), ("clients", "0002_initial")]
    dependencies = [("users", "0002_alter_user_managers_alter_user_role")]

    operations = [
        migrations.CreateModel(
            name="ClientProfile",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name="ID")),
                ("phone", models.CharField(max_length=20)),
                ("address", models.TextField()),
                ("user", models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="profile",
                    to="users.user",
                )),
            ],
            options={"db_table": "clients_clientprofile"},
        ),
    ]
