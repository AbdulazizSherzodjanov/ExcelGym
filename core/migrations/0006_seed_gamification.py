from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.db import migrations
from django.utils import timezone


BADGES = [
    ('first-steps', 'First Steps', 'Complete your first exercise.', '✦'),
    ('formula-beginner', 'Formula Beginner', 'Complete 10 formula exercises.', 'ƒx'),
    ('perfect-score', 'Perfect Score', 'Get a perfect score.', '✓'),
    ('consistent-learner', 'Consistent Learner', 'Practice 3 consecutive days.', '◷'),
    ('weekly-warrior', 'Weekly Warrior', 'Practice 7 consecutive days.', '✧'),
    ('data-explorer', 'Data Explorer', 'Complete 10 data analysis exercises.', '⌕'),
    ('course-graduate', 'Course Graduate', 'Complete your first course.', '▣'),
    ('excel-enthusiast', 'Excel Enthusiast', 'Complete 50 exercises.', '★'),
]


def seed_and_backfill(apps, schema_editor):
    db = schema_editor.connection.alias
    Achievement = apps.get_model('core', 'Achievement')
    User = apps.get_model(*settings.AUTH_USER_MODEL.split('.'))
    UserProfile = apps.get_model('core', 'UserProfile')
    UserStreak = apps.get_model('core', 'UserStreak')
    UserAchievement = apps.get_model('core', 'UserAchievement')
    XPTransaction = apps.get_model('core', 'XPTransaction')
    ExerciseCategory = apps.get_model('core', 'ExerciseCategory')
    ExerciseProgress = apps.get_model('core', 'ExerciseProgress')
    LessonProgress = apps.get_model('core', 'LessonProgress')
    Submission = apps.get_model('core', 'Submission')
    Course = apps.get_model('core', 'Course')
    Lesson = apps.get_model('core', 'Lesson')
    for i, (code, name, description, badge) in enumerate(BADGES):
        Achievement.objects.using(db).get_or_create(code=code, defaults={'name': name, 'description': description, 'badge': badge, 'sort_order': i})
    for category in ExerciseCategory.objects.using(db).all():
        lowered = category.name.lower()
        track = 'finance' if 'financial' in lowered else ('data' if any(key in lowered for key in ('data', 'pivot', 'filter', 'sort')) else category.track)
        if track != category.track:
            ExerciseCategory.objects.using(db).filter(pk=category.pk).update(track=track)
    users = list(User.objects.using(db).all())
    for user in users:
        UserProfile.objects.using(db).get_or_create(user_id=user.pk, defaults={'timezone': settings.TIME_ZONE})
        UserStreak.objects.using(db).get_or_create(user_id=user.pk)
    for row in ExerciseProgress.objects.using(db).filter(completed_at__isnull=False).select_related('exercise'):
        # Preserve points that were already legitimately earned in Phase 3.
        amount = row.points_earned or {'beginner': 10, 'intermediate': 20, 'advanced': 30, 'professional': 50}.get(row.exercise.difficulty, 10)
        XPTransaction.objects.using(db).get_or_create(user_id=row.user_id, source_type='exercise', source_key=str(row.exercise_id), defaults={'amount': amount, 'description': f'Completed exercise: {row.exercise.title}', 'created_at': row.completed_at})
    for row in LessonProgress.objects.using(db).filter(completed_at__isnull=False).select_related('lesson'):
        XPTransaction.objects.using(db).get_or_create(user_id=row.user_id, source_type='lesson', source_key=str(row.lesson_id), defaults={'amount': 5, 'description': f'Completed lesson: {row.lesson.title}', 'created_at': row.completed_at})
    # Rebuild historical streaks using each user's configured timezone.
    for user in users:
        profile = UserProfile.objects.using(db).get(user_id=user.pk)
        try:
            zone = ZoneInfo(profile.timezone)
        except ZoneInfoNotFoundError:
            zone = ZoneInfo(settings.TIME_ZONE)
        dates = sorted({timezone.localtime(row.created_at, zone).date() for row in XPTransaction.objects.using(db).filter(user_id=user.pk)})
        current = longest = 0
        last = None
        for day in dates:
            current = current + 1 if last and day == last + timedelta(days=1) else 1
            longest = max(longest, current)
            last = day
        UserStreak.objects.using(db).filter(user_id=user.pk).update(current_streak=current, longest_streak=longest, last_activity_date=last)
        completed = ExerciseProgress.objects.using(db).filter(user_id=user.pk, completed_at__isnull=False)
        completed_count = completed.count()
        formula_count = completed.filter(exercise__category__track='formula').count()
        data_count = completed.filter(exercise__category__track='data').count()
        eligible = set()
        if completed_count >= 1:
            eligible.add('first-steps')
        if formula_count >= 10:
            eligible.add('formula-beginner')
        if Submission.objects.using(db).filter(user_id=user.pk, is_correct=True, score=100).exists():
            eligible.add('perfect-score')
        if current >= 3:
            eligible.add('consistent-learner')
        if current >= 7:
            eligible.add('weekly-warrior')
        if data_count >= 10:
            eligible.add('data-explorer')
        if completed_count >= 50:
            eligible.add('excel-enthusiast')
        for course in Course.objects.using(db).filter(is_published=True):
            lesson_total = Lesson.objects.using(db).filter(course_id=course.pk).count()
            done = LessonProgress.objects.using(db).filter(user_id=user.pk, lesson__course_id=course.pk, completed_at__isnull=False).count()
            if lesson_total and done >= lesson_total:
                eligible.add('course-graduate')
                break
        achievements = list(Achievement.objects.using(db).filter(code__in=eligible).values_list('pk', flat=True))
        UserAchievement.objects.using(db).bulk_create(
            [UserAchievement(user_id=user.pk, achievement_id=achievement_id) for achievement_id in achievements],
            ignore_conflicts=True,
        )


class Migration(migrations.Migration):
    dependencies = [('core', '0005_achievement_exercisecategory_track_dailychallenge_and_more')]
    operations = [migrations.RunPython(seed_and_backfill, migrations.RunPython.noop)]
