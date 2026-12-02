"""Ticket system, step 2/3: move legacy data into the new structure (data only)."""
import re
import secrets

from django.db import migrations


def forwards(apps, schema_editor):
    alias = schema_editor.connection.alias
    ContactMessage = apps.get_model('website', 'ContactMessage')
    ContactReply = apps.get_model('website', 'ContactReply')
    TicketNote = apps.get_model('website', 'TicketNote')

    for item in ContactMessage.objects.using(alias).iterator():
        ContactMessage.objects.using(alias).filter(pk=item.pk).update(public_token=secrets.token_urlsafe(24))

        # The old inbox joined notes with a literal backslash-n; split on that and on real newlines.
        for chunk in re.split(r'\\n|\r?\n', item.admin_note or ''):
            chunk = chunk.strip()
            if chunk:
                TicketNote.objects.using(alias).create(ticket_id=item.pk, body=chunk)

        # support_reply used to be a second copy of the staff answer; make sure it exists as a message.
        legacy = (item.support_reply or '').strip()
        if legacy and not ContactReply.objects.using(alias).filter(
                conversation_id=item.pk, sender_role='support', body=legacy).exists():
            reply = ContactReply.objects.using(alias).create(conversation_id=item.pk, sender_role='support', body=legacy)
            if item.replied_at:
                ContactReply.objects.using(alias).filter(pk=reply.pk).update(created_at=item.replied_at)


class Migration(migrations.Migration):
    dependencies = [('website', '0026_ticket_schema')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
