"""Show casts and historical credits. Call writers under the performance row lock."""
import hashlib
import json
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import PerformanceParticipation, PerformanceCast, join_actor_roles, split_actor_roles


def member_key(member):
    actor = member.get('actor')
    director = member.get('director')
    if actor:
        return ('actor', actor.pk, member.get('role', '').strip())
    if director:
        return ('director', director.pk, member.get('role', '').strip())
    return ('guest', member.get('actor_name', '').strip(), member.get('role', '').strip())


def row_data(row):
    return {'actor': row.actor, 'director': row.director, 'actor_name': row.actor_name, 'role': row.role}


def participation_defaults(performance, show, member):
    key = member_key(member)
    identity = hashlib.sha256(json.dumps([performance.pk, show.pk if show else None, *key], ensure_ascii=False).encode()).hexdigest()
    name = member['actor'].name if member.get('actor') else member['director'].name if member.get('director') else member.get('actor_name', '')
    return identity, dict(performance=performance, show=show, actor=member.get('actor'), director=member.get('director'),
                          participant_type=key[0], title=performance.title, actor_name=name,
                          role=member.get('role', '').strip(), show_datetime=show.show_datetime if show else None)


def validate_members(members):
    keys = [member_key(member) for member in members]
    if len(keys) != len(set(keys)):
        raise ValidationError({'cast': 'Один участник с одной ролью указан несколько раз.'})


def replace_show_cast(performance, show, members):
    validate_members(members)
    identities = []
    for member in members:
        identity, defaults = participation_defaults(performance, show, member)
        PerformanceParticipation.objects.update_or_create(identity=identity, defaults=defaults)
        identities.append(identity)
    show.participants.exclude(identity__in=identities).delete()
    show.cast_recorded = True
    show.save(update_fields=['cast_recorded'])


def preserve_undated_cast(performance):
    """Do not invent historical dates. Keep the known old cast before it is edited."""
    if performance.afisha:
        return
    for member in performance.cast_members.select_related('actor', 'director'):
        data = row_data(member)
        identity, defaults = participation_defaults(performance, None, data)
        # A dated assignment already covers this cast entry, including future plans.
        owner = {'actor_id': member.actor_id} if member.actor_id else {'director_id': member.director_id} if member.director_id else {'actor_name': member.actor_name, 'participant_type': 'guest'}
        if performance.participations.filter(role=member.role, **owner).exists():
            continue
        PerformanceParticipation.objects.get_or_create(identity=identity, defaults=defaults)


def sync_default_show_casts(performance, new_show_ids=()):
    members = [row_data(row) for row in performance.cast_members.select_related('actor', 'director')]
    for show in performance.shows.all():
        if not show.cast_is_custom and (show.show_datetime > timezone.now() or show.pk in new_show_ids):
            replace_show_cast(performance, show, members)


def sync_shows(performance, shows_data):
    """Keep IDs, even for legacy clients without IDs; omitted past shows are retained."""
    existing = {row.pk: row for row in performance.shows.select_for_update()}
    requested_ids = [data['id'] for data in shows_data if data.get('id')]
    if len(requested_ids) != len(set(requested_ids)) or any(pk not in existing for pk in requested_ids):
        raise ValidationError({'shows': 'ID показа повторяется или принадлежит другому спектаклю.'})
    dates = [data['show_datetime'] for data in shows_data]
    if len(dates) != len(set(dates)):
        raise ValidationError({'shows': 'Дата и время показа повторяются.'})
    seen, created = set(), set()
    for raw in shows_data:
        data = dict(raw)
        pk = data.pop('id', None)
        members = data.pop('participants', None)
        custom_flag = data.pop('cast_is_custom', None)
        show = existing.get(pk) if pk else next((s for s in existing.values() if s.pk not in seen and s.show_datetime == data['show_datetime']), None)
        custom = (show.cast_is_custom if show else False) if custom_flag is None else custom_flag
        if show and show.show_datetime <= timezone.now():
            if show.show_datetime != data['show_datetime']:
                raise ValidationError({'shows': 'Нельзя менять дату состоявшегося показа. Добавьте новый показ.'})
            if members is not None and custom:
                expected = {member_key(row_data(row)) for row in show.participants.select_related('actor', 'director')}
                if expected != {member_key(row) for row in members}:
                    raise ValidationError({'shows': 'Состав состоявшегося показа сохранён в истории и не заменяется.'})
        else:
            if show:
                for field, value in data.items():
                    setattr(show, field, value)
                show.cast_is_custom = custom
                show.save()
            else:
                show = performance.shows.create(**data, cast_is_custom=custom)
                created.add(show.pk)
            if custom:
                if members is None:
                    members = [row_data(row) for row in show.participants.select_related('actor', 'director')]
                replace_show_cast(performance, show, members)
        seen.add(show.pk)
    for pk, show in existing.items():
        if pk not in seen and show.show_datetime > timezone.now():
            show.participants.all().delete()
            show.delete()
    return created


def sync_template_cast(performance, members):
    validate_members(members)
    existing = list(performance.cast_members.select_related('actor', 'director'))
    ids = {row.pk for row in existing}
    requested_ids = [row['id'] for row in members if row.get('id')]
    if len(requested_ids) != len(set(requested_ids)) or any(pk not in ids for pk in requested_ids):
        raise ValidationError({'cast': 'ID записи состава повторяется или принадлежит другому спектаклю.'})
    desired = {member_key(row): row for row in members}
    retained = set()
    for row in existing:
        key = member_key(row_data(row))
        if key in desired and key not in retained:
            name = desired.pop(key).get('actor_name', '')
            if row.actor_name != name:
                row.actor_name = name
                row.save(update_fields=['actor_name'])
            retained.add(key)
        else:
            row.delete()
    for row in desired.values():
        PerformanceCast.objects.create(performance=performance, **{k: v for k, v in row.items() if k != 'id'})


def historical_rows(performance):
    now = timezone.now()
    return [row for row in performance.participations.all() if row.show_datetime is None or row.show_datetime <= now]


def merge_history_credits(person, base):
    now = timezone.now()
    groups = {}
    for row in person.participations.all():
        if row.show_datetime and row.show_datetime > now:
            continue
        perf = row.performance
        visible_id = perf.pk if perf and not perf.deleted_at else None
        key = ('performance', row.performance_id) if row.performance_id else ('snapshot', row.title)
        item = groups.setdefault(key, {'performance_id': visible_id, 'title': perf.title if perf else row.title,
                                      'legacy': visible_id is None, 'role': '', 'shows': [], 'undated_roles': []})
        item['role'] = join_actor_roles([item['role'], row.role])
        if row.show_datetime:
            item['shows'].append({'show_id': row.show_id, 'show_datetime': row.show_datetime.isoformat(), 'role': row.role})
        elif row.role not in item['undated_roles']:
            item['undated_roles'].append(row.role)
    results = list(groups.values())
    for entry in base:
        unlinked = [item for item in groups.values() if item['performance_id'] is None and item['title'] == entry.get('title')]
        if not entry.get('performance_id') and len(unlinked) == 1 and entry.get('role') and set(split_actor_roles(entry['role'])) <= set(split_actor_roles(unlinked[0]['role'])):
            continue
        candidates = [item for item in groups.values() if
                      (entry.get('performance_id') and item['performance_id'] == entry['performance_id']) or
                      (not entry.get('performance_id') and item['title'] == entry.get('title'))]
        if len(candidates) == 1 and entry.get('role') and set(split_actor_roles(entry['role'])) <= set(split_actor_roles(candidates[0]['role'])):
            continue
        results.append(entry)
    return results
