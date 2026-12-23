import json
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .access import can_access_exercise
from .exercise_validation import validate_answers
from .gamification import award_xp, exercise_xp, level_for_xp, local_activity_date, total_xp_for
from .models import DailyChallenge, DailyChallengeCompletion, Difficulty, Exercise, ExerciseCategory, ExerciseProgress, Submission, UserStreak
from .gamification import DAILY_CHALLENGE_XP

MAX_SUBMISSION_BYTES = 16_384


def _next_accessible_exercise(user, current_exercise):
    ordered = list(Exercise.objects.filter(is_published=True).select_related('category').order_by(
        'difficulty', 'category__sort_order', 'title', 'pk',
    ))
    current_index = next((index for index, item in enumerate(ordered) if item.pk == current_exercise.pk), None)
    if current_index is None:
        return None
    return next((item for item in ordered[current_index + 1:] if can_access_exercise(user, item)), None)


def exercise_catalogue(request):
    exercises = Exercise.objects.filter(is_published=True).select_related('category')
    difficulty = request.GET.get('difficulty', '')
    category = request.GET.get('category', '')
    search = request.GET.get('q', '').strip()
    if difficulty in {value for value, _ in Difficulty.choices}:
        exercises = exercises.filter(difficulty=difficulty)
    else:
        difficulty = ''
    if category:
        exercises = exercises.filter(category__slug=category)
    if search:
        exercises = exercises.filter(Q(title__icontains=search) | Q(description__icontains=search) | Q(category__name__icontains=search))
    progress_by_exercise = {}
    if request.user.is_authenticated:
        progress_by_exercise = {
            row.exercise_id: row
            for row in ExerciseProgress.objects.filter(user=request.user, exercise__in=exercises)
        }
    cards = [{
        'exercise': exercise,
        'progress': progress_by_exercise.get(exercise.pk),
        'is_locked': False,
    } for exercise in exercises]
    return render(request, 'exercises/catalogue.html', {
        'exercise_cards': cards,
        'categories': ExerciseCategory.objects.filter(exercises__is_published=True).distinct(),
        'difficulties': Difficulty.choices,
        'selected_difficulty': difficulty,
        'selected_category': category,
        'search_query': search,
    })


def exercise_workspace(request, exercise_slug):
    exercise = get_object_or_404(Exercise.objects.select_related('category'), slug=exercise_slug, is_published=True)
    dataset = getattr(exercise, 'dataset', None)
    if dataset is None:
        return render(request, 'exercises/workspace.html', {
            'exercise': exercise, 'is_locked': False, 'dataset_missing': True,
        })
    progress = None
    attempts_used = 0
    if request.user.is_authenticated:
        progress = ExerciseProgress.objects.filter(user=request.user, exercise=exercise).first()
        attempts_used = progress.attempts_count if progress else 0
    target_cells = [
        {'sheet': target.get('sheet', ''), 'cell': target.get('cell', '').upper()}
        for target in exercise.expected_answers.get('cells', [])
    ]
    workspace = {
        'worksheets': dataset.worksheet_configuration,
        'column_definitions': dataset.column_definitions,
        'initial_cell_values': dataset.initial_cell_values,
        'editable_cells': target_cells,
    }
    return render(request, 'exercises/workspace.html', {
        'exercise': exercise,
        'dataset': dataset,
        'workspace': workspace,
        'target_cells': target_cells,
        'progress': progress,
        'attempts_used': attempts_used,
        'attempts_remaining': None,
        'is_locked': False,
        'is_authenticated': request.user.is_authenticated,
        'daily_challenge_id': request.GET.get('challenge', ''),
    })


@require_POST
def submit_exercise(request, exercise_slug):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'login_required', 'message': 'Create an account or log in to save your attempt.'}, status=401)
    try:
        if int(request.META.get('CONTENT_LENGTH') or 0) > MAX_SUBMISSION_BYTES:
            return JsonResponse({'status': 'invalid', 'message': 'The answer payload is too large.'}, status=413)
    except ValueError:
        return JsonResponse({'status': 'invalid', 'message': 'Invalid request size.'}, status=400)
    if len(request.body) > MAX_SUBMISSION_BYTES:
        return JsonResponse({'status': 'invalid', 'message': 'The answer payload is too large.'}, status=413)
    exercise = get_object_or_404(Exercise.objects.select_related('category'), slug=exercise_slug, is_published=True)
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({'status': 'invalid', 'message': 'Could not read the submitted answers.'}, status=400)
    submitted = payload.get('answers') if isinstance(payload, dict) else None
    if not isinstance(submitted, dict):
        return JsonResponse({'status': 'invalid', 'message': 'Submit answers for the highlighted cells.'}, status=400)
    dataset = getattr(exercise, 'dataset', None)
    if dataset is None:
        return JsonResponse({'status': 'invalid', 'message': 'This exercise is missing its spreadsheet dataset.'}, status=409)

    with transaction.atomic():
        # Serialize a user's concurrent submissions before assigning an attempt number.
        User.objects.select_for_update().get(pk=request.user.pk)
        progress, _ = ExerciseProgress.objects.get_or_create(user=request.user, exercise=exercise)
        progress = ExerciseProgress.objects.select_for_update().get(pk=progress.pk)
        attempt_number = (Submission.objects.filter(user=request.user, exercise=exercise).aggregate(value=Max('attempt_number'))['value'] or 0) + 1
        result = validate_answers(exercise, dataset, submitted)
        points_awarded = 0
        xp_awarded = 0
        challenge_xp_awarded = 0
        unlocked_achievements = []
        now = timezone.now()
        if result['is_correct'] and progress.completed_at is None:
            progress.completed_at = now
            # Preserve Phase 3 exercise points while recording Phase 4 XP separately.
            points_awarded = exercise.points
            progress.points_earned = exercise.points
            award = award_xp(request.user, 'exercise', exercise.pk, exercise_xp(exercise), f'Completed exercise: {exercise.title}', now)
            xp_awarded = award.transaction.amount if award.created else 0
            unlocked_achievements = [item.achievement.name for item in award.unlocked]
        progress.attempts_count = attempt_number
        progress.best_score = max(progress.best_score, result['score'])
        progress.save(update_fields=('attempts_count', 'best_score', 'completed_at', 'points_earned'))
        Submission.objects.create(
            user=request.user,
            exercise=exercise,
            submitted_answer=submitted,
            score=result['score'],
            is_correct=result['is_correct'],
            attempt_number=attempt_number,
            points_awarded=points_awarded,
            completed_at=now,
        )
        challenge_id = request.GET.get('challenge')
        if result['is_correct'] and challenge_id:
            challenge = DailyChallenge.objects.select_for_update().filter(pk=challenge_id, exercise=exercise).first()
            if challenge:
                from .gamification import server_date
                if challenge.date == server_date():
                    challenge_completion, created = DailyChallengeCompletion.objects.get_or_create(
                        user=request.user, challenge=challenge,
                        defaults={'submission': Submission.objects.get(user=request.user, exercise=exercise, attempt_number=attempt_number), 'completed_at': now},
                    )
                    if created:
                        challenge_award = award_xp(request.user, 'daily_challenge', challenge.pk, DAILY_CHALLENGE_XP, 'Completed the daily challenge', now)
                        challenge_xp_awarded = challenge_award.transaction.amount if challenge_award.created else 0

    if result['is_correct']:
        status = 'correct'
        message = 'Correct. Your answer checks out.'
    elif result['error']:
        status = 'invalid'
        message = result['error']
    else:
        status = 'incorrect'
        message = 'Not quite. Review the data and try another formula.'
    response = {
        'status': status,
        'message': message,
        'score': result['score'],
        'correct_cells': result['correct_cells'],
        'total_cells': result['total_cells'],
        'points_awarded': points_awarded,
        'xp_awarded': xp_awarded,
        'challenge_xp_awarded': challenge_xp_awarded,
        'total_points': progress.points_earned,
        'total_xp': total_xp_for(request.user),
        'level': level_for_xp(total_xp_for(request.user))['name'],
        'unlocked_achievements': unlocked_achievements,
        'attempt_number': attempt_number,
        'attempts_remaining': None,
        'completed': progress.completed_at is not None,
    }
    if result['is_correct']:
        response['explanation'] = exercise.explanation
        streak = UserStreak.objects.filter(user=request.user).first()
        today = local_activity_date(request.user, now)
        response['current_streak'] = (
            streak.current_streak
            if streak and streak.last_activity_date and streak.last_activity_date >= today - timedelta(days=1)
            else 0
        )
        response['unlocked_achievement_details'] = [
            {
                'name': item.achievement.name,
                'description': item.achievement.description,
                'badge': item.achievement.badge,
            }
            for item in award.unlocked
        ] if xp_awarded else []
        next_exercise = _next_accessible_exercise(request.user, exercise)
        if next_exercise:
            response['next_exercise_url'] = reverse('exercise_workspace', args=(next_exercise.slug,))
            response['next_exercise_title'] = next_exercise.title
        else:
            response['next_exercise_url'] = reverse('exercise_catalogue')
            response['next_exercise_title'] = ''
    elif exercise.hints:
        response['hint'] = exercise.hints[0]
    return JsonResponse(response)


@login_required
def exercise_progress(request):
    progress_rows = ExerciseProgress.objects.filter(user=request.user).select_related('exercise', 'exercise__category')
    submissions = Submission.objects.filter(user=request.user).select_related('exercise', 'exercise__category')
    stats = submissions.aggregate(total=Count('id'), correct=Count('id', filter=Q(is_correct=True)), points=Sum('points_awarded'))
    total = stats['total'] or 0
    return render(request, 'exercises/progress.html', {
        'progress_rows': progress_rows,
        'submission_history': submissions[:12],
        'completed_count': progress_rows.filter(completed_at__isnull=False).count(),
        'total_points': stats['points'] or 0,
        'accuracy': round(100 * (stats['correct'] or 0) / total) if total else 0,
        'attempt_count': total,
        'correct_count': stats['correct'] or 0,
        'failed_count': total - (stats['correct'] or 0),
    })
