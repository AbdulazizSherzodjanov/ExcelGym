from django.core.management.base import BaseCommand
from django.utils.text import slugify

from core.models import AccessLevel, Difficulty, Exercise, ExerciseCategory, ExerciseDataset


def cell_column(index):
    label = ''
    while index:
        index, remainder = divmod(index - 1, 26)
        label = chr(65 + remainder) + label
    return label


def build_dataset(sheet_name, headers, rows, output_cell, output_label, column_widths=None):
    cells = {}
    table = [headers, *rows]
    for row_index, row in enumerate(table, start=1):
        for column_index, value in enumerate(row, start=1):
            cells[f'{cell_column(column_index)}{row_index}'] = value
    output_letter = ''.join(char for char in output_cell if char.isalpha())
    output_row = int(''.join(char for char in output_cell if char.isdigit()))
    output_column = 0
    for char in output_letter.upper():
        output_column = output_column * 26 + ord(char) - 64
    if output_label:
        cells[f'{cell_column(max(1, output_column - 1))}{output_row}'] = output_label
    cells[output_cell] = ''
    widths = column_widths or {}
    columns = {sheet_name: [
        {'column': cell_column(index), 'label': label, 'width': widths.get(cell_column(index), 130)}
        for index, label in enumerate(headers, start=1)
    ]}
    source_rows = [dict(zip(headers, row)) for row in rows]
    dataset = {
        'spreadsheet_data': source_rows,
        'worksheet_configuration': [{'name': sheet_name, 'row_count': max(14, len(table) + 5), 'column_count': max(8, len(headers))}],
        'column_definitions': columns,
        'initial_cell_values': {sheet_name: cells},
    }
    return dataset


EXERCISES = [
    {
        'title': 'Add the weekly sales', 'category': 'SUM', 'difficulty': Difficulty.BEGINNER,
        'access_level': AccessLevel.FREE, 'points': 10, 'target': 'B7', 'expected': 5750,
        'description': 'Add five daily sales amounts to find the weekly total.',
        'instructions': 'In cell B7, enter a formula that adds all five daily sales amounts in B2:B6. Use a formula so the answer updates when source values change.',
        'explanation': 'SUM adds the numeric values in a range. The colon in B2:B6 includes every cell from the first row through the last row.',
        'hints': ['The total belongs in B7. Look for a function that adds a range.', 'Use the SUM function with B2:B6.'],
        'headers': ['Day', 'Sales'], 'rows': [['Monday', 1250], ['Tuesday', 980], ['Wednesday', 1430], ['Thursday', 870], ['Friday', 1220]],
        'sheet': 'Weekly Sales', 'target_label': 'Weekly total', 'widths': {'A': 180, 'B': 130},
    },
    {
        'title': 'Find the average order value', 'category': 'AVERAGE', 'difficulty': Difficulty.BEGINNER,
        'access_level': AccessLevel.FREE, 'points': 10, 'target': 'B7', 'expected': 1150,
        'description': 'Calculate the average value across five customer orders.',
        'instructions': 'Enter a formula in B7 to calculate the arithmetic mean of order values in B2:B6.',
        'explanation': 'AVERAGE returns the arithmetic mean of numeric cells. Blank cells and text are ignored; numeric zero is included.',
        'hints': ['The result cell is B7 and the order values are in B2:B6.', 'Try AVERAGE with the range B2:B6.'],
        'headers': ['Order', 'Value (€)'], 'rows': [['EG-201', 1250], ['EG-202', 980], ['EG-203', 1430], ['EG-204', 870], ['EG-205', 1220]],
        'sheet': 'Order Values', 'target_label': 'Average value', 'widths': {'A': 150, 'B': 140},
    },
    {
        'title': 'Spot the highest transaction', 'category': 'MIN and MAX', 'difficulty': Difficulty.BEGINNER,
        'access_level': AccessLevel.FREE, 'points': 10, 'target': 'B7', 'expected': 1430,
        'description': 'Find the largest transaction in a short sales ledger.',
        'instructions': 'In B7, return the highest transaction amount from B2:B6.',
        'explanation': 'MAX returns the largest numeric value in its arguments. It returns the amount, not the row where that amount appears.',
        'hints': ['Compare the five values in B2:B6.', 'The MAX function returns the greatest value in a range.'],
        'headers': ['Transaction', 'Amount (€)'], 'rows': [['TX-110', 1250], ['TX-111', 980], ['TX-112', 1430], ['TX-113', 870], ['TX-114', 1220]],
        'sheet': 'Transactions', 'target_label': 'Highest amount', 'widths': {'A': 155, 'B': 150},
    },
    {
        'title': 'Find the lowest transaction', 'category': 'MIN and MAX', 'difficulty': Difficulty.BEGINNER,
        'access_level': AccessLevel.FREE, 'points': 10, 'target': 'B7', 'expected': 870,
        'description': 'Identify the smallest transaction amount in the ledger.',
        'instructions': 'In B7, return the lowest transaction amount from B2:B6.',
        'explanation': 'MIN returns the smallest numeric value in its arguments. Blank cells and text in a referenced range are ignored.',
        'hints': ['Use the amounts in B2:B6.', 'MIN returns the smallest value.'],
        'headers': ['Transaction', 'Amount (€)'], 'rows': [['TX-210', 1250], ['TX-211', 980], ['TX-212', 1430], ['TX-213', 870], ['TX-214', 1220]],
        'sheet': 'Transactions', 'target_label': 'Lowest amount', 'widths': {'A': 155, 'B': 150},
    },
    {
        'title': 'Count completed orders', 'category': 'COUNTIF', 'difficulty': Difficulty.BEGINNER,
        'access_level': AccessLevel.FREE, 'points': 12, 'target': 'C7', 'expected': 3,
        'description': 'Count orders whose status is marked Complete.',
        'instructions': 'Enter a formula in C7 to count the cells in C2:C6 that contain the status Complete.',
        'explanation': 'COUNTIF counts cells in one range that meet one criterion. Text matching is case-insensitive.',
        'hints': ['The status values are in C2:C6.', 'COUNTIF takes the range and the criterion "Complete".'],
        'headers': ['Order', 'Customer', 'Status'], 'rows': [['EG-301', 'Northwind', 'Complete'], ['EG-302', 'Alpine', 'Pending'], ['EG-303', 'Contoso', 'Complete'], ['EG-304', 'Fabrikam', 'Complete'], ['EG-305', 'Litware', 'Pending']],
        'sheet': 'Order Status', 'target_label': 'Completed orders', 'widths': {'A': 110, 'B': 145, 'C': 135},
    },
    {
        'title': 'Calculate line revenue', 'category': 'Basic formulas', 'difficulty': Difficulty.INTERMEDIATE,
        'access_level': AccessLevel.FREE, 'points': 15, 'target': 'D2', 'expected': 180,
        'description': 'Calculate line revenue from the quantity and unit price.',
        'instructions': 'In D2, multiply the quantity in B2 by the unit price in C2. Enter a formula that uses the cell references.',
        'explanation': 'Multiplication uses the * operator. The result is 12 × €15 = €180.',
        'hints': ['Quantity is in B2 and unit price is in C2.', 'Use the * operator between the two cell references.'],
        'headers': ['Product', 'Quantity', 'Unit price (€)', 'Revenue (€)'], 'rows': [['Desk lamp', 12, 15, '']],
        'sheet': 'Line Revenue', 'target_label': '', 'widths': {'A': 160, 'B': 110, 'C': 145, 'D': 145},
    },
    {
        'title': 'Calculate gross profit margin', 'category': 'Financial calculations', 'difficulty': Difficulty.INTERMEDIATE,
        'access_level': AccessLevel.FREE, 'points': 15, 'target': 'D2', 'expected': 0.35, 'tolerance': 0.000001,
        'description': 'Calculate gross profit as a share of revenue.',
        'instructions': 'In D2, divide gross profit in B2 by revenue in C2. The cell is formatted as a percentage, so return the decimal ratio (for example 0.35 for 35%).',
        'explanation': 'Gross profit margin is gross profit divided by revenue. Here €4,200 ÷ €12,000 = 0.35, which displays as 35%.',
        'hints': ['The profit is B2 and revenue is C2.', 'Divide the profit cell by the revenue cell.'],
        'headers': ['Period', 'Gross profit (€)', 'Revenue (€)', 'Gross margin'], 'rows': [['Q1', 4200, 12000, '']],
        'sheet': 'Margin', 'target_label': '', 'widths': {'A': 110, 'B': 155, 'C': 140, 'D': 135},
    },
    {
        'title': 'Classify large transactions', 'category': 'IF', 'difficulty': Difficulty.INTERMEDIATE,
        'access_level': AccessLevel.FREE, 'points': 15, 'target': 'C2', 'expected': 'High',
        'description': 'Label a transaction High when its amount is at least €1,000.',
        'instructions': 'In C2, use a formula to return High when the amount in B2 is at least 1000. Return Standard otherwise.',
        'explanation': 'IF evaluates a logical test and returns one value when true and another when false. The >= operator includes the threshold itself.',
        'hints': ['The amount is in B2. The threshold is 1000.', 'Use IF with B2>=1000, then the two text labels in double quotes.'],
        'headers': ['Transaction', 'Amount (€)', 'Class'], 'rows': [['TX-401', 1250, '']],
        'sheet': 'Transaction Class', 'target_label': '', 'widths': {'A': 140, 'B': 135, 'C': 130},
    },
    {
        'title': 'Total sales for Office', 'category': 'SUMIF', 'difficulty': Difficulty.INTERMEDIATE,
        'access_level': AccessLevel.FREE, 'points': 15, 'target': 'B7', 'expected': 1500,
        'description': 'Add sales only for the Office product category.',
        'instructions': 'In B7, sum amounts from B2:B6 only when the matching category in A2:A6 is Office.',
        'explanation': 'SUMIF uses a criteria range and criterion to decide which aligned values to add. Office sales total €500 + €700 + €300 = €1,500.',
        'hints': ['Categories are in A2:A6 and values are in B2:B6.', 'Use SUMIF with A2:A6 as the criteria range, "Office" as the criterion, and B2:B6 as the sum range.'],
        'headers': ['Category', 'Sales (€)'], 'rows': [['Office', 500], ['Travel', 200], ['Office', 700], ['Hardware', 400], ['Office', 300]],
        'sheet': 'Category Sales', 'target_label': 'Office total', 'widths': {'A': 150, 'B': 140},
    },
    {
        'title': 'Look up a product price', 'category': 'VLOOKUP', 'difficulty': Difficulty.INTERMEDIATE,
        'access_level': AccessLevel.FREE, 'points': 18, 'target': 'B7', 'expected': 24.5,
        'description': 'Look up a product code and return its price from a reference list.',
        'instructions': 'The requested code is in A7. In B7, use an exact-match lookup in A2:C5 and return the third column (price).',
        'explanation': 'VLOOKUP searches the first column of the table. FALSE requests an exact match; 3 returns the price column within A2:C5.',
        'hints': ['The lookup value is A7 and the table starts at A2.', 'Use VLOOKUP with column index 3 and FALSE for exact match.'],
        'headers': ['Code', 'Product', 'Price (€)'], 'rows': [['P-101', 'Desk lamp', 18.5], ['P-102', 'Monitor stand', 24.5], ['P-103', 'USB hub', 12], ['P-104', 'Keyboard', 39]],
        'sheet': 'Product Prices', 'target_label': 'Requested price', 'widths': {'A': 110, 'B': 160, 'C': 125},
        'extra_cells': {'A7': 'P-102'},
    },
]


class Command(BaseCommand):
    help = 'Create or update the initial ExcelGym practice exercises.'

    def handle(self, *args, **options):
        created_exercises = 0
        for order, item in enumerate(EXERCISES, start=1):
            category_name = item['category']
            category_track = ExerciseCategory.Track.FINANCE if 'financial' in category_name.lower() else ExerciseCategory.Track.FORMULA
            category, _ = ExerciseCategory.objects.get_or_create(
                slug=slugify(category_name),
                defaults={'name': category_name, 'difficulty': item['difficulty'], 'sort_order': order, 'track': category_track},
            )
            if category.track != category_track:
                category.track = category_track
                category.save(update_fields=('track',))
            exercise, created = Exercise.objects.update_or_create(
                slug=slugify(item['title']),
                defaults={
                    'title': item['title'], 'description': item['description'],
                    'instructions': item['instructions'], 'difficulty': item['difficulty'],
                    'category': category, 'validation_method': Exercise.ValidationMethod.FORMULA_RESULT,
                    'expected_answers': {'cells': [{
                        'sheet': item['sheet'], 'cell': item['target'], 'expected_value': item['expected'],
                        'tolerance': item.get('tolerance', 0), 'require_formula': True,
                    }]},
                    'hints': item['hints'], 'explanation': item['explanation'],
                    'points': item['points'], 'access_level': item['access_level'],
                    'is_published': True,
                },
            )
            created_exercises += int(created)
            dataset = build_dataset(
                item['sheet'], item['headers'], item['rows'], item['target'],
                item.get('target_label', ''), item.get('widths'),
            )
            for sheet_name, cell_values in dataset['initial_cell_values'].items():
                cell_values.update(item.get('extra_cells', {}))
            ExerciseDataset.objects.update_or_create(exercise=exercise, defaults=dataset)
        self.stdout.write(self.style.SUCCESS(
            f'Practice library ready: {len(EXERCISES)} exercises ({created_exercises} created).'
        ))
