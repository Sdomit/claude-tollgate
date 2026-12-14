import { test } from 'node:test'
import assert from 'node:assert/strict'
import { autoCleanupOn, toggledConfig, tollgateInstalled } from '../../src/tollgate.ts'

test('tollgateInstalled: only a tollgate@ key in the registry counts', () => {
  assert.equal(tollgateInstalled('{"version":2,"plugins":{"tollgate@tollgate":[{}]}}'), true)
  assert.equal(tollgateInstalled('{"version":2,"plugins":{"token-optimizer@tollgate":[{}]}}'), false)
  for (const t of ['', 'not json', 'null', '{}']) assert.equal(tollgateInstalled(t), false, t)
})

test('toggledConfig: flips auto_cleanup and keeps the threshold', () => {
  const on = toggledConfig('{"auto_cleanup": false, "cleanup_threshold": 180000}')
  assert.deepEqual(JSON.parse(on), { auto_cleanup: true, cleanup_threshold: 180000 })
  assert.equal(autoCleanupOn(on), true)
  assert.equal(autoCleanupOn(toggledConfig(on)), false)
  assert.deepEqual(JSON.parse(toggledConfig('')), { auto_cleanup: true })
  assert.equal(autoCleanupOn('{"auto_cleanup": "yes"}'), false)
})
