/* Deliberately small formula interpreter. Never calls eval or Function. */
(function (global) {
  'use strict';
  class FormulaError extends Error {}
  const tokenPattern = /\s+|(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?|"(?:""|[^"])*"|\$?[A-Za-z]{1,3}\$?[1-9]\d{0,3}|[A-Za-z_][A-Za-z0-9_]*|<=|>=|<>|[+\-*/=<>:,()]/y;
  const cellPattern = /^(\$?)([A-Za-z]{1,3})(\$?)([1-9]\d{0,3})$/;
  const criteriaPattern = /^(<=|>=|<>|=|<|>)(.*)$/s;

  function coords(address) {
    const match = cellPattern.exec(address);
    if (!match) throw new FormulaError('Invalid cell reference.');
    let col = 0;
    for (const char of match[2].toUpperCase()) col = col * 26 + char.charCodeAt(0) - 64;
    const row = Number(match[4]);
    if (col > 16384 || row > 10000) throw new FormulaError('Cell reference is outside the supported worksheet range.');
    return [col, row];
  }
  function address(col, row) {
    let name = '';
    while (col) {
      const remainder = (col - 1) % 26;
      name = String.fromCharCode(65 + remainder) + name;
      col = Math.floor((col - 1) / 26);
    }
    return name + row;
  }
  function flatten(value, engine) {
    if (value instanceof RangeRef) return engine.range(value);
    if (value instanceof CellRef) return [engine.getCell(value.address)];
    return [value];
  }
  class CellRef { constructor(value) { this.address = value; } }
  class RangeRef { constructor(start, end) { this.start = start; this.end = end; } }

  class Evaluator {
    constructor(cells, sheetName) {
      this.cells = cells;
      this.sheetName = sheetName;
      this.cache = new Map();
      this.active = new Set();
      this.maxRange = 5000;
    }
    calculate(formula) {
      if (typeof formula !== 'string' || !formula.startsWith('=')) throw new FormulaError('Enter a formula that starts with =.');
      if (formula.length > 512) throw new FormulaError('Formula is too long.');
      const result = new Parser(formula.slice(1), this).parse();
      if (result instanceof RangeRef || result instanceof CellRef) throw new FormulaError('A formula must return one value.');
      if (typeof result === 'number' && !Number.isFinite(result)) throw new FormulaError('Formula result must be finite.');
      return result;
    }
    getCell(cell, depth = 0) {
      if (depth > 40) throw new FormulaError('Formula references are nested too deeply.');
      const [col, row] = coords(cell);
      const normalized = address(col, row);
      if (this.cache.has(normalized)) return this.cache.get(normalized);
      if (this.active.has(normalized)) throw new FormulaError('Circular references are not supported.');
      this.active.add(normalized);
      try {
        const raw = this.cells[normalized];
        const value = typeof raw === 'string' && raw.startsWith('=')
          ? new Parser(raw.slice(1), this, depth + 1).parse()
          : raw;
        this.cache.set(normalized, value);
        return value;
      } finally { this.active.delete(normalized); }
    }
    range(rangeRef) {
      const [c1, r1] = coords(rangeRef.start.address), [c2, r2] = coords(rangeRef.end.address);
      const minCol = Math.min(c1, c2), maxCol = Math.max(c1, c2);
      const minRow = Math.min(r1, r2), maxRow = Math.max(r1, r2);
      if ((maxCol - minCol + 1) * (maxRow - minRow + 1) > this.maxRange) throw new FormulaError('That range is too large to calculate.');
      const values = [];
      for (let r = minRow; r <= maxRow; r++) for (let c = minCol; c <= maxCol; c++) values.push(this.getCell(address(c, r)));
      return values;
    }
    matrix(rangeRef) {
      const [c1, r1] = coords(rangeRef.start.address), [c2, r2] = coords(rangeRef.end.address);
      const minCol = Math.min(c1, c2), maxCol = Math.max(c1, c2);
      const minRow = Math.min(r1, r2), maxRow = Math.max(r1, r2);
      if ((maxCol - minCol + 1) * (maxRow - minRow + 1) > this.maxRange) throw new FormulaError('That range is too large to calculate.');
      const rows = [];
      for (let r = minRow; r <= maxRow; r++) {
        const row = [];
        for (let c = minCol; c <= maxCol; c++) row.push(this.getCell(address(c, r)));
        rows.push(row);
      }
      return rows;
    }
  }

  class Parser {
    constructor(source, engine, depth = 0) {
      this.engine = engine;
      this.depth = depth;
      this.tokens = [];
      let position = 0;
      while (position < source.length) {
        tokenPattern.lastIndex = position;
        const match = tokenPattern.exec(source);
        if (!match || match.index !== position) throw new FormulaError('Formula contains an unsupported character or function.');
        position = tokenPattern.lastIndex;
        const token = match[0];
        if (!/^\s+$/.test(token)) this.tokens.push(token);
        if (this.tokens.length > 256) throw new FormulaError('Formula contains too many parts.');
      }
      this.index = 0;
    }
    peek(value) { return this.tokens[this.index] === value; }
    take() { if (this.index >= this.tokens.length) throw new FormulaError('Formula is incomplete.'); return this.tokens[this.index++]; }
    expect(value) { if (!this.peek(value)) throw new FormulaError(`Formula is missing ${value}.`); return this.take(); }
    parse() {
      if (!this.tokens.length) throw new FormulaError('Enter a formula after =.');
      const value = this.comparison();
      if (this.index !== this.tokens.length) throw new FormulaError('Formula has an unexpected extra part.');
      return value;
    }
    comparison() {
      const left = this.sum();
      const op = this.tokens[this.index];
      if (['=', '<>', '<', '>', '<=', '>='].includes(op)) { this.index++; return this.compare(left, this.sum(), op); }
      return left;
    }
    sum() {
      let value = this.product();
      while (this.peek('+') || this.peek('-')) {
        const op = this.take(), right = this.product();
        value = op === '+' ? this.number(value) + this.number(right) : this.number(value) - this.number(right);
      }
      return value;
    }
    product() {
      let value = this.unary();
      while (this.peek('*') || this.peek('/')) {
        const op = this.take(), right = this.unary(), leftNumber = this.number(value), rightNumber = this.number(right);
        if (op === '/' && rightNumber === 0) throw new FormulaError('Cannot divide by zero.');
        value = op === '*' ? leftNumber * rightNumber : leftNumber / rightNumber;
      }
      return value;
    }
    unary() {
      if (this.peek('+')) { this.take(); return this.number(this.unary()); }
      if (this.peek('-')) { this.take(); return -this.number(this.unary()); }
      return this.primary();
    }
    primary() {
      if (this.depth > 40) throw new FormulaError('Formula is nested too deeply.');
      if (this.peek('(')) { this.take(); const value = this.comparison(); this.expect(')'); return value; }
      const token = this.take();
      if (/^(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?$/.test(token)) return Number(token);
      if (token.startsWith('"')) return token.slice(1, -1).replace(/""/g, '"');
      if (cellPattern.test(token)) {
        const first = new CellRef(token);
        if (this.peek(':')) { this.take(); const end = this.take(); if (!cellPattern.test(end)) throw new FormulaError('Range endpoints must be cell references.'); return new RangeRef(first, new CellRef(end)); }
        return this.engine.getCell(token, this.depth);
      }
      if (/^[A-Za-z_][A-Za-z0-9_]*$/.test(token)) {
        const name = token.toUpperCase();
        if (name === 'TRUE') return true;
        if (name === 'FALSE') return false;
        if (!['SUM', 'AVERAGE', 'MIN', 'MAX', 'COUNT', 'COUNTIF', 'SUMIF', 'IF', 'VLOOKUP', 'XLOOKUP'].includes(name)) throw new FormulaError(`${name} is not supported in practice formulas yet.`);
        this.expect('(');
        const args = [];
        if (!this.peek(')')) { args.push(this.comparison()); while (this.peek(',')) { this.take(); args.push(this.comparison()); } }
        this.expect(')');
        return this.call(name, args);
      }
      throw new FormulaError('Expected a number, cell reference, or supported function.');
    }
    call(name, args) {
      if (['SUM', 'AVERAGE', 'MIN', 'MAX', 'COUNT'].includes(name)) {
        const values = args.flatMap(arg => flatten(arg, this.engine));
        const numbers = values.filter(value => typeof value === 'number' && Number.isFinite(value));
        if (name === 'SUM') return numbers.reduce((sum, value) => sum + value, 0);
        if (name === 'COUNT') return numbers.length;
        if (!numbers.length) throw new FormulaError(`${name} needs a numeric value.`);
        if (name === 'AVERAGE') return numbers.reduce((sum, value) => sum + value, 0) / numbers.length;
        return name === 'MIN' ? Math.min(...numbers) : Math.max(...numbers);
      }
      if (name === 'IF') {
        this.count(name, args, 2, 3);
        return this.truthy(args[0]) ? args[1] : (args.length === 3 ? args[2] : false);
      }
      if (name === 'COUNTIF' || name === 'SUMIF') {
        this.count(name, args, 2, name === 'SUMIF' ? 3 : 2);
        if (!(args[0] instanceof RangeRef)) throw new FormulaError(`${name} first argument must be a range.`);
        const criteriaValues = this.engine.range(args[0]);
        if (name === 'COUNTIF') return criteriaValues.filter(value => this.matches(value, args[1])).length;
        const sums = args.length === 3 ? (args[2] instanceof RangeRef ? this.engine.range(args[2]) : null) : criteriaValues;
        if (!sums || sums.length !== criteriaValues.length) throw new FormulaError('SUMIF ranges must have matching sizes.');
        return sums.reduce((total, value, index) => total + (this.matches(criteriaValues[index], args[1]) && typeof value === 'number' ? value : 0), 0);
      }
      if (name === 'VLOOKUP') {
        this.count(name, args, 4, 4);
        if (args[3] !== false && args[3] !== 0) throw new FormulaError('VLOOKUP currently supports exact match only; use FALSE.');
        if (!(args[1] instanceof RangeRef)) throw new FormulaError('VLOOKUP table_array must be a range.');
        const rows = this.engine.matrix(args[1]), col = Math.trunc(this.number(args[2]));
        if (!rows.length || col < 1 || col > rows[0].length) throw new FormulaError('VLOOKUP column index is outside the table range.');
        const found = rows.find(row => this.same(row[0], args[0]));
        if (!found) throw new FormulaError('Lookup value was not found.');
        return found[col - 1];
      }
      if (name === 'XLOOKUP') {
        this.count(name, args, 3, 4);
        if (!(args[1] instanceof RangeRef) || !(args[2] instanceof RangeRef)) throw new FormulaError('XLOOKUP lookup and return arrays must be ranges.');
        const lookups = this.engine.range(args[1]), results = this.engine.range(args[2]);
        if (lookups.length !== results.length) throw new FormulaError('XLOOKUP arrays must have matching sizes.');
        const index = lookups.findIndex(value => this.same(value, args[0]));
        if (index >= 0) return results[index];
        if (args.length === 4) return args[3];
        throw new FormulaError('Lookup value was not found.');
      }
      throw new FormulaError('Unsupported function.');
    }
    count(name, args, min, max) { if (args.length < min || args.length > max) throw new FormulaError(`${name} received the wrong number of arguments.`); }
    number(value) {
      if (value === null || value === undefined || value === '') return 0;
      if (typeof value === 'boolean') return Number(value);
      if (typeof value === 'number' && Number.isFinite(value)) return value;
      throw new FormulaError('Arithmetic requires numeric values.');
    }
    truthy(value) { return typeof value === 'string' ? value !== '' : Boolean(value); }
    same(left, right) { return typeof left === 'string' && typeof right === 'string' ? left.toLocaleLowerCase() === right.toLocaleLowerCase() : left === right; }
    compare(left, right, operator) {
      if (left instanceof RangeRef || right instanceof RangeRef) throw new FormulaError('A range cannot be compared directly.');
      if (typeof left === 'string' && typeof right === 'string') { left = left.toLocaleLowerCase(); right = right.toLocaleLowerCase(); }
      switch (operator) {
        case '=': return left === right;
        case '<>': return left !== right;
        case '<': return left < right;
        case '>': return left > right;
        case '<=': return left <= right;
        case '>=': return left >= right;
        default: throw new FormulaError('Unsupported comparison.');
      }
    }
    matches(value, criterion) {
      if (typeof criterion !== 'string') return this.same(value, criterion);
      const match = criteriaPattern.exec(criterion);
      if (!match) return String(value ?? '').toLocaleLowerCase() === criterion.toLocaleLowerCase();
      const op = match[1], raw = match[2], numeric = Number(raw);
      const left = Number.isFinite(numeric) && raw !== '' ? this.number(value) : String(value ?? '').toLocaleLowerCase();
      const right = Number.isFinite(numeric) && raw !== '' ? numeric : raw.toLocaleLowerCase();
      return this.compare(left, right, op);
    }
  }
  global.ExcelGymFormula = { Evaluator, FormulaError, coords, address };
})(window);
