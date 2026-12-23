import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .exercise_validation import validate_answers
from .exercise_views import _next_accessible_exercise
from .formula_engine import FormulaError, FormulaEvaluator
from .models import (
    AccessLevel, Difficulty, Exercise, ExerciseCategory, ExerciseDataset,
    ExerciseProgress, Submission, Subscription, UserAchievement, XPTransaction,
)


class FormulaEngineTests(TestCase):
    def setUp(self):
        self.cells = {
            'Sales': {
                'A1': 'Category', 'B1': 'Value', 'A2': 'Office', 'B2': 100,
                'A3': 'Travel', 'B3': 50, 'A4': 'Office', 'B4': 200,
                'B5': 150, 'C2': 'Complete', 'C3': 'Open', 'C4': 'Complete',
            },
        }
        self.engine = FormulaEvaluator(self.cells)

    def test_arithmetic_references_and_precedence(self):
        self.assertEqual(self.engine.calculate('=B2+B3*2', 'Sales'), 200)
        self.assertEqual(self.engine.calculate('=B2*$B$3', 'Sales'), 5000)
        self.assertEqual(self.engine.calculate('=-(B2-B3)', 'Sales'), -50)

    def test_aggregate_functions_and_blanks(self):
        self.assertEqual(self.engine.calculate('=SUM(B2:B5)', 'Sales'), 500)
        self.assertEqual(self.engine.calculate('=AVERAGE(B2:B5)', 'Sales'), 125)
        self.assertEqual(self.engine.calculate('=MIN(B2:B5)', 'Sales'), 50)
        self.assertEqual(self.engine.calculate('=MAX(B2:B5)', 'Sales'), 200)
        self.assertEqual(self.engine.calculate('=COUNT(B2:B5)', 'Sales'), 4)
        self.assertEqual(self.engine.calculate('=SUM(B2:B20)', 'Sales'), 500)

    def test_criteria_if_and_lookup_functions(self):
        self.assertEqual(self.engine.calculate('=COUNTIF(C2:C4,"Complete")', 'Sales'), 2)
        self.assertEqual(self.engine.calculate('=SUMIF(A2:A4,"Office",B2:B4)', 'Sales'), 300)
        self.assertEqual(self.engine.calculate('=IF(B2>=100,"High","Standard")', 'Sales'), 'High')
        self.assertEqual(self.engine.calculate('=VLOOKUP("Travel",A2:B4,2,FALSE)', 'Sales'), 50)
        self.assertEqual(self.engine.calculate('=XLOOKUP("Office",A2:A4,B2:B4,"n/a")', 'Sales'), 100)

    def test_bad_functions_ranges_cycles_and_division_are_rejected(self):
        for formula in ('=IMPORTXML(A1)', '=1/0', '=SUM(A1:A10000)', '=A2+__import__("os")'):
            with self.subTest(formula=formula), self.assertRaises(FormulaError):
                self.engine.calculate(formula, 'Sales')
        cycle_engine = FormulaEvaluator({'Sales': {'A1': '=B1', 'B1': '=A1'}})
        with self.assertRaises(FormulaError):
            cycle_engine.calculate('=A1', 'Sales')


class ExerciseFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username='practice-user', password='StrongPass!2026')
        call_command('seed_exercises', verbosity=0)

    def test_seed_command_creates_ten_published_exercises_and_datasets(self):
        call_command('seed_exercises', verbosity=0)
        self.assertEqual(Exercise.objects.filter(is_published=True).count(), 10)
        self.assertEqual(ExerciseDataset.objects.count(), 10)

    def test_catalogue_filters_and_workspace_loads_dataset_and_editor(self):
        response = self.client.get(reverse('exercise_catalogue'), {'difficulty': 'beginner', 'q': 'sales'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Add the weekly sales')
        self.assertNotContains(response, 'Look up a product price')
        exercise = Exercise.objects.get(slug='add-the-weekly-sales')
        response = self.client.get(reverse('exercise_workspace', args=(exercise.slug,)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'sheet-grid')
        self.assertContains(response, 'B2:B6')
        self.assertContains(response, 'formula.js')

    def test_all_ten_seeded_exercises_accept_a_correct_formula(self):
        formulas = {
            'add-the-weekly-sales': '=SUM(B2:B6)',
            'find-the-average-order-value': '=AVERAGE(B2:B6)',
            'spot-the-highest-transaction': '=MAX(B2:B6)',
            'find-the-lowest-transaction': '=MIN(B2:B6)',
            'count-completed-orders': '=COUNTIF(C2:C6,"Complete")',
            'calculate-line-revenue': '=B2*C2',
            'calculate-gross-profit-margin': '=B2/C2',
            'classify-large-transactions': '=IF(B2>=1000,"High","Standard")',
            'total-sales-for-office': '=SUMIF(A2:A6,"Office",B2:B6)',
            'look-up-a-product-price': '=VLOOKUP(A7,A2:C5,3,FALSE)',
        }
        self.client.force_login(self.user)
        Subscription.objects.create(user=self.user, status=Subscription.Status.ACTIVE)
        for slug, formula in formulas.items():
            with self.subTest(exercise=slug):
                exercise = Exercise.objects.get(slug=slug)
                target = exercise.expected_answers['cells'][0]
                response = self.client.post(
                    reverse('submit_exercise', args=(slug,)),
                    data=json.dumps({'answers': {target['sheet']: {target['cell']: formula}}}),
                    content_type='application/json',
                )
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response.json()['status'], 'correct', response.json())
        self.assertEqual(Submission.objects.filter(user=self.user, is_correct=True).count(), 10)
        self.assertEqual(ExerciseProgress.objects.filter(user=self.user, completed_at__isnull=False).count(), 10)

    def test_multiple_valid_formulas_tolerance_and_points_awarded_once(self):
        exercise = Exercise.objects.get(slug='add-the-weekly-sales')
        self.client.force_login(self.user)
        target = exercise.expected_answers['cells'][0]
        url = reverse('submit_exercise', args=(exercise.slug,))
        for attempt, formula in enumerate(('=SUM(B2:B6)', '=B2+B3+B4+B5+B6'), start=1):
            response = self.client.post(url, data=json.dumps({'answers': {target['sheet']: {target['cell']: formula}}}), content_type='application/json')
            self.assertEqual(response.json()['status'], 'correct')
            self.assertEqual(response.json()['points_awarded'], exercise.points if attempt == 1 else 0)
            self.assertEqual(response.json()['attempt_number'], attempt)

        near = Exercise.objects.get(slug='calculate-gross-profit-margin')
        Subscription.objects.get_or_create(user=self.user, defaults={'status': Subscription.Status.ACTIVE})
        near.expected_answers = {'cells': [{'sheet': 'Margin', 'cell': 'D2', 'expected_value': 0.35, 'tolerance': 1e-9, 'require_formula': True}]}
        near.save(update_fields=('expected_answers',))
        response = self.client.post(reverse('submit_exercise', args=(near.slug,)), data=json.dumps({'answers': {'Margin': {'D2': '=B2/C2'}}}), content_type='application/json')
        self.assertEqual(response.json()['status'], 'correct')

    def test_submission_feedback_exposes_real_awards_streak_and_next_exercise(self):
        exercise = Exercise.objects.get(slug='add-the-weekly-sales')
        self.client.force_login(self.user)
        target = exercise.expected_answers['cells'][0]
        response = self.client.post(
            reverse('submit_exercise', args=(exercise.slug,)),
            data=json.dumps({'answers': {target['sheet']: {target['cell']: '=SUM(B2:B6)'}}}),
            content_type='application/json',
        )
        payload = response.json()
        self.assertEqual(payload['status'], 'correct')
        self.assertEqual(payload['xp_awarded'], XPTransaction.objects.get(user=self.user).amount)
        self.assertEqual(payload['current_streak'], 1)
        self.assertIn('next_exercise_url', payload)
        self.assertEqual(
            payload['unlocked_achievement_details'],
            [
                {'name': item.achievement.name, 'description': item.achievement.description, 'badge': item.achievement.badge}
                for item in UserAchievement.objects.filter(user=self.user).select_related('achievement')
            ],
        )

    def test_no_next_exercise_links_back_to_practice_catalogue(self):
        Subscription.objects.create(user=self.user, status=Subscription.Status.ACTIVE)
        final_exercise = Exercise.objects.filter(is_published=True).select_related('category').order_by(
            'difficulty', 'category__sort_order', 'title', 'pk',
        ).last()
        self.assertIsNone(_next_accessible_exercise(self.user, final_exercise))

    def test_incorrect_invalid_and_out_of_area_answers_are_saved_without_solution_leak(self):
        exercise = Exercise.objects.get(slug='add-the-weekly-sales')
        self.client.force_login(self.user)
        url = reverse('submit_exercise', args=(exercise.slug,))
        target = exercise.expected_answers['cells'][0]
        wrong = self.client.post(url, data=json.dumps({'answers': {target['sheet']: {target['cell']: '=SUM(B2:B5)'}}}), content_type='application/json')
        self.assertEqual(wrong.json()['status'], 'incorrect')
        self.assertIn('hint', wrong.json())
        self.assertNotIn('explanation', wrong.json())
        invalid = self.client.post(url, data=json.dumps({'answers': {target['sheet']: {target['cell']: '=IMPORTXML(A1)'}}}), content_type='application/json')
        self.assertEqual(invalid.json()['status'], 'invalid')
        extra = self.client.post(url, data=json.dumps({'answers': {target['sheet']: {target['cell']: '=SUM(B2:B6)', 'A1': 'tampered'}}}), content_type='application/json')
        self.assertEqual(extra.json()['status'], 'invalid')
        self.assertEqual(Submission.objects.filter(user=self.user, exercise=exercise).count(), 3)

    def test_user_auth_protection_unpublished_and_unlimited_attempts(self):
        free = Exercise.objects.get(slug='add-the-weekly-sales')
        Exercise.objects.filter(slug='calculate-line-revenue').update(access_level='pro')
        legacy_pro = Exercise.objects.get(slug='calculate-line-revenue')
        legacy_response = self.client.get(reverse('exercise_workspace', args=(legacy_pro.slug,)))
        self.assertEqual(legacy_response.status_code, 200)
        self.assertContains(legacy_response, 'Line Revenue')
        self.assertNotContains(legacy_response, 'included with Pro')
        url = reverse('submit_exercise', args=(free.slug,))
        anonymous = self.client.post(url, data='{}', content_type='application/json')
        self.assertEqual(anonymous.status_code, 401)
        self.client.force_login(self.user)
        target = free.expected_answers['cells'][0]
        for _ in range(7):
            response = self.client.post(url, data=json.dumps({'answers': {target['sheet']: {target['cell']: '=0'}}}), content_type='application/json')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['attempt_number'], _ + 1)
        progress = ExerciseProgress.objects.get(user=self.user, exercise=free)
        self.assertEqual(progress.attempts_count, 7)

        pro = Exercise.objects.get(slug='calculate-line-revenue')
        response = self.client.get(reverse('exercise_workspace', args=(pro.slug,)))
        self.assertContains(response, 'Line Revenue')
        self.assertNotContains(response, 'included with Pro')
        pro.is_published = False
        pro.save(update_fields=('is_published',))
        self.assertEqual(self.client.get(reverse('exercise_workspace', args=(pro.slug,))).status_code, 404)

    def test_active_pro_access_and_progress_history(self):
        pro = Exercise.objects.get(slug='calculate-line-revenue')
        self.client.force_login(self.user)
        Subscription.objects.create(user=self.user, status=Subscription.Status.ACTIVE)
        response = self.client.get(reverse('exercise_workspace', args=(pro.slug,)))
        self.assertContains(response, 'Line Revenue')
        target = pro.expected_answers['cells'][0]
        response = self.client.post(
            reverse('submit_exercise', args=(pro.slug,)),
            data=json.dumps({'answers': {target['sheet']: {target['cell']: '=B2*C2'}}}),
            content_type='application/json',
        )
        self.assertEqual(response.json()['status'], 'correct')
        progress = self.client.get(reverse('exercise_progress'))
        self.assertEqual(progress.status_code, 200)
        self.assertContains(progress, 'Calculate line revenue')
        self.assertContains(progress, '15')
        Subscription.objects.filter(user=self.user).update(current_period_end=timezone.now() - timedelta(days=1))
        self.assertContains(self.client.get(reverse('exercise_workspace', args=(pro.slug,))), 'Line Revenue')


class ExerciseValidationUnitTests(TestCase):
    def test_backend_tolerance_and_formula_result_comparison(self):
        category = ExerciseCategory.objects.create(name='Tolerant math', slug='tolerant-math', difficulty=Difficulty.BEGINNER)
        exercise = Exercise.objects.create(
            title='Rounding', slug='rounding', description='Test floating point.', instructions='Calculate the total.',
            category=category, expected_answers={'cells': [{'sheet': 'S', 'cell': 'A3', 'expected_value': 0.3, 'tolerance': 1e-9, 'require_formula': True}]},
            explanation='Decimal fractions can be represented with small floating-point differences.',
        )
        dataset = ExerciseDataset.objects.create(
            exercise=exercise, worksheet_configuration=[{'name': 'S', 'row_count': 4, 'column_count': 2}],
            initial_cell_values={'S': {'A1': 0.1, 'A2': 0.2}},
        )
        answer = validate_answers(exercise, dataset, {'S': {'A3': '=A1+A2'}})
        self.assertTrue(answer['is_correct'])
        self.assertEqual(answer['score'], 100)
