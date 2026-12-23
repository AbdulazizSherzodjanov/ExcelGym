from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .access import can_access_lesson
from .forms import SignUpForm
from .gamification import LESSON_XP, award_xp, ensure_daily_challenge, level_for_xp, local_activity_date, total_xp_for
from .models import Category, Course, DailyChallengeCompletion, Difficulty, ExerciseProgress, Lesson, LessonProgress, Submission, UserProfile, UserStreak


def home(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'core/home.html')


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = SignUpForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect('dashboard')
    return render(request, 'registration/register.html', {'form': form})


def course_catalogue(request):
    courses = Course.objects.filter(is_published=True).select_related('category').annotate(total_lessons=Count('lessons'))
    difficulty = request.GET.get('difficulty', '')
    category = request.GET.get('category', '')
    search = request.GET.get('q', '').strip()
    valid_difficulties = {value for value, _ in Difficulty.choices}
    if difficulty in valid_difficulties:
        courses = courses.filter(difficulty=difficulty)
    else:
        difficulty = ''
    if category:
        courses = courses.filter(category__slug=category)
    if search:
        courses = courses.filter(Q(title__icontains=search) | Q(description__icontains=search) | Q(category__name__icontains=search))
    return render(request, 'learning/catalogue.html', {
        'courses': courses,
        'categories': Category.objects.filter(courses__is_published=True).distinct(),
        'difficulties': Difficulty.choices,
        'selected_difficulty': difficulty,
        'selected_category': category,
        'search_query': search,
    })


def course_detail(request, course_slug):
    course = get_object_or_404(Course.objects.select_related('category'), slug=course_slug, is_published=True)
    lessons = course.lessons.all()
    completed_ids = set()
    completion_percent = 0
    if request.user.is_authenticated:
        completed_ids = set(LessonProgress.objects.filter(
            user=request.user, lesson__course=course, completed_at__isnull=False,
        ).values_list('lesson_id', flat=True))
        total = lessons.count()
        completion_percent = round(len(completed_ids) * 100 / total) if total else 0
    lesson_rows = [{
        'lesson': lesson,
        'is_completed': lesson.id in completed_ids,
        'is_locked': not can_access_lesson(request.user, lesson),
    } for lesson in lessons]
    return render(request, 'learning/course_detail.html', {
        'course': course,
        'lesson_rows': lesson_rows,
        'completion_percent': completion_percent,
    })


def lesson_detail(request, course_slug, lesson_slug):
    course = get_object_or_404(Course, slug=course_slug, is_published=True)
    lesson = get_object_or_404(Lesson, course=course, slug=lesson_slug)
    siblings = list(course.lessons.all())
    position = next(index for index, item in enumerate(siblings) if item.pk == lesson.pk)
    previous_lesson = siblings[position - 1] if position > 0 else None
    next_lesson = siblings[position + 1] if position + 1 < len(siblings) else None
    accessible = can_access_lesson(request.user, lesson)
    progress = None
    if request.user.is_authenticated and accessible:
        progress, _ = LessonProgress.objects.get_or_create(user=request.user, lesson=lesson)
        if progress.last_accessed_at < timezone.now():
            progress.last_accessed_at = timezone.now()
            progress.save(update_fields=('last_accessed_at',))
    return render(request, 'learning/lesson_detail.html', {
        'course': course,
        'lesson': lesson,
        'previous_lesson': previous_lesson,
        'next_lesson': next_lesson,
        'progress': progress,
        'is_completed': bool(progress and progress.is_completed),
        'is_locked': not accessible,
    })


@login_required
def complete_lesson(request, course_slug, lesson_slug):
    if request.method != 'POST':
        return redirect('lesson_detail', course_slug=course_slug, lesson_slug=lesson_slug)
    course = get_object_or_404(Course, slug=course_slug, is_published=True)
    lesson = get_object_or_404(Lesson, course=course, slug=lesson_slug)
    if not can_access_lesson(request.user, lesson):
        return redirect('lesson_detail', course_slug=course_slug, lesson_slug=lesson_slug)
    with transaction.atomic():
        progress, _ = LessonProgress.objects.get_or_create(user=request.user, lesson=lesson)
        progress = LessonProgress.objects.select_for_update().get(pk=progress.pk)
        if progress.completed_at is None:
            now = timezone.now()
            progress.completed_at = now
            progress.save(update_fields=('completed_at',))
            award = award_xp(request.user, 'lesson', lesson.pk, LESSON_XP, f'Completed lesson: {lesson.title}', now)
            messages.success(request, f'Lesson completed · +{LESSON_XP} XP')
            for item in award.unlocked:
                messages.success(request, f'Achievement unlocked: {item.achievement.name}')
    return redirect('lesson_detail', course_slug=course_slug, lesson_slug=lesson_slug)


@login_required
def dashboard(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    courses = Course.objects.filter(is_published=True).select_related('category').annotate(total_lessons=Count('lessons'))
    course_progress = []
    for course in courses:
        completed = LessonProgress.objects.filter(user=request.user, lesson__course=course, completed_at__isnull=False).count()
        course_progress.append({
            'course': course,
            'completed': completed,
            'percent': round(completed * 100 / course.total_lessons) if course.total_lessons else 0,
        })
    recent_progress = LessonProgress.objects.filter(user=request.user, completed_at__isnull=True).select_related('lesson__course').first()
    continue_lesson = recent_progress.lesson if recent_progress and can_access_lesson(request.user, recent_progress.lesson) else None
    if continue_lesson is None:
        completed_lesson_ids = LessonProgress.objects.filter(user=request.user, completed_at__isnull=False).values_list('lesson_id', flat=True)
        continue_lesson = next((item for item in Lesson.objects.filter(course__is_published=True).select_related('course') if item.id not in completed_lesson_ids and can_access_lesson(request.user, item)), None)
    if continue_lesson is None and recent_progress:
        # Keep the existing Phase 2 continue link for a user's in-progress Pro lesson.
        continue_lesson = recent_progress.lesson
    completed_lesson_ids = set(LessonProgress.objects.filter(user=request.user, completed_at__isnull=False).values_list('lesson_id', flat=True))
    recommended_lessons = [lesson for lesson in Lesson.objects.filter(course__is_published=True).select_related('course')
                           if lesson.pk not in completed_lesson_ids and lesson.pk != getattr(continue_lesson, 'pk', None)
                           and can_access_lesson(request.user, lesson)][:3]
    exercise_stats = Submission.objects.filter(user=request.user).aggregate(
        attempts=Count('id'),
        correct=Count('id', filter=Q(is_correct=True)),
    )
    xp = total_xp_for(request.user)
    level = level_for_xp(xp)
    streak, _ = UserStreak.objects.get_or_create(user=request.user)
    today = local_activity_date(request.user, timezone.now())
    current_streak = streak.current_streak if streak.last_activity_date and streak.last_activity_date >= today - timedelta(days=1) else 0
    challenge = ensure_daily_challenge()
    challenge_completed = DailyChallengeCompletion.objects.filter(user=request.user, challenge=challenge).exists() if challenge else False
    total_lessons = Lesson.objects.filter(course__is_published=True).count()
    completed_lessons = LessonProgress.objects.filter(user=request.user, completed_at__isnull=False, lesson__course__is_published=True).count()
    last_completed = LessonProgress.objects.filter(user=request.user, completed_at__isnull=False).select_related('lesson', 'lesson__course').first()
    return render(request, 'core/dashboard.html', {
        'course_progress': course_progress,
        'continue_lesson': continue_lesson,
        'exercise_completed_count': ExerciseProgress.objects.filter(user=request.user, completed_at__isnull=False).count(),
        'exercise_total_points': ExerciseProgress.objects.filter(user=request.user).aggregate(points=Sum('points_earned'))['points'] or 0,
        'exercise_attempt_count': exercise_stats['attempts'] or 0,
        'exercise_accuracy': round(100 * (exercise_stats['correct'] or 0) / exercise_stats['attempts']) if exercise_stats['attempts'] else 0,
        'total_xp': xp, 'level': level, 'streak': streak, 'current_streak': current_streak,
        'daily_challenge': challenge, 'profile': profile,
        'lessons_completed_count': LessonProgress.objects.filter(user=request.user, completed_at__isnull=False).count(),
        'overall_progress_percent': round(completed_lessons * 100 / total_lessons) if total_lessons else 0,
        'last_completed_lesson': last_completed.lesson if last_completed else None,
        'recent_exercises': ExerciseProgress.objects.filter(user=request.user, completed_at__isnull=False).select_related('exercise', 'exercise__category')[:4],
        'recommended_lessons': recommended_lessons,
        'challenge_completed': challenge_completed,
    })
from datetime import timedelta

