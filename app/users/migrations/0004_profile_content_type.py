from django.db import migrations


def move_content_type(apps, schema_editor):
    # Preserve the ID referenced by permissions and admin log entries.
    content_types = apps.get_model("contenttypes", "ContentType").objects
    content_types.using(schema_editor.connection.alias).filter(
        app_label="clients", model="clientprofile"
    ).update(app_label="users")


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0003_clientprofile"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]
    operations = [migrations.RunPython(move_content_type, migrations.RunPython.noop)]
