from django.conf import settings
from django.db import models
from django.utils import timezone


class AccessLevel(models.TextChoices):
    FREE = 'free', 'Free'


FREE_ACCESS_CHOICES = ((AccessLevel.FREE, AccessLevel.FREE.label),)


class Difficulty(models.TextChoices):
    BEGINNER = 'beginner', 'Beginner'
    INTERMEDIATE = 'intermediate', 'Intermediate'
    ADVANCED = 'advanced', 'Advanced'
    PROFESSIONAL = 'professional', 'Professional'


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    description = models.CharField(max_length=240, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('sort_order', 'name')
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name


class Course(models.Model):
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    description = models.TextField()
    thumbnail = models.URLField(blank=True)
    difficulty = models.CharField(max_length=20, choices=Difficulty.choices, default=Difficulty.BEGINNER)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='courses')
    estimated_minutes = models.PositiveSmallIntegerField(default=60, help_text='Estimated course duration in minutes.')
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=False, db_index=True)
    access_level = models.CharField(max_length=8, choices=FREE_ACCESS_CHOICES, default=AccessLevel.FREE)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ('sort_order', 'title')
        indexes = [models.Index(fields=('is_published', 'difficulty', 'access_level'))]

    def __str__(self):
        return self.title

    @property
    def lesson_count(self):
        return self.lessons.count()


class Lesson(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='lessons')
    career_path = models.ForeignKey('CareerPath', on_delete=models.SET_NULL, null=True, blank=True, related_name='lessons')
    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=190)
    introduction = models.TextField()
    learning_objectives = models.JSONField(default=list, blank=True, help_text='A list of short learning objectives.')
    content = models.TextField(help_text='Plain text lesson content. Use blank lines to separate paragraphs.')
    formula_examples = models.JSONField(default=list, blank=True, help_text='List of formula/example objects for display in the lesson.')
    practical_examples = models.JSONField(default=list, blank=True, help_text='List of practical example objects for display in the lesson.')
    common_mistakes = models.JSONField(default=list, blank=True, help_text='A list of common mistakes to display in the lesson.')
    order = models.PositiveSmallIntegerField(default=1)
    estimated_minutes = models.PositiveSmallIntegerField(default=8)
    access_level = models.CharField(max_length=8, choices=FREE_ACCESS_CHOICES, default=AccessLevel.FREE)

    class Meta:
        ordering = ('order', 'id')
        constraints = [
            models.UniqueConstraint(fields=('course', 'slug'), name='unique_lesson_slug_per_course'),
        ]
        indexes = [models.Index(fields=('course', 'order'))]

    def __str__(self):
        return f'{self.course.title}: {self.title}'


class Subscription(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'
        PAST_DUE = 'past_due', 'Past due'
        CANCELED = 'canceled', 'Canceled'
        TRIALING = 'trialing', 'Trialing'
        UNPAID = 'unpaid', 'Unpaid'
        INCOMPLETE = 'incomplete', 'Incomplete'

    class Plan(models.TextChoices):
        FREE = 'free', 'Free'
        MONTHLY = 'monthly', 'Pro monthly'
        ANNUAL = 'annual', 'Pro annual'
        LEGACY = 'legacy', 'Legacy Pro'
        UNKNOWN = 'unknown', 'Unknown'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='subscription')
    stripe_customer_id = models.CharField(max_length=255, blank=True, null=True, unique=True)
    stripe_subscription_id = models.CharField(max_length=255, blank=True, null=True, unique=True)
    stripe_price_id = models.CharField(max_length=255, blank=True)
    plan = models.CharField(max_length=12, choices=Plan.choices, default=Plan.FREE)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.INACTIVE)
    current_period_start = models.DateTimeField(null=True, blank=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'subscription entitlement'

    def __str__(self):
        return f'{self.user} — {self.get_status_display()}'

    @property
    def is_entitled(self):
        from .access import is_pro_user
        return is_pro_user(self.user)


class StripeEvent(models.Model):
    """Processed Stripe event IDs make webhook retries safe and idempotent."""
    stripe_event_id = models.CharField(max_length=255, unique=True)
    event_type = models.CharField(max_length=120)
    received_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f'{self.event_type}: {self.stripe_event_id}'


class LessonProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='lesson_progress')
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='progress_records')
    last_accessed_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-last_accessed_at',)
        constraints = [models.UniqueConstraint(fields=('user', 'lesson'), name='unique_user_lesson_progress')]
        indexes = [models.Index(fields=('user', '-last_accessed_at'))]

    def __str__(self):
        return f'{self.user} — {self.lesson}'

    @property
    def is_completed(self):
        return self.completed_at is not None


class ExerciseCategory(models.Model):
    class Track(models.TextChoices):
        FORMULA = 'formula', 'Formulas'
        DATA = 'data', 'Data analysis'
        FINANCE = 'finance', 'Finance'
        BUSINESS = 'business', 'Business'

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    difficulty = models.CharField(max_length=20, choices=Difficulty.choices)
    track = models.CharField(max_length=12, choices=Track.choices, default=Track.FORMULA)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('difficulty', 'sort_order', 'name')
        verbose_name_plural = 'exercise categories'

    def __str__(self):
        return self.name


class Exercise(models.Model):
    class ValidationMethod(models.TextChoices):
        FORMULA_RESULT = 'formula_result', 'Formula result'
        EXACT_VALUE = 'exact_value', 'Exact value'

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField()
    instructions = models.TextField()
    difficulty = models.CharField(max_length=20, choices=Difficulty.choices, default=Difficulty.BEGINNER)
    category = models.ForeignKey(ExerciseCategory, on_delete=models.PROTECT, related_name='exercises')
    expected_answers = models.JSONField(default=dict, help_text='Server-only targets: cells with expected_value, tolerance, and require_formula.')
    validation_method = models.CharField(max_length=20, choices=ValidationMethod.choices, default=ValidationMethod.FORMULA_RESULT)
    hints = models.JSONField(default=list, blank=True, help_text='Progressive hints, from general to specific.')
    explanation = models.TextField()
    points = models.PositiveSmallIntegerField(default=10)
    time_limit_minutes = models.PositiveSmallIntegerField(default=0, help_text='0 means no time limit.')
    access_level = models.CharField(max_length=8, choices=FREE_ACCESS_CHOICES, default=AccessLevel.FREE)
    is_published = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ('difficulty', 'category__sort_order', 'title')
        indexes = [models.Index(fields=('is_published', 'difficulty', 'access_level'))]

    def __str__(self):
        return self.title


class ExerciseDataset(models.Model):
    exercise = models.OneToOneField(Exercise, on_delete=models.CASCADE, related_name='dataset')
    spreadsheet_data = models.JSONField(default=list, blank=True, help_text='Source records represented as JSON data.')
    worksheet_configuration = models.JSONField(default=list, help_text='Worksheet names and visible row/column counts.')
    column_definitions = models.JSONField(default=dict, blank=True, help_text='Per-worksheet column labels and widths.')
    initial_cell_values = models.JSONField(default=dict, help_text='Per-worksheet A1 cell address to initial value maps.')

    def __str__(self):
        return f'Dataset: {self.exercise.title}'


class Submission(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='exercise_submissions')
    exercise = models.ForeignKey(Exercise, on_delete=models.CASCADE, related_name='submissions')
    submitted_answer = models.JSONField()
    score = models.PositiveSmallIntegerField(default=0)
    is_correct = models.BooleanField(default=False)
    attempt_number = models.PositiveIntegerField()
    points_awarded = models.PositiveSmallIntegerField(default=0)
    completed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ('-completed_at',)
        constraints = [models.UniqueConstraint(fields=('user', 'exercise', 'attempt_number'), name='unique_exercise_attempt_per_user')]
        indexes = [models.Index(fields=('user', '-completed_at'))]

    def __str__(self):
        return f'{self.user} — {self.exercise} (attempt {self.attempt_number})'


class ExerciseProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='exercise_progress')
    exercise = models.ForeignKey(Exercise, on_delete=models.CASCADE, related_name='progress_records')
    attempts_count = models.PositiveIntegerField(default=0)
    best_score = models.PositiveSmallIntegerField(default=0)
    points_earned = models.PositiveSmallIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-completed_at',)
        constraints = [models.UniqueConstraint(fields=('user', 'exercise'), name='unique_user_exercise_progress')]
        indexes = [models.Index(fields=('user', 'completed_at'))]

    def __str__(self):
        return f'{self.user} — {self.exercise}'


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    timezone = models.CharField(max_length=64, default=settings.TIME_ZONE)
    is_public = models.BooleanField(default=False)
    leaderboard_opt_out = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Profile: {self.user}'


class XPTransaction(models.Model):
    class Source(models.TextChoices):
        EXERCISE = 'exercise', 'Exercise completion'
        LESSON = 'lesson', 'Lesson completion'
        DAILY_CHALLENGE = 'daily_challenge', 'Daily challenge'
        SIMULATION = 'simulation', 'Business simulation'
        ADMIN = 'admin', 'Admin adjustment'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='xp_transactions')
    source_type = models.CharField(max_length=20, choices=Source.choices)
    source_key = models.CharField(max_length=120)
    amount = models.PositiveIntegerField()
    description = models.CharField(max_length=180)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ('-created_at', '-id')
        constraints = [models.UniqueConstraint(fields=('user', 'source_type', 'source_key'), name='unique_xp_reward_source')]
        indexes = [models.Index(fields=('user', 'created_at'))]

    def __str__(self):
        return f'{self.user}: +{self.amount} XP ({self.get_source_type_display()})'


class UserStreak(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='streak')
    current_streak = models.PositiveIntegerField(default=0)
    longest_streak = models.PositiveIntegerField(default=0)
    last_activity_date = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user}: {self.current_streak} day streak'


class Achievement(models.Model):
    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=220)
    badge = models.CharField(max_length=8, default='✦')
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('sort_order', 'name')

    def __str__(self):
        return self.name


class UserAchievement(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='achievements')
    achievement = models.ForeignKey(Achievement, on_delete=models.CASCADE, related_name='awards')
    awarded_at = models.DateTimeField(default=timezone.now)
    seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('-awarded_at',)
        constraints = [models.UniqueConstraint(fields=('user', 'achievement'), name='unique_user_achievement')]

    def __str__(self):
        return f'{self.user}: {self.achievement.name}'


class DailyChallenge(models.Model):
    date = models.DateField(unique=True)
    exercise = models.ForeignKey(Exercise, on_delete=models.PROTECT, related_name='daily_challenges')
    xp_reward = models.PositiveSmallIntegerField(default=25)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ('-date',)

    def __str__(self):
        return f'{self.date}: {self.exercise.title}'


class DailyChallengeCompletion(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='daily_challenge_completions')
    challenge = models.ForeignKey(DailyChallenge, on_delete=models.CASCADE, related_name='completions')
    submission = models.OneToOneField(Submission, on_delete=models.PROTECT, related_name='daily_challenge_completion')
    completed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ('-completed_at',)
        constraints = [models.UniqueConstraint(fields=('user', 'challenge'), name='unique_daily_challenge_completion')]

    def __str__(self):
        return f'{self.user}: {self.challenge.date} challenge'


class CareerPath(models.Model):
    title = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField()
    difficulty = models.CharField(max_length=20, choices=Difficulty.choices, default=Difficulty.BEGINNER)
    estimated_minutes = models.PositiveSmallIntegerField(default=180)
    required_skills = models.JSONField(default=list, blank=True)
    access_level = models.CharField(max_length=8, choices=FREE_ACCESS_CHOICES, default=AccessLevel.FREE)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_published = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ('sort_order', 'title')

    def __str__(self):
        return self.title


class Simulation(models.Model):
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    career_path = models.ForeignKey(CareerPath, on_delete=models.CASCADE, related_name='simulations')
    description = models.TextField()
    scenario = models.TextField()
    company_name = models.CharField(max_length=120)
    role = models.CharField(max_length=120)
    difficulty = models.CharField(max_length=20, choices=Difficulty.choices, default=Difficulty.BEGINNER)
    estimated_minutes = models.PositiveSmallIntegerField(default=45)
    learning_objectives = models.JSONField(default=list, blank=True)
    engine_exercise = models.OneToOneField(Exercise, on_delete=models.PROTECT, related_name='business_simulation')
    access_level = models.CharField(max_length=8, choices=FREE_ACCESS_CHOICES, default=AccessLevel.FREE)
    is_published = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ('career_path__sort_order', 'title')
        indexes = [models.Index(fields=('is_published', 'difficulty', 'access_level'))]

    def __str__(self):
        return self.title


class SimulationTask(models.Model):
    class ValidationMethod(models.TextChoices):
        FORMULA_RESULT = 'formula_result', 'Formula result'
        EXACT_VALUE = 'exact_value', 'Exact value'

    simulation = models.ForeignKey(Simulation, on_delete=models.CASCADE, related_name='tasks')
    title = models.CharField(max_length=180)
    instructions = models.TextField()
    order = models.PositiveSmallIntegerField(default=1)
    points = models.PositiveSmallIntegerField(default=10)
    expected_result = models.JSONField(default=dict, help_text='Server-side answer key with cells, expected_value, tolerance, and require_formula.')
    validation_method = models.CharField(max_length=20, choices=ValidationMethod.choices, default=ValidationMethod.FORMULA_RESULT)
    explanation = models.TextField(blank=True)
    hints = models.JSONField(default=list, blank=True)
    skills = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ('order', 'id')
        constraints = [models.UniqueConstraint(fields=('simulation', 'order'), name='unique_simulation_task_order')]

    def __str__(self):
        return f'{self.simulation.title}: {self.title}'


class SimulationSubmission(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='simulation_submissions')
    simulation = models.ForeignKey(Simulation, on_delete=models.CASCADE, related_name='submissions')
    task = models.ForeignKey(SimulationTask, on_delete=models.CASCADE, related_name='submissions')
    submitted_answer = models.JSONField()
    score = models.PositiveSmallIntegerField(default=0)
    is_correct = models.BooleanField(default=False)
    attempt_number = models.PositiveIntegerField()
    submitted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ('-submitted_at',)
        constraints = [models.UniqueConstraint(fields=('user', 'task', 'attempt_number'), name='unique_simulation_task_attempt')]
        indexes = [models.Index(fields=('user', '-submitted_at'))]

    def __str__(self):
        return f'{self.user} — {self.task} (attempt {self.attempt_number})'


class SimulationCompletion(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='simulation_completions')
    simulation = models.ForeignKey(Simulation, on_delete=models.CASCADE, related_name='completions')
    tasks_completed = models.PositiveSmallIntegerField(default=0)
    total_tasks = models.PositiveSmallIntegerField(default=0)
    accuracy = models.PositiveSmallIntegerField(default=0)
    points_earned = models.PositiveIntegerField(default=0)
    xp_earned = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(default=timezone.now)
    duration_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('-completed_at',)
        constraints = [models.UniqueConstraint(fields=('user', 'simulation'), name='unique_user_simulation_completion')]

    def __str__(self):
        return f'{self.user} — {self.simulation.title}'
