from django.db import migrations


def activate_pending_accounts(apps, schema_editor):
    """Konta założone, gdy wymagane było potwierdzenie e-maila, a nigdy niepotwierdzone,
    stają się aktywne - rejestracja nie wymaga już potwierdzenia."""
    UserProfile = apps.get_model('core', 'UserProfile')
    User = apps.get_model('auth', 'User')
    pending = UserProfile.objects.filter(email_confirmed=False).values_list('user_id', flat=True)
    User.objects.filter(pk__in=list(pending), is_active=False).update(is_active=True)


class Migration(migrations.Migration):

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('core', '0004_email_confirmation_forum_images'),
    ]

    operations = [
        migrations.RunPython(activate_pending_accounts, migrations.RunPython.noop),
        migrations.RemoveField(model_name='userprofile', name='email_confirmed'),
    ]
