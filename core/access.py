"""Access policy for the completely free ExcelGym platform.

The access fields and subscription records remain in the schema for backward
compatibility, but legacy values never restrict access.
"""


def is_pro_user(user):
    """Compatibility shim: the platform no longer has a Pro entitlement."""
    return False


def can_access_course(user, course):
    return True


def can_access_lesson(user, lesson):
    return True


def can_access_exercise(user, exercise):
    return True
