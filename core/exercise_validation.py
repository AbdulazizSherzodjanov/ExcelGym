"""Server-side answer checking for spreadsheet exercises."""
import math

from .formula_engine import FormulaError, FormulaEvaluator
from .models import Exercise


def validate_answers(exercise, dataset, submitted):
    targets = exercise.expected_answers.get('cells', [])
    if not targets:
        return {'score': 0, 'is_correct': False, 'correct_cells': 0, 'total_cells': 0, 'error': 'This exercise is not configured for answer checking yet.'}
    if not isinstance(submitted, dict):
        return {'score': 0, 'is_correct': False, 'correct_cells': 0, 'total_cells': len(targets), 'error': 'Submit an answer for each requested cell.'}

    allowed = {}
    for target in targets:
        sheet = target.get('sheet', '')
        cell = target.get('cell', '').upper()
        if not sheet or not cell:
            return {'score': 0, 'is_correct': False, 'correct_cells': 0, 'total_cells': len(targets), 'error': 'This exercise has an invalid answer key.'}
        allowed.setdefault(sheet, set()).add(cell)
    if set(submitted) - set(allowed):
        return {'score': 0, 'is_correct': False, 'correct_cells': 0, 'total_cells': len(targets), 'error': 'Answers included cells outside the exercise answer area.'}
    for sheet, sheet_answers in submitted.items():
        if not isinstance(sheet_answers, dict) or set(cell.upper() for cell in sheet_answers) - allowed.get(sheet, set()):
            return {'score': 0, 'is_correct': False, 'correct_cells': 0, 'total_cells': len(targets), 'error': 'Answers included cells outside the exercise answer area.'}

    normalized_submitted = {
        sheet: {cell.upper(): value for cell, value in values.items()}
        for sheet, values in submitted.items()
    }
    answer_formulas = {}
    for target in targets:
        sheet, cell = target['sheet'], target['cell'].upper()
        value = normalized_submitted.get(sheet, {}).get(cell)
        if isinstance(value, str) and value.startswith('='):
            answer_formulas.setdefault(sheet, {})[cell] = value

    evaluator = FormulaEvaluator(dataset.initial_cell_values, answer_formulas)
    correct_count = 0
    errors = []
    for target in targets:
        sheet, cell = target['sheet'], target['cell'].upper()
        value = normalized_submitted.get(sheet, {}).get(cell)
        if value is None or value == '':
            errors.append('An answer cell is blank.')
            continue
        require_formula = target.get(
            'require_formula',
            exercise.validation_method == Exercise.ValidationMethod.FORMULA_RESULT,
        )
        if require_formula:
            if not isinstance(value, str) or not value.startswith('='):
                errors.append('Enter a formula in the highlighted answer cell.')
                continue
            try:
                actual = evaluator.calculate(value, sheet)
            except FormulaError as exc:
                errors.append(str(exc))
                continue
        else:
            actual = value
        expected = target.get('expected_value')
        tolerance = target.get('tolerance', 0)
        try:
            tolerance = float(tolerance)
            if not math.isfinite(tolerance) or tolerance < 0:
                raise ValueError
        except (TypeError, ValueError):
            return {'score': 0, 'is_correct': False, 'correct_cells': 0, 'total_cells': len(targets), 'error': 'This exercise has an invalid numerical tolerance.'}
        if _matches_expected(actual, expected, tolerance):
            correct_count += 1

    total = len(targets)
    return {
        'score': round(100 * correct_count / total),
        'is_correct': correct_count == total,
        'correct_cells': correct_count,
        'total_cells': total,
        'error': errors[0] if errors else '',
    }


def _matches_expected(actual, expected, tolerance):
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            return False
        return math.isfinite(float(actual)) and abs(float(actual) - float(expected)) <= tolerance
    if isinstance(expected, str) and isinstance(actual, str):
        return actual.casefold() == expected.casefold()
    return actual == expected
