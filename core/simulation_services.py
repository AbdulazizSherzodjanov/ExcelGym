from types import SimpleNamespace

from .exercise_validation import validate_answers
from .models import (
    AccessLevel, Difficulty, Exercise, Lesson, Simulation, SimulationCompletion,
    SimulationSubmission,
)


SIMULATION_XP_RANGES = {
    Difficulty.BEGINNER: (50, 100),
    Difficulty.INTERMEDIATE: (100, 200),
    Difficulty.ADVANCED: (200, 300),
    Difficulty.PROFESSIONAL: (300, 500),
}


def can_access_simulation(user, simulation):
    return True


def calculate_simulation_xp(difficulty, tasks_completed, total_tasks, accuracy):
    minimum, maximum = SIMULATION_XP_RANGES.get(difficulty, SIMULATION_XP_RANGES[Difficulty.BEGINNER])
    if total_tasks <= 0:
        return minimum
    completion_ratio = max(0, min(1, tasks_completed / total_tasks))
    accuracy_ratio = max(0, min(100, accuracy)) / 100
    return minimum + round((maximum - minimum) * completion_ratio * accuracy_ratio)


def saved_answers(user, simulation, initial_cell_values):
    submissions = SimulationSubmission.objects.filter(
        user=user, simulation=simulation, is_correct=True,
    ).order_by('task__order', 'submitted_at')
    for submission in submissions:
        for sheet, cells in (submission.submitted_answer or {}).items():
            if isinstance(cells, dict):
                initial_cell_values.setdefault(sheet, {}).update({key.upper(): value for key, value in cells.items()})
    return initial_cell_values


def validate_task_answer(task, dataset, submitted):
    expected = {'cells': list((task.expected_result or {}).get('cells', []))}
    formula_method = task.validation_method == task.ValidationMethod.FORMULA_RESULT
    for target in expected['cells']:
        target.setdefault('require_formula', formula_method)
    validator_exercise = SimpleNamespace(
        expected_answers=expected,
        validation_method=Exercise.ValidationMethod.FORMULA_RESULT if formula_method else Exercise.ValidationMethod.EXACT_VALUE,
        ValidationMethod=Exercise.ValidationMethod,
    )
    return validate_answers(validator_exercise, dataset, submitted)


def recommend_next(user, simulation):
    failed = SimulationSubmission.objects.filter(
        user=user, simulation=simulation, is_correct=False,
    ).order_by('-submitted_at').select_related('task').first()
    weak_skill = (failed.task.skills or [None])[0] if failed else None
    lesson = exercise = None
    if weak_skill:
        lesson = Lesson.objects.filter(
            course__is_published=True, title__icontains=weak_skill,
        ).select_related('course').first()
        exercise = Exercise.objects.filter(
            is_published=True,
        ).filter(title__icontains=weak_skill).select_related('category').first()
    if lesson or exercise:
        return {'skill': weak_skill, 'lesson': lesson, 'exercise': exercise, 'simulation': None}
    next_simulation = next((item for item in Simulation.objects.filter(
        is_published=True, career_path__is_published=True,
    ).exclude(pk=simulation.pk).select_related('career_path').order_by('career_path__sort_order', 'title') if can_access_simulation(user, item)), None)
    return {'skill': None, 'lesson': None, 'exercise': None, 'simulation': next_simulation}


def career_skill_levels(user, career_path):
    completed_ids = SimulationCompletion.objects.filter(
        user=user, simulation__career_path=career_path,
    ).values_list('simulation_id', flat=True)
    skill_counts = {}
    for task in career_path.simulations.filter(pk__in=completed_ids).values_list('tasks__skills', flat=True):
        for skill in task or []:
            skill_counts[skill] = skill_counts.get(skill, 0) + 1
    levels = []
    for skill in career_path.required_skills or []:
        count = skill_counts.get(skill, 0)
        level = 'Advanced' if count >= 4 else 'Intermediate' if count >= 2 else 'Beginner'
        levels.append({'name': skill, 'level': level, 'tasks_completed': count})
    return levels
