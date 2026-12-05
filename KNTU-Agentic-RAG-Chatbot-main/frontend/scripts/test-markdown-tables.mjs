import assert from 'node:assert/strict'
import {
  isSeparatorRow,
  isTableStart,
  parseTableBlock,
  splitTableBlocks,
  splitTableRow,
} from '../src/utils/markdownTable.js'

const lines = [
  '| نام | مقدار |',
  '| :--- | ---: |',
  '| الف | ۱ |',
  '| ب | \\| |',
]

assert.equal(isSeparatorRow(lines[1]), true)
assert.equal(isTableStart(lines, 0), true)
assert.deepEqual(splitTableRow(lines[3]), ['ب', '|'])

const table = parseTableBlock(lines)
assert.deepEqual(table.headers, ['نام', 'مقدار'])
assert.deepEqual(table.rows, [
  ['الف', '۱'],
  ['ب', '|'],
])
assert.equal(table.align[0], 'right')
assert.equal(table.align[1], 'left')

const segments = splitTableBlocks(
  'متن قبل\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nمتن بعد',
)
assert.equal(segments.length, 3)
assert.equal(segments[0].type, 'text')
assert.equal(segments[1].type, 'table')
assert.deepEqual(segments[1].headers, ['a', 'b'])
assert.deepEqual(segments[1].rows, [['1', '2']])
assert.equal(segments[2].type, 'text')

// A prose line containing a pipe must not become a table without a separator.
assert.equal(isTableStart(['متن | با پایپ', 'خط بعدی'], 0), false)
assert.deepEqual(splitTableBlocks('متن | با پایپ'), [
  { type: 'text', content: 'متن | با پایپ' },
])

// Missing cells are padded so every row has the header width.
const padded = parseTableBlock(['| a | b | c |', '|---|---|---|', '| 1 |'])
assert.deepEqual(padded.rows, [['1', '', '']])

console.log('markdown table tests passed')
