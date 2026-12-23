(function () {
  'use strict';
  const root = document.getElementById('exercise-workspace');
  if (!root || !window.ExcelGymFormula) return;

  const data = JSON.parse(document.getElementById('workspace-data').textContent);
  const hints = JSON.parse(document.getElementById('exercise-hints').textContent);
  const editable = new Set(data.editable_cells.map(item => `${item.sheet}::${item.cell.toUpperCase()}`));
  const initial = JSON.parse(JSON.stringify(data.initial_cell_values));
  let cells = JSON.parse(JSON.stringify(initial));
  let styles = {};
  let activeSheet = data.worksheets[0]?.name || 'Sheet1';
  let selectedAddress = 'A1';
  let editingInput = null;
  let editingOriginal = null;
  let hintsShown = 0;

  const grid = document.getElementById('sheet-grid');
  const tabs = document.getElementById('worksheet-tabs');
  const formulaInput = document.getElementById('formula-input');
  const nameBox = document.getElementById('selected-address');
  const calcStatus = document.getElementById('calc-status');
  const feedback = document.getElementById('answer-feedback');
  const submitButton = document.getElementById('submit-answer');
  const attemptIndicator = document.getElementById('attempt-indicator');
  const attemptFooter = document.getElementById('attempt-footer');

  function columnName(index) { return window.ExcelGymFormula.address(index, 1).replace(/\d+$/, ''); }
  function cellAllowed(sheet, cell) { return editable.has(`${sheet}::${cell}`); }
  function activeCells(sheet = activeSheet) { return cells[sheet] || (cells[sheet] = {}); }
  function activeStyles(sheet = activeSheet) { return styles[sheet] || (styles[sheet] = {}); }
  function rawValue(sheet, address) { return activeCells(sheet)[address] ?? ''; }

  function calculatedValue(sheet, address) {
    const raw = cells[sheet]?.[address];
    if (typeof raw === 'string' && raw.startsWith('=')) {
      return new window.ExcelGymFormula.Evaluator(cells[sheet] || {}, sheet).calculate(raw);
    }
    return raw;
  }

  function formatted(value, style) {
    if (value === undefined || value === null) return '';
    if (typeof value === 'number' && Number.isFinite(value)) {
      if (style?.format === 'percent') return `${(value * 100).toLocaleString('en-US', {maximumFractionDigits: 2})}%`;
      if (style?.format === 'currency') return new Intl.NumberFormat('en-US', {style: 'currency', currency: 'EUR', maximumFractionDigits: 2}).format(value);
      return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(8)));
    }
    if (typeof value === 'boolean') return value ? 'TRUE' : 'FALSE';
    return String(value);
  }

  function renderGrid() {
    const config = data.worksheets.find(sheet => sheet.name === activeSheet) || {row_count: 14, column_count: 8};
    const columnCount = Math.min(Math.max(Number(config.column_count) || 8, 5), 20);
    const rowCount = Math.min(Math.max(Number(config.row_count) || 14, 12), 200);
    const colDefs = (data.column_definitions || {})[activeSheet] || [];
    const widthByColumn = Object.fromEntries(colDefs.map(def => [def.column, def.width]));
    const table = document.createElement('table');
    table.className = 'sheet-table';
    table.setAttribute('role', 'presentation');
    const thead = document.createElement('thead');
    const header = document.createElement('tr');
    const corner = document.createElement('th');
    corner.className = 'sheet-corner';
    header.appendChild(corner);
    for (let col = 1; col <= columnCount; col++) {
      const th = document.createElement('th');
      th.textContent = columnName(col);
      if (widthByColumn[th.textContent]) th.style.width = `${widthByColumn[th.textContent]}px`;
      header.appendChild(th);
    }
    thead.appendChild(header);
    table.appendChild(thead);
    const tbody = document.createElement('tbody');
    for (let row = 1; row <= rowCount; row++) {
      const tr = document.createElement('tr');
      const rowHead = document.createElement('th');
      rowHead.className = 'sheet-row-number';
      rowHead.textContent = String(row);
      tr.appendChild(rowHead);
      for (let col = 1; col <= columnCount; col++) {
        const address = `${columnName(col)}${row}`;
        const td = document.createElement('td');
        td.dataset.cell = address;
        td.dataset.sheet = activeSheet;
        td.setAttribute('role', 'gridcell');
        td.tabIndex = 0;
        const value = document.createElement('span');
        value.className = 'cell-value';
        const editor = document.createElement('input');
        editor.className = 'cell-editor';
        editor.type = 'text';
        editor.autocomplete = 'off';
        editor.spellcheck = false;
        editor.hidden = true;
        const canEdit = cellAllowed(activeSheet, address);
        if (canEdit) td.classList.add('answer-cell');
        if (activeSheet === activeSheet && address === selectedAddress) td.classList.add('selected');
        td.append(value, editor);
        td.addEventListener('click', event => {
          // The cell editor is inside this td, so its click must not restart editing.
          if (event.target === editor) return;
          if (canEdit) startEdit(td, editor);
          else selectCell(activeSheet, address);
        });
        td.addEventListener('dblclick', () => { if (canEdit) startEdit(td, editor); });
        td.addEventListener('keydown', event => {
          // Key events from the nested input bubble to the cell. Handling them
          // here blurs/reinitializes the input on every character and drops focus.
          if (event.target === editor) return;
          if (!canEdit || event.ctrlKey || event.metaKey || event.altKey) return;
          if (event.key === 'Enter' || event.key === 'F2') { event.preventDefault(); startEdit(td, editor); }
          else if (event.key.length === 1 || event.key === 'Backspace') {
            event.preventDefault();
            startEdit(td, editor);
            editor.value = event.key === 'Backspace' ? '' : event.key;
            editor.setSelectionRange(editor.value.length, editor.value.length);
          }
        });
        editor.addEventListener('input', () => {
          if (editor.value.length > 512) editor.value = editor.value.slice(0, 512);
          activeCells()[address] = editor.value;
          formulaInput.value = editor.value;
          updateCalculatedCells(address);
        });
        editor.addEventListener('keydown', event => {
          event.stopPropagation();
          if (event.key === 'Enter') { event.preventDefault(); editor.blur(); }
          if (event.key === 'Escape') {
            event.preventDefault();
            editor.value = String(editingOriginal ?? '');
            editor.blur();
          }
        });
        editor.addEventListener('blur', () => finishEdit(td, editor));
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    grid.replaceChildren(table);
    renderCellValues();
    updateSelection();
  }

  function selectCell(sheet, address) {
    if (editingInput) editingInput.blur();
    activeSheet = sheet;
    selectedAddress = address;
    nameBox.textContent = address;
    formulaInput.value = String(rawValue(sheet, address));
    formulaInput.readOnly = !cellAllowed(sheet, address);
    formulaInput.classList.toggle('formula-readonly', formulaInput.readOnly);
    updateSelection();
    const status = cellAllowed(sheet, address) ? 'Answer cell selected' : 'Read-only dataset cell';
    calcStatus.textContent = status;
  }

  function updateSelection() {
    grid.querySelectorAll('td[data-cell]').forEach(td => {
      td.classList.toggle('selected', td.dataset.sheet === activeSheet && td.dataset.cell === selectedAddress);
    });
  }

  function startEdit(td, editor) {
    if (editingInput && editingInput !== editor) editingInput.blur();
    selectCell(activeSheet, td.dataset.cell);
    editingInput = editor;
    editingOriginal = String(rawValue(activeSheet, td.dataset.cell));
    editor.hidden = false;
    editor.value = editingOriginal;
    td.querySelector('.cell-value').hidden = true;
    editor.focus();
    editor.select();
  }

  function finishEdit(td, editor) {
    if (editor.hidden) return;
    const address = td.dataset.cell;
    activeCells()[address] = editor.value;
    editor.hidden = true;
    td.querySelector('.cell-value').hidden = false;
    if (editingInput === editor) editingInput = null;
    if (!editingInput) editingOriginal = null;
    if (activeSheet === td.dataset.sheet && selectedAddress === address) formulaInput.value = editor.value;
    renderCellValues();
  }

  function renderCellValues(skipAddress = '') {
    grid.querySelectorAll('td[data-cell]').forEach(td => {
      const cell = td.dataset.cell;
      const valueNode = td.querySelector('.cell-value');
      const style = activeStyles(td.dataset.sheet)[cell] || {};
      td.classList.toggle('cell-bold', Boolean(style.bold));
      td.classList.toggle('cell-currency', style.format === 'currency');
      td.classList.toggle('cell-percent', style.format === 'percent');
      td.style.backgroundColor = style.fill || '';
      if (editingInput && editingInput === td.querySelector('.cell-editor')) return;
      try {
        valueNode.textContent = formatted(calculatedValue(td.dataset.sheet, cell), style);
        td.classList.remove('cell-formula-error');
      } catch {
        valueNode.textContent = '#VALUE!';
        td.classList.add('cell-formula-error');
      }
    });
    if (skipAddress) updateCalculatedStatus(skipAddress);
  }

  function updateCalculatedCells(sourceAddress) {
    renderCellValues(sourceAddress);
    if (!formulaInput.value.startsWith('=')) calcStatus.textContent = 'Value ready';
  }

  function updateCalculatedStatus(address) {
    const raw = activeCells()[address];
    if (typeof raw === 'string' && raw.startsWith('=')) {
      try {
        const result = calculatedValue(activeSheet, address);
        calcStatus.textContent = `Calculated: ${formatted(result, activeStyles()[address])}`;
      } catch {
        calcStatus.textContent = 'Formula needs a fix';
      }
    } else {
      calcStatus.textContent = 'Value ready';
    }
  }

  function renderTabs() {
    tabs.replaceChildren();
    data.worksheets.forEach(sheet => {
      const button = document.createElement('button');
      button.type = 'button';
      button.setAttribute('role', 'tab');
      button.setAttribute('aria-selected', String(sheet.name === activeSheet));
      button.className = sheet.name === activeSheet ? 'active' : '';
      button.textContent = sheet.name;
      button.addEventListener('click', () => {
        activeSheet = sheet.name;
        selectedAddress = 'A1';
        renderTabs();
        renderGrid();
        selectCell(activeSheet, selectedAddress);
      });
      tabs.appendChild(button);
    });
  }

  function applyStyle(name, value) {
    if (!activeStyles()[selectedAddress]) activeStyles()[selectedAddress] = {};
    const current = activeStyles()[selectedAddress];
    current[name] = typeof value === 'function' ? value(current[name]) : value;
    renderCellValues();
  }

  document.getElementById('format-bold').addEventListener('click', () => applyStyle('bold', value => !value));
  document.getElementById('format-currency').addEventListener('click', () => applyStyle('format', 'currency'));
  document.getElementById('format-percent').addEventListener('click', () => applyStyle('format', 'percent'));
  document.getElementById('format-fill').addEventListener('input', event => applyStyle('fill', event.target.value));
  document.getElementById('reset-workbook').addEventListener('click', () => {
    cells = JSON.parse(JSON.stringify(initial));
    styles = {};
    feedback.replaceChildren();
    renderGrid();
    formulaInput.value = String(rawValue(activeSheet, selectedAddress));
    calcStatus.textContent = 'Spreadsheet reset';
  });

  formulaInput.addEventListener('input', () => {
    if (formulaInput.readOnly) return;
    activeCells()[selectedAddress] = formulaInput.value.slice(0, 512);
    const editor = grid.querySelector(`td[data-cell="${selectedAddress}"] .cell-editor`);
    if (editor && !editor.hidden) editor.value = formulaInput.value.slice(0, 512);
    renderCellValues(selectedAddress);
  });
  formulaInput.addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); formulaInput.blur(); } });

  document.getElementById('hint-button').addEventListener('click', () => {
    const content = document.getElementById('hint-content');
    const count = document.getElementById('hint-count');
    if (!hints.length) { content.hidden = false; content.textContent = 'No hints have been added for this exercise.'; return; }
    hintsShown = Math.min(hintsShown + 1, hints.length);
    content.hidden = false;
    content.textContent = hints[hintsShown - 1];
    count.textContent = `${hintsShown} of ${hints.length} hints revealed`;
    document.querySelector('#hint-button span').textContent = hintsShown < hints.length ? '＋' : '✓';
  });

  function showFeedback(payload) {
    feedback.replaceChildren();
    const accepted = payload.status === 'correct';
    feedback.className = `answer-feedback feedback-${payload.status}${accepted ? ' accepted-panel' : ''}`;
    feedback.setAttribute('role', accepted || payload.status === 'login_required' ? 'status' : 'alert');
    feedback.setAttribute('aria-live', accepted || payload.status === 'login_required' ? 'polite' : 'assertive');
    feedback.setAttribute('aria-atomic', 'true');

    const heading = document.createElement('div');
    heading.className = 'feedback-heading';
    const mark = document.createElement('span');
    mark.className = 'feedback-mark';
    mark.setAttribute('aria-hidden', 'true');
    mark.textContent = accepted ? '✓' : payload.status === 'incorrect' ? '↻' : 'i';
    const headingText = document.createElement('div');
    const eyebrow = document.createElement('small');
    eyebrow.className = 'feedback-eyebrow';
    eyebrow.textContent = accepted ? 'SUBMISSION RESULT' : payload.status === 'incorrect' ? 'KEEP GOING' : 'SUBMISSION RESULT';
    const title = document.createElement('b');
    title.textContent = accepted ? 'Accepted' : payload.status === 'incorrect' ? (Number(payload.score) > 0 ? 'Partially correct' : 'Not quite yet') : payload.status === 'login_required' ? 'Sign in to save your work' : 'Could not check this answer';
    headingText.append(eyebrow, title);
    heading.append(mark, headingText);
    feedback.appendChild(heading);

    const message = document.createElement('p');
    message.className = 'feedback-message';
    message.textContent = payload.message || (accepted ? 'Your answer passed the checks.' : 'Review your entries and try again.');
    feedback.appendChild(message);

    if (payload.score !== undefined) {
      const metrics = document.createElement('div');
      metrics.className = 'feedback-metrics';
      const addMetric = (label, value, detail = '') => {
        const item = document.createElement('div');
        const valueNode = document.createElement('b');
        valueNode.textContent = value;
        const labelNode = document.createElement('span');
        labelNode.textContent = label;
        item.append(valueNode, labelNode);
        if (detail) { const detailNode = document.createElement('small'); detailNode.textContent = detail; item.appendChild(detailNode); }
        metrics.appendChild(item);
      };
      addMetric('Score', `${payload.score}%`, payload.correct_cells !== undefined ? `${payload.correct_cells} of ${payload.total_cells} checks passed` : 'Exercise checks');
      if (accepted) {
        const awarded = (Number(payload.xp_awarded) || 0) + (Number(payload.challenge_xp_awarded) || 0);
        addMetric('XP earned', `+${awarded}`, payload.challenge_xp_awarded ? 'Includes daily challenge bonus' : 'For this submission');
        if (payload.current_streak !== undefined) addMetric('Current streak', `${payload.current_streak} ${payload.current_streak === 1 ? 'day' : 'days'}`, 'Consecutive learning days');
      } else if (payload.attempt_number !== undefined) addMetric('Attempt', `${payload.attempt_number}`);
      feedback.appendChild(metrics);
    }

    if (accepted && payload.unlocked_achievement_details?.length) {
      const achievements = document.createElement('div');
      achievements.className = 'feedback-achievements';
      payload.unlocked_achievement_details.forEach(item => {
        const badge = document.createElement('div');
        badge.className = 'feedback-achievement';
        const name = document.createElement('b');
        name.textContent = `${item.badge || '★'} ${item.name}`;
        const description = document.createElement('span');
        description.textContent = item.description || 'Achievement unlocked';
        badge.append(name, description);
        achievements.appendChild(badge);
      });
      feedback.appendChild(achievements);
    }
    if (accepted && payload.explanation) {
      const details = document.createElement('details');
      details.className = 'feedback-explanation-details';
      const summary = document.createElement('summary');
      summary.textContent = 'Review the explanation';
      const explanation = document.createElement('p');
      explanation.textContent = payload.explanation;
      details.append(summary, explanation);
      feedback.appendChild(details);
    }
    if (!accepted && payload.hint) {
      const hint = document.createElement('p');
      hint.className = 'feedback-hint';
      hint.textContent = `Hint: ${payload.hint}`;
      feedback.appendChild(hint);
    }
    const actions = document.createElement('div');
    actions.className = 'feedback-actions';
    if (payload.status === 'login_required') {
      const link = document.createElement('a');
      link.href = `/accounts/login/?next=${encodeURIComponent(window.location.pathname)}`;
      link.className = 'feedback-link';
      link.textContent = 'Log in to save progress ↗';
      actions.appendChild(link);
    } else if (accepted) {
      if (payload.next_exercise_url) {
        const link = document.createElement('a');
        link.href = payload.next_exercise_url;
        link.className = 'feedback-link feedback-primary-link';
        link.textContent = payload.next_exercise_title ? `Next: ${payload.next_exercise_title} ↗` : 'Explore practice ↗';
        actions.appendChild(link);
      }
      const progress = document.createElement('a');
      progress.href = payload.simulation_completed_url || '/practice/progress/';
      progress.className = 'feedback-link';
      progress.textContent = payload.simulation_completed_url ? 'View results ↗' : 'View practice progress ↗';
      actions.appendChild(progress);
    } else if (payload.status === 'incorrect' || payload.status === 'invalid' || payload.status === 'error') {
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.className = 'feedback-retry';
      retry.textContent = 'Try again';
      retry.addEventListener('click', () => {
        feedback.replaceChildren();
        feedback.className = 'answer-feedback';
        feedback.setAttribute('role', 'status');
        feedback.setAttribute('aria-live', 'polite');
        formulaInput.focus();
      });
      actions.appendChild(retry);
    }
    if (actions.childElementCount) feedback.appendChild(actions);
    if (payload.attempt_number !== undefined && attemptIndicator) attemptIndicator.textContent = `${payload.attempt_number} saved attempts`;
  }

  document.getElementById('exercise-form').addEventListener('submit', async event => {
    event.preventDefault();
    if (root.dataset.isAuthenticated !== 'true') {
      showFeedback({status: 'login_required', message: 'Create an account or log in to save your attempt.'});
      return;
    }
    const answers = {};
    data.editable_cells.forEach(target => {
      answers[target.sheet] ||= {};
      answers[target.sheet][target.cell] = String(cells[target.sheet]?.[target.cell] ?? '');
    });
    const csrf = document.querySelector('#exercise-form [name=csrfmiddlewaretoken]').value;
    submitButton.disabled = true;
    submitButton.textContent = 'Checking…';
    try {
      const response = await fetch(root.dataset.submitUrl, {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
        body: JSON.stringify({answers}),
      });
      const payload = await response.json();
      showFeedback(payload);
    } catch {
      showFeedback({status: 'error', message: 'We could not reach the answer checker. Check your connection and retry.'});
    } finally {
      submitButton.disabled = false;
      submitButton.innerHTML = 'Submit answer <span>↗</span>';
    }
  });

  renderTabs();
  renderGrid();
  selectCell(activeSheet, selectedAddress);
})();
