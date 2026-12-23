from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import (
    AccessLevel, Achievement, Course, DailyChallenge, Difficulty, Exercise, ExerciseCategory,
    ExerciseProgress, LessonProgress, UserAchievement, UserProfile,
    UserStreak, XPTransaction,
)


LEVELS = (
    ('Beginner', 0, 100),
    ('Apprentice', 100, 300),
    ('Intermediate', 300, 700),
    ('Advanced', 700, 1500),
    ('Expert', 1500, 3000),
    ('Excel Master', 3000, None),
)
EXERCISE_XP = {
    Difficulty.BEGINNER: 10,
    Difficulty.INTERMEDIATE: 20,
    Difficulty.ADVANCED: 30,
    Difficulty.PROFESSIONAL: 50,
}
LESSON_XP = 5
DAILY_CHALLENGE_XP = 25


@dataclass
class AwardResult:
    transaction: XPTransaction | None
    created: bool
    unlocked: list


def level_for_xp(total_xp):
    total_xp = max(0, int(total_xp or 0))
    for name, minimum, next_minimum in LEVELS:
        if next_minimum is None or total_xp < next_minimum:
            if next_minimum is None:
                return {
                    'name': name, 'minimum_xp': minimum, 'next_level_xp': None,
                    'xp_to_next': 0, 'progress_percent': 100,
                }
            span = next_minimum - minimum
            progress = (total_xp - minimum) / span * 100
            return {
                'name': name, 'minimum_xp': minimum, 'next_level_xp': next_minimum,
                'xp_to_next': next_minimum - total_xp,
                'progress_percent': max(0, min(100, round(progress))),
            }


def total_xp_for(user):
    return user.xp_transactions.aggregate(total=Sum('amount'))['total'] or 0


def exercise_xp(exercise):
    return EXERCISE_XP.get(exercise.difficulty, EXERCISE_XP[Difficulty.BEGINNER])


def get_profile_timezone(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    try:
        return profile, ZoneInfo(profile.timezone)
    except ZoneInfoNotFoundError:
        return profile, ZoneInfo(settings.TIME_ZONE)


def server_date(instant=None):
    instant = instant or timezone.now()
    return timezone.localtime(instant, ZoneInfo(settings.TIME_ZONE)).date()


def local_activity_date(user, instant):
    _, zone = get_profile_timezone(user)
    if timezone.is_naive(instant):
        instant = timezone.make_aware(instant, ZoneInfo(settings.TIME_ZONE))
    return timezone.localtime(instant, zone).date()


def _record_streak_day(user, activity_date):
    streak, _ = UserStreak.objects.get_or_create(user=user)
    last = streak.last_activity_date
    if last is None:
        streak.current_streak = 1
    elif activity_date == last:
        return streak
    elif activity_date == last + timedelta(days=1):
        streak.current_streak += 1
    elif activity_date > last + timedelta(days=1):
        streak.current_streak = 1
    else:
        # Late-arriving or backfilled activity never rewinds a live streak.
        return streak
    streak.longest_streak = max(streak.longest_streak, streak.current_streak)
    streak.last_activity_date = activity_date
    streak.save(update_fields=('current_streak', 'longest_streak', 'last_activity_date', 'updated_at'))
    return streak


def _course_graduated(user):
    courses = Course.objects.filter(is_published=True).annotate(lesson_total=Count('lessons')).filter(lesson_total__gt=0)
    for course in courses:
        completed = LessonProgress.objects.filter(
            user=user, lesson__course=course, completed_at__isnull=False,
        ).count()
        if completed >= course.lesson_total:
            return True
    return False


def evaluate_achievements(user, now=None):
    now = now or timezone.now()
    completed = ExerciseProgress.objects.filter(user=user, completed_at__isnull=False)
    exercise_count = completed.count()
    formula_count = completed.filter(exercise__category__track=ExerciseCategory.Track.FORMULA).count()
    data_count = completed.filter(exercise__category__track=ExerciseCategory.Track.DATA).count()
    perfect = user.exercise_submissions.filter(is_correct=True, score=100).exists()
    streak = UserStreak.objects.filter(user=user).first()
    current_streak = streak.current_streak if streak else 0
    conditions = {
        'first-steps': exercise_count >= 1,
        'formula-beginner': formula_count >= 10,
        'perfect-score': perfect,
        'consistent-learner': current_streak >= 3,
        'weekly-warrior': current_streak >= 7,
        'data-explorer': data_count >= 10,
        'course-graduate': _course_graduated(user),
        'excel-enthusiast': exercise_count >= 50,
    }
    earned_codes = set(UserAchievement.objects.filter(user=user).values_list('achievement__code', flat=True))
    unlocked = []
    for code, eligible in conditions.items():
        if eligible and code not in earned_codes:
            achievement = Achievement.objects.filter(code=code).first()
            if achievement:
                award, created = UserAchievement.objects.get_or_create(user=user, achievement=achievement)
                if created:
                    unlocked.append(award)
    return unlocked


@transaction.atomic
def award_xp(user, source_type, source_key, amount, description, occurred_at=None):
    if not user or not user.is_authenticated:
        raise ValueError('XP can only be awarded to an authenticated user.')
    if int(amount) <= 0:
        raise ValueError('XP rewards must be positive.')
    User = get_user_model()
    User.objects.select_for_update().get(pk=user.pk)
    reward, created = XPTransaction.objects.get_or_create(
        user=user,
        source_type=source_type,
        source_key=str(source_key),
        defaults={
            'amount': int(amount),
            'description': description,
            'created_at': occurred_at or timezone.now(),
        },
    )
    if created:
        _record_streak_day(user, local_activity_date(user, reward.created_at))
        unlocked = evaluate_achievements(user, reward.created_at)
    else:
        unlocked = []
    return AwardResult(transaction=reward, created=created, unlocked=unlocked)


def ensure_daily_challenge(day=None):
    day = day or server_date()
    challenge = DailyChallenge.objects.filter(date=day).select_related('exercise').first()
    if challenge:
        return challenge
    eligible = list(Exercise.objects.filter(
        is_published=True, access_level=AccessLevel.FREE,
    ).order_by('slug'))
    if not eligible:
        return None
    exercise = eligible[day.toordinal() % len(eligible)]
    challenge, _ = DailyChallenge.objects.get_or_create(date=day, defaults={'exercise': exercise, 'xp_reward': DAILY_CHALLENGE_XP})
    return challenge


def weekly_start(instant=None):
    instant = instant or timezone.now()
    zone = ZoneInfo(settings.TIME_ZONE)
    local_day = timezone.localtime(instant, zone).date()
    monday = local_day - timedelta(days=local_day.weekday())
    return timezone.make_aware(datetime.combine(monday, time.min), zone)
