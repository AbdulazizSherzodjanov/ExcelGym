"""Legacy billing URLs kept as harmless redirects for old bookmarks.

Subscription models and their historical records remain available to the
application, but payment operations are disabled while ExcelGym is free.
"""
from django.http import HttpResponse
from django.shortcuts import redirect
from django.views.decorators.csrf import csrf_exempt


def start_checkout(request, plan=''):
    return redirect('pricing')


def checkout_success(request):
    return redirect('pricing')


def checkout_cancel(request):
    return redirect('pricing')


def customer_portal(request):
    return redirect('pricing')


@csrf_exempt
def stripe_webhook(request):
    return HttpResponse('Payment processing is disabled.', status=410)
