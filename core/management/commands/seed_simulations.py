import random
from collections import defaultdict
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.utils.text import slugify

from core.models import (
    AccessLevel, CareerPath, Difficulty, Exercise, ExerciseCategory,
    ExerciseDataset, Simulation, SimulationTask,
)


def column_name(number):
    result = ''
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def make_cells(headers, rows):
    cells = {}
    for column, header in enumerate(headers, 1):
        cells[f'{column_name(column)}1'] = header
    for row_index, row in enumerate(rows, 2):
        for column, value in enumerate(row, 1):
            cells[f'{column_name(column)}{row_index}'] = value
    return cells


def target(cell, value, *, tolerance=0, formula=True):
    return {'cells': [{'sheet': 'Operations', 'cell': cell, 'expected_value': value, 'tolerance': tolerance, 'require_formula': formula}]}


def task(title, instructions, order, cell, expected, skill, formula, explanation, *, tolerance=0, hints=None, formula_required=True):
    return {
        'title': title, 'instructions': instructions, 'order': order, 'points': 10,
        'expected_result': target(cell, expected, tolerance=tolerance, formula=formula_required),
        'validation_method': SimulationTask.ValidationMethod.FORMULA_RESULT if formula_required else SimulationTask.ValidationMethod.EXACT_VALUE,
        'explanation': explanation, 'skills': [skill],
        'hints': hints or [f'Use {skill} with the relevant cells or ranges in this workbook.'],
    }


def sales_data():
    rng = random.Random(5101)
    products = {
        'Electronics': [('Wireless keyboard', 48.5, 27.25), ('USB-C hub', 32.0, 16.4), ('Monitor arm', 82.0, 49.3), ('Webcam', 69.0, 38.5)],
        'Home': [('Desk lamp', 34.0, 15.1), ('Storage set', 29.5, 12.2), ('Desk mat', 24.0, 8.7), ('Book stand', 31.0, 14.8)],
        'Office': [('Notebook pack', 13.0, 4.2), ('Pen set', 9.5, 2.8), ('File tray', 18.0, 7.1), ('Planner', 21.0, 8.5)],
        'Outdoor': [('Travel mug', 26.0, 10.4), ('Compact umbrella', 22.0, 9.8), ('Day pack', 58.0, 31.5), ('Picnic blanket', 42.0, 19.6)],
    }
    rows, revenues, profits, completed = [], [], [], 0
    start = date(2026, 10, 1)
    for i in range(100):
        category = tuple(products)[i % 4]
        product, price, cost = products[category][(i // 4) % 4]
        quantity = rng.randint(1, 9)
        revenue = round(quantity * price, 2)
        profit = round(quantity * (price - cost), 2)
        status = 'Completed' if i % 7 else 'Pending'
        completed += status == 'Completed'
        revenues.append(revenue)
        profits.append(profit)
        rows.append([
            f'NR-{51000+i}', (start + timedelta(days=i % 31)).isoformat(), product,
            category, ('North', 'South', 'East', 'West')[i % 4],
            ('A. Chen', 'M. Singh', 'J. Lopez', 'S. Reed')[i % 4],
            quantity, price, cost, status, revenue, round(quantity * cost, 2), profit,
        ])
    by_category = defaultdict(float)
    for row in rows:
        by_category[row[3]] += row[10]
    categories = ['Electronics', 'Home', 'Office', 'Outdoor']
    cells = make_cells(['Transaction ID', 'Date', 'Product', 'Category', 'Region', 'Sales rep', 'Quantity', 'Unit price (€)', 'Unit cost (€)', 'Status', 'Revenue (€)', 'Cost (€)', 'Profit (€)'], rows)
    for row, category in enumerate(categories, 2):
        cells[f'O{row}'] = category
        cells[f'P{row}'] = round(by_category[category], 2)
    sales_total = round(sum(revenues), 2)
    profit_total = round(sum(profits), 2)
    cells.update({'R1': 'Manager summary', 'S1': 'Result'})
    expected = [
        sales_total,
        round(sales_total / 100, 2),
        max(revenues),
        min(revenues),
        round(by_category['Electronics'], 2),
        max(categories, key=lambda name: by_category[name]),
        completed,
        profit_total,
        round(profit_total / sales_total, 6),
        'Profitable' if profit_total > 0 else 'Loss-making',
    ]
    formulae = [
        '=SUM(K2:K101)', '=AVERAGE(K2:K101)', '=MAX(K2:K101)', '=MIN(K2:K101)',
        '=SUMIF(D2:D101,"Electronics",K2:K101)', '=XLOOKUP(MAX(P2:P5),P2:P5,O2:O5,"No result")',
        '=COUNTIF(J2:J101,"Completed")', '=SUM(M2:M101)', '=SUM(M2:M101)/SUM(K2:K101)',
        '=IF(S9>0,"Profitable","Loss-making")',
    ]
    output_cells = [f'S{i}' for i in range(2, 12)]
    names = ['Calculate total revenue', 'Calculate average order value', 'Find the highest order', 'Find the lowest order', 'Calculate revenue for Electronics', 'Identify the best-performing category', 'Count completed orders', 'Calculate total profit', 'Calculate profit margin', 'Prepare the profitability summary']
    instructions = [
        'Calculate the month’s total revenue from the Revenue column.', 'Calculate the average value of all 100 orders.',
        'Return the largest individual order revenue.', 'Return the smallest individual order revenue.',
        'Use SUMIF to total revenue for the Electronics category.',
        'Return the category whose revenue is highest, using the category summary in columns O:P.',
        'Count rows marked Completed in the Status column.', 'Calculate total profit from the Profit column.',
        'Calculate profit margin as total profit divided by total revenue.',
        'Use IF to return Profitable when total profit is positive; otherwise return Loss-making.',
    ]
    skills = ['SUM', 'AVERAGE', 'MAX', 'MIN', 'SUMIF', 'XLOOKUP', 'COUNTIF', 'SUM', 'Percentage calculations', 'IF']
    details = []
    for i, (name, instruction, cell, value, formula, skill) in enumerate(zip(names, instructions, output_cells, expected, formulae, skills), 1):
        details.append(task(name, instruction, i, cell, value, skill, formula, f'Enter {formula}. The result is checked against the underlying 100 transaction records.', tolerance=0.02 if isinstance(value, (int, float)) else 0, hints=[f'The result belongs in {cell}.', f'Try {formula}.']))
    return cells, 19, details, ['SUM', 'AVERAGE', 'MAX', 'MIN', 'COUNTIF', 'SUMIF', 'XLOOKUP', 'IF', 'Revenue analysis', 'Profit margin']


def finance_data():
    rng = random.Random(5102)
    rows = []
    revenue_total = expense_total = cogs_total = 0
    monthly = defaultdict(int)
    budget_revenue = 0
    operating_expenses = []
    for i in range(100):
        month = i % 12 + 1
        department = ('Retail', 'Online', 'Wholesale', 'Services')[i % 4]
        revenue = rng.randint(18_000, 64_000)
        cogs = round(revenue * rng.uniform(.34, .62), 2)
        opex = round(rng.randint(2_500, 11_000), 2)
        budget = round(revenue * rng.uniform(.90, 1.12), 2)
        budget_revenue += budget
        revenue_total += revenue
        expense_total += cogs + opex
        cogs_total += cogs
        operating_expenses.append(opex)
        monthly[month] += revenue
        rows.append([f'2026-{month:02d}', department, revenue, cogs, opex, budget, round(budget * .45, 2)])
    cells = make_cells(['Month', 'Business unit', 'Revenue (€)', 'Cost of goods (€)', 'Operating expense (€)', 'Budget revenue (€)', 'Budget expense (€)'], rows)
    months = sorted(monthly)
    for i, month in enumerate(months, 2):
        cells[f'J{i}'] = f'2026-{month:02d}'
        cells[f'K{i}'] = monthly[month]
    net_profit = revenue_total - expense_total
    gross_profit = revenue_total - cogs_total
    variance = revenue_total - budget_revenue
    growth = (monthly[12] - monthly[11]) / monthly[11]
    expected = [revenue_total, round(expense_total, 2), round(gross_profit, 2), round(net_profit, 2), round(net_profit / revenue_total, 6), 'Above budget' if variance >= 0 else 'Below budget', round(variance, 2), max(operating_expenses), round(growth, 6), 'Healthy margin' if net_profit / revenue_total >= .1 else 'Review margin']
    formulae = [
        '=SUM(C2:C101)', '=SUM(D2:D101,E2:E101)', '=SUM(C2:C101)-SUM(D2:D101)',
        '=SUM(C2:C101)-SUM(D2:D101,E2:E101)', '=N5/N2',
        '=IF(N2>SUM(F2:F101),"Above budget","Below budget")', '=SUM(C2:C101)-SUM(F2:F101)',
        '=MAX(E2:E101)', '=(K13-K12)/K12', '=IF(N5/N2>=0.1,"Healthy margin","Review margin")',
    ]
    names = ['Calculate total revenue', 'Calculate total expenses', 'Calculate gross profit', 'Calculate net profit', 'Calculate net profit margin', 'Compare actual revenue with budget', 'Calculate revenue variance', 'Find the largest operating expense', 'Calculate month-over-month revenue growth', 'Prepare the monthly financial summary']
    skills = ['SUM', 'SUM', 'Financial modelling', 'Financial modelling', 'Percentage calculations', 'IF', 'Variance calculations', 'MAX', 'Percentage calculations', 'IF']
    instructions = [
        'Sum the Revenue column for all 100 reporting lines.', 'Add cost of goods and operating expenses across all lines.',
        'Calculate gross profit as revenue less cost of goods.', 'Calculate net profit as revenue less cost of goods and operating expenses.',
        'Divide net profit by revenue to calculate the net profit margin.',
        'Compare total actual revenue with the total Budget revenue and return Above budget or Below budget.',
        'Calculate total actual revenue less total budget revenue.',
        'Return the largest single operating expense entry.',
        'Compare the December total in K13 with November in K12; calculate the relative change.',
        'Return Healthy margin when net margin is at least 10%; otherwise return Review margin.',
    ]
    cells.update({'M1': 'Monthly report', 'N1': 'Result'})
    details = [task(name, instruction, i, f'N{i+1}', value, skill, formula, f'This checks the report against the seeded monthly ledger. Formula: {formula}', tolerance=.02 if isinstance(value, (int, float)) else 0) for i, (name, instruction, value, skill, formula) in enumerate(zip(names, instructions, expected, skills, formulae), 1)]
    return cells, 14, details, ['SUM', 'IF', 'Variance analysis', 'Percentage calculations', 'Financial reporting', 'Month-over-month growth']


def accountant_data():
    rng = random.Random(5103)
    rows = []
    recorded_total = expected_total = 0
    duplicate_id = 'AC-70001'
    for i in range(100):
        txn_id = duplicate_id if i in (0, 37) else f'AC-{70001+i:05d}'
        expected = round(rng.uniform(42, 4200), 2)
        recorded = expected if i not in (2, 19, 61) else round(expected + (125.50 if i == 2 else -18.75), 2)
        if i == 15:
            recorded_value = ''
        else:
            recorded_value = recorded
            recorded_total += recorded
        expected_total += expected
        rows.append([txn_id, (date(2026, 9, 1) + timedelta(days=i % 30)).isoformat(), ('Northwind Supplies', 'Alder Office Co.', 'Metro Freight', 'Parkside Services')[i % 4], ('Supplies', 'Travel', 'Freight', 'Services')[i % 4], recorded_value, expected])
    cells = make_cells(['Transaction ID', 'Date', 'Vendor', 'Account', 'Recorded amount (€)', 'Expected amount (€)'], rows)
    total_difference = round(recorded_total - expected_total, 2)
    expected_outputs = [round(recorded_total, 2), 2, 1, 'Match', round(rows[2][4] - rows[2][5], 2), 'Investigate', total_difference, 'Review']
    formulas = [
        '=SUM(E2:E101)', '=COUNTIF(A2:A101,A2)', '=COUNTIF(E2:E101,"")',
        '=IF(E2=F2,"Match","Mismatch")', '=E4-F4', '=IF(E4<>F4,"Investigate","OK")',
        '=SUM(E2:E101)-SUM(F2:F101)', '=IF(N8=0,"Balanced","Review")',
    ]
    names = ['Calculate recorded transaction total', 'Check the repeated transaction ID', 'Count missing recorded amounts', 'Compare the first recorded and expected values', 'Calculate a known discrepancy', 'Flag the discrepant row', 'Calculate the overall reconciliation difference', 'Summarize the reconciliation']
    instructions = [
        'Sum all recorded amounts. Excel SUM ignores blank cells.',
        'Count how often the first transaction ID appears in the ID column.',
        'Count blank cells in the Recorded amount column.',
        'Use IF to compare the first recorded amount with its expected amount.',
        'Calculate the difference between the recorded and expected amount in row 4.',
        'Use IF to return Investigate when the row 4 amounts do not match; otherwise return OK.',
        'Calculate total recorded amounts less total expected amounts.',
        'Return Balanced when the reconciliation difference is zero; otherwise return Review.',
    ]
    skills = ['SUM', 'COUNTIF', 'COUNTIF', 'IF', 'Arithmetic', 'IF', 'Reconciliation', 'IF']
    cells.update({'M1': 'Reconciliation', 'N1': 'Result'})
    details = [task(name, instruction, i, f'N{i+1}', value, skill, formula, f'Enter {formula}. Blank recorded amounts and duplicate IDs are present in the ledger.', tolerance=.02 if isinstance(value, (int, float)) else 0) for i, (name, instruction, value, skill, formula) in enumerate(zip(names, instructions, expected_outputs, skills, formulas), 1)]
    return cells, 14, details, ['IF', 'COUNTIF', 'SUM', 'Transaction reconciliation', 'Duplicate checks', 'Missing-value checks']


def operations_data():
    rng = random.Random(5104)
    products = [('Monitor', 'Electronics', 240), ('Keyboard', 'Electronics', 55), ('Chair', 'Furniture', 180), ('Desk', 'Furniture', 310), ('Notebook pack', 'Supplies', 18), ('Printer paper', 'Supplies', 32), ('Safety vest', 'Safety', 24), ('First-aid kit', 'Safety', 42)]
    rows, categories = [], defaultdict(float)
    stock_total = 0
    reorder_count = 0
    values = []
    for i in range(100):
        name, category, price = products[i % len(products)]
        on_hand = rng.randint(8, 240)
        reorder = rng.randint(30, 75)
        if i == 0:
            on_hand, reorder = 11, 48
        cost = round(price * rng.uniform(.48, .76), 2)
        inventory_value = round(on_hand * cost, 2)
        status = 'Reorder' if on_hand < reorder else 'OK'
        stock_total += on_hand
        reorder_count += status == 'Reorder'
        values.append(inventory_value)
        categories[category] += inventory_value
        rows.append([f'{name} {100+i:03d}', category, on_hand, reorder, cost, ('Harbor Wholesale', 'Northstar Supply', 'Cedar Distribution')[i % 3], ('Berlin', 'Hamburg', 'Munich', 'Leipzig')[i % 4], inventory_value, status])
    cells = make_cells(['Product', 'Category', 'On hand', 'Reorder level', 'Unit cost (€)', 'Supplier', 'Warehouse', 'Inventory value (€)', 'Stock status'], rows)
    for row, category in enumerate(('Electronics', 'Furniture', 'Supplies', 'Safety'), 2):
        cells[f'K{row}'] = category
        cells[f'L{row}'] = round(categories[category], 2)
    expected = [stock_total, reorder_count, round(sum(values), 2), max(categories, key=categories.get), round(stock_total / 100, 2), 'Reorder', 37]
    formulas = [
        '=SUM(C2:C101)', '=COUNTIF(I2:I101,"Reorder")', '=SUM(H2:H101)',
        '=XLOOKUP(MAX(L2:L5),L2:L5,K2:K5,"No match")', '=AVERAGE(C2:C101)',
        '=IF(C2<D2,"Reorder","OK")', '=MAX(D2-C2,0)',
    ]
    names = ['Calculate current inventory', 'Count products below reorder level', 'Calculate total inventory value', 'Find the highest-value inventory category', 'Calculate average stock per item', 'Flag the first low-stock item', 'Calculate the units needed to restock it']
    instructions = [
        'Sum the On hand quantities across the 100 stocked products.',
        'Count products with Reorder in the Stock status column.',
        'Sum inventory value across all items.',
        'Return the category with the highest value using the prepared category summary in K:L.',
        'Calculate the average On hand quantity.',
        'Use IF to return Reorder when row 2 stock is below its reorder level; otherwise return OK.',
        'Calculate how many units the first low-stock item needs to reach its reorder level.',
    ]
    skills = ['SUM', 'COUNTIF', 'SUM', 'XLOOKUP', 'AVERAGE', 'IF', 'Reorder planning']
    cells.update({'M1': 'Inventory review', 'N1': 'Result'})
    details = [task(name, instruction, i, f'N{i+1}', value, skill, formula, f'Enter {formula}. The workbook contains 100 stocked items.', tolerance=.02 if isinstance(value, (int, float)) else 0) for i, (name, instruction, value, skill, formula) in enumerate(zip(names, instructions, expected, skills, formulas), 1)]
    return cells, 14, details, ['IF', 'SUM', 'AVERAGE', 'COUNTIF', 'SUMIF', 'Inventory analysis', 'Reorder planning']


SIMULATION_CONFIG = [
    {
        'path': {'title': 'Data Analyst', 'slug': 'data-analyst', 'difficulty': Difficulty.BEGINNER, 'estimated_minutes': 150, 'access_level': AccessLevel.FREE, 'sort_order': 1, 'required_skills': ['SUM', 'AVERAGE', 'COUNTIF', 'SUMIF', 'XLOOKUP', 'IF'], 'description': 'Clean, analyze, and communicate business data through realistic reporting assignments.'},
        'simulation': {'title': 'Sales Analyst at Nova Retail', 'slug': 'sales-analyst-nova-retail', 'difficulty': Difficulty.INTERMEDIATE, 'access_level': AccessLevel.FREE, 'estimated_minutes': 50, 'company_name': 'Nova Retail', 'role': 'Junior Sales Analyst', 'scenario': 'You are a junior sales analyst at Nova Retail. Your manager gives you 100 sales transactions and asks you to analyze the month’s performance.'},
        'builder': sales_data,
        'description': 'Analyze a month of Nova Retail orders and prepare the sales performance summary requested by your manager.',
        'objectives': ['Calculate sales metrics using formulas', 'Summarize category performance', 'Report profit and margin accurately'],
    },
    {
        'path': {'title': 'Financial Analyst', 'slug': 'financial-analyst', 'difficulty': Difficulty.INTERMEDIATE, 'estimated_minutes': 220, 'access_level': AccessLevel.FREE, 'sort_order': 2, 'required_skills': ['SUM', 'IF', 'Variance analysis', 'Percentage calculations', 'Financial reporting'], 'description': 'Prepare monthly reporting, compare actuals with budget, and explain performance changes.'},
        'simulation': {'title': 'Monthly Finance Review', 'slug': 'financial-analyst-monthly-report', 'difficulty': Difficulty.ADVANCED, 'access_level': AccessLevel.FREE, 'estimated_minutes': 60, 'company_name': 'Northstar Components', 'role': 'Junior Financial Analyst', 'scenario': 'You are a junior financial analyst preparing a monthly company report. Your manager needs actual performance, expenses, budget variance, and month-over-month growth.'},
        'builder': finance_data,
        'description': 'Prepare an actual-versus-budget report from 100 monthly financial ledger entries.',
        'objectives': ['Calculate gross and net profit', 'Measure actual versus budget variance', 'Report month-over-month growth'],
    },
    {
        'path': {'title': 'Accountant', 'slug': 'accountant', 'difficulty': Difficulty.INTERMEDIATE, 'estimated_minutes': 180, 'access_level': AccessLevel.FREE, 'sort_order': 3, 'required_skills': ['IF', 'COUNTIF', 'SUM', 'Transaction reconciliation', 'Duplicate checks'], 'description': 'Reconcile payment records, locate exceptions, and prepare a clear control summary.'},
        'simulation': {'title': 'Month-End Transaction Reconciliation', 'slug': 'accountant-month-end-reconciliation', 'difficulty': Difficulty.INTERMEDIATE, 'access_level': AccessLevel.FREE, 'estimated_minutes': 45, 'company_name': 'Alder & Finch Group', 'role': 'Accounting Associate', 'scenario': 'You are assisting the accounting department with transaction reconciliation. Review 100 payment records, find exceptions, and report the difference.'},
        'builder': accountant_data,
        'description': 'Review a 100-row transaction ledger containing a repeated ID, a missing amount, and amount discrepancies.',
        'objectives': ['Check for duplicate transaction IDs', 'Compare recorded and expected values', 'Summarize reconciliation differences'],
    },
    {
        'path': {'title': 'Operations Specialist', 'slug': 'operations-specialist', 'difficulty': Difficulty.BEGINNER, 'estimated_minutes': 160, 'access_level': AccessLevel.FREE, 'sort_order': 4, 'required_skills': ['IF', 'SUM', 'AVERAGE', 'COUNTIF', 'Inventory analysis', 'Reorder planning'], 'description': 'Monitor inventory levels, quantify stock exposure, and plan replenishment actions.'},
        'simulation': {'title': 'Warehouse Inventory Review', 'slug': 'operations-inventory-review', 'difficulty': Difficulty.BEGINNER, 'access_level': AccessLevel.FREE, 'estimated_minutes': 45, 'company_name': 'Cedar Distribution', 'role': 'Operations Specialist', 'scenario': 'You are an operations analyst responsible for monitoring inventory. Your manager needs a stock review and a clear first reorder action from 100 warehouse items.'},
        'builder': operations_data,
        'description': 'Review 100 inventory records and prepare the key figures for a warehouse replenishment meeting.',
        'objectives': ['Summarize stock and inventory value', 'Identify low-stock products', 'Calculate a restock quantity'],
    },
]


class Command(BaseCommand):
    help = 'Create or update deterministic ExcelGym career paths and business simulations.'

    def handle(self, *args, **options):
        category, _ = ExerciseCategory.objects.get_or_create(
            slug='business-simulations',
            defaults={'name': 'Business simulations', 'difficulty': Difficulty.BEGINNER, 'track': ExerciseCategory.Track.BUSINESS, 'sort_order': 99},
        )
        task_total = row_total = 0
        for config in SIMULATION_CONFIG:
            path, _ = CareerPath.objects.update_or_create(slug=config['path']['slug'], defaults={**config['path'], 'is_published': True})
            sim_data = config['simulation']
            engine_exercise, _ = Exercise.objects.update_or_create(
                slug=f"engine-{sim_data['slug']}",
                defaults={
                    'title': f"Workbook: {sim_data['title']}", 'description': 'Internal spreadsheet model for a business simulation.',
                    'instructions': 'Simulation-managed tasks.', 'difficulty': sim_data['difficulty'], 'category': category,
                    'expected_answers': {'cells': []}, 'explanation': 'Simulation answer validation is managed per task.',
                    'points': 0, 'access_level': AccessLevel.FREE, 'is_published': False,
                },
            )
            cells, column_count, tasks, _skills = config['builder']()
            source_columns = []
            for column in range(1, column_count + 1):
                label = cells.get(f'{column_name(column)}1')
                if not label:
                    break
                source_columns.append((column_name(column), label))
            source_rows = [
                {label: cells.get(f'{column}{row}', '') for column, label in source_columns}
                for row in range(2, 102)
            ]
            simulation, _ = Simulation.objects.update_or_create(
                slug=sim_data['slug'],
                defaults={
                    **sim_data, 'career_path': path, 'description': config['description'],
                    'learning_objectives': config['objectives'], 'engine_exercise': engine_exercise,
                    'is_published': True,
                },
            )
            ExerciseDataset.objects.update_or_create(
                exercise=engine_exercise,
                defaults={
                    'spreadsheet_data': source_rows,
                    'worksheet_configuration': [{'name': 'Operations', 'row_count': max(120, len(cells) // max(column_count, 1) + 10), 'column_count': column_count}],
                    'column_definitions': {'Operations': [{'column': column_name(index), 'label': '', 'width': 125} for index in range(1, column_count+1)]},
                    'initial_cell_values': {'Operations': cells},
                },
            )
            for task_data in tasks:
                SimulationTask.objects.update_or_create(
                    simulation=simulation, order=task_data['order'],
                    defaults={key: value for key, value in task_data.items() if key != 'order'},
                )
            task_total += len(tasks)
            row_total += 100
            self.stdout.write(f"Ready: {path.title} / {simulation.title} ({len(tasks)} tasks, 100 rows)")
        self.stdout.write(self.style.SUCCESS(f'Seeded {len(SIMULATION_CONFIG)} paths, {len(SIMULATION_CONFIG)} simulations, {task_total} tasks, {row_total} dataset rows.'))
