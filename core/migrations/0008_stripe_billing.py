from django.db import migrations, models
import django.utils.timezone


def preserve_existing_entitlements(apps, schema_editor):
    Subscription = apps.get_model('core', 'Subscription')
    Subscription.objects.using(schema_editor.connection.alias).filter(status='active').update(plan='legacy')


class Migration(migrations.Migration):
    dependencies = [('core', '0007_careerpath_alter_xptransaction_source_type_and_more')]

    operations = [
        migrations.AddField('subscription', 'stripe_customer_id', models.CharField(blank=True, max_length=255, null=True, unique=True)),
        migrations.AddField('subscription', 'stripe_subscription_id', models.CharField(blank=True, max_length=255, null=True, unique=True)),
        migrations.AddField('subscription', 'stripe_price_id', models.CharField(blank=True, max_length=255)),
        migrations.AddField('subscription', 'plan', models.CharField(choices=[('free', 'Free'), ('monthly', 'Pro monthly'), ('annual', 'Pro annual'), ('legacy', 'Legacy Pro'), ('unknown', 'Unknown')], default='free', max_length=12)),
        migrations.AddField('subscription', 'current_period_start', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('subscription', 'cancel_at_period_end', models.BooleanField(default=False)),
        migrations.AddField('subscription', 'created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
        migrations.AlterField('subscription', 'status', models.CharField(choices=[('active', 'Active'), ('inactive', 'Inactive'), ('past_due', 'Past due'), ('canceled', 'Canceled'), ('trialing', 'Trialing'), ('unpaid', 'Unpaid'), ('incomplete', 'Incomplete')], default='inactive', max_length=12)),
        migrations.RunPython(preserve_existing_entitlements, migrations.RunPython.noop),
        migrations.CreateModel(name='StripeEvent', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('stripe_event_id', models.CharField(max_length=255, unique=True)),
            ('event_type', models.CharField(max_length=120)),
            ('received_at', models.DateTimeField(default=django.utils.timezone.now)),
            ('processed_at', models.DateTimeField(default=django.utils.timezone.now)),
        ]),
    ]
