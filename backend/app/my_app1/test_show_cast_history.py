from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from django.test import TestCase, override_settings, TransactionTestCase
from django.utils import timezone
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from rest_framework.exceptions import ValidationError
from .tests import make_actor, make_performance
from .models import PerformanceCast, PerformanceShow, PerformanceParticipation, DirectorsTheatre, promote_past_performances, promote_performance
from .serializers import PerfomanceSerializer, ActorsSerializer


@override_settings(PERFORMANCE_RELATIONS_ENABLED=False)
class ShowCastHistoryTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.a = make_actor('Первый актёр')
        self.b = make_actor('Второй актёр')
        self.past = self.now - timedelta(days=7)
        self.future = self.now + timedelta(days=7)

    def member(self, actor=None, role='Роль'):
        actor = actor or self.a
        return {'actor': actor.pk, 'actor_name': actor.name, 'role': role}

    def save(self, perf=None, **data):
        serializer = PerfomanceSerializer(perf, data=data, partial=perf is not None)
        serializer.is_valid(raise_exception=True)
        return serializer.save()

    def create(self, **extra):
        return self.save(title='Постановка', author='Автор', description='Описание', genre='Драма', age_limit='12+',
                         **{'afisha': True, 'cast': [self.member()], 'shows': [
                             {'show_datetime': self.past.isoformat()}, {'show_datetime': self.future.isoformat()},
                         ], **extra})

    def credits(self, actor):
        actor.refresh_from_db()
        return ActorsSerializer(actor).data['performance_credits']

    def test_return_and_next_cast_preserve_past_actor_before_and_after_promotion(self):
        perf = self.create(afisha=False)
        old_show = perf.shows.get(show_datetime=self.past)
        perf = self.save(perf, afisha=True, cast=[self.member(self.b, 'Новая роль')],
                         shows=[{'show_datetime': self.future.isoformat()}])
        self.assertTrue(perf.shows.filter(pk=old_show.pk).exists())
        credit = self.credits(self.a)[0]
        self.assertEqual(credit['shows'][0]['role'], 'Роль')
        self.assertEqual(credit['shows'][0]['show_id'], old_show.pk)
        self.assertFalse(self.credits(self.b))
        with patch('django.utils.timezone.now', return_value=self.future + timedelta(hours=2)):
            promote_past_performances()
            promote_performance(perf)
            self.assertEqual(self.credits(self.a)[0]['role'], 'Роль')
            self.assertEqual(self.credits(self.b)[0]['role'], 'Новая роль')
            self.assertEqual(perf.participations.count(), 2)

    def test_participation_is_visible_even_while_next_show_keeps_play_in_afisha(self):
        perf = self.create()
        self.assertTrue(perf.afisha)
        self.assertEqual(self.credits(self.a)[0]['shows'][0]['show_id'], perf.shows.first().pk)

    def test_ids_stay_stable_with_full_form_and_with_legacy_clients_without_ids(self):
        perf = self.create()
        ids = list(perf.shows.values_list('pk', flat=True))
        cast_id = perf.cast_members.get().pk
        for include_ids in (True, False):
            shows = [{'show_datetime': s.show_datetime.isoformat(), **({'id': s.pk} if include_ids else {})} for s in perf.shows.all()]
            self.save(perf, description='Правка описания', shows=shows,
                      cast=[{**self.member(), **({'id': cast_id} if include_ids else {})}])
            self.assertEqual(list(perf.shows.values_list('pk', flat=True)), ids)
            self.assertEqual(perf.cast_members.get().pk, cast_id)
        self.assertEqual(perf.participations.count(), 2)

    def test_custom_cast_and_explicit_empty_cast_are_not_overwritten_by_common_cast(self):
        perf = self.create(shows=[{'show_datetime': self.future.isoformat(), 'cast_is_custom': True, 'cast': []},
                                 {'show_datetime': (self.future + timedelta(days=1)).isoformat(), 'cast_is_custom': True, 'cast': [self.member(self.b)]}])
        self.save(perf, cast=[self.member(role='Другая')])
        empty, custom = list(perf.shows.all())
        self.assertTrue(empty.cast_recorded)
        self.assertFalse(empty.participants.exists())
        self.assertEqual(custom.participants.get().actor_id, self.b.pk)

    def test_past_cast_and_date_changes_are_rejected_atomically(self):
        perf = self.create()
        show = perf.shows.first()
        for data in ({'id': show.pk, 'show_datetime': self.future.isoformat()},
                     {'id': show.pk, 'show_datetime': show.show_datetime.isoformat(), 'cast_is_custom': True, 'cast': [self.member(self.b)]}):
            with self.assertRaises(ValidationError):
                self.save(perf, title='Не должно сохраниться', shows=[data])
            perf.refresh_from_db()
            self.assertEqual(perf.title, 'Постановка')
        self.assertEqual(show.participants.get().actor_id, self.a.pk)

    def test_omitting_past_show_retains_it_but_removing_future_cancels_assignments(self):
        perf = self.create()
        self.save(perf, shows=[])
        self.assertEqual(perf.shows.count(), 1)
        self.assertEqual(perf.participations.count(), 1)
        with patch('django.utils.timezone.now', return_value=self.future + timedelta(days=1)):
            self.assertEqual(len(self.credits(self.a)[0]['shows']), 1)

    def test_foreign_ids_and_duplicates_are_rejected_without_partial_changes(self):
        perf, other = self.create(), self.create()
        for data in ({'shows': [{'id': other.shows.first().pk, 'show_datetime': self.future.isoformat()}]},
                     {'cast': [{**self.member(), 'id': other.cast_members.get().pk}]},
                     {'cast': [self.member(), self.member()]},
                     {'shows': [{'show_datetime': self.future.isoformat()}] * 2}):
            with self.assertRaises(ValidationError):
                self.save(perf, title='Не должно сохраниться', **data)
            perf.refresh_from_db()
            self.assertEqual(perf.title, 'Постановка')
            self.assertEqual(perf.participations.count(), 2)

    def test_actor_legacy_edit_cannot_erase_or_change_dated_cast(self):
        perf = self.create(afisha=False)
        before = list(perf.participations.values())
        serializer = ActorsSerializer(self.a, data={'perfomances': [], 'role_in_perfomances': []}, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        self.assertEqual(list(perf.participations.values()), before)
        self.assertEqual(self.credits(self.a)[0]['role'], 'Роль')

    def test_old_undated_roles_are_preserved_without_assigning_past_show_dates(self):
        perf = make_performance(afisha=False)
        show = PerformanceShow.objects.create(performance=perf, show_datetime=self.past)
        PerformanceCast.objects.create(performance=perf, actor=self.a, role='Старая роль')
        self.save(perf, afisha=True, cast=[self.member(self.b)])
        credit = self.credits(self.a)[0]
        self.assertEqual(credit['undated_roles'], ['Старая роль'])
        self.assertEqual(credit['shows'], [])
        self.assertFalse(show.participants.exists())

    def test_anonymous_afisha_does_not_expose_cast_but_admin_can_edit_it(self):
        perf = self.create()
        public = PerfomanceSerializer(perf).data
        self.assertEqual(public['cast'], [])
        self.assertEqual(public['cast_history'], [])
        self.assertTrue(all(not show['cast'] for show in public['shows']))
        admin = SimpleNamespace(user=SimpleNamespace(is_authenticated=True, is_superuser=True))
        data = PerfomanceSerializer(perf, context={'request': admin}).data
        self.assertTrue(data['shows'][0]['cast'])
        self.assertEqual(len(data['cast_history']), 1)

    def test_snapshots_survive_actor_and_performance_deletion(self):
        perf = self.create()
        row = perf.participations.filter(show_datetime=self.past).get()
        self.a.delete()
        row.refresh_from_db()
        self.assertIsNone(row.actor_id)
        self.assertEqual(row.actor_name, 'Первый актёр')
        perf.delete()
        row.refresh_from_db()
        self.assertIsNone(row.performance_id)
        self.assertIsNone(row.show_id)
        self.assertEqual(row.title, 'Постановка')
        self.assertEqual(row.show_datetime, self.past)

    @override_settings(PERFORMANCE_RELATIONS_ENABLED=True)
    def test_fk_mode_preserves_previous_actor_after_current_cast_replacement(self):
        perf = self.create(afisha=False)
        self.save(perf, cast=[self.member(self.b)])
        self.assertEqual(self.credits(self.a)[0]['role'], 'Роль')

    def test_guest_and_director_participations_have_independent_snapshots(self):
        director = DirectorsTheatre.objects.create(name='Режиссёр', description='Биография')
        perf = self.create(cast=[{'director': director.pk, 'role': 'Король'}, {'actor_name': 'Гость', 'role': 'Посол'}])
        self.assertEqual(set(perf.participations.values_list('participant_type', flat=True)), {'guest', 'director'})
        director.delete()
        self.assertEqual(perf.participations.filter(actor_name='Режиссёр').count(), 2)

    @override_settings(PERFORMANCE_RELATIONS_ENABLED=True)
    def test_fk_mode_does_not_publish_future_roles_as_undated_history(self):
        perf = self.create(afisha=False)
        self.save(perf, cast=[self.member(self.b)])
        self.assertEqual(self.credits(self.b), [])

    def test_legacy_client_saving_a_show_does_not_reset_its_custom_cast(self):
        perf = self.create(shows=[{'show_datetime': self.future.isoformat(), 'cast_is_custom': True, 'cast': [self.member(self.b)]}])
        show = perf.shows.get()
        self.save(perf, cast=[self.member()], shows=[{'id': show.pk, 'show_datetime': (self.future + timedelta(hours=1)).isoformat()}])
        show.refresh_from_db()
        self.assertTrue(show.cast_is_custom)
        self.assertEqual(show.participants.get().actor_id, self.b.pk)
        self.assertEqual(show.participants.get().show_datetime, self.future + timedelta(hours=1))

    def test_malformed_legacy_arrays_are_not_truncated_by_promotion(self):
        self.a.perfomances = ['Старое название']
        self.a.role_in_perfomances = ['Старая роль', 'Роль без названия']
        self.a.save()
        perf = self.create()
        promote_performance(perf)
        self.a.refresh_from_db()
        self.assertEqual(self.a.role_in_perfomances, ['Старая роль', 'Роль без названия'])
        credits = self.credits(self.a)
        self.assertTrue(any(c.get('role') == 'Роль без названия' for c in credits))

    def test_worker_command_respects_manual_afisha_hold(self):
        from django.core.management import call_command
        perf = make_performance(afisha=True)
        perf.afisha_hold = True
        perf.save()
        PerformanceShow.objects.create(performance=perf, show_datetime=self.past)
        call_command('promote_past_performances', verbosity=0)
        perf.refresh_from_db()
        self.assertTrue(perf.afisha)

    def test_deleting_a_show_or_production_never_matures_cancelled_future_roles(self):
        perf = self.create()
        perf.shows.filter(show_datetime=self.future).delete()
        self.assertEqual(perf.participations.count(), 1)
        other = self.create()
        other.delete()
        self.assertEqual(PerformanceParticipation.objects.filter(title='Постановка', show_datetime__isnull=False).count(), 2)
        self.assertFalse(PerformanceParticipation.objects.filter(show_datetime=self.future).exists())


class CastHistoryMigrationTests(TransactionTestCase):
    def test_additive_migration_keeps_originals_and_does_not_guess_past_dates(self):
        executor = MigrationExecutor(connection)
        before = [('my_app1', '0028_remove_demo_site_reviews')]
        after = [('my_app1', '0030_preserve_cast_history')]
        try:
            executor.migrate(before)
            apps = executor.loader.project_state(before).apps
            Actor = apps.get_model('my_app1', 'Actors')
            Perf = apps.get_model('my_app1', 'Perfomances')
            Cast = apps.get_model('my_app1', 'PerformanceCast')
            Show = apps.get_model('my_app1', 'PerformanceShow')
            actor = Actor.objects.create(name='Сохранить', favorite_quote='Цитата', author_quote='Автор', image_url='', perfomances=['Постановка'], role_in_perfomances=['Историческая роль', 'Роль без названия'])
            perf = Perf.objects.create(title='Постановка', author='Автор', genre='Драма', description='Текст', age_limit='12+', afisha=False)
            cast = Cast.objects.create(performance=perf, actor=actor, role='Роль')
            past = Show.objects.create(performance=perf, show_datetime=timezone.now()-timedelta(days=1))
            future = Show.objects.create(performance=perf, show_datetime=timezone.now()+timedelta(days=1))
            actor_before = Actor.objects.values().get(pk=actor.pk)
            executor = MigrationExecutor(connection)
            executor.migrate(after)
            apps = executor.loader.project_state(after).apps
            Row = apps.get_model('my_app1', 'PerformanceParticipation')
            self.assertEqual(apps.get_model('my_app1', 'Actors').objects.values().get(pk=actor.pk), actor_before)
            self.assertTrue(apps.get_model('my_app1', 'PerformanceCast').objects.filter(pk=cast.pk).exists())
            self.assertFalse(Row.objects.filter(show_id=past.pk).exists())
            self.assertEqual(Row.objects.filter(show_id=future.pk).count(), 1)
            self.assertEqual(Row.objects.filter(performance_id=perf.pk, show__isnull=True, show_datetime__isnull=True).count(), 1)
            self.assertTrue(Row.objects.filter(actor_id=actor.pk, performance__isnull=True, show_datetime__isnull=True, title='Постановка', role='Историческая роль').exists())
            self.assertTrue(Row.objects.filter(actor_id=actor.pk, performance__isnull=True, title='', role='Роль без названия').exists())
            from importlib import import_module
            count = Row.objects.count()
            with transaction.atomic():
                import_module('my_app1.migrations.0030_preserve_cast_history').preserve(apps, SimpleNamespace(connection=connection))
            self.assertEqual(Row.objects.count(), count)
        finally:
            MigrationExecutor(connection).migrate(after)
