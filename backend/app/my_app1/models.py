from django.db import models, transaction
from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.utils import timezone
from .mixins import ImageUploadMixin
from django.conf import settings
from django.utils.crypto import salted_hmac

# Условный импорт PostgreSQL полей
try:
    from django.contrib.postgres import fields as postgres_fields
    # Проверяем, используется ли PostgreSQL
    if 'postgresql' in settings.DATABASES['default']['ENGINE']:
        ArrayField = postgres_fields.ArrayField
        USE_POSTGRES_FIELDS = True
    else:
        # Для SQLite используем JSONField как fallback
        ArrayField = models.JSONField
        USE_POSTGRES_FIELDS = False
except ImportError:
    # Fallback на JSONField если PostgreSQL недоступен
    ArrayField = models.JSONField
    USE_POSTGRES_FIELDS = False


class PasswordResetLimit(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    window_started = models.DateTimeField(db_index=True)
    count = models.PositiveIntegerField(default=0)


class CustomUserManager(BaseUserManager):
    def create_user(self, password, email=None, phone_number=None, **extra_fields):
        if not email and not phone_number:
            raise ValueError('Пользователь должен иметь email или номер телефона')

        email_normalized = self.normalize_email(email) if email else None
        # Пустая строка и NULL эквивалентны «телефона нет» (unique допускает много NULL).
        phone_normalized = phone_number or None
        user = self.model(
            email=email_normalized,
            phone_number=phone_normalized,
            **extra_fields
        )
        user.set_password(password)
        user.save(using=self._db)
        return user
    

    def create_superuser(self, password, email=None, phone_number=None, **extra_fields):
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_staff', True)

        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Суперпользователь должен иметь is_superuser=True')
        
        # Для суперпользователя обычно требуется email, но позволим и телефон
        return self.create_user(password=password, email=email, phone_number=phone_number, **extra_fields)


class User(AbstractBaseUser):
    class Meta:
        db_table = 'user'
    
    created_at = models.DateTimeField(auto_now_add=True, null=False)
    updated_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True, default=None, blank=True)
    email = models.EmailField(unique=True, null=True, blank=True)
    password = models.CharField(max_length=500, null=False)
    phone_number = models.CharField(max_length=20, unique=True, null=True, blank=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    profile_photo = models.URLField(null=False, blank=True)
    access_token = models.CharField(max_length=500, blank=True, null=True)
    refresh_token = models.CharField(max_length=500, blank=True, null=True)
    auth_version = models.PositiveBigIntegerField(default=0, editable=False)

    # Оставляем email в качестве USERNAME_FIELD для совместимости с админкой
    USERNAME_FIELD = "email"

    objects = CustomUserManager()

    @property
    def is_active(self):
        return self.deleted_at is None

    def _get_session_auth_hash(self, secret=None):
        # Django browser sessions must not revive after account restoration either.
        return salted_hmac(
            'my_app1.User.session', f'{self.password}:{self.auth_version}',
            secret=secret, algorithm='sha256',
        ).hexdigest()

    def save(self, *args, **kwargs):
        # Serialize lifecycle changes with token issuance/rotation. An increment
        # also on restoration ensures sessions never revive with the account.
        update_fields = kwargs.get('update_fields')
        watched = {'deleted_at', 'password'}
        if self._state.adding or (update_fields is not None and not watched.intersection(update_fields)):
            return super().save(*args, **kwargs)
        using = kwargs.get('using') or self._state.db or 'default'
        with transaction.atomic(using=using):
            previous = type(self).objects.using(using).select_for_update().get(pk=self.pk)
            fields = watched if update_fields is None else watched.intersection(update_fields)
            changed = any(getattr(previous, field) != getattr(self, field) for field in fields)
            self.auth_version = previous.auth_version + int(changed)
            if changed:
                self.access_token = None
                self.refresh_token = None
                if update_fields is not None:
                    kwargs['update_fields'] = set(update_fields) | {'auth_version', 'access_token', 'refresh_token'}
            return super().save(*args, **kwargs)


class Perfomances(ImageUploadMixin, models.Model): # Спектакли
    # Коллективы постановки. По умолчанию (в т.ч. при авто-добавлении режиссёру)
    # используется труппа Норильского народного театра, для которого делается сайт.
    COLLECTIVE_NORILSK = 'Труппа норильского народного театра'
    COLLECTIVE_DA = 'Образцовый коллектив театральная студия «ДА»'
    DEFAULT_COLLECTIVE = COLLECTIVE_NORILSK
    COLLECTIVE_CHOICES = [COLLECTIVE_NORILSK, COLLECTIVE_DA]

    class Meta:
        db_table = 'perfomances'
    
    created_at = models.DateTimeField(auto_now_add=True, null=False)
    updated_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)
    title = models.CharField(max_length=50, null=False) # Название спектакля
    author = models.CharField(max_length=50, null=False)
    genre = models.CharField(max_length=20, null=False)
    age_limit = models.CharField(max_length=5, null=False)
    duration = models.TimeField(null=True) # Длительность
    premiere_date = models.DateField(null=True) # Дата премьеры
    production_team = ArrayField(
        models.CharField(max_length=70),
        blank=True,
        default=list) # Постановочная команда
    
    description = models.CharField(max_length=2000, null=False)
    afisha = models.BooleanField(default=True) # Если True -> отображать в разделе "Афиша",
                                               # если False -> отображать в разделе "Спектакли".
    roles_propagated = models.BooleanField(default=False) # Были ли роли из состава уже добавлены
                                                          # на страницы актёров (однократно при переходе
                                                          # спектакля в раздел "Спектакли").
    director_propagated = models.BooleanField(default=False) # Был ли спектакль уже добавлен на страницу
                                                             # режиссёра (отдельный флаг, чтобы работал
                                                             # "докат", если режиссёра задали позже).
    # После ручного возврата в «Афишу» без будущих показов авто-промоут не должен
    # сразу вернуть спектакль в «Спектакли». Снимается, когда появляется будущий показ.
    afisha_hold = models.BooleanField(default=False)
    image_url = models.URLField(null=False, blank=True)
    performances_image = models.URLField(null=True, blank=True) # Изображение для раздела "Спектакли"
    images_list = ArrayField(
        models.URLField(null=True),
        blank=True,
        default=list
    ) # Список фотографий со спектакля для карусели внизу карточки спектакля.
    ticket_url = models.URLField(null=True, blank=True) # Ссылка на покупку билетов.
    director = models.ForeignKey(
        'DirectorsTheatre',
        related_name='directed_performances',
        null=True, blank=True,
        on_delete=models.SET_NULL
    ) # Режиссёр спектакля. Имя видно уже в "Афише"; сам спектакль добавляется
      # режиссёру на страницу при переходе в раздел "Спектакли".
    # Если режиссёра нет в базе — имя хранится здесь («Другой(-ая)»).
    guest_director_name = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text='Имя режиссёра не из базы («Другой(-ая)»).',
    )
    # Данные для карточки на странице режиссёра (задаются заранее в админке).
    production_title = models.CharField(max_length=200, blank=True, default='')
    # Название постановки; если пусто — берётся название спектакля (title).
    production_collective = models.CharField(max_length=300, blank=True, default='')
    # Коллектив постановки; если пусто — DEFAULT_COLLECTIVE (труппа Норильского театра).
    production_year = models.IntegerField(null=True, blank=True)
    # Год постановки; если пусто — год премьеры / последнего показа / текущий.


class Actors(ImageUploadMixin, models.Model):
    GENDER_MALE = 'male'
    GENDER_FEMALE = 'female'
    GENDER_CHOICES = [
        (GENDER_MALE, 'Актёр'),
        (GENDER_FEMALE, 'Актриса'),
    ]

    class Meta:
        db_table = 'actors'
    
    created_at = models.DateTimeField(auto_now_add=True, null=False)
    updated_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True, blank=True, default=None)
    name = models.CharField(max_length=50, null=False)
    # NULL = определять автоматически по имени и фамилии; значение задаётся
    # администратором только для ручного исправления.
    gender_override = models.CharField(
        max_length=10,
        choices=GENDER_CHOICES,
        null=True,
        blank=True,
        default=None,
    )
    place_of_work = models.CharField(max_length=200, blank=True) # Место работы
    joined_at = models.DateField(null=True, blank=True) # Когда актёр пришёл в театр (год+месяц)
    left_at = models.DateField(null=True, blank=True) # Когда актёр выбыл (null = активный)
    favorite_writer = ArrayField(
        models.CharField(max_length=250),
        blank=True,
        default=list
    )

    favorite_character = ArrayField(
      models.CharField(max_length=250),
      blank=True,
      default=list  
    ) # Любимый персонаж

    favorite_painter = ArrayField(
        models.CharField(max_length=350),
        blank=True,
        default=list
    ) # Любимый художник

    favorite_film = ArrayField(
        models.CharField(max_length=250),
        blank=True,
        default=list
    ) # Любимый фильм

    favorite_piece = ArrayField(
        models.CharField(max_length=50),
        blank=True,
        default=list
    ) # Любимая пьеса

    favorite_quote = models.CharField(max_length=1000, null=False) # Любимая цитата о театре
    author_quote = models.CharField(max_length=50, null=False) # Автор цитаты
    favorite_song = ArrayField(
        models.CharField(max_length=250),
        blank=True,
        default=list
    ) # Любимая песня

    author_song = ArrayField(
        models.CharField(max_length=250),
        blank=True,
        default=list
    ) # Автор песни

    perfomances = ArrayField(
        models.CharField(max_length=100),
        blank=True,
        default=list
    ) # Спектакли

    role_in_perfomances = ArrayField(
        models.CharField(max_length=50),
        blank=True,
        default=list
    ) # Роли в спектаклях

    image_url = models.URLField(null=False, blank=True)

    @property
    def is_active(self):
        """Активный актёр — тот, у кого не проставлена дата ухода."""
        return self.left_at is None

    @property
    def years_in_theatre(self):
        """Число полных лет в студии, вычисляется от даты прихода.

        Для выбывших актёров счётчик «замораживается» на дате ухода (left_at),
        иначе считается до сегодняшнего дня (в таймзоне театра).
        """
        if not self.joined_at:
            return 0
        end = self.left_at or timezone.localdate()
        years = end.year - self.joined_at.year
        if (end.month, end.day) < (self.joined_at.month, self.joined_at.day):
            years -= 1
        return max(years, 0)


class DirectorsTheatre(ImageUploadMixin, models.Model): # Режиссёры театра
    SECTION_ARTISTIC = 'artistic_director'
    SECTION_DIRECTOR = 'director'
    SECTION_CHOICES = [
        (SECTION_ARTISTIC, 'Художественные руководители'),
        (SECTION_DIRECTOR, 'Режиссёры'),
    ]

    class Meta:
        db_table = 'directors_theatre'
    
    created_at = models.DateTimeField(auto_now_add=True, null=False)
    updated_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)
    name = models.CharField(max_length=50, null=False)
    description = models.CharField(max_length=2000, null=False)
    # Секция на странице «Команда»: худрук или режиссёр.
    team_section = models.CharField(
        max_length=32,
        choices=SECTION_CHOICES,
        default=SECTION_ARTISTIC,
        help_text='В какую секцию на странице «Команда» попадает человек.',
    )
    perfomances = ArrayField(
        models.CharField(max_length=200),
        blank=True,
        default=list
    ) # Поставленные спектакли

    years = ArrayField(
        models.IntegerField(),
        blank=True,
        default=list
    ) # Года, в которые ставились спектакли (на фронте надо приписывать слово "год")

    team_name = ArrayField(
        models.CharField(max_length=300),
        blank=True,
        default=list
    ) # Названия коллективов, учавствующих в спектакле (сделать на фронте выпадающий список, чтобы
      # оттуда можно было выбрать название коллектива или внести свой)

    image_url = models.URLField(null=False, blank=True)


class News(ImageUploadMixin, models.Model):
    class Meta:
        db_table = 'news'
    
    created_at = models.DateTimeField(auto_now_add=True, null=False)
    updated_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)
    title = models.CharField(max_length=150, null=False)
    description = models.CharField(max_length=2000, null=False)
    summary = models.CharField(max_length=300, blank=True) # Краткое описание новости
    is_published = models.BooleanField(default=False, blank=True) # Опубликована или нет новость
    image_url = models.URLField(null=False, blank=True)
    date_publish = models.DateField(null=True, blank=True) # Дата публикации новости
    images_list = ArrayField(
        models.URLField(null=True),
        blank=True,
        default=list
    ) # Карусель фотографий для новости.


class Archive(ImageUploadMixin, models.Model): # Проекты (бывший «Архив»)
    class Meta:
        db_table = 'archive'
    
    created_at = models.DateTimeField(auto_now_add=True, null=False)
    updated_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)
    title = models.CharField(max_length=100, null=False)
    description = models.CharField(max_length=2000, null=False)
    age_limit = models.CharField(max_length=5, null=True, blank=True)
    premiere_date = models.DateField(null=True)
    afisha = models.BooleanField(default=True) # Если False -> отображать в разделе «Проекты»,
                                                # если True -> отображать в разделе «Афиша».
    # Держит мероприятие в афише после ручного возврата, пока дата не станет будущей.
    afisha_hold = models.BooleanField(default=False)
    image_url = models.URLField(null=False, blank=True)
    archive_image = models.URLField(null=True, blank=True) # Изображение для карточки в разделе «Проекты».
    images_list = ArrayField(
        models.URLField(null=True),
        blank=True,
        default=list
    ) # Ссылки на изображения со спектаклей.


class Achievements(ImageUploadMixin, models.Model): # Достижения
    class Meta:
        db_table = 'achievements'
    
    created_at = models.DateTimeField(auto_now_add=True, null=False)
    updated_at = models.DateTimeField(null=True)
    deleted_at = models.DateTimeField(null=True)
    achievement = models.CharField(max_length=500, null=False)
    image_url = models.URLField(null=False, blank=True)
    images_list = ArrayField(models.URLField(max_length=500), blank=True, default=list) # Галерея фотографий достижения.
    assigned = models.DateField(null=True, blank=True) # Дата присвоения достижения.


class PerformanceShow(models.Model): # Показы спектакля (несколько дат и времён)
    class Meta:
        db_table = 'performance_show'
        ordering = ['show_datetime']

    performance = models.ForeignKey(
        Perfomances,
        related_name='shows',
        on_delete=models.CASCADE
    )
    show_datetime = models.DateTimeField() # Дата и время конкретного показа (tz-aware)
    ticket_url = models.URLField(null=True, blank=True) # Ссылка на покупку билетов для этого показа
    cast_recorded = models.BooleanField(default=False)
    cast_is_custom = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class PerformanceCast(models.Model): # Общий состав для будущих показов
    class Meta:
        db_table = 'performance_cast'
        unique_together = ('performance', 'actor', 'role')
        ordering = ['id']

    performance = models.ForeignKey(
        Perfomances,
        related_name='cast_members',
        on_delete=models.CASCADE
    )
    # actor может отсутствовать, если это приглашённый актёр не из базы («Другой(ая)»)
    actor = models.ForeignKey(
        Actors,
        related_name='cast_roles',
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )
    # В составе можно указать и режиссёра театра (он тоже играет роль).
    director = models.ForeignKey(
        'DirectorsTheatre',
        related_name='cast_roles',
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )
    actor_name = models.CharField(max_length=100, blank=True, default='') # Имя актёра не из базы
    role = models.CharField(max_length=100) # Роль актёра в этом спектакле
    created_at = models.DateTimeField(auto_now_add=True)


class PerformanceParticipation(models.Model):
    """Independent cast snapshots: editing the next show cannot erase a past role."""
    performance = models.ForeignKey(Perfomances, null=True, on_delete=models.SET_NULL, related_name='participations')
    show = models.ForeignKey(PerformanceShow, null=True, on_delete=models.SET_NULL, related_name='participants')
    actor = models.ForeignKey(Actors, null=True, on_delete=models.SET_NULL, related_name='participations')
    director = models.ForeignKey(DirectorsTheatre, null=True, on_delete=models.SET_NULL, related_name='participations')
    identity = models.CharField(max_length=64, unique=True)
    participant_type = models.CharField(max_length=8)
    title = models.CharField(max_length=100)
    actor_name = models.CharField(max_length=100)
    role = models.CharField(max_length=100, blank=True)
    show_datetime = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['show_datetime', 'id']


@receiver(pre_delete, sender=Perfomances)
@receiver(pre_delete, sender=PerformanceShow)
def discard_unplayed_participations(sender, instance, using, **kwargs):
    # Planned assignments must not turn into played credits after a show is deleted.
    rows = instance.participations if sender is Perfomances else instance.participants
    rows.using(using).filter(show_datetime__gt=timezone.now()).delete()


class LegacyPerformanceCredit(models.Model):
    """Additive migration ledger: original array values are never rewritten."""
    actor = models.ForeignKey(Actors, null=True, blank=True, on_delete=models.CASCADE, related_name='legacy_credits')
    director = models.ForeignKey(DirectorsTheatre, null=True, blank=True, on_delete=models.CASCADE, related_name='legacy_credits')
    performance = models.ForeignKey(Perfomances, null=True, on_delete=models.SET_NULL)
    legacy_index = models.PositiveIntegerField()
    snapshot = models.JSONField()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=(models.Q(actor__isnull=False, director__isnull=True) | models.Q(actor__isnull=True, director__isnull=False)), name='legacy_credit_one_owner'),
            models.UniqueConstraint(fields=['actor', 'legacy_index'], name='legacy_credit_actor_index'),
            models.UniqueConstraint(fields=['director', 'legacy_index'], name='legacy_credit_director_index'),
        ]


# Разделитель нескольких ролей одного актёра в одном спектакле на карточке.
ACTOR_ROLE_SEPARATOR = ' / '


def split_actor_roles(role_value):
    """Разбить объединённую строку ролей обратно на отдельные роли."""
    text = (role_value or '').strip()
    if not text:
        return []
    if ACTOR_ROLE_SEPARATOR in text:
        return [part.strip() for part in text.split(ACTOR_ROLE_SEPARATOR) if part.strip()]
    return [text]


def join_actor_roles(roles):
    """Склеить роли одного спектакля в одну строку без дублей."""
    seen = set()
    ordered = []
    for role in roles or []:
        for part in split_actor_roles(role):
            if part not in seen:
                seen.add(part)
                ordered.append(part)
    return ACTOR_ROLE_SEPARATOR.join(ordered)


def coalesce_actor_performance_arrays(titles, roles):
    """Свести дубли названий спектаклей к одной плашке с несколькими ролями."""
    titles = list(titles or [])
    roles = list(roles or [])
    grouped = {}
    order = []
    for i, title in enumerate(titles):
        key = title or ''
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(roles[i] if i < len(roles) else '')
    new_titles = []
    new_roles = []
    for title in order:
        new_titles.append(title)
        new_roles.append(join_actor_roles(grouped[title]))
    return new_titles, new_roles


def sync_performance_cast_to_actors(perf, previous_actor_ids=()):
    """Keep the legacy arrays additive; dated history is independent of afisha."""
    from .performance_history import preserve_undated_cast, historical_rows
    preserve_undated_cast(perf)
    if settings.PERFORMANCE_RELATIONS_ENABLED:
        return
    current = {}
    for member in historical_rows(perf):
        if member.actor_id:
            current.setdefault(member.actor_id, []).append(member.role)
    for actor_id in sorted(current):
        actor_roles = current[actor_id]
        try:
            actor = Actors.objects.select_for_update().get(pk=actor_id)
        except Actors.DoesNotExist:
            continue
        titles = list(actor.perfomances or [])
        roles = list(actor.role_in_perfomances or [])
        if len(titles) != len(roles):
            # Keep malformed legacy arrays untouched; canonical history still supplies new credits.
            continue
        titles.append(perf.title)
        roles.append(join_actor_roles(actor_roles))
        actor.perfomances, actor.role_in_perfomances = coalesce_actor_performance_arrays(titles, roles)
        actor.updated_at = timezone.now()
        actor.save(update_fields=['perfomances', 'role_in_perfomances', 'updated_at'])


def remove_performance_from_director(perf):
    """Remove a propagated performance from the director's parallel arrays."""
    if settings.PERFORMANCE_RELATIONS_ENABLED:
        return

    if not perf.director_id or not perf.director_propagated:
        return

    with transaction.atomic():
        try:
            director = DirectorsTheatre.objects.select_for_update().get(
                pk=perf.director_id
            )
        except DirectorsTheatre.DoesNotExist:
            return

        production_title = (perf.production_title or '').strip() or perf.title
        titles = list(director.perfomances or [])
        try:
            index = titles.index(production_title)
        except ValueError:
            return

        years = list(director.years or [])
        teams = list(director.team_name or [])
        titles.pop(index)
        if index < len(years):
            years.pop(index)
        if index < len(teams):
            teams.pop(index)

        director.perfomances = titles
        director.years = years
        director.team_name = teams
        director.updated_at = timezone.now()
        director.save(update_fields=[
            'perfomances', 'years', 'team_name', 'updated_at',
        ])


def _director_entry_year(perf):
    """Год постановки для записи на странице режиссёра."""
    if perf.production_year:
        return perf.production_year
    if perf.premiere_date:
        return perf.premiere_date.year
    last_show = perf.shows.order_by('-show_datetime').first()
    return last_show.show_datetime.year if last_show else timezone.now().year


def sync_director_performance_entry(perf, *, previous_title=None):
    """Обновить запись спектакля на странице режиссёра после правки в админке.

    Коллектив / название / год на карточке режиссёра берутся из полей спектакля
    (`production_collective`, `production_title`, год). Раньше они записывались
    только при первом promote — при последующем редактировании не обновлялись.
    """
    if settings.PERFORMANCE_RELATIONS_ENABLED:
        return

    if not perf.director_id or not perf.director_propagated:
        return

    production_title = (perf.production_title or '').strip() or perf.title
    collective = ((perf.production_collective or '').strip()
                  or Perfomances.DEFAULT_COLLECTIVE)
    year = _director_entry_year(perf)
    lookup_titles = []
    for candidate in (
        (previous_title or '').strip(),
        production_title,
        (perf.title or '').strip(),
    ):
        if candidate and candidate not in lookup_titles:
            lookup_titles.append(candidate)

    with transaction.atomic():
        try:
            director = DirectorsTheatre.objects.select_for_update().get(
                pk=perf.director_id
            )
        except DirectorsTheatre.DoesNotExist:
            return

        titles = list(director.perfomances or [])
        years = list(director.years or [])
        teams = list(director.team_name or [])

        index = None
        for candidate in lookup_titles:
            try:
                index = titles.index(candidate)
                break
            except ValueError:
                continue
        if index is None:
            return

        while len(years) < len(titles):
            years.append(year)
        while len(teams) < len(titles):
            teams.append(collective)

        titles[index] = production_title
        years[index] = year
        teams[index] = collective

        director.perfomances = titles
        director.years = years
        director.team_name = teams
        director.updated_at = timezone.now()
        director.save(update_fields=[
            'perfomances', 'years', 'team_name', 'updated_at',
        ])


def sync_actor_roles_to_performances(actor):
    """Синхронизировать массивы ролей актёра с таблицей `PerformanceCast`.

    Для старых постановок без записанной истории показов используем массивы
    `perfomances` / `role_in_perfomances`. Для каждого названия ищем спектакль
    в БД (единственное точное совпадение title) и обновляем общий состав.
    Если история показов уже существует, редактирование старых массивов её
    не меняет и не заменяет будущие назначения.
    При неизвестном/неоднозначном названии операция отменяется. Будущий состав,
    не представленный в историческом списке актёра, не удаляется.
    """
    if settings.PERFORMANCE_RELATIONS_ENABLED:
        return

    from rest_framework.exceptions import ValidationError
    titles = list(actor.perfomances or [])
    roles = list(actor.role_in_perfomances or [])
    if len(titles) != len(roles):
        raise ValidationError({'perfomances': 'Названия и роли не выровнены. Редактируйте состав по ID в карточке спектакля.'})
    titles, roles = coalesce_actor_performance_arrays(titles, roles)
    desired = {}  # performance_id -> [roles]
    for i, raw_title in enumerate(titles):
        title = (raw_title or '').strip()
        if not title:
            raise ValidationError({'perfomances': 'Для роли отсутствует название спектакля.'})
        role = (roles[i] if i < len(roles) else '') or ''
        perfs = Perfomances.objects.filter(title=title, deleted_at__isnull=True)
        matches = list(perfs)
        if len(matches) != 1:
            raise ValidationError({'perfomances': 'Спектакль не найден однозначно. Сохранённые роли не изменены; используйте карточку спектакля по ID.'})
        perf = matches[0]
        desired.setdefault(perf.id, []).extend(split_actor_roles(role) or [''])

    existing = list(
        PerformanceCast.objects.filter(actor=actor).select_related('performance')
    )
    by_perf = {}
    for row in existing:
        by_perf.setdefault(row.performance_id, []).append(row)

    for perf_id, role_list in desired.items():
        if PerformanceParticipation.objects.filter(performance_id=perf_id).exists():
            continue
        current = {c.role: c for c in by_perf.get(perf_id, [])}
        for role in role_list:
            if role in current:
                current.pop(role)
            else:
                PerformanceCast.objects.get_or_create(
                    performance_id=perf_id,
                    actor=actor,
                    role=role,
                    defaults={
                        'director': None,
                        'actor_name': actor.name or '',
                    },
                )
        for leftover in current.values():
            leftover.delete()

    for perf_id, rows in by_perf.items():
        if perf_id not in desired:
            if PerformanceParticipation.objects.filter(performance_id=perf_id).exists():
                continue
            # Future/hidden casts are not represented in the actor's legacy list.
            if rows[0].performance.afisha or rows[0].performance.deleted_at:
                continue
            for row in rows:
                row.delete()


def promote_performance(performance):
    """Перевести спектакль из раздела «Афиша» в раздел «Спектакли».

    Сохраняет историю участия независимо от статуса афиши и дополняет старые
    массивы карточек актёров зафиксированными прошедшими ролями. Не заменяет
    составы отдельных показов. Функция идемпотентна и безопасна при параллельных
    вызовах: запись спектакля и записи актёров блокируются через
    `select_for_update`, а повторное добавление одной и той же пары
    (спектакль, роль) исключается.

    Возвращает обновлённый объект спектакля.
    """
    with transaction.atomic():
        perf = Perfomances.objects.select_for_update().get(pk=performance.pk)

        # Спектакль становится прошедшим — состав должен появиться у актёров.
        perf.afisha = False
        perf.roles_propagated = True
        perf.afisha_hold = False
        # Билеты больше не нужны: спектакль уже сыгран.
        perf.ticket_url = None

        # Добавляем спектакль режиссёру (на его страницу), однократно и
        # НЕЗАВИСИМО от раздачи ролей актёрам: отдельный флаг director_propagated
        # позволяет «докатить» режиссёра, если его назначили уже после перевода.
        # Название/коллектив/год — из полей спектакля с дефолтами.
        if perf.director_id and not perf.director_propagated and not settings.PERFORMANCE_RELATIONS_ENABLED:
            director = DirectorsTheatre.objects.select_for_update().get(
                pk=perf.director_id)
            prod_title = (perf.production_title or '').strip() or perf.title
            dir_titles = list(director.perfomances or [])
            if prod_title not in dir_titles:
                dir_years = list(director.years or [])
                dir_teams = list(director.team_name or [])
                if perf.production_year:
                    year = perf.production_year
                elif perf.premiere_date:
                    year = perf.premiere_date.year
                else:
                    last_show = perf.shows.order_by('-show_datetime').first()
                    year = (last_show.show_datetime.year if last_show
                            else timezone.now().year)
                collective = ((perf.production_collective or '').strip()
                              or Perfomances.DEFAULT_COLLECTIVE)
                # Массивы перфомансов/годов/коллективов параллельны по индексу.
                dir_titles.append(prod_title)
                dir_years.append(year)
                dir_teams.append(collective)
                director.perfomances = dir_titles
                director.years = dir_years
                director.team_name = dir_teams
                director.updated_at = timezone.now()
                director.save(update_fields=[
                    'perfomances', 'years', 'team_name', 'updated_at'
                ])
            perf.director_propagated = True

        perf.afisha = False
        perf.updated_at = timezone.now()
        perf.save(update_fields=[
            'afisha', 'roles_propagated', 'director_propagated', 'afisha_hold',
            'ticket_url', 'updated_at',
        ])
        # Ссылки на билеты у отдельных показов тоже очищаем.
        perf.shows.filter(ticket_url__isnull=False).exclude(ticket_url='').update(
            ticket_url=None
        )
        # Единая синхронизация состава с карточками актёров.
        sync_performance_cast_to_actors(perf)
        return perf


def refresh_afisha_hold(performance):
    """Обновить afisha_hold: держать в афише, пока нет будущих показов.

    Нужно, чтобы ручной возврат прошедшего спектакля в «Афишу» не отменялся
    сразу же вызовом promote_past_performances(). Как только появляется будущий
    показ — hold снимается, и после его окончания сработает обычный автоперенос.
    """
    if not performance.afisha:
        if performance.afisha_hold:
            performance.afisha_hold = False
            performance.updated_at = timezone.now()
            performance.save(update_fields=['afisha_hold', 'updated_at'])
        return performance

    now = timezone.now()
    has_future = performance.shows.filter(show_datetime__gt=now).exists()
    hold = not has_future
    if performance.afisha_hold != hold:
        performance.afisha_hold = hold
        performance.updated_at = timezone.now()
        performance.save(update_fields=['afisha_hold', 'updated_at'])
    return performance


def promote_past_performances():
    """Перевести все спектакли, у которых последний показ уже прошёл."""
    from django.db.models import Max

    now = timezone.now()
    candidates = (
        Perfomances.objects
        .filter(afisha=True, deleted_at__isnull=True, afisha_hold=False)
        .annotate(last_show=Max('shows__show_datetime'))
        .filter(last_show__isnull=False, last_show__lte=now)
        .order_by('id')
    )
    promoted = []
    for performance in candidates:
        promoted.append(promote_performance(performance))
    return promoted


def promote_archive(archive):
    """Перевести мероприятие из «Афиши» в «Проекты» (afisha=False)."""
    with transaction.atomic():
        item = Archive.objects.select_for_update().get(pk=archive.pk)
        item.afisha = False
        item.afisha_hold = False
        item.updated_at = timezone.now()
        item.save(update_fields=['afisha', 'afisha_hold', 'updated_at'])
        return item


def refresh_archive_afisha_hold(archive):
    """Обновить afisha_hold для мероприятия (проекты / афиша).

    Ручной возврат прошедшего мероприятия в афишу не должен сразу отменяться
    promote_past_archives(). Hold снимается, когда premiere_date становится
    будущей (или пустой — тогда автоперенос не трогает запись).
    """
    if not archive.afisha:
        if archive.afisha_hold:
            archive.afisha_hold = False
            archive.updated_at = timezone.now()
            archive.save(update_fields=['afisha_hold', 'updated_at'])
        return archive

    today = timezone.localdate()
    # Hold нужен только если дата уже прошла (иначе автоперенос и так не сработает).
    hold = bool(archive.premiere_date and archive.premiere_date < today)
    if archive.afisha_hold != hold:
        archive.afisha_hold = hold
        archive.updated_at = timezone.now()
        archive.save(update_fields=['afisha_hold', 'updated_at'])
    return archive


def promote_past_archives():
    """Перевести мероприятия с прошедшей premiere_date из афиши в проекты."""
    today = timezone.localdate()
    candidates = (
        Archive.objects
        .filter(
            afisha=True,
            deleted_at__isnull=True,
            afisha_hold=False,
            premiere_date__isnull=False,
            premiere_date__lt=today,
        )
        .order_by('id')
    )
    promoted = []
    for archive in candidates:
        promoted.append(promote_archive(archive))
    return promoted


class Review(models.Model): # Отзыв пользователя о спектакле или актёре
    MAX_REACTIONS_PER_USER = 3 # Не более 3 разных реакций от одного пользователя на отзыв

    class Meta:
        db_table = 'review'
        ordering = ['-created_at']
        constraints = [
            # У отзыва ровно одна цель: спектакль, актёр, режиссёр,
            # архивное мероприятие или новость.
            models.CheckConstraint(
                check=(
                    models.Q(performance__isnull=False, actor__isnull=True,
                             director__isnull=True, archive__isnull=True, news__isnull=True) |
                    models.Q(performance__isnull=True, actor__isnull=False,
                             director__isnull=True, archive__isnull=True, news__isnull=True) |
                    models.Q(performance__isnull=True, actor__isnull=True,
                             director__isnull=False, archive__isnull=True, news__isnull=True) |
                    models.Q(performance__isnull=True, actor__isnull=True,
                             director__isnull=True, archive__isnull=False, news__isnull=True) |
                    models.Q(performance__isnull=True, actor__isnull=True,
                             director__isnull=True, archive__isnull=True, news__isnull=False)
                ),
                name='review_exactly_one_target',
            ),
        ]

    author = models.ForeignKey(
        'User', related_name='reviews', on_delete=models.CASCADE
    )
    performance = models.ForeignKey(
        Perfomances, related_name='reviews', null=True, blank=True,
        on_delete=models.CASCADE
    )
    actor = models.ForeignKey(
        Actors, related_name='reviews', null=True, blank=True,
        on_delete=models.CASCADE
    )
    director = models.ForeignKey(
        DirectorsTheatre, related_name='reviews', null=True, blank=True,
        on_delete=models.CASCADE
    )
    archive = models.ForeignKey(
        Archive, related_name='reviews', null=True, blank=True,
        on_delete=models.CASCADE
    )
    news = models.ForeignKey(
        News, related_name='reviews', null=True, blank=True,
        on_delete=models.CASCADE
    )
    text = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True, default=None) # Мягкое удаление


class ReviewReaction(models.Model): # Реакция пользователя на отзыв
    HEART = 'heart'
    LIKE = 'like'
    LAUGH = 'laugh'
    WOW = 'wow'
    SAD = 'sad'
    REACTION_CHOICES = [
        (HEART, '❤️'),
        (LIKE, '👍'),
        (LAUGH, '😂'),
        (WOW, '😮'),
        (SAD, '😢'),
    ]

    class Meta:
        db_table = 'review_reaction'
        unique_together = ('review', 'user', 'reaction')

    review = models.ForeignKey(
        Review, related_name='reactions', on_delete=models.CASCADE
    )
    user = models.ForeignKey(
        'User', related_name='review_reactions', on_delete=models.CASCADE
    )
    reaction = models.CharField(max_length=10, choices=REACTION_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)


class EmailVerification(models.Model): # Код подтверждения email при регистрации
    CODE_TTL_MINUTES = 10       # срок жизни кода
    MAX_ATTEMPTS = 5            # максимум попыток ввода кода
    RESEND_COOLDOWN_SECONDS = 30  # минимальный интервал между отправками кода

    class Meta:
        db_table = 'email_verification'

    email = models.EmailField(unique=True)
    code = models.CharField(max_length=6)
    # Пароль будущего пользователя хранится уже захешированным.
    password = models.CharField(max_length=255)
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()

    def is_expired(self):
        return timezone.now() >= self.expires_at


class SiteContent(models.Model): # Редактируемые надписи сайта (мини-CMS)
    class Meta:
        db_table = 'site_content'
        ordering = ['section', 'order', 'id']

    key = models.CharField(max_length=100, unique=True) # уникальный ключ строки
    value = models.TextField(blank=True, default='') # сам текст
    section = models.CharField(max_length=100, blank=True, default='') # группа (Шапка/Футер/...)
    label = models.CharField(max_length=200, blank=True, default='') # человекочитаемое название поля
    multiline = models.BooleanField(default=False) # многострочное ли поле в админке
    order = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.key


class BirthdayGreeting(models.Model): # Варианты поздравительного текста
    class Meta:
        db_table = 'birthday_greeting'
        ordering = ['id']

    text = models.TextField()
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.text[:50]


class ActorBirthday(models.Model): # Дни рождения актёров и режиссёров
    class Meta:
        db_table = 'actor_birthday'
        ordering = ['birth_date']
        constraints = [
            # Ровно один именинник: либо актёр, либо режиссёр.
            models.CheckConstraint(
                check=(
                    models.Q(actor__isnull=False, director__isnull=True) |
                    models.Q(actor__isnull=True, director__isnull=False)
                ),
                name='birthday_exactly_one_person'
            ),
        ]

    actor = models.OneToOneField(
        Actors, related_name='birthday', on_delete=models.CASCADE,
        null=True, blank=True
    )
    director = models.OneToOneField(
        'DirectorsTheatre', related_name='birthday', on_delete=models.CASCADE,
        null=True, blank=True
    )
    birth_date = models.DateField() # полная дата; для показа учитываются день и месяц
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def person_name(self):
        if self.actor_id:
            return self.actor.name
        if self.director_id:
            return self.director.name
        return ''

    @property
    def person_image(self):
        if self.actor_id:
            return self.actor.image_url
        if self.director_id:
            return self.director.image_url
        return ''

    def __str__(self):
        return f'{self.person_name}: {self.birth_date}'


class SiteReview(models.Model): # Отзывы для секции на главной (парсятся из ВК + ручные)
    class Meta:
        db_table = 'site_review'
        ordering = ['-review_date', '-id']
        constraints = [
            # Один и тот же комментарий ВК не дублируется.
            models.UniqueConstraint(
                fields=['vk_owner_id', 'vk_post_id', 'vk_comment_id'],
                condition=models.Q(vk_comment_id__isnull=False),
                name='uniq_vk_comment'
            ),
        ]

    author_name = models.CharField(max_length=200)      # Фамилия и имя
    role = models.CharField(max_length=120, blank=True, default='Зритель')
    avatar_url = models.URLField(max_length=500, blank=True, default='')
    rating = models.PositiveSmallIntegerField(null=True, blank=True, default=None)
    text = models.TextField()
    review_date = models.DateField(null=True, blank=True)  # дата отзыва
    source_url = models.URLField(max_length=500, blank=True, default='')
    source = models.CharField(max_length=20, default='vk')  # 'vk' | 'manual'
    vk_owner_id = models.BigIntegerField(null=True, blank=True)
    vk_post_id = models.BigIntegerField(null=True, blank=True)
    vk_comment_id = models.BigIntegerField(null=True, blank=True)
    excluded = models.BooleanField(default=False)  # явное исключение, импорт не снимает
    pinned = models.BooleanField(default=False)   # админ закрепил в секции
    hidden = models.BooleanField(default=False)   # админ убрал из секции
    position = models.IntegerField(default=0)     # порядок закреплённых
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.author_name}: {self.text[:40]}'


class VkParserState(models.Model): # Состояние парсера отзывов ВК (singleton)
    class Meta:
        db_table = 'vk_parser_state'

    group_domain = models.CharField(max_length=100, blank=True, default='')
    initial_done = models.BooleanField(default=False)  # первый полный проход выполнен
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_result = models.CharField(max_length=500, blank=True, default='')

    @classmethod
    def get_solo(cls):
        # Старые установки могли содержать несколько строк: используем самую раннюю.
        obj = cls.objects.order_by("pk").first()
        if obj is None:
            obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class VkImportJob(models.Model):
    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['group_domain'], condition=models.Q(status__in=['pending', 'running']),
            name='one_active_vk_import_per_group')]
        ordering = ['-id']

    group_domain = models.CharField(max_length=100)
    backend = models.CharField(max_length=10)
    full = models.BooleanField(default=False)
    trigger = models.CharField(max_length=10, default='manual')
    status = models.CharField(max_length=12, default='pending', db_index=True)
    stage = models.CharField(max_length=120, default='Ожидает запуска')
    stats = models.JSONField(default=dict)
    error = models.CharField(max_length=500, blank=True, default='')
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
