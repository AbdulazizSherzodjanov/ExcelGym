"""Seed a substantial, repeatable ExcelGym learning and practice library.

The command only creates missing content. It never removes or rewrites user
progress, submissions, achievements, subscriptions, or existing simulations.
"""
from datetime import timedelta
from random import Random

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from core.exercise_validation import validate_answers
from core.formula_engine import FormulaEvaluator
from core.gamification import server_date
from core.models import (
    AccessLevel, CareerPath, Category, Course, DailyChallenge, Difficulty,
    Exercise, ExerciseCategory, ExerciseDataset, Lesson, Simulation,
)


CORE_TITLES = {
    Difficulty.BEGINNER: [
        'Introduction to Excel', 'Understanding workbooks and worksheets', 'Rows, columns and cells',
        'Cell references', 'Formatting cells', 'Basic formulas', 'SUM', 'AVERAGE', 'MIN and MAX',
        'Excel interface and ribbon', 'Create and save workbooks', 'Organize worksheet tabs',
        'Select cells and ranges', 'Enter data accurately', 'Edit cell contents', 'Copy, cut and paste',
        'Use the Fill Handle', 'Relative references',
        'Absolute references', 'Mixed references', 'Number formats', 'Enter and display dates',
        'Work with percentages', 'Currency formats for reports', 'Sort a table safely',
        'Filter a business list', 'Freeze panes for long lists', 'Format data as an Excel Table',
        'Basic arithmetic with cell references', 'Order of operations and parentheses', 'COUNT and COUNTA',
        'IFERROR for missing results', 'ROUND', 'ROUNDUP', 'ROUNDDOWN', 'COUNTIF', 'SUMIF',
        'AVERAGEIF', 'Build a basic chart', 'Clean inconsistent text',
    ],
    Difficulty.INTERMEDIATE: [
        'IF', 'AND and OR', 'COUNTIF and COUNTIFS', 'SUMIF and SUMIFS', 'VLOOKUP', 'XLOOKUP',
        'Text functions', 'Date functions', 'Sorting and filtering', 'AVERAGEIFS', 'Nested IF with clear outcomes',
        'IFS for multiple categories', 'Exact and approximate lookup', 'Audit a VLOOKUP result', 'INDEX',
        'MATCH with exact match', 'Combine INDEX and MATCH', 'Two-way lookup with INDEX and MATCH',
        'Extract text with LEFT RIGHT and MID', 'Measure text with LEN', 'Normalize text with TRIM',
        'Remove nonprinting characters with CLEAN', 'Replace text with SUBSTITUTE', 'FIND and SEARCH',
        'Join text with CONCAT', 'Join lists with TEXTJOIN', 'TODAY and NOW', 'YEAR MONTH and DAY',
        'EOMONTH for period ends', 'Calculate date intervals', 'Conditional formatting rules',
        'Excel Tables and expanding ranges', 'Structured references', 'Data validation rules',
        'Create dependable drop-down lists', 'Remove duplicates with a review step', 'Split fields with Text to Columns',
        'Flash Fill and pattern checks', 'Build a PivotTable summary', 'Refresh and change a PivotTable',
        'Create a PivotChart', 'Lay out a basic dashboard', 'Calculate business KPIs',
        'Clean data from multiple files', 'Handle formula errors clearly', 'Use named ranges carefully',
        'Troubleshoot lookup mismatches', 'Audit formula dependencies', 'Organize a multi-sheet workbook',
        'SUMIFS with date and category criteria',
    ],
    Difficulty.ADVANCED: [
        'INDEX and MATCH', 'Pivot Tables', 'Conditional formatting', 'Data validation', 'Advanced formulas',
        'Data analysis', 'Advanced XLOOKUP search modes', 'Robust INDEX and MATCH lookups',
        'Dynamic arrays and spill ranges', 'FILTER for record selection', 'SORT and SORTBY', 'UNIQUE lists',
        'SEQUENCE for generated series', 'LET for readable calculations', 'Build complex IF logic safely',
        'Advanced SUMIFS analysis', 'Advanced COUNTIFS analysis', 'Analyze multiple conditions',
        'Array formula concepts and compatibility', 'Advanced text parsing', 'Analyze dates across periods',
        'Financial calculations and sign conventions', 'Forecast with explicit assumptions',
        'Scenario analysis with input tables', 'What-if analysis workflow', 'Use Goal Seek responsibly',
        'One-variable and two-variable data tables', 'PivotTable calculated fields',
        'Advanced PivotTable layouts', 'Dashboard architecture', 'Interactive dashboards with controls',
        'Design KPI dashboards', 'Choose charts for the question', 'Dynamic chart ranges',
        'Data visualization for comparison and trend', 'Error-proof a financial model', 'Trace and audit formulas',
        'Optimize large worksheets', 'Improve workbook calculation performance', 'Repeatable data-cleaning workflows',
        'Reporting automation concepts', 'Power Query concepts and refresh steps', 'Import structured data',
        'Transform columns and types', 'Combine tables with append', 'Remove duplicates with key rules',
        'Merge queries on reliable keys', 'Build refreshable reports', 'Management reporting analysis',
        'Tell a decision-focused data story',
    ],
    Difficulty.PROFESSIONAL: [
        'Financial modelling', 'Sales analysis', 'Business reporting', 'Budget management', 'Excel dashboards',
        'Power Query', 'Build a three-statement model structure', 'Create a driver-based budget model',
        'Forecast revenue by volume and price', 'Forecast operating expenses by driver',
        'Analyze contribution and profitability', 'Explain actual-to-budget variance',
        'Prepare a monthly reporting pack', 'Build a management dashboard', 'Create a sales performance report',
        'Analyze customer value and retention', 'Review inventory exposure and turns',
        'Structure financial statements in a workbook', 'Reconcile cash flow movements',
        'Define and govern KPI reporting', 'Measure business performance consistently',
        'Cohort analysis in Excel', 'Customer retention analysis', 'Analyze a sales funnel',
        'Assess product performance', 'Compare regional performance', 'Build a workforce report',
        'Analyze staffing and capacity', 'Add data quality controls', 'Reconcile source and report totals',
        'Design audit-ready spreadsheets', 'Add spreadsheet controls and review checks',
        'Document a model for handover', 'Format a professional workbook', 'Build executive dashboards',
        'Create reusable reporting templates', 'Manage large workbooks safely', 'Protect sensitive spreadsheet data',
        'Collaborate on reporting workflows', 'Complete an end-to-end business case study',
    ],
}


CAREER_TITLES = {
    'data-analyst': [
        'Adopt an analyst mindset', 'Inspect a new dataset', 'Clean inconsistent categories', 'Profile missing data',
        'Find and resolve duplicate records', 'Validate fields against business rules', 'Choose formulas for analysis',
        'Select a lookup strategy', 'Calculate metrics with conditions', 'Build an analysis PivotTable',
        'Summarize results for stakeholders', 'Define and calculate KPIs', 'Analyze sales performance',
        'Compare customer segments', 'Evaluate product mix', 'Compare regional results', 'Measure trend over time',
        'Calculate month-over-month change', 'Design an analyst dashboard', 'Choose clear data visualizations',
        'Translate a business question into analysis', 'Turn findings into evidence-based insights',
        'Complete an analyst case study', 'Practice Excel analyst interview tasks', 'Deliver a final analyst project',
    ],
    'financial-analyst': [
        'Structure financial data for analysis', 'Analyze revenue by source', 'Separate direct and indirect costs',
        'Calculate gross profit', 'Review operating expenses', 'Interpret EBITDA carefully', 'Calculate net profit',
        'Compare margins consistently', 'Build a monthly budget', 'Compare actuals with budget',
        'Explain favorable and unfavorable variances', 'Build a forecast with documented drivers',
        'Prepare a monthly finance report', 'Select financial KPIs', 'Reconcile cash flow movements',
        'Link financial statement schedules', 'Build scenario cases', 'Run sensitivity analysis',
        'Forecast revenue by volume and price', 'Forecast expenses by operational drivers',
        'Build a profit forecast', 'Prepare management commentary', 'Build a finance dashboard',
        'Complete a financial analysis case study', 'Deliver a financial analyst interview task and final project',
    ],
    'accountant': [
        'Structure an accounting workbook', 'Understand debit and credit columns', 'Record transactions consistently',
        'Reconcile two transaction lists', 'Prepare a trial balance check', 'Review a general ledger extract',
        'Age accounts receivable', 'Review accounts payable', 'Detect duplicate transaction IDs',
        'Find missing transaction references', 'Investigate amount and sign errors', 'Analyze expense variances',
        'Categorize expenses with controlled labels', 'Reconcile recorded and reported revenue',
        'Apply bank reconciliation concepts', 'Build a month-end close checklist',
        'Map ledger data to financial statements', 'Add spreadsheet controls', 'Design audit checks and evidence',
        'Validate accounting input fields', 'Prepare accounting reports', 'Build an accountant dashboard',
        'Complete an accounting reconciliation case study', 'Practice an accountant interview task',
        'Deliver a final accounting project',
    ],
    'operations-specialist': [
        'Inspect operations data and process definitions', 'Measure inventory by location', 'Monitor stock against policy',
        'Calculate reorder points from supplied rules', 'Plan safety stock with explicit assumptions',
        'Compare inventory valuation methods', 'Assess supplier delivery and quality', 'Review warehouse stock accuracy',
        'Analyze order volume and status', 'Measure on-time delivery', 'Track supplier and internal lead time',
        'Compare capacity with demand', 'Measure labor and process productivity', 'Define operational KPIs',
        'Analyze process throughput and bottlenecks', 'Separate fixed and variable operating cost',
        'Detect shortage risk', 'Identify potential overstock', 'Forecast demand from historical periods',
        'Build an operations dashboard', 'Prepare operations management reporting',
        'Complete an operations case study', 'Practice an operations analyst interview task',
        'Plan an operations improvement project', 'Deliver a final operations analysis project',
    ],
}


COURSE_CONFIG = {
    Difficulty.BEGINNER: ('excel-foundations', 'Excel Foundations', 'Foundations', AccessLevel.FREE, 1, 'Build confident spreadsheet habits, understand references, and create reliable first calculations.'),
    Difficulty.INTERMEDIATE: ('formulas-functions', 'Formulas & Functions', 'Formulas & Functions', AccessLevel.FREE, 2, 'Apply formulas, lookup methods, data tools, and repeatable workbook practices.'),
    Difficulty.ADVANCED: ('data-analysis', 'Data & Analysis', 'Data & Analysis', AccessLevel.FREE, 3, 'Analyze larger datasets, build robust models, and communicate reliable findings.'),
    Difficulty.PROFESSIONAL: ('business-workflows', 'Business Workflows', 'Business', AccessLevel.FREE, 4, 'Apply Excel to finance, operations, sales reporting, and decision-ready workplace deliverables.'),
}


GUIDES = {
    'errorhandling': ('IFERROR evaluates an expression and returns the original result when no error occurs. If the expression returns an error, it returns the fallback value you provide. Choose a fallback that is honest: a blank or a review label can be safer than zero when zero would be interpreted as a real result.', 'IFERROR can hide a broken reference or invalid source value; investigate why the error occurred before masking it.', '=IFERROR(B2/C2,"Review")'),
    'lookup': ('A lookup connects a key in one list to a related value in another. First confirm that the key is unique enough for the business question, then align the lookup and return ranges and decide how missing keys should be reported.', 'Check for leading/trailing spaces, duplicate keys, and inconsistent data types before trusting a match.', '=XLOOKUP(A2,E2:E100,F2:F100,"Not found")'),
    'criteria': ('Criteria functions calculate only rows whose labels or values meet stated conditions. Define the eligible population first, keep criteria ranges aligned row-for-row, and reconcile the result against a broader total.', 'A mismatched range size or ambiguous criterion can silently produce a misleading subtotal.', '=SUMIFS(D2:D100,B2:B100,"North",C2:C100,"Complete")'),
    'aggregate': ('Aggregation reduces a set of observations to a measure such as a total, average, minimum, maximum, or count. Choose the measure that answers the business question and inspect how blanks, text, and zero values are treated.', 'An average can hide skew and subgroup differences; check the distribution before presenting it as typical.' , '=SUM(B2:B100)'),
    'logic': ('Logical formulas turn a clearly defined rule into a result. Write the rule in plain language first, test boundary values, and make the outcome labels specific enough that a reviewer can act on them.', 'Check both sides of each threshold, including values exactly equal to the boundary.', '=IF(B2>=1000,"Review","Within limit")'),
    'text': ('Text tools standardize or extract parts of labels so records can be grouped and matched consistently. Keep the original field, create a cleaned helper field, and inspect edge cases such as extra spaces, missing delimiters, and mixed case.', 'Cleaning text can merge distinct business labels; compare the cleaned categories with the source before replacing them.' , '=TRIM(A2)'),
    'date': ('Date analysis depends on storing valid Excel date values and defining the reporting calendar. Confirm whether periods are calendar months, fiscal periods, or rolling windows before grouping or comparing records.', 'Text that looks like a date may not behave as a date; verify sorting and calculations on a small sample.' , '=EOMONTH(A2,0)'),
    'reference': ('References control how a formula behaves when it is copied. Keep changing inputs relative and shared assumptions absolute or mixed, then copy the formula into a small test range and inspect the adjusted references.', 'A copied formula can look plausible while pointing at the wrong row or assumption; spot-check the first, middle, and last rows.' , '=B2*$F$1'),
    'sort': ('Sorting and filtering help inspect a list without changing the underlying records. Sort the complete table, preserve the header row, and clear filters after analysis so hidden records are not mistaken for deleted records.', 'Sorting one column by itself can detach values from their records; use a Table or expand the selection.' , ''),
    'table': ('An Excel Table gives a dataset a header row, filter controls, and an expanding structured range. Tables make recurring workbooks easier to extend, but confirm that formulas, totals, and PivotTable sources include new records.', 'Blank rows and merged headers can split a source into multiple regions and disrupt analysis.' , ''),
    'pivot': ('A PivotTable summarizes fields without manually writing a total for every group. Start with one record per row and one field per column, place categories in Rows and numeric measures in Values, and verify the aggregation type.', 'A numeric field may default to Count when imported as text; inspect the summary and source data types.' , ''),
    'chart': ('A chart should make a comparison, trend, or composition easier to understand. Choose the chart after defining the message, label the period and units, and keep the scale and category order honest.', 'Avoid using a pie chart for many categories or a truncated axis that exaggerates small differences.' , ''),
    'dashboard': ('A useful dashboard begins with a specific audience and a small set of decisions. Define each KPI, show its period and unit, provide a comparison or target, and keep the underlying calculations traceable.', 'Do not combine metrics with different periods or definitions without making that difference visible.' , ''),
    'finance': ('Financial analysis relies on consistent periods, signs, units, and definitions. Separate assumptions from outputs, show how a measure is built, and reconcile totals to the underlying schedule before explaining a change.', 'A percentage change from a zero or negative base needs special treatment and clear explanation.' , '=IFERROR((C2-B2)/B2,0)'),
    'variance': ('Variance analysis compares actual results with a clearly defined baseline such as budget or prior period. Calculate both the absolute difference and, when meaningful, the relative difference; explain the driver rather than treating the number as the explanation.', 'State the sign convention so favorable and unfavorable variances are not reversed.' , '=C2-B2'),
    'forecast': ('A forecast extends explicit assumptions into future periods. Separate actuals from forecast values, document drivers, avoid presenting a forecast as certainty, and compare later actual results with the assumptions that produced it.', 'A trend alone may not represent seasonality, price changes, capacity limits, or one-off events.' , '=B2*(1+C2)'),
    'inventory': ('Inventory decisions balance availability, cash tied up in stock, and replenishment lead time. Define the unit of measure and location, compare stock with policy thresholds, and investigate exceptions before changing orders.', 'Do not compare quantities across products with different pack sizes or units without conversion.' , '=E2*H2'),
    'reconcile': ('Reconciliation compares two independently maintained records using stable keys and explicit tolerances. Match records, classify unmatched and mismatched items, and keep an exception list so a zero net difference does not hide offsetting errors.', 'Matching only on amount can pair unrelated transactions; use an appropriate reference key and date context.' , '=F2-G2'),
    'quality': ('Data quality checks make assumptions visible before analysis. Inspect completeness, uniqueness, validity, consistency, and plausible ranges; record the count of exceptions and resolve or disclose them before reporting.', 'Removing an unusual value without investigation can erase a real event or control issue.' , ''),
    'reporting': ('A professional report defines the metric, reporting period, source, and intended reader. Keep data preparation separate from presentation, label estimates and actuals, and make the path from source to conclusion reviewable.', 'A polished chart does not compensate for an undefined measure or incomplete period.' , ''),
    'model': ('A maintainable model separates inputs, calculations, and outputs. Use consistent units and time columns, centralize assumptions, add independent checks, and document ownership and refresh steps.', 'Avoid embedding changing assumptions in many formulas; centralize them and label their source.' , ''),
    'powerquery': ('Power Query records repeatable import and transformation steps. Preserve the source, set data types deliberately, name steps clearly, and test refreshes when source columns or file locations change.', 'A successful refresh does not prove that the transformation still represents the intended business rule.' , ''),
    'operations': ('Operations analysis connects records to service, capacity, quality, and cost decisions. Define the process boundary and units first, then compare performance by location, product, supplier, and period.', 'Averages can conceal bottlenecks and high-variance groups; pair them with distribution or exception checks.' , ''),
    'accounting': ('Accounting workbooks need traceable inputs, consistent debit/credit signs, reconciled totals, and review evidence. Preserve source transaction identifiers and distinguish a balancing check from proof that every entry is correct.', 'A balanced total can still contain offsetting errors or misclassified transactions.' , ''),
    'analysis': ('Strong analysis starts with a decision question, verifies the dataset, selects a relevant measure, and compares like-for-like groups or periods. Test whether the conclusion changes under a reasonable alternative assumption.', 'A pattern or correlation alone does not establish a causal explanation.' , ''),
}


def guide_for(title):
    text = title.casefold()
    rules = [
        (('iferror', 'formula errors', 'error handling'), 'errorhandling'),
        (('lookup', 'xlookup', 'vlookup', 'index and match', 'index/match', 'match '), 'lookup'),
        (('sumif', 'countif', 'averageif', 'criteria'), 'criteria'),
        (('sum', 'average', 'min and max', 'count and counta', 'aggregation'), 'aggregate'),
        ((' if ', 'ifs', 'logical', 'and and or', 'classify'), 'logic'),
        (('text', 'concat', 'trim', 'clean', 'substitute', 'find', 'search', 'flash fill'), 'text'),
        (('date', 'today', 'now', 'year', 'month', 'day', 'eomonth', 'period end'), 'date'),
        (('reference', 'fill handle', 'cell references', 'absolute', 'relative', 'mixed'), 'reference'),
        (('sort', 'filter', 'freeze pane'), 'sort'),
        (('table', 'structured reference'), 'table'),
        (('pivot',), 'pivot'), (('chart', 'visualization'), 'chart'), (('dashboard',), 'dashboard'),
        (('variance', 'actual-to-budget'), 'variance'), (('forecast', 'forecasting'), 'forecast'),
        (('inventory', 'stock', 'reorder', 'warehouse'), 'inventory'),
        (('reconcil', 'trial balance', 'ledger', 'debit', 'credit', 'account', 'audit', 'month-end'), 'accounting'),
        (('power query', 'query', 'import structured', 'transform columns', 'append', 'merge'), 'powerquery'),
        (('quality', 'duplicate', 'missing', 'validate', 'clean', 'data cleaning', 'data validation'), 'quality'),
        (('model', 'financial statement', 'budget', 'profit', 'margin', 'cash flow', 'ebitda', 'expense', 'revenue'), 'finance'),
        (('operations', 'capacity', 'supplier', 'delivery', 'productivity', 'process', 'throughput'), 'operations'),
        (('report', 'management', 'executive', 'workforce', 'template', 'collaborat'), 'reporting'),
    ]
    for keywords, key in rules:
        if any(word in text for word in keywords):
            return key
    if any(word in text for word in ('analyst', 'insight', 'customer', 'sales', 'regional', 'trend', 'cohort', 'funnel', 'product')):
        return 'analysis'
    if any(word in text for word in ('scenario', 'sensitivity', 'what-if', 'goal seek', 'data table', 'dynamic array', 'filter for', 'sortby', 'unique lists', 'sequence', 'let ')):
        return 'model'
    if any(word in text for word in ('format', 'workbook', 'worksheet', 'cell', 'ribbon', 'paste', 'select', 'enter data', 'arithmetic', 'formula', 'round', 'basic')):
        return 'model'
    return 'analysis'


def lesson_defaults(title, difficulty, order, access, career=None):
    guide_key = guide_for(title)
    concept, caution, formula = GUIDES[guide_key]
    if title == 'Exact and approximate lookup':
        concept = 'Choose the match behavior deliberately. Exact lookup is appropriate for identifiers such as order IDs. Approximate lookup is useful for bands such as commission rates, but the first lookup column must be sorted ascending for VLOOKUP with TRUE (or omitted range_lookup). Test values below, on, between, and above the band boundaries.'
        caution = 'VLOOKUP with TRUE assumes the first table column is sorted ascending; unsorted data can return an incorrect approximate match.'
    elif title == 'Two-way lookup with INDEX and MATCH':
        concept = 'A two-way lookup uses one MATCH to find the row and another MATCH to find the column, then INDEX returns their intersection. Use exact match mode 0 for both header and row keys, and verify that the lookup ranges align with the INDEX matrix.'
        caution = 'A row or column MATCH range that does not align with the INDEX matrix can return the wrong intersection or an error.'
    role = f' in the {career.title} workflow' if career else ''
    introduction = f'Apply {title.lower()} to a defined business question{role}, with checks that make the result reviewable.'
    content = (
        f'Purpose\n{concept}\n\n'
        f'Workflow\n1. State the question and define the rows, period, units, and business rule.\n'
        f'2. Inspect the source fields and confirm that each row represents the intended record.\n'
        f'3. Apply {title} to the relevant fields, keeping assumptions and criteria visible.\n'
        f'4. Reconcile the result to a small manual sample or an independent total.\n'
        f'5. Record the definition, exceptions, and next action alongside the output.\n\n'
        f'Workplace application\nUse this approach when preparing {title.lower()} for a recurring report. Keep the source extract unchanged, calculate in a clearly labeled analysis area, and make the reporting period and units visible so another analyst can reproduce the result.\n\n'
        f'Quality check\n{caution} Compare the result with the source population before sharing it.'
    )
    objectives = [
        f'Explain when {title.lower()} is useful and what question it answers.',
        'Apply a repeatable workflow to realistic business data.',
        'Check assumptions and communicate an interpretable result.',
    ]
    examples = []
    if formula:
        examples.append({
            'title': f'{title} example',
            'description': f'On a prepared worksheet, apply this pattern to the relevant fields and verify the output against the source records. Function availability depends on the Excel version where applicable.',
            'formula': formula,
            'result': '',
            'explanation': concept,
        })
    practical = [{
        'title': 'Workplace application',
        'description': f'You have a business extract with a defined reporting period. Use {title.lower()} to produce one decision-ready output, then document the definition and one independent check.',
        'formula': formula,
    }]
    examples = lesson_examples(title, examples)
    mistakes = [caution, 'Presenting a result without its period, unit, source, or inclusion rule.', 'Replacing source data before keeping a recoverable, clearly named copy.']
    return {
        'title': title,
        'slug': slugify(title),
        'introduction': introduction,
        'learning_objectives': objectives,
        'content': content,
        'formula_examples': examples,
        'practical_examples': practical,
        'common_mistakes': mistakes,
        'order': order,
        'estimated_minutes': 7 if difficulty == Difficulty.BEGINNER else 10 if difficulty == Difficulty.INTERMEDIATE else 13 if difficulty == Difficulty.ADVANCED else 15,
        'access_level': access,
        'career_path': career,
    }


def lesson_formula(title):
    text = title.casefold()
    if any(term in text for term in ('text to columns', 'flash fill', 'pivot', 'chart', 'dashboard', 'format', 'freeze pane', 'paste', 'sort ', 'filter ', 'validation', 'workbook', 'worksheet', 'ribbon', 'collaborat', 'template', 'power query', 'visualization')):
        return ''
    specific = [
        (('roundup',), '=ROUNDUP(B2,0)'), (('rounddown',), '=ROUNDDOWN(B2,0)'),
        (('round',), '=ROUND(B2,2)'), (('countifs',), '=COUNTIFS(B2:B100,"North",C2:C100,"Complete")'),
        (('sumifs',), '=SUMIFS(D2:D100,B2:B100,"North",C2:C100,"Complete")'),
        (('averageifs',), '=AVERAGEIFS(D2:D100,B2:B100,"North",C2:C100,"Complete")'),
        (('averageif',), '=AVERAGEIF(B2:B100,"North",D2:D100)'),
        (('sumif',), '=SUMIF(B2:B100,"North",D2:D100)'),
        (('countif',), '=COUNTIF(B2:B100,"Complete")'),
        (('xlookup',), '=XLOOKUP(A2,E2:E100,F2:F100,"Not found")'),
        (('vlookup',), '=VLOOKUP(A2,E2:F100,2,FALSE)'),
        (('two-way lookup',), '=INDEX(B2:G100,MATCH(A2,A2:A100,0),MATCH(B1,B1:G1,0))'),
        (('exact and approximate', 'approximate lookup'), '=VLOOKUP(A2,E2:F100,2,TRUE)'),
        (('index and match', 'index/match', 'index + match'), '=INDEX(F2:F100,MATCH(A2,E2:E100,0))'),
        (('index',), '=INDEX(B2:B100,3)'), (('match',), '=MATCH(A2,E2:E100,0)'),
        (('left', 'right', 'mid'), '=LEFT(A2,3)'), (('len',), '=LEN(A2)'),
        (('trim',), '=TRIM(A2)'), (('clean',), '=CLEAN(A2)'),
        (('substitute',), '=SUBSTITUTE(A2,"-"," ")'), (('find',), '=FIND("-",A2)'),
        (('search',), '=SEARCH("west",A2)'), (('concat',), '=CONCAT(A2," ",B2)'),
        (('textjoin',), '=TEXTJOIN(", ",TRUE,A2:A5)'),
        (('today and now',), '=TODAY()'), (('today',), '=TODAY()'), (('now',), '=NOW()'),
        (('year',), '=YEAR(A2)'), (('month',), '=MONTH(A2)'), (('day',), '=DAY(A2)'),
        (('eomonth',), '=EOMONTH(A2,0)'), (('date interval', 'date intervals'), '=B2-A2'),
        (('iferror',), '=IFERROR(B2/C2,"Review")'), (('and and or',), '=IF(AND(B2>0,C2="Active"),"Keep","Review")'),
        (('ifs',), '=IFS(B2>=90,"High",B2>=70,"Medium",TRUE,"Low")'),
        (('if ', 'nested if', 'logical'), '=IF(B2>=1000,"Review","Within limit")'),
        (('structured reference',), '=SUM(Orders[Revenue])'),
        (('filter for',), '=FILTER(A2:D100,D2:D100="West","No matches")'),
        (('sortby',), '=SORTBY(A2:D100,D2:D100,1)'), (('sort and sortby',), '=SORT(A2:D100,2,1)'),
        (('unique',), '=UNIQUE(B2:B100)'), (('sequence',), '=SEQUENCE(12)'),
        (('let ',), '=LET(net,C2-D2,net/C2)'),
        (('sumifs',), '=SUMIFS(D2:D100,B2:B100,"North",C2:C100,"Complete")'),
    ]
    for needles, formula in specific:
        if any(needle in text for needle in needles):
            return formula
    if 'sumif' in text: return '=SUMIF(B2:B100,"North",D2:D100)'
    if 'average' in text: return '=AVERAGE(B2:B100)'
    if 'sum' in text: return '=SUM(B2:B100)'
    if 'count' in text: return '=COUNT(B2:B100)'
    return GUIDES[guide_for(title)][2]


def lesson_examples(title, examples):
    if title == 'COUNT and COUNTA':
        return [
            {'title':'Count numeric entries','description':'Use COUNT when the field should contain numbers, such as recorded amounts. Text and blank cells in a referenced range are ignored.','formula':'=COUNT(B2:B100)','result':'','explanation':'COUNT counts numeric values.'},
            {'title':'Count populated identifiers','description':'Use COUNTA to count non-empty cells in an identifier field. Review formulas returning empty text separately when completeness matters.','formula':'=COUNTA(A2:A100)','result':'','explanation':'COUNTA counts non-empty cells, including text.'},
        ]
    if title == 'Extract text with LEFT RIGHT and MID':
        return [
            {'title':'Take characters from the start','description':'Extract a three-character prefix such as a department code.','formula':'=LEFT(A2,3)','result':'','explanation':'LEFT returns characters from the beginning of the text.'},
            {'title':'Take characters from the end','description':'Extract the final four characters of a reference.','formula':'=RIGHT(A2,4)','result':'','explanation':'RIGHT returns characters from the end of the text.'},
            {'title':'Take characters from a position','description':'Extract four characters starting at position three.','formula':'=MID(A2,3,4)','result':'','explanation':'MID uses a starting position and a character count.'},
        ]
    if title == 'YEAR MONTH and DAY':
        return [
            {'title':'Get the calendar year','description':'A2 contains a valid Excel date.','formula':'=YEAR(A2)','result':'','explanation':'YEAR returns the year component of a date.'},
            {'title':'Get the calendar month','description':'A2 contains a valid Excel date.','formula':'=MONTH(A2)','result':'','explanation':'MONTH returns a number from 1 through 12.'},
            {'title':'Get the day of month','description':'A2 contains a valid Excel date.','formula':'=DAY(A2)','result':'','explanation':'DAY returns the day component of a date.'},
        ]
    if title == 'Exact and approximate lookup':
        return [
            {'title':'Exact key match','description':'XLOOKUP uses exact matching by default for an identifier lookup.','formula':'=XLOOKUP(A2,E2:E100,F2:F100,"Not found")','result':'','explanation':'Exact matching avoids treating a nearby identifier as the requested key.'},
            {'title':'Approximate band match','description':'For VLOOKUP with TRUE, the first table column must be sorted in ascending order. The formula returns the appropriate lower band for a sorted threshold table.','formula':'=VLOOKUP(A2,E2:F100,2,TRUE)','result':'','explanation':'Approximate match is appropriate for ordered bands, not unsorted identifiers.'},
        ]
    return examples


def repair_known_lesson_examples(lesson, title, examples):
    old_formula = {
        'COUNT and COUNTA':'=COUNT(B2:B100)',
        'Extract text with LEFT RIGHT and MID':'=LEFT(A2,3)',
        'YEAR MONTH and DAY':'=YEAR(A2)',
        'Exact and approximate lookup':'=XLOOKUP(A2,E2:E100,F2:F100,"Not found")',
        'Two-way lookup with INDEX and MATCH':'=INDEX(F2:F100,MATCH(A2,E2:E100,0))',
    }.get(title)
    if old_formula and len(lesson.formula_examples) == 1 and lesson.formula_examples[0].get('formula') == old_formula:
        lesson.formula_examples = examples
        if title in ('Exact and approximate lookup', 'Two-way lookup with INDEX and MATCH'):
            regenerated = lesson_defaults(title, lesson.course.difficulty, lesson.order, lesson.access_level, lesson.career_path)
            lesson.content = regenerated['content']
            lesson.common_mistakes = regenerated['common_mistakes']
            lesson.introduction = regenerated['introduction']
        lesson.save(update_fields=('formula_examples','content','common_mistakes','introduction'))


def scenario_dataset(domain, seed):
    rng = Random(seed)
    if domain == 'sales':
        headers = ['Order ID', 'Date', 'Customer', 'Region', 'Product', 'Category', 'Units', 'Unit Price (€)', 'Revenue (€)', 'Cost (€)', 'Profit (€)', 'Status']
        customers = ['Alder & Finch', 'Northwind Supply', 'Cedar Grove Retail', 'Meridian Office', 'Pine & Row', 'Harborline Group', 'Summit Works', 'Oakfield Stores']
        regions = ['North', 'South', 'East', 'West', 'Central']
        products = [('Ergo Chair', 'Furniture'), ('USB-C Dock', 'Accessories'), ('LED Task Light', 'Lighting'), ('Monitor Arm', 'Furniture'), ('Wireless Keyboard', 'Accessories'), ('Storage Cabinet', 'Furniture')]
        rows = []
        for i in range(8):
            units, price = rng.randint(2, 28), rng.choice([19.5, 34.0, 59.0, 125.0, 245.0, 410.0])
            revenue = round(units * price, 2); cost = round(revenue * rng.uniform(.48, .78), 2)
            status = ['Complete', 'Complete', 'Pending', 'Returned'][rng.randrange(4)]
            product, category = products[rng.randrange(len(products))]
            rows.append([f'EG-{seed % 9000:04d}-{i+1:03d}', f'2026-{(i % 9)+1:02d}-{(i*3 % 27)+1:02d}', customers[(i+seed) % len(customers)], regions[(i*2+seed) % len(regions)], product, category, units, price, revenue, cost, round(revenue-cost, 2), status])
        cols = {'metric':'I','sum':'I','average':'I','min':'I','max':'I','count':'G','group':'D','category':'F','status':'L','arithmetic':'G2*H2','lookup_key':'E','lookup_value':'H','variance':'I','baseline':'J','actual':'I','budget':'J','value':'I','cost':'J','profit':'K','quantity':'G','unit':'H'}
    elif domain == 'finance':
        headers = ['Month', 'Department', 'Revenue (€)', 'COGS (€)', 'Payroll (€)', 'Marketing (€)', 'Other expense (€)', 'Budget (€)', 'Actual (€)', 'Status']
        depts = ['Retail', 'Services', 'Online', 'Wholesale', 'Support']
        rows = []
        for i in range(8):
            revenue = rng.randrange(18000, 95000, 250)
            cogs = round(revenue*rng.uniform(.30,.56),2); payroll=round(revenue*rng.uniform(.10,.22),2); marketing=round(revenue*rng.uniform(.02,.10),2); other=round(revenue*rng.uniform(.01,.07),2)
            budget=round(revenue*rng.uniform(.91,1.09),2); actual=revenue
            rows.append([f'2026-{(i % 12)+1:02d}', depts[(i+seed)%len(depts)], revenue, cogs, payroll, marketing, other, budget, actual, 'On plan' if actual>=budget else 'Below plan'])
        cols = {'metric':'C','sum':'C','average':'C','min':'C','max':'C','count':'C','group':'B','category':'B','status':'J','arithmetic':'C2-D2','lookup_key':'B','lookup_value':'I','variance':'I','baseline':'H','actual':'I','budget':'H','value':'I','cost':'D','profit':'C','quantity':'C','unit':'H'}
    elif domain == 'operations':
        headers = ['SKU', 'Product', 'Warehouse', 'Supplier', 'On hand', 'Reorder level', 'Units sold', 'Unit cost (€)', 'Stock value (€)', 'Reorder value (€)', 'Status']
        products = ['Cable Organizer', 'Desk Riser', 'Packing Carton', 'Label Printer', 'Safety Glove Set', 'Thermal Roll', 'Storage Tote', 'Barcode Scanner']
        warehouses = ['Berlin DC', 'Leipzig Hub', 'Hamburg DC', 'Munich Hub']
        suppliers = ['Cedar Distribution', 'Meridian Components', 'Northstar Supply', 'Alder Logistics']
        rows=[]
        for i in range(8):
            stock=rng.randint(18,450); reorder=rng.randint(35,140); sold=rng.randint(12,220); unit_cost=rng.choice([1.8,4.25,8.5,17.0,32.0,85.0])
            rows.append([f'SKU-{seed%7000:04d}-{i+1:03d}',products[(i+seed)%len(products)],warehouses[(i*3+seed)%len(warehouses)],suppliers[(i+seed)%len(suppliers)],stock,reorder,sold,unit_cost,round(stock*unit_cost,2),round(reorder*unit_cost,2),'Reorder' if stock<reorder else 'Sufficient'])
        cols={'metric':'I','sum':'I','average':'E','min':'E','max':'E','count':'E','group':'C','category':'C','status':'K','arithmetic':'E2*H2','lookup_key':'B','lookup_value':'H','variance':'I','baseline':'J','actual':'I','budget':'J','value':'I','cost':'J','profit':'I','quantity':'E','unit':'H'}
    else:
        headers=['Transaction ID','Date','Account','Debit (€)','Credit (€)','Expected (€)','Recorded (€)','Status']
        accounts=['Trade Receivables','Cash at Bank','Office Supplies','Travel Expense','Sales Revenue','Freight Expense']
        rows=[]
        for i in range(8):
            expected=round(rng.randrange(4500,860000,250)/100,2); difference=rng.choice([0,0,0,0,12.5,-8.75,23.0]); recorded=round(expected+difference,2)
            is_debit=i%2==0
            rows.append([f'GL-{seed%8000:04d}-{i+1:03d}',f'2026-{(i%9)+1:02d}-{(i*2%27)+1:02d}',accounts[(i+seed)%len(accounts)],recorded if is_debit else 0,recorded if not is_debit else 0,expected,recorded,'Matched' if recorded==expected else 'Review'])
        cols={'metric':'F','sum':'F','average':'F','min':'F','max':'F','count':'F','group':'C','category':'C','status':'H','arithmetic':'F2-G2','lookup_key':'C','lookup_value':'F','variance':'G','baseline':'F','actual':'G','budget':'F','value':'G','cost':'F','profit':'G','quantity':'F','unit':'G'}
    return headers, rows, cols


def make_formula(kind, domain, cols, rows):
    ranges = lambda col: f'{col}2:{col}{len(rows)+1}'
    group_value = rows[0][ord(cols['group'])-65]
    status_value = rows[0][ord(cols['status'])-65]
    if kind == 'sum': return f'=SUM({ranges(cols["sum"])})'
    if kind == 'average': return f'=AVERAGE({ranges(cols["average"])})'
    if kind == 'min': return f'=MIN({ranges(cols["min"])})'
    if kind == 'max': return f'=MAX({ranges(cols["max"])})'
    if kind == 'count': return f'=COUNT({ranges(cols["count"])})'
    if kind == 'arithmetic': return f'={cols["arithmetic"]}'
    if kind == 'classify':
        if domain == 'sales': return '=IF(G2>=15,"Bulk order","Standard order")'
        if domain == 'finance': return '=IF(I2>=H2,"On plan","Below plan")'
        if domain == 'operations': return '=IF(E2<F2,"Reorder","Sufficient")'
        return '=IF(F2=G2,"Matched","Review")'
    if kind == 'count_status': return f'=COUNTIF({ranges(cols["status"])},"{status_value}")'
    if kind == 'sumif': return f'=SUMIF({ranges(cols["group"])},"{group_value}",{ranges(cols["value"])})'
    if kind == 'lookup_v':
        key=cols['lookup_key']; val=cols['lookup_value']; start=ord(key)-64; end=ord(val)-64
        table=f'{key}2:{val}{len(rows)+1}'; index=end-start+1
        return f'=VLOOKUP({key}2,{table},{index},FALSE)'
    if kind == 'lookup_x': return f'=XLOOKUP({cols["lookup_key"]}2,{ranges(cols["lookup_key"])},{ranges(cols["lookup_value"])},"Not found")'
    if kind == 'margin':
        if domain == 'sales': return f'=SUM({ranges("K")})/SUM({ranges("I")})'
        if domain == 'finance': return f'=(SUM({ranges("C")})-SUM({ranges("D")})-SUM({ranges("E")})-SUM({ranges("F")})-SUM({ranges("G")}))/SUM({ranges("C")})'
        if domain == 'operations': return f'=SUM({ranges("J")})/SUM({ranges("I")})'
        return f'=(SUM({ranges("G")})-SUM({ranges("F")}))/SUM({ranges("F")})'
    if kind == 'variance':
        return f'=SUM({ranges(cols["actual"])})-SUM({ranges(cols["budget"])})'
    if kind == 'attainment': return f'=SUM({ranges(cols["actual"])})/SUM({ranges(cols["budget"])})'
    if kind == 'status_rate': return f'=COUNTIF({ranges(cols["status"])},"{status_value}")/COUNT({ranges(cols["count"])})'
    if kind == 'conditional_result':
        if domain == 'sales': return f'=IF(SUM({ranges("K")})>0,"Profitable","Review")'
        if domain == 'finance': return f'=IF(SUM({ranges("I")})>=SUM({ranges("H")}),"On plan","Below plan")'
        if domain == 'operations': return f'=IF(COUNTIF({ranges("K")},"Reorder")=0,"Stock sufficient","Review reorder list")'
        return f'=IF(SUM({ranges("G")})=SUM({ranges("F")}),"Balances","Investigate difference")'
    if kind == 'reconciliation': return f'=SUM({ranges(cols["actual"])})-SUM({ranges(cols["baseline"])})'
    if kind == 'sumif_share': return f'=SUMIF({ranges(cols["group"])},"{group_value}",{ranges(cols["value"])})/SUM({ranges(cols["value"])})'
    raise ValueError(f'Unknown exercise type: {kind}')


EXERCISE_LEVELS = {
    Difficulty.BEGINNER: (50, ['sum','average','min','max','count','arithmetic','classify','count_status','margin']),
    Difficulty.INTERMEDIATE: (50, ['sumif','count_status','lookup_v','lookup_x','average','attainment','variance','classify']),
    Difficulty.ADVANCED: (50, ['margin','variance','attainment','conditional_result','reconciliation','status_rate','sumif_share','lookup_x']),
    Difficulty.PROFESSIONAL: (40, ['reconciliation','variance','margin','attainment','sumif_share','conditional_result','status_rate','count_status','sumif']),
}


def answer_cell(column):
    name = ''
    while column:
        column, rem = divmod(column-1, 26)
        name = chr(65+rem)+name
    return name+'2'


CAREER_CONFIG = {
    'data-analyst': ('data-analyst-career-curriculum', 'Data Analyst Career Curriculum', Difficulty.BEGINNER, AccessLevel.FREE, ['Data cleaning', 'Excel analysis', 'PivotTables', 'Dashboards']),
    'financial-analyst': ('financial-analyst-career-curriculum', 'Financial Analyst Career Curriculum', Difficulty.INTERMEDIATE, AccessLevel.FREE, ['Financial reporting', 'Budgeting', 'Forecasting', 'Variance analysis']),
    'accountant': ('accountant-career-curriculum', 'Accountant Career Curriculum', Difficulty.INTERMEDIATE, AccessLevel.FREE, ['Reconciliation', 'Controls', 'Reporting', 'Audit checks']),
    'operations-specialist': ('operations-analyst-career-curriculum', 'Operations Analyst Career Curriculum', Difficulty.BEGINNER, AccessLevel.FREE, ['Inventory', 'Capacity', 'Service levels', 'Operational KPIs']),
}


SCENARIOS = {
    'sales': ['Harborline Retail', 'Pine & Row', 'Northwind Supply', 'Cedar Grove Stores', 'Meridian Office', 'Summit Workspaces', 'Alder & Finch', 'Oakfield Commerce'],
    'finance': ['Northstar Components', 'Meridian Services', 'Alder Manufacturing', 'Pine & Row Group', 'Cedar Technology', 'Summit Logistics', 'Harborline Media', 'Oakfield Foods'],
    'operations': ['Cedar Distribution', 'Northstar Warehouse', 'Meridian Fulfilment', 'Oakfield Parts', 'Harborline Depot', 'Summit Supply', 'Pine & Row Logistics', 'Alder Operations'],
    'accounting': ['Alder & Finch Group', 'Northwind Services', 'Cedar Grove Holdings', 'Meridian Components', 'Pine & Row Retail', 'Summit Works', 'Harborline Group', 'Oakfield Distribution'],
}


TASK_LABELS = {
    'sum': 'total the relevant business measure with SUM',
    'average': 'calculate the average measure',
    'min': 'identify the minimum value',
    'max': 'identify the maximum value',
    'count': 'count numeric records',
    'arithmetic': 'calculate a row-level business amount',
    'classify': 'classify a record using a decision rule',
    'count_status': 'count records matching a defined status',
    'sumif': 'sum the measure for one selected group',
    'lookup_v': 'retrieve a matching value with an exact lookup',
    'lookup_x': 'retrieve a matching value with XLOOKUP',
    'margin': 'calculate a business ratio from aggregated totals',
    'variance': 'calculate the difference between actual and baseline totals',
    'attainment': 'calculate actual-to-target or coverage ratio',
    'status_rate': 'calculate the share of records in a selected status',
    'conditional_result': 'return an actionable conclusion from the total',
    'reconciliation': 'calculate the net reconciliation difference',
    'sumif_share': 'calculate one group share of the total',
}


def task_label(domain, kind):
    special = {
        ('sales', 'margin'): 'calculate gross margin from sales totals',
        ('finance', 'margin'): 'calculate operating margin after listed expenses',
        ('operations', 'margin'): 'calculate reorder-value coverage from stock totals',
        ('accounting', 'margin'): 'calculate net recorded-versus-expected rate',
        ('sales', 'variance'): 'calculate contribution dollars after cost',
        ('finance', 'variance'): 'calculate actual-to-budget variance',
        ('operations', 'variance'): 'calculate stock-value surplus or shortfall to reorder level',
        ('accounting', 'variance'): 'calculate the net reconciliation variance',
        ('sales', 'attainment'): 'compare revenue with recorded cost',
        ('finance', 'attainment'): 'calculate actual-to-budget attainment',
        ('operations', 'attainment'): 'calculate total-stock-to-reorder coverage',
        ('accounting', 'attainment'): 'calculate recorded-to-expected amount coverage',
        ('sales', 'sumif'): 'sum sales revenue for one selected region',
        ('finance', 'sumif'): 'sum actual revenue for one department',
        ('operations', 'sumif'): 'sum stock value for one warehouse',
        ('accounting', 'sumif'): 'sum recorded amounts for one account',
    }
    return special.get((domain, kind), TASK_LABELS[kind])


def exercise_prompt(domain, kind, scenario, cols):
    text = {
        'sales': 'sales transaction ledger', 'finance': 'monthly finance schedule',
        'operations': 'warehouse inventory register', 'accounting': 'accounting transaction extract',
    }[domain]
    task = task_label(domain, kind)
    if kind in ('sum', 'average', 'min', 'max', 'count'):
        return f'In the highlighted answer cell, use an Excel formula to {task} from the {text}. Use the source values in the prepared table and leave the source records unchanged.'
    if kind == 'arithmetic':
        return f'Calculate the row 2 amount for {scenario} using the supplied component fields. Enter a formula that references the row 2 cells so the result updates if the inputs change.'
    if kind == 'classify':
        rule = {
            'sales':'classify as Bulk order when Units are at least 15; otherwise Standard order',
            'finance':'classify as On plan when Actual is at least Budget; otherwise Below plan',
            'operations':'classify as Reorder when On hand is below Reorder level; otherwise Sufficient',
            'accounting':'classify as Matched when Recorded equals Expected; otherwise Review',
        }[domain]
        return f'Apply this rule to row 2 of the {text}: {rule}. Return the label in the highlighted cell using IF and cell references; do not type the label as a constant.'
    if kind == 'count_status':
        value = 'the selected status' 
        return f'Count records with {value} in the {text}. Use a criteria formula against the Status column and the complete listed data range.'
    if kind in ('lookup_v', 'lookup_x'):
        return f'Use an exact-match lookup in the {text} to retrieve the corresponding value for the first listed key. The result must remain linked to the source table.'
    if kind == 'sumif':
        return f'For {scenario}, {task}. Use the group in the first source record as the criterion. Match the full Group field range to its aligned sum range.'
    if kind == 'margin':
        definitions = {
            'sales':'total Profit divided by total Revenue',
            'finance':'total Revenue less COGS, Payroll, Marketing and Other expense, divided by total Revenue',
            'operations':'total Reorder value divided by total Stock value',
            'accounting':'total Recorded less total Expected, divided by total Expected',
        }
        return f'For {scenario}, calculate {definitions[domain]}. Use the listed totals and report a decimal ratio (for example, 0.25 for 25%).'
    if kind in ('variance', 'reconciliation'):
        return f'For {scenario}, calculate the signed difference between the two aligned totals in the prepared {text}. Keep the order of subtraction explicit and interpret a positive result using the source labels.'
    if kind == 'attainment':
        definitions = {'sales':'total Revenue divided by total Cost','finance':'total Actual divided by total Budget','operations':'total Stock value divided by total Reorder value','accounting':'total Recorded divided by total Expected'}
        return f'For {scenario}, calculate {definitions[domain]}. Use a formula so the ratio changes when the source data changes.'
    if kind == 'status_rate':
        return f'Calculate what proportion of the {text} rows carry the selected status. Divide the matching record count by the count of numeric records; return a decimal ratio.'
    if kind == 'conditional_result':
        return f'Use an IF formula to return a clear business action for {scenario}, based on the aggregate relationship described by the table. Reference the totals rather than hard-coding the result.'
    return f'For {scenario}, calculate the selected group’s share of the total business measure. Use a criteria-based sum divided by the full total.'


def dataset_cells(domain, headers, rows, target, answer_header):
    cells = {}
    for row_index, row in enumerate([headers + [answer_header], *[item + [''] for item in rows]], start=1):
        for col_index, value in enumerate(row, start=1):
            address = answer_cell(col_index)[:-1] + str(row_index)
            cells[address] = value
    cells[target] = ''
    def col_label(n):
        label=''
        while n:
            n, rem = divmod(n-1,26); label=chr(65+rem)+label
        return label
    col_count = len(headers)+1
    sheet = {'name': {'sales':'Sales Ledger','finance':'Finance Review','operations':'Stock Review','accounting':'Reconciliation'}[domain], 'row_count': max(14,len(rows)+5), 'column_count': col_count}
    definitions = [{
        'column': col_label(index),
        'label': '',
        'width': 145 if index <= len(headers) else 180,
    } for index in range(1,col_count+1)]
    return {
        'spreadsheet_data': [dict(zip(headers,row)) for row in rows],
        'worksheet_configuration': [sheet],
        'column_definitions': {sheet['name']: definitions},
        'initial_cell_values': {sheet['name']: cells},
    }, sheet['name']


def course_category(name, order):
    category, _ = Category.objects.get_or_create(slug=slugify(name), defaults={'name': name, 'sort_order': order})
    return category


def seed_courses_and_lessons():
    course_records = {}
    created = 0
    for difficulty, titles in CORE_TITLES.items():
        slug, title, category_name, access, sort_order, description = COURSE_CONFIG[difficulty]
        category = course_category(category_name, sort_order)
        course, _ = Course.objects.get_or_create(slug=slug, defaults={
            'title': title, 'description': description, 'difficulty': difficulty,
            'category': category, 'estimated_minutes': len(titles)*10, 'sort_order': sort_order,
            'is_published': True, 'access_level': access,
        })
        course_records[difficulty] = course
        for order, lesson_title in enumerate(titles, start=1):
            access_level = AccessLevel.FREE if difficulty == Difficulty.BEGINNER else (
                AccessLevel.FREE
            )
            defaults = lesson_defaults(lesson_title, difficulty, order, access_level)
            defaults['formula_examples'] = lesson_examples(lesson_title, [dict(item, formula=lesson_formula(lesson_title)) for item in defaults['formula_examples']])
            lesson, was_created = Lesson.objects.get_or_create(course=course, slug=slugify(lesson_title), defaults=defaults)
            created += int(was_created)
            # Correct an early generated explanation for IFERROR if it is still
            # the exact starter copy. Manual edits and all learner progress stay intact.
            if not was_created and lesson_title == 'IFERROR for missing results' and 'Logical formulas turn a clearly defined rule' in lesson.content:
                for field, value in defaults.items():
                    setattr(lesson, field, value)
                lesson.save(update_fields=tuple(defaults))
            elif not was_created:
                repair_known_lesson_examples(lesson, lesson_title, defaults['formula_examples'])
    return course_records, created


def seed_career_lessons():
    created = 0
    counts = {}
    for path_slug, titles in CAREER_TITLES.items():
        path = CareerPath.objects.filter(slug=path_slug).first()
        if path is None:
            raise CommandError(f'Required CareerPath {path_slug!r} is missing. Run the existing simulation seed command first; no simulation records were changed.')
        course_slug, course_title, difficulty, access, required_skills = CAREER_CONFIG[path_slug]
        category = course_category(f'{path.title} Career', 20 + path.sort_order)
        course, _ = Course.objects.get_or_create(slug=course_slug, defaults={
            'title': course_title, 'description': f'A progressive, workplace-focused Excel curriculum for the {path.title} role.',
            'difficulty': difficulty, 'category': category, 'estimated_minutes': len(titles)*11,
            'sort_order': 20 + path.sort_order, 'is_published': True, 'access_level': access,
        })
        for order, title in enumerate(titles, start=1):
            lesson_access = AccessLevel.FREE
            defaults = lesson_defaults(title, difficulty, order, lesson_access, career=path)
            defaults['formula_examples'] = lesson_examples(title, [dict(item, formula=lesson_formula(title)) for item in defaults['formula_examples']])
            _, was_created = Lesson.objects.get_or_create(course=course, slug=slugify(title), defaults=defaults)
            created += int(was_created)
        counts[path_slug] = course.lessons.filter(career_path=path).count()
    return created, counts


class Command(BaseCommand):
    help = 'Populate ExcelGym with a launch-ready, idempotent curriculum, validated exercises, and scheduled challenges.'

    @transaction.atomic
    def handle(self, *args, **options):
        simulation_count_before = Simulation.objects.count()
        course_records, core_created = seed_courses_and_lessons()
        career_created, career_counts = seed_career_lessons()

        created_exercises = 0
        challenge_candidates = {difficulty: [] for difficulty in EXERCISE_LEVELS}
        formula_checks = 0
        domains = ('sales', 'finance', 'operations', 'accounting')
        level_index = {difficulty: index for index, difficulty in enumerate(EXERCISE_LEVELS)}

        for difficulty, (quantity, kinds) in EXERCISE_LEVELS.items():
            for index in range(quantity):
                domain = domains[index % len(domains)]
                scenario = f'{SCENARIOS[domain][(index // len(domains)) % len(SCENARIOS[domain])]} · Case {index+1:03d}'
                kind = kinds[index % len(kinds)]
                headers, rows, cols = scenario_dataset(domain, (level_index[difficulty]+1)*10000+index+1)
                answer_column = len(headers)+1
                target = answer_cell(answer_column)
                formula = make_formula(kind, domain, cols, rows)
                sheet_name = {'sales':'Sales Ledger','finance':'Finance Review','operations':'Stock Review','accounting':'Reconciliation'}[domain]
                cells = {}
                for row_number, row in enumerate([headers, *rows], start=1):
                    for col_number, value in enumerate(row, start=1):
                        cells[answer_cell(col_number)[:-1]+str(row_number)] = value
                answer = FormulaEvaluator({sheet_name: cells}).calculate(formula, sheet_name)
                task = TASK_LABELS[kind]
                title = f'{difficulty.title()} · {scenario}: {task}'
                slug = f'launch-{difficulty}-{slugify(title)}'
                category_name = f'{domain.title()} · {difficulty.title()}'
                category_slug = slugify(f'launch-{domain}-{difficulty}')
                track = ExerciseCategory.Track.FINANCE if domain in ('finance', 'accounting') else ExerciseCategory.Track.DATA if domain in ('sales', 'operations') else ExerciseCategory.Track.FORMULA
                category, _ = ExerciseCategory.objects.get_or_create(slug=category_slug, defaults={
                    'name': category_name, 'difficulty': difficulty, 'track': track,
                    'sort_order': 30 + level_index[difficulty]*4 + domains.index(domain),
                })
                access = AccessLevel.FREE
                target_cell = f'{answer_column_letter(answer_column)}2'
                exercise, created = Exercise.objects.get_or_create(slug=slug, defaults={
                    'title': title, 'description': f'Apply {difficulty} Excel skills to a synthetic {domain} dataset. The fictional case is designed for formula practice, not as an external benchmark.',
                    'instructions': exercise_prompt(domain, kind, scenario, cols),
                    'difficulty': difficulty, 'category': category,
                    'expected_answers': {'cells': [{'sheet': sheet_name, 'cell': target_cell, 'expected_value': answer, 'tolerance': 1e-9 if isinstance(answer, float) else 0, 'require_formula': True}]},
                    'validation_method': Exercise.ValidationMethod.FORMULA_RESULT,
                    'hints': [f'Identify the target cell and the rows included in the {domain} calculation.', f'Try the appropriate Excel pattern: {formula.split("(")[0].lstrip("=") if "(" in formula else "cell-reference arithmetic"}. Check your ranges against the visible headers.'],
                    'explanation': f'The formula {formula} applies the {kind.replace("_", " ")} method to the listed {domain} records. The answer is calculated from this synthetic dataset and updates when the source values change.',
                    'points': {Difficulty.BEGINNER:10,Difficulty.INTERMEDIATE:15,Difficulty.ADVANCED:20,Difficulty.PROFESSIONAL:25}[difficulty],
                    'time_limit_minutes': 0, 'access_level': access, 'is_published': True,
                })
                created_exercises += int(created)
                dataset_defaults, _ = dataset_cells(domain, headers, rows, target_cell, 'Your answer')
                dataset, _ = ExerciseDataset.objects.get_or_create(exercise=exercise, defaults=dataset_defaults)
                if not created and not exercise.slug.startswith('launch-'):
                    continue
                # Validate every generated answer against the exact same server-side
                # validator used by real submissions before making it challenge-ready.
                result = validate_answers(exercise, dataset, {sheet_name: {target_cell: formula}})
                if not result['is_correct']:
                    calculated = FormulaEvaluator(dataset.initial_cell_values).calculate(formula, sheet_name)
                    raise CommandError(f'Generated exercise failed its own validator: {slug} ({formula}); calculated={calculated!r}, expected={exercise.expected_answers!r}, result={result!r}')
                formula_checks += 1
                if index < 13:
                    challenge_candidates[difficulty].append((exercise, formula))

        current_challenge_count = DailyChallenge.objects.count()
        needed = max(0, 50-current_challenge_count)
        selected_candidates = [item for difficulty in EXERCISE_LEVELS for item in challenge_candidates[difficulty]]
        if needed > len(selected_candidates):
            raise CommandError(f'Only {len(selected_candidates)} new challenge candidates are available for {needed} missing challenge dates.')
        for exercise, _formula in selected_candidates[:needed]:
            if not exercise.time_limit_minutes:
                exercise.time_limit_minutes = 5 if exercise.difficulty == Difficulty.BEGINNER else 8 if exercise.difficulty == Difficulty.INTERMEDIATE else 12 if exercise.difficulty == Difficulty.ADVANCED else 15
                exercise.save(update_fields=('time_limit_minutes',))
        challenge_day = server_date()
        added_challenges = 0
        for index, (exercise, _formula) in enumerate(selected_candidates[:needed]):
            while DailyChallenge.objects.filter(date=challenge_day).exists():
                challenge_day += timedelta(days=1)
            challenge, created = DailyChallenge.objects.get_or_create(
                date=challenge_day,
                    defaults={'exercise': exercise, 'xp_reward': 25},
            )
            added_challenges += int(created)
            challenge_day += timedelta(days=1)

        # Final invariants: content is complete, examples resolve, no expected
        # records were removed, and this command never touched simulations.
        core_count = Lesson.objects.filter(career_path__isnull=True, course__slug__in=[row[0] for row in COURSE_CONFIG.values()]).count()
        career_count = Lesson.objects.filter(career_path__isnull=False).count()
        published_exercises = Exercise.objects.filter(is_published=True).exclude(slug__startswith='engine-').count()
        challenge_count = DailyChallenge.objects.count()
        blank_lessons = sum(
            not title.strip() or len(content.strip()) < 80
            for title, content in Lesson.objects.filter(course__is_published=True).values_list('title', 'content')
        )
        if core_count < 180 or career_count < 100 or published_exercises < 200 or challenge_count < 50 or blank_lessons:
            raise CommandError(f'Content verification failed: core={core_count}, career={career_count}, exercises={published_exercises}, challenges={challenge_count}, blank={blank_lessons}.')
        if Simulation.objects.count() != simulation_count_before:
            raise CommandError('Simulation count changed unexpectedly.')

        self.stdout.write(self.style.SUCCESS(
            f'Content library ready: {core_count} core lessons ({core_created} created), '
            f'{career_count} career lessons ({career_created} created), {published_exercises} published exercises '
            f'({created_exercises} created; {formula_checks} validator checks), {challenge_count} challenges '
            f'({added_challenges} added), {Simulation.objects.count()} simulations preserved.'
        ))
        self.stdout.write('Career lessons: ' + ', '.join(f'{path_slug}={count}' for path_slug, count in career_counts.items()))


def answer_column_letter(index):
    label = ''
    while index:
        index, remainder = divmod(index-1, 26)
        label = chr(65+remainder)+label
    return label
