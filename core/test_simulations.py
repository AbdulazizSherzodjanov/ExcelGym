import json
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import (
    CareerPath, Category, Course, Difficulty,
    Exercise, ExerciseCategory, Lesson, Simulation, SimulationCompletion,
    SimulationSubmission, SimulationTask, Subscription, XPTransaction,
)
from .simulation_services import calculate_simulation_xp, recommend_next


FORMULAS = {
    'sales-analyst-nova-retail': [
        '=SUM(K2:K101)', '=AVERAGE(K2:K101)', '=MAX(K2:K101)', '=MIN(K2:K101)',
        '=SUMIF(D2:D101,"Electronics",K2:K101)', '=XLOOKUP(MAX(P2:P5),P2:P5,O2:O5,"No result")',
        '=COUNTIF(J2:J101,"Completed")', '=SUM(M2:M101)', '=SUM(M2:M101)/SUM(K2:K101)',
        '=IF(S9>0,"Profitable","Loss-making")',
    ],
    'financial-analyst-monthly-report': [
        '=SUM(C2:C101)', '=SUM(D2:D101,E2:E101)', '=SUM(C2:C101)-SUM(D2:D101)',
        '=SUM(C2:C101)-SUM(D2:D101,E2:E101)', '=N5/N2',
        '=IF(N2>SUM(F2:F101),"Above budget","Below budget")', '=SUM(C2:C101)-SUM(F2:F101)',
        '=MAX(E2:E101)', '=(K13-K12)/K12', '=IF(N5/N2>=0.1,"Healthy margin","Review margin")',
    ],
    'accountant-month-end-reconciliation': [
        '=SUM(E2:E101)', '=COUNTIF(A2:A101,A2)', '=COUNTIF(E2:E101,"")',
        '=IF(E2=F2,"Match","Mismatch")', '=E4-F4', '=IF(E4<>F4,"Investigate","OK")',
        '=SUM(E2:E101)-SUM(F2:F101)', '=IF(N8=0,"Balanced","Review")',
    ],
    'operations-inventory-review': [
        '=SUM(C2:C101)', '=COUNTIF(I2:I101,"Reorder")', '=SUM(H2:H101)',
        '=XLOOKUP(MAX(L2:L5),L2:L5,K2:K5,"No match")', '=AVERAGE(C2:C101)',
        '=IF(C2<D2,"Reorder","OK")', '=MAX(D2-C2,0)',
    ],
}


class BusinessSimulationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_simulations', stdout=StringIO())
        cls.user = User.objects.create_user(username='sim-learner', password='StrongPass!2026')

    def test_career_path_catalogue_and_progress_detail(self):
        response = self.client.get(reverse('career_paths'))
        self.assertEqual(response.status_code, 200)
        for title in ('Data Analyst', 'Financial Analyst', 'Accountant', 'Operations Specialist'):
            self.assertContains(response, title)
        path = CareerPath.objects.get(slug='data-analyst')
        self.assertEqual(len(path.simulations.get().engine_exercise.dataset.spreadsheet_data), 100)
        response = self.client.get(reverse('career_path_detail', args=(path.slug,)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Sales Analyst at Nova Retail')
        self.assertEqual(len(response.context['skill_levels']), len(path.required_skills))
        CareerPath.objects.filter(pk=path.pk).update(access_level='pro')
        category = Category.objects.create(name='Career lesson', slug='career-lesson')
        course = Course.objects.create(title='Career curriculum', slug='career-curriculum', description='Career skills', category=category, is_published=True)
        career_lesson = Lesson.objects.create(course=course, career_path=path, title='Career reporting', slug='career-reporting', introduction='Build a report.', content='Use formulas to report business results.', access_level='pro')
        response = self.client.get(reverse('career_path_detail', args=(path.slug,)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, career_lesson.title)
        self.assertNotContains(response, 'Pro path')

    def test_simulation_catalogue_lists_published_assignments(self):
        response = self.client.get(reverse('simulation_catalogue'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['simulation_cards']), 4)
        self.assertContains(response, 'Sales Analyst at Nova Retail')
        self.assertContains(response, 'Monthly Finance Review')

    def test_all_simulations_are_open_and_unpublished_simulations_stay_hidden(self):
        sales = Simulation.objects.get(slug='sales-analyst-nova-retail')
        financial = Simulation.objects.get(slug='financial-analyst-monthly-report')
        CareerPath.objects.filter(pk=financial.career_path_id).update(access_level='pro')
        Simulation.objects.filter(pk=financial.pk).update(access_level='pro')
        open_response = self.client.get(reverse('simulation_workspace', args=(sales.slug,)))
        self.assertEqual(open_response.status_code, 302)
        self.assertIn('/tasks/1/', open_response.url)
        open_financial = self.client.get(reverse('simulation_workspace', args=(financial.slug,)))
        self.assertEqual(open_financial.status_code, 302)
        self.assertIn('/tasks/1/', open_financial.url)
        self.user.subscription = Subscription.objects.create(user=self.user, status=Subscription.Status.ACTIVE)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('simulation_workspace', args=(financial.slug,))).status_code, 302)
        sales.is_published = False
        sales.save(update_fields=('is_published',))
        self.assertEqual(self.client.get(reverse('simulation_workspace', args=(sales.slug,))).status_code, 404)

    def test_tasks_are_ordered_and_workbook_reuses_verified_answers(self):
        self.client.force_login(self.user)
        simulation = Simulation.objects.get(slug='sales-analyst-nova-retail')
        next_task = reverse('simulation_task', args=(simulation.slug, 2))
        response = self.client.get(next_task)
        self.assertRedirects(response, reverse('simulation_task', args=(simulation.slug, 1)))
        first = simulation.tasks.get(order=1)
        response = self.client.post(
            reverse('submit_simulation_task', args=(simulation.slug, 2)),
            data=json.dumps({'answers': {'Operations': {'S3': '=AVERAGE(K2:K101)'}}}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 409)
        incorrect = self.client.post(
            reverse('submit_simulation_task', args=(simulation.slug, 1)),
            data=json.dumps({'answers': {'Operations': {'S2': '=SUM(K2:K3)'}}}),
            content_type='application/json',
        )
        self.assertEqual(incorrect.json()['status'], 'incorrect')
        response = self.client.post(
            reverse('submit_simulation_task', args=(simulation.slug, 1)),
            data=json.dumps({'answers': {'Operations': {'S2': FORMULAS[simulation.slug][0]}}}),
            content_type='application/json',
        )
        self.assertEqual(response.json()['status'], 'correct')
        self.assertEqual(response.json()['attempt_number'], 2)
        self.assertEqual(response.json()['next_url'], reverse('simulation_task', args=(simulation.slug, 2)))
        response = self.client.get(reverse('simulation_task', args=(simulation.slug, 2)))
        self.assertEqual(response.context['workspace']['initial_cell_values']['Operations']['S2'], FORMULAS[simulation.slug][0])

    def test_all_seeded_tasks_validate_award_xp_and_prevent_duplicate_completion(self):
        self.client.force_login(self.user)
        Subscription.objects.create(user=self.user, status=Subscription.Status.ACTIVE)
        for slug, formulas in FORMULAS.items():
            simulation = Simulation.objects.get(slug=slug)
            tasks = list(simulation.tasks.all())
            self.assertEqual(len(formulas), len(tasks))
            for task, formula in zip(tasks, formulas):
                target = task.expected_result['cells'][0]
                response = self.client.post(
                    reverse('submit_simulation_task', args=(simulation.slug, task.order)),
                    data=json.dumps({'answers': {target['sheet']: {target['cell']: formula}}}),
                    content_type='application/json',
                )
                self.assertEqual(response.status_code, 200, (slug, task.order, response.content))
                self.assertEqual(response.json()['status'], 'correct', (slug, task.order, response.json()))
            completion = SimulationCompletion.objects.get(user=self.user, simulation=simulation)
            self.assertEqual(completion.tasks_completed, len(tasks))
            self.assertEqual(completion.accuracy, 100)
            self.assertEqual(completion.points_earned, sum(item.points for item in tasks))
            self.assertGreater(completion.xp_earned, 0)
            duplicate = self.client.post(
                reverse('submit_simulation_task', args=(simulation.slug, tasks[-1].order)),
                data=json.dumps({'answers': {}}), content_type='application/json',
            )
            self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(SimulationCompletion.objects.filter(user=self.user).count(), 4)
        self.assertEqual(XPTransaction.objects.filter(user=self.user, source_type=XPTransaction.Source.SIMULATION).count(), 4)
        response = self.client.get(reverse('simulation_results', args=('sales-analyst-nova-retail',)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'FIRST-TRY ACCURACY')
        path_response = self.client.get(reverse('career_path_detail', args=('data-analyst',)))
        self.assertEqual(path_response.context['progress_percent'], 100)

    def test_failed_task_recommends_matching_lesson_and_exercise(self):
        simulation = Simulation.objects.get(slug='sales-analyst-nova-retail')
        task = simulation.tasks.get(order=5)
        SimulationSubmission.objects.create(
            user=self.user, simulation=simulation, task=task,
            submitted_answer={'Operations': {'S6': '=SUM(K2:K3)'}}, score=0,
            is_correct=False, attempt_number=1,
        )
        category = Category.objects.create(name='Finance', slug='finance')
        course = Course.objects.create(title='Formula lessons', slug='formula-lessons', description='Course', category=category, is_published=True)
        lesson = Lesson.objects.create(course=course, title='SUMIF lesson', slug='sumif-lesson', introduction='SUMIF', content='Use SUMIF to total by condition.')
        exercise_category = ExerciseCategory.objects.create(name='SUMIF', slug='sumif', difficulty=Difficulty.BEGINNER)
        exercise = Exercise.objects.create(title='Practice SUMIF', slug='practice-sumif', description='Exercise', instructions='Use SUMIF', category=exercise_category, is_published=True)
        recommendation = recommend_next(self.user, simulation)
        self.assertEqual(recommendation['skill'], 'SUMIF')
        self.assertEqual(recommendation['lesson'], lesson)
        self.assertEqual(recommendation['exercise'], exercise)

    def test_simulation_xp_range_scales_with_difficulty_completion_and_accuracy(self):
        self.assertEqual(calculate_simulation_xp(Difficulty.BEGINNER, 10, 10, 100), 100)
        self.assertEqual(calculate_simulation_xp(Difficulty.INTERMEDIATE, 10, 10, 50), 150)
        self.assertEqual(calculate_simulation_xp(Difficulty.ADVANCED, 5, 10, 100), 250)
        self.assertEqual(calculate_simulation_xp(Difficulty.PROFESSIONAL, 0, 10, 0), 300)
