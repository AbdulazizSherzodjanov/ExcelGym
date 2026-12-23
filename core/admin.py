from django.contrib import admin
from .models import (
    Category, Course, Exercise, ExerciseCategory, ExerciseDataset,
    Achievement, DailyChallenge, DailyChallengeCompletion, ExerciseProgress, Lesson, LessonProgress, Submission, Subscription,
    UserAchievement, UserProfile, UserStreak, XPTransaction, StripeEvent,
    CareerPath, Simulation, SimulationCompletion, SimulationSubmission, SimulationTask,
)


class LessonInline(admin.StackedInline):
    model = Lesson
    extra = 0
    fields = ('order', 'title', 'slug', 'career_path', 'introduction', 'learning_objectives', 'content', 'formula_examples', 'practical_examples', 'common_mistakes', 'estimated_minutes', 'access_level')
    prepopulated_fields = {'slug': ('title',)}
    ordering = ('order',)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'sort_order')
    list_editable = ('sort_order',)
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('title', 'difficulty', 'category', 'sort_order', 'access_level', 'is_published', 'estimated_minutes')
    list_filter = ('difficulty', 'category', 'access_level', 'is_published')
    list_editable = ('sort_order', 'is_published', 'access_level')
    prepopulated_fields = {'slug': ('title',)}
    search_fields = ('title', 'description')
    inlines = (LessonInline,)
    ordering = ('difficulty', 'title')


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ('title', 'course', 'career_path', 'order', 'estimated_minutes', 'access_level')
    list_filter = ('course', 'career_path', 'access_level')
    list_editable = ('order', 'access_level')
    prepopulated_fields = {'slug': ('title',)}
    search_fields = ('title', 'course__title', 'career_path__title')
    ordering = ('course', 'order')
    fieldsets = (
        (None, {'fields': ('course', 'career_path', 'title', 'slug', 'order', 'estimated_minutes', 'access_level')}),
        ('Lesson content', {'fields': ('introduction', 'learning_objectives', 'content', 'formula_examples', 'practical_examples', 'common_mistakes')}),
    )


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ('user', 'plan', 'status', 'stripe_customer_id', 'stripe_subscription_id', 'current_period_start', 'current_period_end', 'cancel_at_period_end')
    list_filter = ('plan', 'status', 'cancel_at_period_end')
    search_fields = ('user__username', 'user__email', 'stripe_customer_id', 'stripe_subscription_id')
    readonly_fields = ('user', 'stripe_customer_id', 'stripe_subscription_id', 'stripe_price_id', 'plan', 'status', 'current_period_start', 'current_period_end', 'cancel_at_period_end', 'created_at', 'updated_at')


@admin.register(StripeEvent)
class StripeEventAdmin(admin.ModelAdmin):
    list_display = ('stripe_event_id', 'event_type', 'received_at', 'processed_at')
    search_fields = ('stripe_event_id', 'event_type')
    readonly_fields = ('stripe_event_id', 'event_type', 'received_at', 'processed_at')
    ordering = ('-received_at',)


@admin.register(LessonProgress)
class LessonProgressAdmin(admin.ModelAdmin):
    list_display = ('user', 'lesson', 'last_accessed_at', 'completed_at')
    list_filter = ('completed_at', 'lesson__course')
    search_fields = ('user__username', 'lesson__title', 'lesson__course__title')


class ExerciseDatasetInline(admin.StackedInline):
    model = ExerciseDataset
    extra = 0
    max_num = 1
    fields = ('spreadsheet_data', 'worksheet_configuration', 'column_definitions', 'initial_cell_values')


@admin.register(ExerciseCategory)
class ExerciseCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'difficulty', 'track', 'sort_order')
    list_filter = ('difficulty',)
    list_editable = ('sort_order',)
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name',)


@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ('title', 'difficulty', 'category', 'access_level', 'is_published', 'points')
    list_filter = ('difficulty', 'category', 'access_level', 'is_published')
    list_editable = ('access_level', 'is_published')
    prepopulated_fields = {'slug': ('title',)}
    search_fields = ('title', 'description', 'instructions')
    inlines = (ExerciseDatasetInline,)
    fieldsets = (
        ('Exercise', {'fields': ('title', 'slug', 'description', 'instructions', 'difficulty', 'category')}),
        ('Answer checking', {'fields': ('validation_method', 'expected_answers', 'explanation', 'hints')}),
        ('Access and scoring', {'fields': ('points', 'time_limit_minutes', 'access_level', 'is_published')}),
    )


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ('user', 'exercise', 'score', 'is_correct', 'attempt_number', 'points_awarded', 'completed_at')
    list_filter = ('is_correct', 'exercise__difficulty', 'completed_at')
    search_fields = ('user__username', 'exercise__title')
    readonly_fields = ('user', 'exercise', 'submitted_answer', 'score', 'is_correct', 'attempt_number', 'points_awarded', 'completed_at')


@admin.register(ExerciseProgress)
class ExerciseProgressAdmin(admin.ModelAdmin):
    list_display = ('user', 'exercise', 'attempts_count', 'best_score', 'points_earned', 'completed_at')
    list_filter = ('completed_at', 'exercise__difficulty')
    search_fields = ('user__username', 'exercise__title')


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'timezone', 'is_public', 'leaderboard_opt_out')
    list_filter = ('is_public', 'leaderboard_opt_out')
    search_fields = ('user__username',)


@admin.register(XPTransaction)
class XPTransactionAdmin(admin.ModelAdmin):
    list_display = ('user', 'amount', 'source_type', 'description', 'created_at')
    list_filter = ('source_type', 'created_at')
    search_fields = ('user__username', 'description')
    readonly_fields = ('user', 'source_type', 'source_key', 'amount', 'description', 'created_at')


@admin.register(UserStreak)
class UserStreakAdmin(admin.ModelAdmin):
    list_display = ('user', 'current_streak', 'longest_streak', 'last_activity_date')
    search_fields = ('user__username',)


@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'sort_order')
    list_editable = ('sort_order',)
    prepopulated_fields = {'code': ('name',)}


@admin.register(UserAchievement)
class UserAchievementAdmin(admin.ModelAdmin):
    list_display = ('user', 'achievement', 'awarded_at', 'seen_at')
    list_filter = ('achievement',)


@admin.register(DailyChallenge)
class DailyChallengeAdmin(admin.ModelAdmin):
    list_display = ('date', 'exercise', 'xp_reward')
    ordering = ('-date',)


@admin.register(DailyChallengeCompletion)
class DailyChallengeCompletionAdmin(admin.ModelAdmin):
    list_display = ('user', 'challenge', 'completed_at')
    readonly_fields = ('user', 'challenge', 'submission', 'completed_at')


class SimulationTaskInline(admin.StackedInline):
    model = SimulationTask
    extra = 0
    ordering = ('order',)


@admin.register(CareerPath)
class CareerPathAdmin(admin.ModelAdmin):
    list_display = ('title', 'difficulty', 'access_level', 'sort_order', 'is_published')
    list_filter = ('difficulty', 'access_level', 'is_published')
    list_editable = ('sort_order', 'is_published')
    prepopulated_fields = {'slug': ('title',)}
    search_fields = ('title', 'description')


@admin.register(Simulation)
class SimulationAdmin(admin.ModelAdmin):
    list_display = ('title', 'career_path', 'difficulty', 'access_level', 'is_published', 'estimated_minutes')
    list_filter = ('career_path', 'difficulty', 'access_level', 'is_published')
    list_editable = ('is_published', 'access_level')
    prepopulated_fields = {'slug': ('title',)}
    search_fields = ('title', 'company_name', 'role', 'scenario')
    inlines = (SimulationTaskInline,)


@admin.register(SimulationTask)
class SimulationTaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'simulation', 'order', 'points', 'validation_method')
    list_filter = ('simulation', 'validation_method')
    list_editable = ('order', 'points')
    search_fields = ('title', 'instructions', 'simulation__title')


@admin.register(SimulationSubmission)
class SimulationSubmissionAdmin(admin.ModelAdmin):
    list_display = ('user', 'simulation', 'task', 'score', 'is_correct', 'attempt_number', 'submitted_at')
    list_filter = ('simulation', 'is_correct', 'submitted_at')
    search_fields = ('user__username', 'simulation__title', 'task__title')
    readonly_fields = ('user', 'simulation', 'task', 'submitted_answer', 'score', 'is_correct', 'attempt_number', 'submitted_at')


@admin.register(SimulationCompletion)
class SimulationCompletionAdmin(admin.ModelAdmin):
    list_display = ('user', 'simulation', 'tasks_completed', 'accuracy', 'points_earned', 'xp_earned', 'completed_at')
    list_filter = ('simulation', 'completed_at')
    search_fields = ('user__username', 'simulation__title')
    readonly_fields = ('user', 'simulation', 'tasks_completed', 'total_tasks', 'accuracy', 'points_earned', 'xp_earned', 'started_at', 'completed_at', 'duration_seconds')
