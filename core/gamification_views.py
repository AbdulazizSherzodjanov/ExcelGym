from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .forms import ProfileSettingsForm
from .gamification import (
    DAILY_CHALLENGE_XP, ensure_daily_challenge, level_for_xp, local_activity_date,
    total_xp_for, weekly_start,
)
from .models import (
    Achievement, DailyChallengeCompletion, ExerciseProgress,
    LessonProgress, Submission, UserAchievement, UserProfile, UserStreak, XPTransaction,
)


def leaderboard(request):
    mode = request.GET.get('period', 'weekly')
    if mode not in ('weekly', 'all-time'):
        mode = 'weekly'
    transactions = XPTransaction.objects.all()
    if mode == 'weekly':
        transactions = transactions.filter(created_at__gte=weekly_start())
    viewer_rank = viewer_xp = None
    if request.user.is_authenticated and not request.user.profile.leaderboard_opt_out:
        viewer_xp = transactions.filter(user=request.user).aggregate(total=Sum('amount'))['total'] or 0
        if viewer_xp:
            grouped = transactions.values('user_id', 'user__username').annotate(total_xp=Sum('amount'))
            ahead = grouped.filter(total_xp__gt=viewer_xp).count()
            tied_before = grouped.filter(total_xp=viewer_xp, user__username__lt=request.user.username).count()
            viewer_rank = ahead + tied_before + 1
    rows = list(transactions.values('user_id', 'user__username', 'user__profile__is_public').annotate(xp=Sum('amount')).filter(xp__gt=0).exclude(user__profile__leaderboard_opt_out=True).order_by('-xp', 'user__username')[:100])
    for index, row in enumerate(rows, 1):
        row['rank'] = index
        row['initials'] = (row['user__username'][:2] or 'EG').upper()
        row['level'] = level_for_xp(row['xp'])['name']
    return render(request, 'gamification/leaderboard.html', {'rows': rows, 'period': mode, 'viewer_rank': viewer_rank, 'viewer_xp': viewer_xp})


@login_required
def analytics(request):
    subs = Submission.objects.filter(user=request.user)
    correct = subs.filter(is_correct=True).count()
    total = subs.count()
    by_difficulty = list(subs.values('exercise__difficulty').annotate(total=Count('id'), correct=Count('id', filter=Q(is_correct=True))).order_by('exercise__difficulty'))
    by_category = list(subs.values('exercise__category__name').annotate(total=Count('id'), correct=Count('id', filter=Q(is_correct=True))).order_by('-total')[:10])
    today = local_activity_date(request.user, timezone.now())
    daily = []
    recent_since = timezone.now() - timedelta(days=40)
    completed_dates = {}
    for row in ExerciseProgress.objects.filter(user=request.user, completed_at__gte=recent_since).only('completed_at'):
        day = local_activity_date(request.user, row.completed_at)
        completed_dates[day] = completed_dates.get(day, 0) + 1
    xp_dates = {}
    for row in XPTransaction.objects.filter(user=request.user, created_at__gte=recent_since).only('created_at', 'amount'):
        day = local_activity_date(request.user, row.created_at)
        xp_dates[day] = xp_dates.get(day, 0) + row.amount
    for offset in range(29, -1, -1):
        day = today - timedelta(days=offset)
        daily.append({'date': day.isoformat(), 'exercises': completed_dates.get(day, 0), 'xp': xp_dates.get(day, 0)})
    return render(request, 'gamification/analytics.html', {
        'accuracy': round(correct * 100 / total) if total else 0, 'correct': correct, 'incorrect': total-correct,
        'lessons_completed': LessonProgress.objects.filter(user=request.user, completed_at__isnull=False).count(),
        'by_difficulty': by_difficulty, 'by_category': by_category, 'daily_data': daily,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def profile_settings(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    form = ProfileSettingsForm(request.POST or None, user=request.user, profile=profile)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('profile')
    return render(request, 'gamification/profile_settings.html', {'form': form, 'profile': profile})


@login_required
def profile(request):
    user = request.user
    user_profile, _ = UserProfile.objects.get_or_create(user=user)
    xp = total_xp_for(user)
    level = level_for_xp(xp)
    submissions = Submission.objects.filter(user=user)
    attempts = submissions.count()
    correct = submissions.filter(is_correct=True).count()
    streak, _ = UserStreak.objects.get_or_create(user=user)
    today = local_activity_date(user, timezone.now())
    current_streak = streak.current_streak if streak.last_activity_date and streak.last_activity_date >= today - timedelta(days=1) else 0
    achievements = Achievement.objects.all()
    unlocked_ids = set(UserAchievement.objects.filter(user=user).values_list('achievement_id', flat=True))
    achievement_rows = [{'achievement': achievement, 'unlocked': achievement.pk in unlocked_ids} for achievement in achievements]
    history = XPTransaction.objects.filter(user=user)[:12]
    return render(request, 'gamification/my_profile.html', {
        'profile_user': user, 'user_profile': user_profile, 'xp': xp, 'level': level,
        'exercises': ExerciseProgress.objects.filter(user=user, completed_at__isnull=False).count(),
        'lessons': LessonProgress.objects.filter(user=user, completed_at__isnull=False).count(),
        'accuracy': round(correct * 100 / attempts) if attempts else 0,
        'current_streak': current_streak, 'longest_streak': streak.longest_streak,
        'achievements': achievement_rows, 'xp_history': history,
    })


def pricing(request):
    return render(request, 'core/pricing.html')


@login_required
def subscription_management(request):
    return redirect('pricing')


def public_profile(request, username):
    profile = get_object_or_404(UserProfile.objects.select_related('user'), user__username=username, is_public=True)
    user = profile.user
    xp = total_xp_for(user)
    achievements = UserAchievement.objects.filter(user=user).select_related('achievement')
    return render(request, 'gamification/profile.html', {
        'profile_user': user, 'xp': xp, 'level': level_for_xp(xp), 'achievements': achievements,
        'exercises': ExerciseProgress.objects.filter(user=user, completed_at__isnull=False).count(),
        'lessons': LessonProgress.objects.filter(user=user, completed_at__isnull=False).count(),
    })


def daily_challenge(request):
    challenge = ensure_daily_challenge()
    completion = DailyChallengeCompletion.objects.filter(user=request.user, challenge=challenge).first() if challenge and request.user.is_authenticated else None
    return render(request, 'gamification/challenge.html', {'challenge': challenge, 'completion': completion, 'reward': DAILY_CHALLENGE_XP})

