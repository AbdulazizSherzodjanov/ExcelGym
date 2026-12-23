from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .access import can_access_course, is_pro_user
from .models import Category, Course, Subscription


class DisabledBillingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('learner', email='learner@example.com', password='secret-pass-123')

    def test_checkout_and_customer_portal_are_disabled(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.post(reverse('start_checkout', args=['monthly'])), reverse('pricing'))
        self.assertRedirects(self.client.post(reverse('customer_portal')), reverse('pricing'))
        self.assertFalse(Subscription.objects.filter(user=self.user).exists())

    def test_webhook_does_not_process_payment_events(self):
        response = self.client.post(reverse('stripe_webhook'), data=b'{}', content_type='application/json')
        self.assertEqual(response.status_code, 410)

    def test_legacy_subscription_data_is_preserved_but_never_controls_access(self):
        category = Category.objects.create(name='Legacy access', slug='legacy-access')
        course = Course.objects.create(
            title='Legacy course', slug='legacy-course', description='Old access field value',
            category=category, access_level='pro', is_published=True,
        )
        record = Subscription.objects.create(
            user=self.user, plan=Subscription.Plan.LEGACY, status=Subscription.Status.ACTIVE,
        )
        self.assertFalse(is_pro_user(self.user))
        self.assertTrue(can_access_course(self.user, course))
        self.assertEqual(Subscription.objects.get(pk=record.pk).plan, Subscription.Plan.LEGACY)
