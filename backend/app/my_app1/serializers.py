from rest_framework import serializers
from django.db import transaction
from django.conf import settings
from .performance_relations import performance_credits, legacy_entries
from .performance_history import (sync_shows, sync_template_cast, sync_default_show_casts,
                                  preserve_undated_cast, historical_rows, merge_history_credits)
from django.utils import timezone
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import (User, Perfomances, Actors, DirectorsTheatre,
                     News, Archive, Achievements,
                     PerformanceShow, PerformanceCast, PerformanceParticipation,
                     Review, ReviewReaction,
                     SiteContent, BirthdayGreeting, ActorBirthday,
                     SiteReview,
                     sync_performance_cast_to_actors,
                     sync_actor_roles_to_performances,
                     coalesce_actor_performance_arrays,
                     refresh_afisha_hold)
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.exceptions import AuthenticationFailed
from django.contrib.auth.models import update_last_login
from .authentication import check_session
from .actor_gender import actor_role_label


class BlankToNullMixin:
    """Пустые строки в указанных полях превращаем в None до валидации DRF."""
    blank_to_null_fields = ()

    def to_internal_value(self, data):
        if hasattr(data, 'copy'):
            data = data.copy()
        else:
            data = dict(data)
        for field in getattr(self, 'blank_to_null_fields', ()):
            if data.get(field) == '':
                data[field] = None
        return super().to_internal_value(data)


class UserSerializer(BlankToNullMixin, serializers.ModelSerializer):
    is_superuser = serializers.BooleanField(default=False)
    blank_to_null_fields = ('phone_number', 'email', 'deleted_at')

    class Meta:
        model = User
        # ВНИМАНИЕ: access_token / refresh_token намеренно НЕ отдаём наружу.
        fields = ['id', 'deleted_at', 'email', 'created_at',
                  'password', 'phone_number', 'is_superuser', 'profile_photo']
        extra_kwargs = {
            'password': {'write_only': True}
        }

    def validate(self, attrs):
        # На частичном обновлении (например, восстановление пользователя —
        # передаётся только deleted_at) берём недостающие значения из уже
        # сохранённого объекта, иначе валидация ломала бы restore/soft-delete.
        email = attrs.get('email', getattr(self.instance, 'email', None))
        phone_number = attrs.get('phone_number', getattr(self.instance, 'phone_number', None))
        if not email and not phone_number:
            raise serializers.ValidationError("Требуется email или номер телефона")
        request = self.context.get('request')
        if self.instance is not None and request and not request.user.is_superuser:
            forbidden = {'deleted_at', 'created_at', 'password', 'is_superuser'} & attrs.keys()
            if forbidden:
                raise serializers.ValidationError({
                    field: 'Это поле может менять только администратор.'
                    for field in forbidden
                })
        return attrs

    def create(self, validated_data):
        is_superuser = validated_data.pop('is_superuser', False)
        password = validated_data.pop('password')
        email = validated_data.pop('email', None) or None
        phone_number = validated_data.pop('phone_number', None) or None

        if is_superuser:
            user = User.objects.create_superuser(
                password=password,
                email=email,
                phone_number=phone_number,
                **validated_data
            )
        else:
            user = User.objects.create_user(
                password=password,
                email=email,
                phone_number=phone_number,
                **validated_data
            )
        return user

    def update(self, instance, validated_data):
        # Пароль хешируем, а не сохраняем в открытом виде.
        password = validated_data.pop('password', None)
        new_is_superuser = validated_data.pop('is_superuser', None)

        request = self.context.get('request')
        requester = getattr(request, 'user', None) if request else None

        # Менять роль может только суперпользователь (админ-панель «Пользователи»).
        if new_is_superuser is not None:
            if not (requester and requester.is_authenticated and requester.is_superuser):
                raise serializers.ValidationError({
                    'is_superuser': 'Недостаточно прав для изменения роли администратора.',
                })
            # Нельзя снять админку с самого себя — иначе можно остаться без доступа.
            if instance.pk == requester.pk and not new_is_superuser:
                raise serializers.ValidationError({
                    'is_superuser': 'Нельзя снять права администратора с собственного аккаунта.',
                })
            instance.is_superuser = bool(new_is_superuser)
            # Держим is_staff в синхроне с ролью админа сайта.
            instance.is_staff = bool(new_is_superuser)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        update_fields = set(validated_data)
        if password:
            update_fields.add('password')
        if new_is_superuser is not None:
            update_fields.update({'is_superuser', 'is_staff'})
        instance.save(update_fields=update_fields)
        return instance


class RegisterSerializer(serializers.ModelSerializer):
    """Регистрация обычного пользователя. Email обязателен, роль всегда обычная."""
    email = serializers.EmailField(required=True, allow_blank=False)

    class Meta:
        model = User
        fields = ['id', 'email', 'password', 'phone_number']
        extra_kwargs = {
            'password': {'write_only': True},
            'phone_number': {'required': False, 'allow_blank': True, 'allow_null': True},
        }

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Пользователь с таким email уже существует")
        return value

    def validate_phone_number(self, value):
        if value and User.objects.filter(phone_number=value).exists():
            raise serializers.ValidationError("Пользователь с таким телефоном уже существует")
        return value

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def create(self, validated_data):
        # Регистрация всегда создаёт обычного пользователя (никогда не админа).
        return User.objects.create_user(
            password=validated_data['password'],
            email=validated_data['email'],
            phone_number=validated_data.get('phone_number') or None,
        )


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].required = False
        self.fields['phone_number'] = serializers.CharField(required=False, write_only=True)

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['auth_version'] = user.auth_version
        token['email'] = user.email
        token['phone_number'] = user.phone_number
        return token

    def validate(self, attrs):
        email = attrs.get('email')
        phone = attrs.get('phone_number')
        if not email and not phone:
            raise serializers.ValidationError('Укажите email или номер телефона.')
        lookup = {'email': email} if email else {'phone_number': phone}
        with transaction.atomic():
            user = User.objects.select_for_update().filter(**lookup).first()
            if user is None:
                # Match the password-hasher cost of an unknown account.
                User().set_password(attrs['password'])
                raise AuthenticationFailed('Неверные учетные данные')
            if not user.check_password(attrs['password']) or not user.is_active:
                raise AuthenticationFailed('Неверные учетные данные')
            self.user = user
            refresh = self.get_token(user)
            update_last_login(None, user)
            return {'refresh': str(refresh), 'access': str(refresh.access_token)}


class VersionedTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        token = RefreshToken(attrs['refresh'])
        with transaction.atomic():
            user = User.objects.select_for_update().filter(pk=token.get('user_id')).first()
            if user is None:
                raise AuthenticationFailed('Сеанс завершён. Войдите заново.')
            check_session(user, token)
            return super().validate(attrs)


class PerformanceCastSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, min_value=1)
    # Роль может исполнять: актёр из базы, режиссёр из базы либо приглашённый
    # актёр «Другой(ая)» (только имя, actor_name).
    actor = serializers.PrimaryKeyRelatedField(
        queryset=Actors.objects.all(), required=False, allow_null=True
    )
    director = serializers.PrimaryKeyRelatedField(
        queryset=DirectorsTheatre.objects.all(), required=False, allow_null=True
    )
    actor_name = serializers.CharField(required=False, allow_blank=True)
    actor_image = serializers.SerializerMethodField()

    class Meta:
        model = PerformanceCast
        fields = ['id', 'actor', 'director', 'actor_name', 'actor_image', 'role']

    def get_actor_image(self, obj):
        if obj.actor_id:
            return obj.actor.image_url
        if obj.director_id:
            return obj.director.image_url
        return None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Имя показываем из связанной записи (актёр/режиссёр), иначе — свободный текст.
        if instance.actor_id:
            data['actor_name'] = instance.actor.name
        elif instance.director_id:
            data['actor_name'] = instance.director.name
        return data

    def validate(self, attrs):
        actor = attrs.get('actor')
        director = attrs.get('director')
        actor_name = (attrs.get('actor_name') or '').strip()
        if actor and director:
            raise serializers.ValidationError('Выберите только одного участника: актёра или режиссёра.')
        if not actor and not director and not actor_name:
            raise serializers.ValidationError(
                'Нужно выбрать актёра/режиссёра или указать имя.'
            )
        return attrs


class PerformanceParticipationSerializer(PerformanceCastSerializer):
    id = serializers.IntegerField(read_only=True)
    show_id = serializers.IntegerField(read_only=True, allow_null=True)
    show_datetime = serializers.DateTimeField(read_only=True, allow_null=True)

    class Meta:
        model = PerformanceParticipation
        fields = ['id', 'actor', 'director', 'actor_name', 'actor_image', 'role', 'show_id', 'show_datetime']


class PerformanceShowSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False, min_value=1)
    cast = PerformanceParticipationSerializer(many=True, source='participants', required=False)

    class Meta:
        model = PerformanceShow
        fields = ['id', 'show_datetime', 'ticket_url', 'cast', 'cast_recorded', 'cast_is_custom']
        read_only_fields = ['cast_recorded']


class PerfomanceSerializer(BlankToNullMixin, serializers.ModelSerializer):
    afisha = serializers.BooleanField(default=True)
    shows = PerformanceShowSerializer(many=True, required=False)
    cast = PerformanceCastSerializer(many=True, required=False, source='cast_members')
    cast_history = serializers.SerializerMethodField()
    # Имя режиссёра видно всегда (в т.ч. когда спектакль в "Афише").
    director_name = serializers.SerializerMethodField()
    blank_to_null_fields = (
        'duration', 'premiere_date', 'ticket_url', 'performances_image',
        'deleted_at', 'director', 'production_year',
    )

    class Meta:
        model = Perfomances
        fields = '__all__'

    def get_director_name(self, obj):
        if obj.director_id:
            return obj.director.name
        name = (getattr(obj, 'guest_director_name', None) or '').strip()
        return name or None

    def get_cast_history(self, obj):
        return PerformanceParticipationSerializer(historical_rows(obj), many=True).data

    def _is_admin(self):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        return bool(user and user.is_authenticated and user.is_superuser)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Состав и роли скрыты от обычных пользователей, пока спектакль в "Афише".
        # Администраторам (для редактирования в админке) состав отдаём всегда.
        if instance.afisha and not self._is_admin():
            data['cast'] = []
            data['cast_history'] = []
        if not self._is_admin():
            for show in data['shows']:
                if instance.afisha or timezone.datetime.fromisoformat(show['show_datetime'].replace('Z', '+00:00')) > timezone.now():
                    show['cast'] = []
        return data

    def create(self, validated_data):
        shows_data = validated_data.pop('shows', [])
        cast_data = validated_data.pop('cast_members', [])
        if validated_data.get('director') is not None:
            validated_data['guest_director_name'] = ''
        with transaction.atomic():
            performance = Perfomances.objects.create(**validated_data)
            sync_template_cast(performance, cast_data)
            new_ids = sync_shows(performance, shows_data)
            sync_default_show_casts(performance, new_ids)
            preserve_undated_cast(performance)
            refresh_afisha_hold(performance)
            sync_performance_cast_to_actors(performance)
        return performance

    def update(self, instance, validated_data):
        shows_data = validated_data.pop('shows', None)
        cast_data = validated_data.pop('cast_members', None)
        if validated_data.get('director') is not None:
            validated_data['guest_director_name'] = ''
        with transaction.atomic():
            instance = Perfomances.objects.select_for_update().get(pk=instance.pk)
            preserve_undated_cast(instance)
            previous_actor_ids = list(instance.cast_members.exclude(actor=None).values_list('actor_id', flat=True))
            if validated_data.get('afisha') and not instance.afisha:
                instance.roles_propagated = False
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()
            if cast_data is not None:
                sync_template_cast(instance, cast_data)
            new_ids = sync_shows(instance, shows_data) if shows_data is not None else set()
            sync_default_show_casts(instance, new_ids)
            preserve_undated_cast(instance)
            refresh_afisha_hold(instance)
            sync_performance_cast_to_actors(instance, previous_actor_ids)
        return instance


class ActorsSerializer(BlankToNullMixin, serializers.ModelSerializer):
    deleted_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    # Вычисляемые поля: стаж в студии считается из joined_at/left_at.
    time_in_theatre = serializers.SerializerMethodField()
    is_active = serializers.SerializerMethodField()
    role_label = serializers.SerializerMethodField()
    blank_to_null_fields = ('joined_at', 'left_at', 'deleted_at', 'gender_override')

    class Meta:
        model = Actors
        fields = '__all__'

    def get_time_in_theatre(self, obj):
        return str(obj.years_in_theatre)

    def get_is_active(self, obj):
        return obj.is_active

    def get_role_label(self, obj):
        return actor_role_label(obj.name, obj.gender_override)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if settings.PERFORMANCE_RELATIONS_ENABLED:
            data['performance_credits'] = performance_credits(instance)
            return data
        titles, roles = coalesce_actor_performance_arrays(
            data.get('perfomances'), data.get('role_in_perfomances')
        )
        data['perfomances'] = titles
        data['role_in_perfomances'] = roles
        data['performance_credits'] = merge_history_credits(instance, [
            {'title': title, 'role': role, 'performance_id': None, 'legacy': True}
            for title, role in zip(titles, roles)
        ] + [
            {**entry, 'performance_id': None, 'legacy': True}
            for entry in legacy_entries(instance)[len(instance.perfomances or []):]
        ])
        return data

    def validate(self, attrs):
        roles_changed = any(field in attrs and attrs[field] != getattr(self.instance, field, [])
                            for field in ('perfomances', 'role_in_perfomances'))
        if roles_changed:
            titles = attrs.get('perfomances', getattr(self.instance, 'perfomances', []))
            roles = attrs.get('role_in_perfomances', getattr(self.instance, 'role_in_perfomances', []))
            if len(titles) != len(roles):
                raise serializers.ValidationError({'role_in_perfomances': 'Для каждого названия должна быть сохранена своя роль. Данные не изменены.'})
        if settings.PERFORMANCE_RELATIONS_ENABLED:
            for field in ('perfomances', 'role_in_perfomances'):
                if field in attrs and attrs[field] != getattr(self.instance, field, []):
                    raise serializers.ValidationError({field: 'В новом режиме роли редактируются в составе спектакля по ID.'})
        return attrs

    def create(self, validated_data):
        with transaction.atomic():
            if not settings.PERFORMANCE_RELATIONS_ENABLED and ('perfomances' in validated_data or 'role_in_perfomances' in validated_data):
                titles, roles = coalesce_actor_performance_arrays(
                    validated_data.get('perfomances'),
                    validated_data.get('role_in_perfomances'),
                )
                validated_data['perfomances'] = titles
                validated_data['role_in_perfomances'] = roles
            actor = Actors.objects.create(**validated_data)
            sync_actor_roles_to_performances(actor)
        return actor

    def update(self, instance, validated_data):
        with transaction.atomic():
            roles_changed = any(field in validated_data and validated_data[field] != getattr(instance, field)
                                for field in ('perfomances', 'role_in_perfomances'))
            if not settings.PERFORMANCE_RELATIONS_ENABLED and roles_changed:
                titles, roles = coalesce_actor_performance_arrays(
                    validated_data.get('perfomances', instance.perfomances),
                    validated_data.get('role_in_perfomances', instance.role_in_perfomances),
                )
                validated_data['perfomances'] = titles
                validated_data['role_in_perfomances'] = roles
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.save()
            # Если менялись роли/спектакли — синхронизируем состав спектаклей.
            if roles_changed:
                sync_actor_roles_to_performances(instance)
        return instance


class DirectorsSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        if settings.PERFORMANCE_RELATIONS_ENABLED:
            for field in ('perfomances', 'years', 'team_name'):
                if field in attrs and attrs[field] != getattr(self.instance, field, []):
                    raise serializers.ValidationError({field: 'В новом режиме постановка редактируется в карточке спектакля по ID.'})
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if settings.PERFORMANCE_RELATIONS_ENABLED:
            data['performance_credits'] = performance_credits(instance)
        else:
            data['performance_credits'] = merge_history_credits(instance, [
                {**entry, 'performance_id': None, 'legacy': True} for entry in legacy_entries(instance)
            ])
        return data

    class Meta:
        model = DirectorsTheatre
        fields = '__all__'


class NewsSerializer(BlankToNullMixin, serializers.ModelSerializer):
    is_published = serializers.BooleanField(default=False)
    blank_to_null_fields = ('date_publish', 'deleted_at')

    class Meta:
        model = News
        fields = '__all__'


class ArchiveSerializer(BlankToNullMixin, serializers.ModelSerializer):
    blank_to_null_fields = ('premiere_date', 'deleted_at', 'age_limit', 'archive_image')

    class Meta:
        model = Archive
        fields = '__all__'


class AchievementsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Achievements
        fields = '__all__'


class ReviewSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()
    author_photo = serializers.CharField(source='author.profile_photo', read_only=True)
    author_email = serializers.SerializerMethodField()
    reactions = serializers.SerializerMethodField()
    my_reactions = serializers.SerializerMethodField()
    subject_title = serializers.SerializerMethodField()
    subject_type = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ['id', 'author', 'author_name', 'author_photo', 'author_email',
                  'performance', 'actor', 'director', 'archive', 'news',
                  'subject_title', 'subject_type',
                  'text', 'created_at', 'reactions', 'my_reactions']
        read_only_fields = ['author', 'performance', 'actor', 'director',
                            'archive', 'news', 'created_at']

    def get_subject_title(self, obj):
        if obj.performance_id:
            return obj.performance.title
        if obj.actor_id:
            return obj.actor.name
        if obj.director_id:
            return obj.director.name
        if obj.archive_id:
            return obj.archive.title
        if obj.news_id:
            return obj.news.title
        return None

    def get_subject_type(self, obj):
        if obj.performance_id:
            return 'performance'
        if obj.actor_id:
            return 'actor'
        if obj.director_id:
            return 'director'
        if obj.archive_id:
            return 'archive'
        if obj.news_id:
            return 'news'
        return None

    def _current_user(self):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user and user.is_authenticated:
            return user
        return None

    def get_author_name(self, obj):
        email = obj.author.email or ''
        if email:
            return email.split('@')[0]
        return 'Пользователь'

    def get_author_email(self, obj):
        # Полный email автора виден только администратору (для связи/предупреждений).
        user = self._current_user()
        if user and user.is_superuser:
            return obj.author.email
        return None

    def get_reactions(self, obj):
        counts = {}
        for r in obj.reactions.all():
            counts[r.reaction] = counts.get(r.reaction, 0) + 1
        return [{'reaction': k, 'count': v} for k, v in sorted(counts.items())]

    def get_my_reactions(self, obj):
        user = self._current_user()
        if not user:
            return []
        return [r.reaction for r in obj.reactions.all() if r.user_id == user.id]


class ReviewReactionSerializer(serializers.Serializer):
    reaction = serializers.ChoiceField(choices=ReviewReaction.REACTION_CHOICES)


class SiteReviewSerializer(serializers.ModelSerializer):
    rating = serializers.IntegerField(min_value=1, max_value=5, allow_null=True, required=False)

    class Meta:
        model = SiteReview
        fields = ['id', 'author_name', 'role', 'avatar_url', 'rating', 'text',
                  'review_date', 'source_url', 'source', 'pinned', 'hidden',
                  'position', 'excluded', 'created_at']
        read_only_fields = ['id', 'source', 'created_at']


class SiteContentSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteContent
        fields = ['id', 'key', 'value', 'section', 'label', 'multiline', 'order']
        # Ключи/группы задаются в коде; через API меняется только текст.
        read_only_fields = ['id', 'key', 'section', 'label', 'multiline', 'order']


class BirthdayGreetingSerializer(serializers.ModelSerializer):
    class Meta:
        model = BirthdayGreeting
        fields = ['id', 'text', 'is_active', 'created_at']
        read_only_fields = ['id', 'created_at']


class ActorBirthdaySerializer(serializers.ModelSerializer):
    # Именинником может быть актёр или режиссёр.
    actor = serializers.PrimaryKeyRelatedField(
        queryset=Actors.objects.all(), required=False, allow_null=True
    )
    director = serializers.PrimaryKeyRelatedField(
        queryset=DirectorsTheatre.objects.all(), required=False, allow_null=True
    )
    person_name = serializers.CharField(read_only=True)
    person_image = serializers.CharField(read_only=True)
    # Обратная совместимость: actor_name/actor_image = имя/фото именинника.
    actor_name = serializers.CharField(source='person_name', read_only=True)
    actor_image = serializers.CharField(source='person_image', read_only=True)

    class Meta:
        model = ActorBirthday
        fields = ['id', 'actor', 'director', 'person_name', 'person_image',
                  'actor_name', 'actor_image', 'birth_date']

    def validate(self, attrs):
        # На create — ровно один из actor/director; на partial update допускаем отсутствие.
        actor = attrs.get('actor', getattr(self.instance, 'actor', None))
        director = attrs.get('director', getattr(self.instance, 'director', None))
        if bool(actor) == bool(director):
            raise serializers.ValidationError(
                'Укажите ровно одного именинника: актёра ИЛИ режиссёра.'
            )
        return attrs
