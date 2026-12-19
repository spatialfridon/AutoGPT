// Browser checks for calculator/index.html.
//
// Runs offline against the local file with headless Chromium through
// Playwright. No network access or API key is needed.
//
//   cd calculator/tests && npm install playwright && npx playwright install chromium
//   node calculator.test.js
//
// Exit code 0 means every check passed.

'use strict';

const path = require('path');
const { chromium } = require('playwright');

const PAGE = 'file://' + path.resolve(__dirname, '..', 'index.html');

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 480, height: 800 } });
  await page.goto(PAGE);

  const result = async () => (await page.textContent('#result')).trim();
  const expr = async () => (await page.textContent('#expression')).trim();
  const d = (n) => `#keys button[data-digit="${n}"]`;
  const op = (o) => `#keys button[data-op="${o}"]`;
  const act = (a) => `#keys button[data-action="${a}"]`;
  const press = async (...sels) => { for (const s of sels) await page.click(s); };
  const clear = () => page.click(act('clear'));
  const many = async (sel, n) => { for (let i = 0; i < n; i++) await page.click(sel); };

  let fails = 0;
  const check = async (name, got, want) => {
    const g = await got;
    const ok = g === want;
    if (!ok) fails++;
    console.log(`${ok ? 'PASS' : 'FAIL'} ${name} -> ${JSON.stringify(g)}${ok ? '' : ` (want ${JSON.stringify(want)})`}`);
  };
  const assert = (name, ok) => { if (!ok) fails++; console.log(`${ok ? 'PASS' : 'FAIL'} ${name}`); };

  // Chained operations
  await press(d(2), op('+'), d(3), op('+'), d(4), act('equals'));
  await check('2 + 3 + 4 =', result(), '9');
  await check('expression after =', expr(), '5 + 4 =');

  // Repeat equals
  await clear(); await press(d(2), op('+'), d(3), act('equals'));
  await check('2 + 3 =', result(), '5');
  await press(act('equals')); await check('repeat = once', result(), '8');
  await press(act('equals')); await check('repeat = twice', result(), '11');

  // Continue from a result
  await clear(); await press(d(5), act('equals'), op('+'), d(2), act('equals'));
  await check('5 = + 2 =', result(), '7');

  // Operator replacement
  await clear(); await press(d(6), op('+'), op('*'), d(2), act('equals'));
  await check('6 + * 2 =', result(), '12');

  // Floating point
  await clear(); await press(d(0), act('decimal'), d(1), op('+'), d(0), act('decimal'), d(2), act('equals'));
  await check('0.1 + 0.2', result(), '0.3');
  await clear(); await press(d(0), act('decimal'), d(1), op('+'), d(0), act('decimal'), d(2), op('+'), d(0), act('decimal'), d(3), act('equals'));
  await check('0.1 + 0.2 + 0.3', result(), '0.6');
  await clear(); await press(d(1), op('/'), d(3), op('*'), d(3), act('equals'));
  await check('1 / 3 * 3', result(), '1');
  await clear(); await press(d(1), op('/'), d(3), act('equals'), op('*'), d(3), act('equals'));
  await check('(1 / 3) = * 3 =', result(), '1');
  await clear(); await press(d(1), op('/'), d(3), act('equals'));
  await check('1 / 3 display rounding', result(), '0.333333333333');

  // Division by zero
  await clear(); await press(d(5), op('/'), d(0), act('equals'));
  await check('5 / 0', result(), 'Cannot divide by zero');
  await press(d(7)); await check('next key resets', result(), '7');
  await check('expression cleared after error', expr(), '');
  await clear(); await press(d(1), op('/'), d(0), op('+'));
  await check('chained / 0 on operator press', result(), 'Cannot divide by zero');

  // Overflow
  await clear(); await many(d(9), 16); await press(op('*')); await many(d(9), 16);
  for (let i = 0; i < 25 && (await result()) !== 'Overflow'; i++) await press(act('equals'));
  await check('overflow message', result(), 'Overflow');
  assert('overflow sets error state', await page.$eval('#result', (e) => e.classList.contains('error')));
  await press(d(5), op('+'), d(1), act('equals'));
  await check('recovers after overflow', result(), '6');
  await clear(); await press(d(1), op('*')); await many(d(9), 16);
  for (let i = 0; i < 25; i++) { await press(act('equals')); if (parseFloat(await result()) > 1e300) break; }
  await press(op('+')); await many(d(9), 16); await press(act('percent'));
  await check('percent overflow', result(), 'Overflow');
  await press(d(2)); await check('recovers after percent overflow', result(), '2');

  // Decimal point
  await clear(); await press(d(1), act('decimal'), act('decimal'), d(5), act('decimal'));
  await check('one decimal point', result(), '1.5');

  // Backspace
  await clear(); await press(d(1), d(2), d(3), act('backspace'));
  await check('backspace', result(), '12');
  await press(act('backspace'), act('backspace'), act('backspace'));
  await check('backspace to zero', result(), '0');
  await clear(); await many(d(9), 16); await press(op('*'), d(9), d(9), d(9), act('equals'), act('negate'), act('backspace'));
  await check('backspace on exponent value clears', result(), '0');
  await clear(); await press(d(5), d(0), act('percent'), act('backspace'));
  await check('backspace on percent result clears', result(), '0');
  await clear(); await press(d(2), op('+'), d(3), act('equals'), act('backspace'));
  await check('backspace right after = clears the result', result(), '0');
  await press(d(4), act('equals'));
  await check('repeat = after clearing applies to the new entry', result(), '7');

  // Percent
  await clear(); await press(d(5), d(0), act('percent'));
  await check('50 %', result(), '0.5');
  await clear(); await press(d(2), d(0), d(0), op('+'), d(1), d(0), act('percent'), act('equals'));
  await check('200 + 10 % =', result(), '220');

  // Sign toggle
  await clear(); await press(d(8), act('negate'));
  await check('negate', result(), '-8');
  await press(act('negate')); await check('negate back', result(), '8');
  await press(op('*'), d(3), act('negate'), act('equals'));
  await check('8 * -3 =', result(), '-24');
  await clear(); await press(d(1), op('/'), d(3), act('equals'), act('negate'));
  await check('negate a result', result(), '-0.333333333333');

  // Input limits and formatting
  await clear(); await many(d(9), 17);
  await check('input capped at 16 digits', result(), '9999999999999999');
  await press(op('*'), d(9), d(9), d(9), act('equals'));
  await check('large result in exponential notation', result(), '9.99e+18');
  await clear(); await press(d(1), op('/'), d(8)); await many(d(0), 10); await press(act('equals'));
  await check('tiny result in exponential notation', result(), '1.25e-11');

  // Long numbers shrink to fit
  await clear(); await many(d(8), 16);
  assert('long number fits the display', await page.evaluate(() => {
    const r = document.getElementById('result');
    return r.scrollWidth <= r.clientWidth;
  }));

  // Keyboard
  await clear();
  await page.keyboard.type('12*3'); await page.keyboard.press('Enter');
  await check('keyboard 12*3 Enter', result(), '36');
  await page.keyboard.press('Escape'); await check('Escape clears', result(), '0');
  await page.keyboard.type('9.5-0.5=');
  await check('keyboard 9.5-0.5=', result(), '9');
  await page.keyboard.type('7'); await page.keyboard.press('Backspace');
  await check('keyboard Backspace', result(), '0');
  await page.keyboard.type('50%'); await check('keyboard %', result(), '0.5');

  // Design rules
  const nonGray = await page.evaluate(() => {
    const bad = [];
    for (const el of document.querySelectorAll('*')) {
      const cs = getComputedStyle(el);
      for (const p of ['color', 'backgroundColor', 'outlineColor', 'borderColor']) {
        const m = cs[p].match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
        if (m && !(m[1] === m[2] && m[2] === m[3])) bad.push(`${el.tagName} ${p} ${cs[p]}`);
      }
    }
    return bad;
  });
  assert(`grayscale only ${JSON.stringify(nonGray)}`, nonGray.length === 0);
  const minHeight = (p) => p.evaluate(() => Math.min(...[...document.querySelectorAll('#keys button')].map((b) => b.getBoundingClientRect().height)));
  assert('desktop buttons at least 56px tall', (await minHeight(page)) >= 56);
  const maxWidth = await page.$eval('.calculator', (e) => e.getBoundingClientRect().width);
  assert('max width about 360px', maxWidth <= 360);

  const mobile = await browser.newPage({ viewport: { width: 375, height: 667 } });
  await mobile.goto(PAGE);
  assert('mobile buttons at least 56px tall', (await minHeight(mobile)) >= 56);

  await browser.close();
  console.log(fails ? `${fails} FAILURES` : 'ALL PASS');
  process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
