"""Preserve known casts, without guessing who played in old show dates."""
import hashlib
import json
from itertools import zip_longest
from django.db import migrations
from django.utils import timezone


def preserve(apps, schema_editor):
    db = schema_editor.connection.alias
    Performance = apps.get_model('my_app1', 'Perfomances')
    Participation = apps.get_model('my_app1', 'PerformanceParticipation')
    now = timezone.now()
    # Keep one coherent snapshot while old workers/admin requests may still be running.
    if schema_editor.connection.vendor == 'postgresql':
        names = [apps.get_model('my_app1', model)._meta.db_table
                 for model in ('Perfomances', 'PerformanceShow', 'PerformanceCast')]
        quoted = ', '.join(schema_editor.connection.ops.quote_name(name) for name in names)
        with schema_editor.connection.cursor() as cursor:
            cursor.execute('LOCK TABLE ' + quoted + ' IN SHARE ROW EXCLUSIVE MODE')
    # Preserve pre-existing profile history as unlinked, undated snapshots. Do not
    # guess that a matching title refers to a particular production or show.
    Actor = apps.get_model('my_app1', 'Actors')
    for actor in Actor.objects.using(db).all().iterator():
        for index, (title, role) in enumerate(zip_longest(actor.perfomances or [], actor.role_in_perfomances or [], fillvalue='')):
            if not title and not role:
                continue
            identity = hashlib.sha256(json.dumps(
                ['legacy-array', actor.pk, index, title, role], ensure_ascii=False
            ).encode()).hexdigest()
            Participation.objects.using(db).get_or_create(identity=identity, defaults={
                'actor_id': actor.pk, 'participant_type': 'actor', 'title': title or '',
                'actor_name': actor.name, 'role': role or '',
            })
    for performance in Performance.objects.using(db).all().iterator():
        members = list(performance.cast_members.using(db).select_related('actor', 'director'))
        # Only upcoming shows have an unambiguous currently planned cast.
        shows = list(performance.shows.using(db).filter(show_datetime__gt=now))
        targets = ([None] if not performance.afisha else []) + shows
        for show in targets:
            for member in members:
                if member.actor_id:
                    kind, owner, name = 'actor', member.actor_id, member.actor.name
                elif member.director_id:
                    kind, owner, name = 'director', member.director_id, member.director.name
                else:
                    kind, owner, name = 'guest', member.actor_name.strip(), member.actor_name
                role = member.role.strip()
                identity = hashlib.sha256(json.dumps(
                    [performance.pk, show.pk if show else None, kind, owner, role], ensure_ascii=False
                ).encode()).hexdigest()
                Participation.objects.using(db).get_or_create(identity=identity, defaults={
                    'performance_id': performance.pk, 'show_id': show.pk if show else None,
                    'actor_id': member.actor_id, 'director_id': member.director_id,
                    'participant_type': kind, 'title': performance.title, 'actor_name': name,
                    'role': role, 'show_datetime': show.show_datetime if show else None,
                })
            if show:
                show.cast_recorded = True
                show.save(using=db, update_fields=['cast_recorded'])


class Migration(migrations.Migration):
    dependencies = [('my_app1', '0029_performanceshow_cast_is_custom_and_more')]
    operations = [migrations.RunPython(preserve, migrations.RunPython.noop)]
