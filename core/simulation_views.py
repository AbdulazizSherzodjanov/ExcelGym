import json

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Max, Min, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .access import can_access_exercise, can_access_lesson
from .gamification import award_xp, total_xp_for
from .models import (
    CareerPath, Simulation,
    Lesson, LessonProgress, SimulationCompletion, SimulationSubmission, SimulationTask,
)
from .simulation_services import (
    calculate_simulation_xp, can_access_simulation, career_skill_levels,
    recommend_next, saved_answers, validate_task_answer,
)

MAX_SIMULATION_PAYLOAD = 16_384


def simulation_catalogue(request):
    simulations = Simulation.objects.filter(
        is_published=True, career_path__is_published=True,
    ).select_related('career_path').annotate(task_count=Count('tasks'))
    completed_ids = set()
    if request.user.is_authenticated:
        completed_ids = set(SimulationCompletion.objects.filter(
            user=request.user, simulation__in=simulations,
        ).values_list('simulation_id', flat=True))
    cards = [{
        'simulation': simulation,
        'task_count': simulation.task_count,
        'is_locked': False,
        'is_completed': simulation.pk in completed_ids,
    } for simulation in simulations]
    return render(request, 'simulations/catalogue.html', {'simulation_cards': cards})


def career_paths(request):
    paths = CareerPath.objects.filter(is_published=True).annotate(
        published_simulation_count=Count('simulations', filter=Q(simulations__is_published=True), distinct=True),
    )
    rows = []
    for path in paths:
        completions = SimulationCompletion.objects.filter(user=request.user, simulation__career_path=path) if request.user.is_authenticated else SimulationCompletion.objects.none()
        done = completions.count()
        total = path.published_simulation_count
        rows.append({
            'path': path, 'simulation_count': total, 'completed_count': done,
            'percent': round(100 * done / total) if total else 0,
        'is_locked': False,
        })
    return render(request, 'simulations/career_paths.html', {'career_paths': rows})


def career_path_detail(request, path_slug):
    path = get_object_or_404(CareerPath, slug=path_slug, is_published=True)
    simulations = path.simulations.filter(is_published=True).annotate(task_count=Count('tasks')).select_related('career_path')
    completions = {}
    if request.user.is_authenticated:
        completions = {row.simulation_id: row for row in SimulationCompletion.objects.filter(user=request.user, simulation__in=simulations)}
    cards = [{
        'simulation': item, 'completion': completions.get(item.pk),
        'task_count': item.task_count,
        'is_locked': False,
    } for item in simulations]
    lessons = path.lessons.filter(course__is_published=True).select_related('course').order_by('order', 'id')
    completed_lesson_ids = set()
    if request.user.is_authenticated:
        completed_lesson_ids = set(LessonProgress.objects.filter(
            user=request.user, lesson__in=lessons, completed_at__isnull=False,
        ).values_list('lesson_id', flat=True))
    lesson_rows = [{
        'lesson': lesson,
        'is_completed': lesson.pk in completed_lesson_ids,
        'is_locked': False,
    } for lesson in lessons]
    done = sum(bool(row['completion']) for row in cards)
    total = len(cards)
    skills = career_skill_levels(request.user, path) if request.user.is_authenticated else [
        {'name': skill, 'level': 'Beginner', 'tasks_completed': 0} for skill in path.required_skills
    ]
    return render(request, 'simulations/career_path_detail.html', {
        'career_path': path, 'simulation_cards': cards, 'completed_count': done,
        'career_lesson_rows': lesson_rows,
        'simulation_count': total, 'progress_percent': round(100 * done / total) if total else 0,
        'skill_levels': skills, 'is_locked': False,
    })


def simulation_workspace(request, simulation_slug, task_order=None):
    simulation = get_object_or_404(
        Simulation.objects.select_related('career_path', 'engine_exercise', 'engine_exercise__category'),
        slug=simulation_slug, career_path__is_published=True, is_published=True,
    )
    completion = SimulationCompletion.objects.filter(user=request.user, simulation=simulation).first() if request.user.is_authenticated else None
    if completion:
        return simulation_results(request, simulation_slug)
    tasks = list(simulation.tasks.all())
    done_ids = set()
    if request.user.is_authenticated:
        done_ids = set(SimulationSubmission.objects.filter(user=request.user, simulation=simulation, is_correct=True).values_list('task_id', flat=True).distinct())
    next_task = next((task for task in tasks if task.pk not in done_ids), None)
    if not task_order:
        if next_task is None:
            return render(request, 'simulations/workspace.html', {'simulation': simulation, 'is_locked': False, 'no_tasks': True})
        return redirect('simulation_task', simulation_slug=simulation.slug, task_order=next_task.order)
    task = next((row for row in tasks if row.order == task_order), None)
    if task is None:
        return redirect('simulation_workspace', simulation_slug=simulation.slug)
    if task.pk in done_ids and next_task:
        return redirect('simulation_task', simulation_slug=simulation.slug, task_order=next_task.order)
    if task.pk not in done_ids and (next_task is None or task.pk != next_task.pk):
        if next_task:
            return redirect('simulation_task', simulation_slug=simulation.slug, task_order=next_task.order)
        return redirect('simulation_workspace', simulation_slug=simulation.slug)
    dataset = getattr(simulation.engine_exercise, 'dataset', None)
    if dataset is None:
        return render(request, 'simulations/workspace.html', {'simulation': simulation, 'dataset_missing': True})
    initial = {sheet: dict(values) for sheet, values in dataset.initial_cell_values.items()}
    if request.user.is_authenticated:
        initial = saved_answers(request.user, simulation, initial)
    targets = [
        {'sheet': target.get('sheet', ''), 'cell': target.get('cell', '').upper()}
        for target in (task.expected_result or {}).get('cells', [])
    ]
    workspace = {
        'worksheets': dataset.worksheet_configuration,
        'column_definitions': dataset.column_definitions,
        'initial_cell_values': initial,
        'editable_cells': targets,
    }
    task_rows = [{
        'task': item, 'is_complete': item.pk in done_ids,
        'is_current': item.pk == task.pk,
    } for item in tasks]
    return render(request, 'simulations/workspace.html', {
        'simulation': simulation, 'task': task, 'task_rows': task_rows,
        'task_count': len(tasks), 'completed_count': len(done_ids),
        'workspace': workspace, 'target_cells': targets,
        'dataset': dataset, 'hints': task.hints,
        'is_locked': False, 'is_authenticated': request.user.is_authenticated,
        'submit_url': f'/simulations/{simulation.slug}/tasks/{task.order}/submit/',
        'next_task_order': task.order + 1 if task.order < (tasks[-1].order if tasks else 0) else None,
        'points_available': task.points,
    })


@require_POST
def submit_simulation_task(request, simulation_slug, task_order):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'login_required', 'message': 'Log in to save your simulation progress.'}, status=401)
    try:
        if int(request.META.get('CONTENT_LENGTH') or 0) > MAX_SIMULATION_PAYLOAD or len(request.body) > MAX_SIMULATION_PAYLOAD:
            return JsonResponse({'status': 'invalid', 'message': 'The answer payload is too large.'}, status=413)
    except ValueError:
        return JsonResponse({'status': 'invalid', 'message': 'Invalid request size.'}, status=400)
    simulation = get_object_or_404(Simulation.objects.select_related('career_path', 'engine_exercise'), slug=simulation_slug, career_path__is_published=True, is_published=True)
    task = get_object_or_404(SimulationTask, simulation=simulation, order=task_order)
    if SimulationCompletion.objects.filter(user=request.user, simulation=simulation).exists():
        return JsonResponse({'status': 'completed', 'message': 'This simulation is already complete.', 'results_url': f'/simulations/{simulation.slug}/results/'}, status=409)
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({'status': 'invalid', 'message': 'Could not read the submitted answers.'}, status=400)
    submitted = payload.get('answers') if isinstance(payload, dict) else None
    if not isinstance(submitted, dict):
        return JsonResponse({'status': 'invalid', 'message': 'Submit answers for the highlighted cells.'}, status=400)
    dataset = getattr(simulation.engine_exercise, 'dataset', None)
    if dataset is None:
        return JsonResponse({'status': 'invalid', 'message': 'This simulation dataset is not configured.'}, status=409)

    with transaction.atomic():
        User.objects.select_for_update().get(pk=request.user.pk)
        complete_ids = set(SimulationSubmission.objects.filter(
            user=request.user, simulation=simulation, is_correct=True,
        ).values_list('task_id', flat=True).distinct())
        tasks = list(simulation.tasks.all())
        current = next((row for row in tasks if row.pk not in complete_ids), None)
        if current is None or current.pk != task.pk:
            return JsonResponse({'status': 'out_of_order', 'message': 'Complete the current task before moving on.'}, status=409)
        attempt = (SimulationSubmission.objects.filter(user=request.user, task=task).aggregate(value=Max('attempt_number'))['value'] or 0) + 1
        attempts = SimulationSubmission.objects.filter(user=request.user, task=task).aggregate(total=Count('id'))['total']
        if attempts == 0:
            dataset.initial_cell_values = {sheet: dict(values) for sheet, values in dataset.initial_cell_values.items()}
            saved_answers(request.user, simulation, dataset.initial_cell_values)
        result = validate_task_answer(task, dataset, submitted)
        now = timezone.now()
        row = SimulationSubmission.objects.create(
            user=request.user, simulation=simulation, task=task,
            submitted_answer=submitted, score=result['score'], is_correct=result['is_correct'],
            attempt_number=attempt, submitted_at=now,
        )
        response = {
            'status': 'correct' if result['is_correct'] else ('invalid' if result['error'] else 'incorrect'),
            'message': 'Task verified. Your work has been saved.' if result['is_correct'] else (result['error'] or 'Review the workbook and try again.'),
            'score': result['score'], 'attempt_number': attempt,
            'points_awarded': task.points if result['is_correct'] else 0,
            'completed': result['is_correct'],
        }
        if result['is_correct']:
            response['explanation'] = task.explanation
            completed_ids = complete_ids | {task.pk}
            if len(completed_ids) == len(tasks):
                first_attempts = {}
                for submission_row in SimulationSubmission.objects.filter(user=request.user, simulation=simulation).order_by('attempt_number', 'submitted_at'):
                    first_attempts.setdefault(submission_row.task_id, submission_row)
                first_try_correct = sum(1 for item in first_attempts.values() if item.is_correct)
                accuracy = round(100 * first_try_correct / len(tasks)) if tasks else 0
                points = sum(item.points for item in tasks)
                base = SimulationSubmission.objects.filter(user=request.user, simulation=simulation).aggregate(start=Min('submitted_at'))['start'] or now
                xp = calculate_simulation_xp(simulation.difficulty, len(tasks), len(tasks), accuracy)
                completion, created = SimulationCompletion.objects.get_or_create(
                    user=request.user, simulation=simulation,
                    defaults={
                        'tasks_completed': len(tasks), 'total_tasks': len(tasks), 'accuracy': accuracy,
                        'points_earned': points, 'xp_earned': xp, 'started_at': base,
                        'completed_at': now, 'duration_seconds': max(0, int((now-base).total_seconds())),
                    },
                )
                if created:
                    award = award_xp(request.user, 'simulation', simulation.pk, xp, f'Completed simulation: {simulation.title}', now)
                    response['xp_awarded'] = award.transaction.amount if award.created else 0
                    response['unlocked_achievements'] = [item.achievement.name for item in award.unlocked]
                response['simulation_completed_url'] = f'/simulations/{simulation.slug}/results/'
            else:
                following = next(item for item in tasks if item.pk not in completed_ids)
                response['next_url'] = f'/simulations/{simulation.slug}/tasks/{following.order}/'
        elif task.hints:
            response['hint'] = task.hints[0]
    return JsonResponse(response)


@login_required
def simulation_results(request, simulation_slug):
    simulation = get_object_or_404(Simulation.objects.select_related('career_path'), slug=simulation_slug, career_path__is_published=True, is_published=True)
    completion = get_object_or_404(SimulationCompletion, user=request.user, simulation=simulation)
    submissions = SimulationSubmission.objects.filter(user=request.user, simulation=simulation)
    task_results = []
    for task in simulation.tasks.all():
        last = submissions.filter(task=task, is_correct=True).order_by('-submitted_at').first()
        task_results.append({'task': task, 'submission': last})
    recommendation = recommend_next(request.user, simulation)
    if recommendation.get('lesson') and not can_access_lesson(request.user, recommendation['lesson']):
        recommendation['lesson'] = None
    if recommendation.get('exercise') and not can_access_exercise(request.user, recommendation['exercise']):
        recommendation['exercise'] = None
    total_xp = total_xp_for(request.user)
    return render(request, 'simulations/results.html', {
        'simulation': simulation, 'completion': completion, 'task_results': task_results,
        'recommendation': recommendation, 'total_xp': total_xp,
    })
