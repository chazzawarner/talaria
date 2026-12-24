/** Bugs put into a copy of the page on purpose. A rule that has never caught one proves nothing. */
export const plants = [
  { rule: 'oneInstant', file: 'panels/Trajectory.tsx', from: 'data-testid="viewport-time" data-time={r.time[k]}', to: 'data-testid="viewport-time" data-time={r.time[over ?? k]}' },
  { rule: 'onlyRecordedTimes', file: 'panels/Signals.tsx', from: 'data-time={record.time[k]}', to: 'data-time={record.time[k]! + (over ?? 0) / 1e5}' },
  { rule: 'verdictIsTheRecords', file: 'record.ts', from: 'if (!r.passed) return { passed: false, reason: outcome }', to: 'if (!r.passed) return { passed: r.failed > 0, reason: outcome }' },
  { rule: 'passedMeansNoAlarm', file: 'record.ts', from: 'if (r.failed > 0) return', to: 'if (!r.passed && r.failed > 0) return', also: { from: 'if (!r.passed) return { passed: false, reason: outcome }', to: 'if (!r.passed) return { passed: r.failed > 0, reason: outcome }' } },
  { rule: 'twoAlarmsAtMost', file: 'panels/Trajectory.tsx', from: 'listsFailures ? r.checks', to: 'panel ? r.checks' },
  { rule: 'askedRunOpens', file: 'store.ts', from: 'if (mine === opening) set(', to: 'if (mine) set(' },
  { rule: 'tooltipNamesItsPlot', file: 'panels/Signals.tsx', from: 'shown.find((s) => s.key === key)', to: '(key ? shown[0] : undefined)' },
  { rule: 'noConsoleErrors', file: 'panels/Signals.tsx', from: '<Strip key={s.key}', to: '<Strip key={s.unit}' },
  { rule: 'noUnhandledPromiseRejections', file: 'store.ts', from: 'openError: e instanceof Error ? e.message : String(e) }', to: 'openError: String(e) }; void Promise.reject(e)' },
  { rule: 'noUncaughtExceptions', file: 'panels/State.tsx', from: 'tip?.record === record ? tip.of', to: 'tip ? tip.of' },
]
