"""Restricted Excel-like formula evaluator shared by exercise validation.

This intentionally implements a small, explicit grammar. It never evaluates
Python, JavaScript, or user-supplied code.
"""
from dataclasses import dataclass
import math
import re


class FormulaError(ValueError):
    """A safe, user-displayable formula or calculation error."""


@dataclass(frozen=True)
class CellRef:
    address: str


@dataclass(frozen=True)
class RangeRef:
    start: CellRef
    end: CellRef


TOKEN = re.compile(
    r'(?P<SPACE>\s+)'
    r'|(?P<NUMBER>(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)'
    r'|(?P<STRING>"(?:""|[^"])*")'
    r'|(?P<CELL>\$?[A-Za-z]{1,3}\$?[1-9]\d{0,3})'
    r'|(?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)'
    r'|(?P<OP><=|>=|<>|[+\-*/=<>:,()])'
)
CELL_PATTERN = re.compile(r'^(\$?)([A-Za-z]{1,3})(\$?)([1-9]\d{0,3})$')
CRITERION_PATTERN = re.compile(r'^(<=|>=|<>|=|<|>)(.*)$', re.DOTALL)


def _column_number(label):
    result = 0
    for char in label.upper():
        result = result * 26 + ord(char) - 64
    if result > 16384:
        raise FormulaError('Cell reference is outside the supported worksheet range.')
    return result


def _coordinates(address):
    match = CELL_PATTERN.match(address)
    if not match:
        raise FormulaError('Invalid cell reference.')
    column = _column_number(match.group(2))
    row = int(match.group(4))
    if row > 10000:
        raise FormulaError('Cell reference is outside the supported worksheet range.')
    return column, row


def _address(column, row):
    letters = ''
    while column:
        column, remainder = divmod(column - 1, 26)
        letters = chr(65 + remainder) + letters
    return f'{letters}{row}'


class FormulaEvaluator:
    MAX_FORMULA_LENGTH = 512
    MAX_TOKENS = 256
    MAX_RANGE_CELLS = 5000
    MAX_RECURSION = 40

    def __init__(self, worksheets, answer_formulas=None):
        self.worksheets = worksheets or {}
        self.answer_formulas = answer_formulas or {}
        self._cache = {}
        self._active_cells = set()

    def calculate(self, formula, sheet_name):
        if not isinstance(formula, str) or not formula.startswith('='):
            raise FormulaError('Enter a formula that starts with =.')
        if len(formula) > self.MAX_FORMULA_LENGTH:
            raise FormulaError('Formula is too long.')
        parser = _Parser(formula[1:], self, sheet_name)
        result = parser.parse()
        if isinstance(result, (RangeRef, CellRef)):
            raise FormulaError('A formula must return a single value.')
        if isinstance(result, float) and not math.isfinite(result):
            raise FormulaError('Formula result must be a finite number.')
        return result

    def cell_value(self, sheet_name, address, depth=0):
        if depth > self.MAX_RECURSION:
            raise FormulaError('Formula references are nested too deeply.')
        column, row = _coordinates(address)
        normalized = _address(column, row)
        key = (sheet_name, normalized)
        if key in self._cache:
            return self._cache[key]
        if key in self._active_cells:
            raise FormulaError('Circular references are not supported.')
        self._active_cells.add(key)
        try:
            formula = self.answer_formulas.get(sheet_name, {}).get(normalized)
            if formula is None:
                formula = self.worksheets.get(sheet_name, {}).get(normalized)
            if isinstance(formula, str) and formula.startswith('='):
                parser = _Parser(formula[1:], self, sheet_name, depth=depth + 1)
                value = parser.parse()
            else:
                value = formula
            self._cache[key] = value
            return value
        finally:
            self._active_cells.remove(key)

    def range_values(self, sheet_name, range_ref):
        start_col, start_row = _coordinates(range_ref.start.address)
        end_col, end_row = _coordinates(range_ref.end.address)
        first_col, last_col = sorted((start_col, end_col))
        first_row, last_row = sorted((start_row, end_row))
        count = (last_col - first_col + 1) * (last_row - first_row + 1)
        if count > self.MAX_RANGE_CELLS:
            raise FormulaError('That range is too large to calculate.')
        return [
            self.cell_value(sheet_name, _address(column, row))
            for row in range(first_row, last_row + 1)
            for column in range(first_col, last_col + 1)
        ]


class _Parser:
    def __init__(self, source, evaluator, sheet_name, depth=0):
        self.evaluator = evaluator
        self.sheet_name = sheet_name
        self.depth = depth
        self.tokens = []
        position = 0
        while position < len(source):
            match = TOKEN.match(source, position)
            if not match:
                raise FormulaError('Formula contains an unsupported character or function.')
            position = match.end()
            if match.lastgroup != 'SPACE':
                self.tokens.append((match.lastgroup, match.group()))
                if len(self.tokens) > evaluator.MAX_TOKENS:
                    raise FormulaError('Formula contains too many parts.')
        self.index = 0

    def parse(self):
        if not self.tokens:
            raise FormulaError('Enter a formula after =.')
        result = self._comparison()
        if self.index != len(self.tokens):
            raise FormulaError('Formula has an unexpected extra part.')
        return result

    def _peek(self, value=None, kind=None):
        if self.index >= len(self.tokens):
            return False
        token_kind, token_value = self.tokens[self.index]
        return (value is None or token_value == value) and (kind is None or token_kind == kind)

    def _take(self):
        if self.index >= len(self.tokens):
            raise FormulaError('Formula is incomplete.')
        token = self.tokens[self.index]
        self.index += 1
        return token

    def _expect(self, value):
        if not self._peek(value=value):
            raise FormulaError(f'Formula is missing {value}.')
        return self._take()

    def _comparison(self):
        left = self._sum()
        if self._peek(kind='OP') and self.tokens[self.index][1] in ('=', '<>', '<', '>', '<=', '>='):
            operator = self._take()[1]
            right = self._sum()
            return self._compare(left, right, operator)
        return left

    def _sum(self):
        result = self._product()
        while self._peek('+') or self._peek('-'):
            operator = self._take()[1]
            right = self._product()
            left_num, right_num = self._number(result), self._number(right)
            result = left_num + right_num if operator == '+' else left_num - right_num
        return result

    def _product(self):
        result = self._unary()
        while self._peek('*') or self._peek('/'):
            operator = self._take()[1]
            right = self._unary()
            left_num, right_num = self._number(result), self._number(right)
            if operator == '/' and right_num == 0:
                raise FormulaError('Cannot divide by zero.')
            result = left_num * right_num if operator == '*' else left_num / right_num
        return result

    def _unary(self):
        if self._peek('+'):
            self._take()
            return self._number(self._unary())
        if self._peek('-'):
            self._take()
            return -self._number(self._unary())
        return self._primary()

    def _primary(self):
        if self.depth > self.evaluator.MAX_RECURSION:
            raise FormulaError('Formula is nested too deeply.')
        if self._peek('('):
            self._take()
            result = self._comparison()
            self._expect(')')
            return result
        if self.index >= len(self.tokens):
            raise FormulaError('Formula is incomplete.')
        kind, value = self.tokens[self.index]
        if kind == 'NUMBER':
            self._take()
            number = float(value)
            return int(number) if number.is_integer() else number
        if kind == 'STRING':
            self._take()
            return value[1:-1].replace('""', '"')
        if kind == 'CELL':
            self._take()
            start = CellRef(value)
            if self._peek(':'):
                self._take()
                end_kind, end_value = self._take()
                if end_kind != 'CELL':
                    raise FormulaError('Range endpoints must be cell references.')
                return RangeRef(start, CellRef(end_value))
            return self.evaluator.cell_value(self.sheet_name, value, self.depth)
        if kind == 'IDENT':
            name = self._take()[1].upper()
            if name == 'TRUE':
                return True
            if name == 'FALSE':
                return False
            if name not in {'SUM', 'AVERAGE', 'MIN', 'MAX', 'COUNT', 'COUNTIF', 'SUMIF', 'IF', 'VLOOKUP', 'XLOOKUP'}:
                raise FormulaError(f'{name} is not supported in practice formulas yet.')
            self._expect('(')
            args = []
            if not self._peek(')'):
                args.append(self._comparison())
                while self._peek(','):
                    self._take()
                    args.append(self._comparison())
            self._expect(')')
            return self._call(name, args)
        raise FormulaError('Expected a number, cell reference, or supported function.')

    def _values(self, value):
        if isinstance(value, RangeRef):
            return self.evaluator.range_values(self.sheet_name, value)
        if isinstance(value, CellRef):
            return [self.evaluator.cell_value(self.sheet_name, value.address, self.depth)]
        return [value]

    def _call(self, name, args):
        if name in {'SUM', 'AVERAGE', 'MIN', 'MAX', 'COUNT'}:
            values = [item for arg in args for item in self._values(arg)]
            numbers = [self._number(item) for item in values if self._is_number(item)]
            if name == 'SUM':
                return sum(numbers)
            if name == 'COUNT':
                return len(numbers)
            if not numbers:
                raise FormulaError(f'{name} needs at least one numeric value.')
            if name == 'AVERAGE':
                return sum(numbers) / len(numbers)
            return min(numbers) if name == 'MIN' else max(numbers)
        if name == 'IF':
            self._check_count(name, args, 2, 3)
            return args[1] if self._truthy(args[0]) else (args[2] if len(args) == 3 else False)
        if name in {'COUNTIF', 'SUMIF'}:
            self._check_count(name, args, 2, 3 if name == 'SUMIF' else 2)
            if not isinstance(args[0], RangeRef):
                raise FormulaError(f'{name} first argument must be a range.')
            criteria_values = self.evaluator.range_values(self.sheet_name, args[0])
            if name == 'COUNTIF':
                return sum(self._matches(value, args[1]) for value in criteria_values)
            sum_values = self.evaluator.range_values(self.sheet_name, args[2]) if len(args) == 3 and isinstance(args[2], RangeRef) else criteria_values
            if len(sum_values) != len(criteria_values):
                raise FormulaError('SUMIF ranges must have matching sizes.')
            return sum(self._number(value) for value, criteria_value in zip(sum_values, criteria_values) if self._matches(criteria_value, args[1]) and self._is_number(value))
        if name == 'VLOOKUP':
            self._check_count(name, args, 4, 4)
            if args[3] not in (False, 0):
                raise FormulaError('VLOOKUP currently supports exact match only; use FALSE as its fourth argument.')
            if not isinstance(args[1], RangeRef):
                raise FormulaError('VLOOKUP table_array must be a range.')
            rows = self._range_matrix(args[1])
            column_number = int(self._number(args[2]))
            if not rows or column_number < 1 or column_number > len(rows[0]):
                raise FormulaError('VLOOKUP column index is outside the table range.')
            for row in rows:
                if self._same(row[0], args[0]):
                    return row[column_number - 1]
            raise FormulaError('Lookup value was not found.')
        if name == 'XLOOKUP':
            self._check_count(name, args, 3, 4)
            if not isinstance(args[1], RangeRef) or not isinstance(args[2], RangeRef):
                raise FormulaError('XLOOKUP lookup and return arrays must be ranges.')
            lookup_values = self.evaluator.range_values(self.sheet_name, args[1])
            return_values = self.evaluator.range_values(self.sheet_name, args[2])
            if len(lookup_values) != len(return_values):
                raise FormulaError('XLOOKUP arrays must have matching sizes.')
            for lookup, result in zip(lookup_values, return_values):
                if self._same(lookup, args[0]):
                    return result
            if len(args) == 4:
                return args[3]
            raise FormulaError('Lookup value was not found.')
        raise FormulaError('Unsupported function.')

    def _range_matrix(self, value):
        start_col, start_row = _coordinates(value.start.address)
        end_col, end_row = _coordinates(value.end.address)
        first_col, last_col = sorted((start_col, end_col))
        first_row, last_row = sorted((start_row, end_row))
        count = (last_col - first_col + 1) * (last_row - first_row + 1)
        if count > self.evaluator.MAX_RANGE_CELLS:
            raise FormulaError('That range is too large to calculate.')
        return [[self.evaluator.cell_value(self.sheet_name, _address(column, row), self.depth)
                 for column in range(first_col, last_col + 1)] for row in range(first_row, last_row + 1)]

    @staticmethod
    def _check_count(name, args, minimum, maximum):
        if not minimum <= len(args) <= maximum:
            raise FormulaError(f'{name} received the wrong number of arguments.')

    @staticmethod
    def _is_number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    @staticmethod
    def _number(value):
        if value is None or value == '':
            return 0
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, (int, float)):
            number = float(value)
            if math.isfinite(number):
                return number
        raise FormulaError('Arithmetic requires numeric values.')

    @staticmethod
    def _truthy(value):
        if isinstance(value, str):
            return value != ''
        return bool(value)

    @staticmethod
    def _same(left, right):
        if isinstance(left, str) and isinstance(right, str):
            return left.casefold() == right.casefold()
        return left == right

    def _compare(self, left, right, operator):
        if isinstance(left, RangeRef) or isinstance(right, RangeRef):
            raise FormulaError('A range cannot be compared directly.')
        if isinstance(left, str) and isinstance(right, str):
            left_value, right_value = left.casefold(), right.casefold()
        else:
            left_value, right_value = left, right
        try:
            return {
                '=': lambda: left_value == right_value,
                '<>': lambda: left_value != right_value,
                '<': lambda: left_value < right_value,
                '>': lambda: left_value > right_value,
                '<=': lambda: left_value <= right_value,
                '>=': lambda: left_value >= right_value,
            }[operator]()
        except TypeError:
            raise FormulaError('Cannot compare these value types.') from None

    def _matches(self, value, criterion):
        if not isinstance(criterion, str):
            return self._same(value, criterion)
        match = CRITERION_PATTERN.match(criterion)
        if match:
            operator, raw = match.groups()
            try:
                right = float(raw)
                left = self._number(value)
            except (ValueError, FormulaError):
                left, right = str(value or '').casefold(), raw.casefold()
        else:
            operator, left, right = '=', str(value or '').casefold(), criterion.casefold()
        return self._compare(left, right, operator)
