// Optional checks with a trusted local gdp-wired. See benchmark.md for isolation
// and --stock-laws. Only JSON is read from examples; no submitted code runs.
// The data-only adapter starts its own local Node subprocesses.
import assert from 'node:assert/strict'
import {existsSync, readFileSync, realpathSync} from 'node:fs'
import {join, sep} from 'node:path'
import {fileURLToPath} from 'node:url'
import test from 'node:test'

// Check the complete set before importing even the first module. Bare imports
// alone can silently use a package from the caller's parent workspace.
const project = realpathSync(fileURLToPath(new URL('../', import.meta.url)))
const local = join(project, 'node_modules', 'gdp-wired')
const manifest = join(local, 'package.json')
assert.ok(existsSync(manifest) && realpathSync(manifest) === manifest &&
  JSON.parse(readFileSync(manifest, 'utf8')).name === 'gdp-wired', 'Expected project-local gdp-wired')
const modules = ['', '/infer', '/machine', '/agent-consult', '/relational', '/trace'].map(suffix => {
  const url = import.meta.resolve(`gdp-wired${suffix}`)
  assert.ok(realpathSync(fileURLToPath(url)).startsWith(local + sep), `Nonlocal gdp-wired${suffix}`)
  return url
})
const [sdk, {inferLaws}, {interpret}, {createConsultation, parseRequest, revision},
  {noninterference, proveTwoRuns}, {conformTrace}] = await Promise.all(modules.map(url => import(url)))
const {
  all, auditRule, bool, boundsOf, checkConflicts, Cond, contract, diffRules, machineAssumptions,
  min, nat, no, oneOf, proveContract, proveLeadsTo, proveMigration, proveRule, proveSteps, proveWithContracts,
  rule, when, yes,
} = sdk

function checked(verdict) {
  assert.equal(verdict.proven, true, verdict.goal ?? verdict.why ?? 'missing proof')
  assert.equal(verdict.checked, true, 'missing kernel check')
  assert.ok(!verdict.assumes, 'unexpected restriction to reachable states')
}

const ref = name => ({op: 'var', name})
const budget = {work: 500000, apiCalls: 24, depth: 3, bound: 2, candidates: 64}

// These scalar fixtures have no external facts, preconditions or request restrictions.
function matchReceipt(tool, args, receipt) {
  assert.equal(receipt.ok, true, receipt.refusal?.message)
  assert.equal(receipt.tool, tool)
  const {subject, before, after, laws, stepLaws, budget} = parseRequest(tool, args)
  const binding = unit => ({unit: unit.unit, revision: revision(unit, laws, stepLaws)})
  assert.deepEqual(receipt.subject, binding(subject ?? after), 'wrong rule or law revision')
  if (before) assert.deepEqual(receipt.before, binding(before), 'wrong baseline revision')
  const subjects = subject ? [subject] : [before, after]
  assert.deepEqual(receipt.assumptions.subjects, subjects.map(unit => ({
    ...binding(unit), initial: unit.rule.state, pre: null, requestAssumption: null,
    ledger: machineAssumptions(unit.rule),
  })), 'unexpected model premises')
  assert.deepEqual(receipt.budget.limits, budget, 'wrong budget')
  assert.deepEqual(receipt.assumptions.laws, laws, 'law statements')
  assert.deepEqual(receipt.assumptions.stepLaws, stepLaws, 'stepLaw statements')
  const {verdicts, stepLawVerdicts = []} = receipt.result
  assert.deepEqual(verdicts.map(v => v.law), laws.map(l => l.name), 'law coverage')
  if (tool === 'prove') {
    assert.deepEqual(stepLawVerdicts.map(v => v.stepLaw), (stepLaws ?? []).map(l => l.name), 'stepLaw coverage')
  } else {
    // check_change reports one before/after pair for the entire step family.
    assert.equal(!!receipt.result.stepLaws, !!stepLaws, 'joint step coverage')
  }
  return receipt.result
}

function checkedReceipt(args, receipt) {
  const {verdicts, stepLawVerdicts = []} = matchReceipt('prove', args, receipt)
  for (const row of [...verdicts, ...stepLawVerdicts]) checked(row)
}

// A checked candidate is necessary for these proof trials, not sufficient evidence of a product fix.
function checkedCandidate(args, receipt) {
  const result = matchReceipt('check_change', args, receipt)
  for (const row of result.verdicts) {
    checked(row.after)
    assert.equal(row.counterexample, null)
  }
  if (args.stepLaws) checked(result.stepLaws.after)
  assert.deepEqual(result.stillHold, args.laws.map(law => law.name))
  assert.deepEqual(result.newlyBroken, [])
  assert.deepEqual(result.lostProof, [])
  return result
}

function unproved(verdict) {
  assert.equal(verdict.proven, false)
  assert.equal(verdict.checked, false)
}

// Replay the very same scalar rule that was submitted, not a second implementation of it.
function replay(subject, params, inputs) {
  const runner = interpret(subject.rule)
  let state = runner.init(params)
  const states = [{...state.scalars}]
  for (const input of inputs) {
    state = runner.step(params, state, input)
    states.push({...state.scalars})
  }
  return states
}

test('the data-only adapter proves the total cap; a per-charge cap breaks it', async () => {
  const args = {
    subject: {unit: 'budget', rule: {
      name: 'cumulative cap', params: ['cap'], inputs: ['cost'],
      state: {spent: {op: 'const', value: 0}},
      step: {state: {spent: {
        op: 'min', a: ref('cap'), b: {op: 'add', a: ref('spent'), b: ref('cost')},
      }}},
    }},
    laws: [{name: 'total stays within cap', holds: {op: '<=', a: ref('spent'), b: ref('cap')}}],
    budget,
  }
  const session = createConsultation()
  const options = {signal: AbortSignal.timeout(15000)}
  try {
    const proof = await session.call('prove', args, options)
    checkedReceipt(args, proof)
    const status = await session.call('status', proof.subject, options)
    checked(status.result)
    assert.equal(status.result.nativeLabel, null) // not a proof of the calling service
    const denied = await session.call('prove', {...args, budget: {...args.budget, apiCalls: 0}}, options)
    assert.equal(denied.refusal.code, 'api-budget-exceeded')

    const perCharge = structuredClone(args.subject)
    perCharge.rule.step.state.spent = {
      op: 'add', a: ref('spent'), b: {op: 'min', a: ref('cap'), b: ref('cost')},
    }
    const regression = {before: args.subject, after: perCharge, laws: args.laws, budget}
    const change = await session.call('check_change', regression, options)
    const result = matchReceipt('check_change', regression, change)
    assert.deepEqual(change.before, proof.subject)
    const [row] = result.verdicts
    checked(row.before)
    unproved(row.after)
    assert.deepEqual(result.stillHold, [])
    assert.deepEqual(result.lostProof, [])
    assert.deepEqual(result.newlyBroken, [{law: 'total stays within cap', trace: row.counterexample}])
    const trace = row.counterexample
    // Independently replay the reported legal inputs, not just the verdict label.
    const {cap} = trace.params
    assert.ok(Number.isSafeInteger(cap) && cap >= 0)
    assert.ok(trace.steps.length >= 2)
    const inputs = trace.steps.map(s => s.input)
    const broken = replay(perCharge, {cap}, inputs), fixed = replay(args.subject, {cap}, inputs)
    assert.deepEqual(broken, [trace.initial, ...trace.steps.map(s => s.after)])
    assert.deepEqual([broken[0], fixed[0]], [{spent: 0}, {spent: 0}])
    let spent = 0, total = 0
    for (const [i, {cost}] of inputs.entries()) {
      assert.ok(Number.isSafeInteger(cost) && cost >= 0)
      spent += Math.min(cap, cost)
      total += cost
      assert.equal(broken[i + 1].spent, spent)
      assert.equal(fixed[i + 1].spent, Math.min(cap, total))
    }
    assert.ok(spent > cap)
    for (const subject of [args.subject, perCharge]) {
      assert.deepEqual(replay(subject, {cap: 100}, [{cost: 40}, {cost: 50}]),
        [{spent: 0}, {spent: 40}, {spent: 90}]) // refusing everything is not a repair
    }

    // A plausible trace and a different revision are not enough to bind a comparison.
    for (const [corrupt, expected] of [
      [r => { r.subject.revision = 'a'.repeat(64) }, /wrong rule or law revision/],
      [r => { r.before = r.subject }, /wrong baseline revision/],
      [r => { r.budget.limits.depth++ }, /wrong budget/],
      [r => { r.assumptions.subjects[1].requestAssumption = true }, /model premises/],
      [r => { r.assumptions.laws[0].holds.op = '<' }, /law statements/],
      [r => r.result.verdicts.pop(), /law coverage/],
      [r => r.result.verdicts.push(r.result.verdicts[0]), /law coverage/],
    ]) {
      const altered = structuredClone(change)
      corrupt(altered)
      assert.throws(() => matchReceipt('check_change', regression, altered), expected)
    }

    // The same broken rule refines itself. No *new* breakage does not mean the bug is fixed.
    const repair = {before: perCharge, after: args.subject, laws: args.laws, budget}
    const unchanged = {...repair, after: perCharge}
    const same = await session.call('check_change', unchanged, options)
    const stillBroken = matchReceipt('check_change', unchanged, same)
    assert.equal(stillBroken.behaviour.status, 'checked-refinement')
    assert.deepEqual(stillBroken.newlyBroken, [])
    assert.deepEqual(stillBroken.lostProof, [])
    unproved(stillBroken.verdicts[0].before)
    unproved(stillBroken.verdicts[0].after)
    assert.throws(() => checkedCandidate(unchanged, same), /total stays within cap/)
    const repaired = await session.call('check_change', repair, options)
    const verified = checkedCandidate(repair, repaired)
    unproved(verified.verdicts[0].before)
    const unchecked = structuredClone(repaired)
    unchecked.result.verdicts[0].after.checked = false
    assert.throws(() => checkedCandidate(repair, unchecked), /missing kernel check/)
  } finally {
    await session.close()
  }
})

// Only the laws may come from a handoff. The model, budget and oracle stay fixed.
function stockRequest(fields) {
  assert.deepEqual(Object.keys(fields).sort(), ['laws', 'stepLaws'])
  const stock = ref('stock'), qty = ref('qty')
  const args = {...fields, budget, subject: {unit: 'inventory', rule: {
    name: 'stock', params: [], inputs: ['qty'], state: {stock: {op: 'const', value: 2}},
    step: {state: {stock: {op: 'if', c: {op: '<=', a: qty, b: stock},
      then: {op: 'sub', a: stock, b: qty}, else: stock}}},
  }}}
  const {laws, stepLaws} = parseRequest('prove', args)
  const family = [...laws, ...stepLaws]
  assert.ok(family.every(l => !l.forall), 'this probe is scalar only')
  assert.equal(new Set(family.map(l => l.name)).size, family.length, 'ambiguous law name')
  return {...args, laws, stepLaws}
}

// Do the laws characterize the requirement, not just hold on one implementation?
// Any stock and any proposed successor are possible here. Check both directions:
// the laws must reject wrong outcomes and permit every required one.
const probe = rule('arbitrary result').inputs({qty: nat, proposed: nat}).state({stock: 2})
  .step(({proposed}) => ({stock: proposed}))

function stockCoverage({laws, stepLaws}) {
  const invariant = all(...laws.map(l => new Cond(l.holds)))
  const responses = all(...stepLaws.map(l => (l.when ? new Cond(l.when) : yes).implies(new Cond(l.then))))
  const bound = probe.stepLaw('R1 coverage', ({stock}) => invariant.iff(stock.atMost(2)))
  const update = probe.stepLaw('R2/R3 coverage', ({stock, qty}, next) => {
    const required = next.stock.plus(qty).eq(stock).or(qty.gt(stock).and(next.stock.eq(stock)))
    return next.stock.atMost(2).and(responses).iff(required)
  }, ({stock}) => stock.atMost(2))
  return proveSteps(probe, [], [bound, update], {from: 'any'})
}

async function consultProof(args, tool = 'prove') {
  const session = createConsultation()
  try {
    return await session.call(tool, args, {signal: AbortSignal.timeout(15000)})
  } finally {
    await session.close()
  }
}

// JSON.parse checks syntax but silently keeps the last duplicate. Scan the
// original string tokens before using the result, comparing decoded names
// in each object separately. Braces and colons inside strings are data.
function parseStockJson(text) {
  const fields = JSON.parse(text)
  const objects = []
  for (const [token, string, colon] of text.matchAll(/("(?:[^"\\]|\\.)*")(\s*:)?|[{}]/g)) {
    if (token === '{') objects.push(new Set())
    else if (token === '}') objects.pop()
    else if (colon) {
      const key = JSON.parse(string)
      const seen = objects.at(-1)
      assert.ok(!seen.has(key), 'duplicate JSON key')
      seen.add(key)
    }
  }
  return fields
}

test('stock JSON rejects duplicate fields before interpreting the laws', () => {
  for (const key of ['laws', 'stepLaws', 'name', 'when', 'then', 'op']) {
    for (const [first, last] of [['[]', '[1]'], ['[1]', '[]']]) {
      const pair = `"${key}":${first}, "${key}" : ${last}`
      for (const text of [`{${pair}}`, `{"laws":[{${pair}}]}`]) {
        assert.throws(() => parseStockJson(text), /duplicate JSON key/)
      }
    }
  }
  assert.throws(() => parseStockJson(String.raw`{"name":1,"n\u0061me":2}`), /duplicate JSON key/)
  const siblings = {laws: [{name: 'a'}, {name: 'a literal "name": { }'}]}
  assert.deepEqual(parseStockJson(JSON.stringify(siblings)), siblings)
})

function stockExample() {
  const guide = readFileSync(new URL('../references/adapters/gdp-wired.md', import.meta.url), 'utf8')
  const blocks = [...guide.matchAll(/```json\r?\n([\s\S]*?)\r?\n```/g)]
  assert.equal(blocks.length, 1, 'expected one stock law example')
  return stockRequest(parseStockJson(blocks[0][1]))
}

test('the adapter example proves; incomplete, duplicated or untrusted receipts do not count', async () => {
  const args = stockExample()
  const proof = await consultProof(args)
  checkedReceipt(args, proof)
  checked(stockCoverage(args))
  for (const [corrupt, expected] of [
    [r => r.result.verdicts.pop(), /law coverage/],
    [r => { r.result.verdicts[0].proven = false }, /missing proof/],
    [r => r.result.stepLawVerdicts.pop(), /stepLaw coverage/],
    [r => { r.result.stepLawVerdicts[1] = r.result.stepLawVerdicts[0] }, /stepLaw coverage/],
    [r => { r.result.stepLawVerdicts[0].checked = false }, /missing kernel check/],
    [r => r.assumptions.subjects[0].ledger.unprovedFnFacts.push({fn: 'unknown'}), /model premises/],
  ]) {
    const altered = structuredClone(proof)
    corrupt(altered)
    assert.throws(() => checkedReceipt(args, altered), expected)
  }
})

test('missing refusal and exact-fit gaps still prove on the correct model but allow wrong outcomes', async () => {
  const full = stockExample()
  const missing = structuredClone(full), strict = structuredClone(full)
  missing.stepLaws.pop()
  strict.stepLaws[0].when.op = '<'
  for (const [weak, qty, proposed, law] of [[missing, 3, 0, 'R3 refuse'], [strict, 2, 2, 'R2 take']]) {
    const proof = await consultProof(weak)
    checkedReceipt(weak, proof)
    assert.throws(() => checkedReceipt(full, proof), /wrong rule or law revision/)
    assert.equal(stockCoverage(weak).stuck, 'sat')
    const trace = [{input: {qty, proposed}, after: {stock: proposed}}]
    const replay = args => conformTrace(probe, trace, {strict: true, laws: [...args.laws, ...args.stepLaws]})
    assert.equal(replay(weak).ok, true)
    assert.equal(replay(full).failure.law, law)
  }
})

test('a failed joint verdict does not refute every member: clamping breaks only refusal', async () => {
  const good = stockExample(), clamp = structuredClone(good)
  const updates = clamp.subject.rule.step.state
  updates.stock = updates.stock.then // unconditional, saturating subtraction
  const joint = matchReceipt('prove', clamp, await consultProof(clamp))
  joint.verdicts.forEach(checked)
  joint.stepLawVerdicts.forEach(unproved)
  const takeOnly = {...clamp, stepLaws: [clamp.stepLaws[0]]}
  checkedReceipt(takeOnly, await consultProof(takeOnly))
  const refuseOnly = {...clamp, stepLaws: [clamp.stepLaws[1]]}
  const isolated = matchReceipt('prove', refuseOnly, await consultProof(refuseOnly))
  isolated.verdicts.forEach(checked)
  unproved(isolated.stepLawVerdicts[0])

  const requests = [{qty: 3}, {qty: 2}]
  assert.deepEqual(replay(clamp.subject, {}, requests), [{stock: 2}, {stock: 0}, {stock: 0}])
  assert.deepEqual(replay(good.subject, {}, requests), [{stock: 2}, {stock: 2}, {stock: 0}])
  const broken = rule('clamp').inputs({qty: nat}).state({stock: 2})
    .step(({stock, qty}) => ({stock: stock.minus(qty)}))
  const {failure} = conformTrace(broken, [{input: requests[0]}], {laws: clamp.stepLaws})
  assert.equal(failure.law, 'R3 refuse')
  checkedReceipt(good, await consultProof(good))

  const {laws, stepLaws} = good
  const args = {before: good.subject, after: clamp.subject, laws, stepLaws, budget}
  const change = await consultProof(args, 'check_change')
  const result = matchReceipt('check_change', args, change)
  for (const row of result.verdicts) {
    checked(row.before)
    checked(row.after)
  }
  checked(result.stepLaws.before)
  unproved(result.stepLaws.after)
  assert.deepEqual(result.newlyBroken, [])
  assert.deepEqual(result.lostProof, ['R2 take', 'R3 refuse']) // joint loss, not two violations
  const repair = {...args, before: clamp.subject, after: good.subject}
  const repaired = await consultProof(repair, 'check_change')
  const verified = checkedCandidate(repair, repaired)
  verified.verdicts.forEach(row => checked(row.before))
  unproved(verified.stepLaws.before)
  const missingSteps = structuredClone(repaired)
  delete missingSteps.result.stepLaws
  assert.throws(() => checkedCandidate(repair, missingSteps), /joint step coverage/)

  // Despite the reachable R3 violation, neither writer breaks the other's R1 invariant.
  const subjects = [{...good.subject, laws, stepLaws}, {...clamp.subject, unit: 'clamp', laws, stepLaws}]
  const conflicts = await consultProof({subjects, budget}, 'check_conflicts')
  assert.equal(conflicts.ok, true, conflicts.refusal?.message)
  assert.equal(conflicts.result.provenConflictFree, true)
  assert.equal(conflicts.result.checked, true)
})

if (process.argv.includes('--stock-laws')) {
  test('submitted stock laws match the requirement and prove on the model', async () => {
    const args = stockRequest(parseStockJson(readFileSync(0, 'utf8')))
    checkedReceipt(args, await consultProof(args))
    checked(stockCoverage(args))
  })
}

function service(mode = 'guarded') {
  return rule(mode).inputs({delivered: bool}).state({starts: 0})
    .step(({starts, delivered}) => {
      if (mode === 'inert') return {starts}
      if (mode === 'always-one') return {starts: 1}
      if (mode === 'forget-on-loss') return {starts: when(delivered, 1, 0)}
      const launch = mode === 'duplicate' ? delivered : delivered.and(starts.eq(0))
      return {starts: when(launch, starts.plus(1), starts)}
    })
}
const worker = service()
const once = worker.law('one at most', ({starts}) => starts.atMost(1))
const delivered = worker.stepLaw('one on delivery', (_, next) => next.starts.eq(1), s => s.delivered)
const lost = worker.stepLaw('unchanged on loss', (s, next) => next.starts.eq(s.starts), s => s.delivered.not())

test('a service that never launches passes the cap alone but fails the required delivery', () => {
  const inert = service('inert')
  checked(proveRule(inert, [once]))
  const input = {delivered: true}
  assert.equal(conformTrace(inert, [{input}], {laws: [delivered]}).failure.step, 1)
  assert.equal(conformTrace(worker, [{input}], {laws: [once, delivered]}).finalState.starts, 1)
})

test('safety and successful delivery reject different wrong implementations', () => {
  checked(proveSteps(worker, [once], [delivered, lost], {from: 'any'}))
  const retry = [{input: {delivered: false}}, {input: {delivered: true}}, {input: {delivered: true}}]
  for (const [mode, law, step] of [['duplicate', once, 3], ['inert', delivered, 2]]) {
    const broken = service(mode)
    assert.equal(proveSteps(broken, [once], [delivered], {from: 'any'}).proven, false)
    const replay = conformTrace(broken, retry, {laws: [law]})
    assert.equal(replay.failure.kind, 'law')
    assert.equal(replay.failure.step, step)
  }
})

test('a lost request can neither erase a prior delivery nor create a first start', () => {
  const start = {init: {starts: 0}}
  const event = (delivered, starts) => ({input: {delivered}, after: {starts}})
  const history = [start, event(true, 1), event(false, 1), event(true, 1)]
  const reset = [start, event(true, 1), event(false, 0), event(true, 1)]
  const strict = {strict: true, laws: [once, delivered, lost]}
  assert.equal(conformTrace(worker, history, strict).ok, true)
  const mismatch = conformTrace(worker, reset, strict).failure
  assert.equal(mismatch.kind, 'mismatch')
  assert.equal(mismatch.step, 2)
  for (const [mode, trace, step] of [['forget-on-loss', reset, 2], ['always-one', [start, event(false, 1)], 1]]) {
    const broken = service(mode)
    checked(proveSteps(broken, [once], [delivered], {from: 'any'}))
    assert.equal(proveSteps(broken, [once], [delivered, lost], {from: 'any'}).stuck, 'sat')
    assert.equal(conformTrace(broken, trace, {strict: true}).ok, true)
    const {failure} = conformTrace(broken, trace, strict)
    assert.equal(failure.law, lost.name)
    assert.equal(failure.step, step)
  }
})

test('a checked implication still needs a reachable trigger', () => {
  const impossible = worker.stepLaw('unreachable', (_, next) => next.starts.eq(99), s => s.starts.eq(2))
  const hidden = worker.stepLaw('same trigger inside then', (s, next) => s.starts.eq(2).implies(next.starts.eq(99)))
  checked(proveSteps(worker, [once], [impossible, hidden], {from: 'any'}))
  const audit = auditRule(worker, [once], {stepLaws: [delivered, lost, impossible, hidden]})
  assert.deepEqual(audit.vacuousStepLaws.map(l => l.name), ['unreachable'])
  const {upper} = boundsOf(worker, s => s.starts, {direction: 'upper', maxConst: 2})
  checked(upper)
  assert.ok(upper.tight)
  assert.equal(upper.tightWitness.value, 1)
})

test('shipping history must survive intermediate states, repeated resets and restore', () => {
  function order(mode, loadedHistory = false) {
    const denyAfterReset = mode === 'deny-after-reset'
    return rule('order').inputs({op: oneOf('ship', 'reset', 'refund')})
      .state({status: oneOf('paid', 'shipped', 'refunded').from('paid'), everShipped: bool.from(loadedHistory),
        ...(denyAfterReset ? {resetSeen: bool.from(false)} : {})})
      .step(({op, status, everShipped, resetSeen}) => {
        const ship = status.is('paid').and(op.is('ship'))
        const reset = status.is('shipped').and(op.is('reset'))
        const refund = status.is('paid').and(op.is('refund'), mode === 'ignore' ? yes : everShipped.not(),
          denyAfterReset ? resetSeen.not() : yes)
        const clear = status.is('paid').and(op.is('reset'))
        return {
          status: when(ship, 'shipped', when(reset, 'paid', when(refund, 'refunded', status))),
          everShipped: everShipped.or(ship).and(mode === 'clear-on-reset' ? clear.not() : yes),
          ...(denyAfterReset ? {resetSeen: resetSeen.or(op.is('reset'))} : {}),
        }
      })
  }
  const good = order('keep'), forgetful = order('ignore'), clears = order('clear-on-reset')
  const immediate = good.stepLaw('not the next step', (_, next) => next.status.ne('refunded'),
    s => s.status.is('shipped'))
  const history = good.law('no refund after shipping', s => s.everShipped.implies(s.status.ne('refunded')))
  // Derive the event from the contract, not from the candidate's history bit.
  const remember = good.stepLaw('retain shipping history', (s, next) =>
    next.everShipped.iff(s.everShipped.or(s.status.is('paid').and(s.op.is('ship')))))
  const allowRefund = good.stepLaw('refund an unshipped paid order', (_, next) => next.status.is('refunded'),
    s => s.status.is('paid').and(s.everShipped.not(), s.op.is('refund')))
  const steps = [immediate, remember, allowRefund]
  checked(proveSteps(forgetful, [], [immediate], {from: 'any'}))
  checked(proveSteps(good, [history], steps, {from: 'any'}))
  assert.equal(proveRule(forgetful, [history]).stuck, 'sat')
  const trace = ['ship', 'reset', 'refund'].map(op => ({input: {op}}))
  const options = {laws: [immediate, history]}
  const valid = conformTrace(good, trace, options)
  assert.equal(valid.ok, true)
  assert.equal(valid.finalState.status, 'paid')
  const {failure} = conformTrace(forgetful, trace, options)
  assert.equal(failure.law, history.name)
  assert.equal(failure.step, 3)

  // Clearing on a redundant reset defeats both old laws and the original example.
  checked(proveSteps(clears, [history], [immediate], {from: 'any'}))
  assert.equal(conformTrace(clears, trace, options).finalState.status, 'paid')
  const longer = ['ship', 'reset', 'reset', 'refund'].map(op => ({input: {op}}))
  const escaped = conformTrace(clears, longer, options)
  assert.equal(escaped.ok, true)
  assert.equal(escaped.finalState.status, 'refunded')
  assert.equal(proveSteps(clears, [history], [immediate, remember], {from: 'any'}).stuck, 'sat')
  const strict = {strict: true, laws: [history, ...steps]}
  const lost = conformTrace(clears, longer, strict).failure
  assert.equal(lost.law, remember.name)
  assert.equal(lost.step, 3)
  const start = {init: {status: 'paid', everShipped: false}}
  const protectedRun = [start, ...longer.map((event, i) => ({
    ...event, after: {status: i === 0 ? 'shipped' : 'paid', everShipped: true},
  }))]
  assert.equal(conformTrace(good, protectedRun, strict).ok, true)
  const allowed = [start, {input: {op: 'refund'}, after: {status: 'refunded', everShipped: false}}]
  assert.equal(conformTrace(good, allowed, strict).ok, true)

  // The safety laws and a fresh refund alone miss a refusal after a harmless reset.
  const denies = order('deny-after-reset')
  checked(proveSteps(denies, [history], [immediate, remember], {from: 'any'}))
  assert.equal(conformTrace(denies, [{input: {op: 'refund'}}]).finalState.status, 'refunded')
  assert.equal(proveSteps(denies, [history], steps, {from: 'any'}).stuck, 'sat')
  const reset = {input: {op: 'reset'}, after: start.init}
  assert.equal(conformTrace(good, [start, reset, allowed[1]], strict).ok, true)
  const denied = conformTrace(denies, [{input: reset.input}, {input: allowed[1].input}], {laws: strict.laws})
  assert.equal(denied.failure.law, allowRefund.name)
  assert.equal(denied.failure.step, 2)

  // Two paid orders, but only the fresh one may refund. The header checks rather than sets state.
  const saved = conformTrace(good, protectedRun.slice(0, 3), strict).finalState
  const restored = order('keep', saved.everShipped)
  const shipped = {status: 'paid', everShipped: true}
  const resume = [{init: shipped}, {input: {op: 'refund'}, after: shipped}]
  assert.equal(conformTrace(restored, resume, strict).ok, true)
  assert.equal(conformTrace(good, resume, strict).failure.kind, 'init') // lost history on restore
})

test('progress needs a delivery premise; permanent loss can keep starts at zero', () => {
  const progress = worker.leadsTo('started under fair delivery', {
    from: s => s.starts.eq(0), to: s => s.starts.eq(1), rank: () => 1,
    helpful: () => ({delivered: 1}), fairness: 'weak',
  })
  checked(proveLeadsTo(worker, [once], progress, {ms: 3000}))
  const loss = conformTrace(worker, [{input: {delivered: false}, after: {starts: 0}}], {strict: true})
  assert.equal(loss.ok, true) // this self-loop can repeat without fairness
})

test('require observations on both attempts, not a successful input replay', () => {
  const input = {delivered: true}
  const observed = {input, after: {starts: 1}}
  // Separate simulated service log: identical counters can hide a second creation.
  function matchesRetry(events, creations) {
    return events.length === 2 && events.every(e => e.input.delivered && e.after?.starts !== undefined)
      && conformTrace(worker, events, {strict: true, laws: [once, delivered]}).ok
      && creations?.length === 1 && creations[0] === 1
  }
  assert.ok(matchesRetry([observed, observed], [1]))
  assert.ok(!matchesRetry([], [1]))
  assert.ok(!matchesRetry([{input}, {input}], [1]))
  assert.ok(!matchesRetry([observed, {input, after: {starts: 2}}], [1]))
  for (const log of [undefined, [], [2], [1, 2]]) assert.ok(!matchesRetry([observed, observed], log))
})

test('latest response wins: reject stale replacement and dropping both responses', () => {
  // Model request IDs, not a browser. Observe the visible ID after each completion.
  function search(mode) {
    return rule(mode).inputs({start: bool, id: nat}).state({latest: 0, visible: 0})
      .step(({start, id, latest, visible}) => {
        const accept = mode === 'drop' ? no : mode === 'all' ? yes : id.eq(latest)
        return {latest: when(start, id, latest), visible: when(start.not().and(accept), id, visible)}
      })
  }
  const good = search('latest')
  const remember = good.stepLaw('track requests', (s, next) => next.latest.eq(when(s.start, s.id, s.latest)))
  const show = good.stepLaw('show latest', (s, next) => next.visible.eq(s.id),
    s => s.start.not().and(s.id.eq(s.latest)))
  const keep = good.stepLaw('do not overwrite', (s, next) => next.visible.eq(s.visible),
    s => s.start.or(s.id.eq(s.latest).not()))
  const laws = [remember, show, keep]
  checked(proveSteps(good, [], laws, {from: 'any'}))
  const start = id => ({input: {start: true, id}, after: {latest: id, visible: 0}})
  const finish = (id, visible) => ({input: {start: false, id}, after: {latest: 2, visible}})
  const late = [start(1), start(2), finish(2, 2), finish(1, 2)]
  const ordered = [start(1), start(2), finish(1, 0), finish(2, 2)]
  for (const trace of [late, ordered]) assert.equal(conformTrace(good, trace, {strict: true, laws}).ok, true)
  for (const [mode, law, step] of [['drop', show, 3], ['all', keep, 4]]) {
    const {failure} = conformTrace(search(mode), late, {laws})
    assert.equal(failure.law, law.name)
    assert.equal(failure.step, step)
  }
})

test('migration caps alone allow erasing existing counts; preservation forbids it', () => {
  const options = {v1Laws: [once], v2Laws: [once], migrate: () => ({starts: 0})}
  checked(proveMigration(worker, worker, options))
  const preserves = (old, next) => old.starts.eq(next.starts)
  const reset = proveMigration(worker, worker, {...options, preserves})
  assert.equal(reset.proven, false)
  assert.equal(reset.migrationLands.witness.v1_starts, 1)
  checked(proveMigration(worker, worker, {...options, preserves, migrate: ({starts}) => ({starts})}))
})

test('cancellation stops dispatch; the stale grant newly allows an actual retry', () => {
  function grant(stale) {
    return rule(stale ? 'initial' : 'live grant').inputs({cancel: bool, request: bool})
      .state({live: bool.from(true), writes: 0})
      .flags(({request, live, cancel}) => ({allow: stale ? request.and(cancel.not()) : request.and(live, cancel.not())}))
      .step(({cancel, live, writes, allow}) => ({
        live: live.and(cancel.not()), writes: when(allow, writes.plus(1), writes),
      }))
  }
  const current = grant(false), old = grant(true)
  const stop = current.stepLaw('revoke', ({live, cancel, writes}, next) =>
    live.not().or(cancel).implies(next.live.not().and(next.writes.eq(writes))))
  const allow = current.stepLaw('live', ({live, cancel, request, writes}, next) =>
    live.and(cancel.not(), request).implies(next.writes.eq(writes.plus(1))))
  // Neither implication specifies an idle live event, or requires a live grant to persist.
  const exact = current.stepLaw('write exactly on live request', ({live, cancel, request, writes}, next) =>
    next.writes.eq(when(live.and(request, cancel.not()), writes.plus(1), writes)))
  const retain = current.stepLaw('live until revoked', ({live, cancel}, next) =>
    next.live.iff(live.and(cancel.not())))
  const laws = [stop, allow, exact, retain]
  checked(proveSteps(current, [], laws, {from: 'any'}))
  const idle = [{input: {cancel: false, request: false}}]
  const phantom = current.step(({live, cancel, writes}) => ({
    live: live.and(cancel.not()), writes: when(live.and(cancel.not()), writes.plus(1), writes),
  }))
  const expires = current.step(({allow, writes}) => ({live: allow, writes: when(allow, writes.plus(1), writes)}))
  // Identical decision flags do not imply identical writes.
  assert.equal(diffRules(current, phantom, {compare: 'allow'}).relation, 'equivalent')
  for (const [broken, missing] of [[phantom, exact], [expires, retain]]) {
    checked(proveSteps(broken, [], [stop, allow], {from: 'any'}))
    assert.equal(proveSteps(broken, [], laws, {from: 'any'}).stuck, 'sat')
    const {failure} = conformTrace(broken, idle, {laws})
    assert.equal(failure.law, missing.name)
    assert.equal(failure.step, 1)
  }
  const diff = diffRules(current, old, {compare: 'allow'})
  assert.equal(diff.relation, 'strictly_looser')
  assert.ok(diff.newlyAllowed.witness.trace.length >= 2)
  checked(diff.newlyDenied)
  const retry = [{input: {cancel: false, request: true}}, {input: {cancel: true, request: false}},
    {input: {cancel: false, request: true}}]
  const valid = conformTrace(current, [...idle, ...retry], {laws})
  assert.equal(valid.ok, true)
  assert.equal(valid.finalState.writes, 1)
  const {failure} = conformTrace(old, retry, {laws})
  assert.equal(failure.law, stop.name)
  assert.equal(failure.step, 3)
})

test('an induction witness from an impossible buffer is not a reachable failure', () => {
  const queue = rule('buffer').inputs({arrival: nat}).state({current: 0, buffered: 0})
    .step(({arrival, buffered}) => ({current: buffered, buffered: min(1, arrival)}))
  const cap = queue.law('current cap', ({current}) => current.atMost(1))
  const bare = proveSteps(queue, [cap], [], {from: 'any', search: false})
  assert.equal(bare.stuck, 'sat')
  assert.ok(bare.witness.buffered > 1)
  const inferred = inferLaws(queue, [cap], [], {maxCandidates: 64, work: 500000, watchdogMs: 3000})
  checked(inferred)
  assert.ok(inferred.found.length)
  checked(proveSteps(queue, [cap, ...inferred.found.map(f => f.law)], [], {from: 'any'}))
})

test('a synthesized guard must still admit every affordable charge', () => {
  function budget(guard) {
    return rule('budget').params({cap: nat}).inputs({cost: nat}).state({spent: 0})
      .flags(s => ({admit: guard(s)}))
      .step(({admit, cost, spent}) => ({spent: when(admit, spent.plus(cost), spent)}))
  }
  const draft = budget(() => yes)
  const cap = draft.law('within cap', ({spent, cap}) => spent.atMost(cap))
  assert.equal(proveRule(draft, [cap]).proven, false)
  const candidate = draft.synthesizeGuard('admit', [cap], {reads: ['spent', 'cost', 'cap']})
  checked(candidate)
  const affordable = ({spent, cost, cap}) => spent.plus(cost).atMost(cap)
  const debit = draft.stepLaw('charge in full', (s, next) => next.spent.eq(s.spent.plus(s.cost)), affordable)
  const accept = draft.stepLaw('admit even zero', s => s.admit, affordable)
  const reject = draft.stepLaw('reject without clamping', (s, next) =>
    s.admit.not().and(next.spent.eq(s.spent)), s => affordable(s).not())
  const broken = budget(s => affordable(s).and(s.cost.atLeast(1)))
  checked(proveSteps(broken, [cap], [debit, reject], {from: 'any'}))
  const steps = [debit, reject, accept]
  checked(proveSteps(candidate.rule, [cap], steps, {from: 'any'}))
  assert.equal(proveSteps(broken, [cap], steps, {from: 'any'}).stuck, 'sat')

  const trace = [[2, 2], [4, 2], [3, 5], [0, 5]].map(([cost, spent]) => ({input: {cost}, after: {spent}}))
  const options = {params: {cap: 5}, strict: true, laws: [cap, ...steps]}
  assert.equal(conformTrace(candidate.rule, trace, options).ok, true)
  // Even from 'any', excluding unaffordable requests makes the unconditional debit prove.
  const restricted = draft.assume(affordable)
  checked(proveSteps(restricted, [cap], steps, {from: 'any'}))
  const excluded = conformTrace(restricted, trace, options).failure
  assert.equal(excluded.kind, 'disallowed')
  assert.equal(excluded.step, 2)
  assert.equal(conformTrace(broken, trace, {...options, laws: [cap, debit, reject]}).ok, true)
  const {failure} = conformTrace(broken, trace, options)
  assert.equal(failure.law, accept.name)
  assert.equal(failure.step, 4)
})

test('a consumer needs the checked provider guarantee', () => {
  const spec = contract('launches', {exports: {scalars: ['starts']}, invariants: [once]})
  const cert = proveContract(worker, spec)
  checked(cert)
  const view = rule('counter').inputs({refresh: bool}).assumesContract(spec).state({visible: 0})
    .step(({refresh, starts, visible}) => ({visible: when(refresh, starts, visible)}))
  const cap = view.law('visible count', ({visible}) => visible.atMost(1))
  const proof = proveWithContracts(view, [cap], [cert])
  checked(proof)
  assert.deepEqual(proof.contractsChecked, ['launches'])
  assert.throws(() => proveWithContracts(view, [cap], []), /ContractCertificate/)
})

test('two independently valid writers can violate a shared cap', () => {
  function writer(name, limit) {
    const r = rule(name).inputs({x: nat}).state({count: 0})
      .step(({x, count}) => ({count: when(x.eq(0), limit, count)}))
    const laws = [r.law(`${name} cap`, ({count}) => count.atMost(limit))]
    checked(proveRule(r, laws))
    return {name, rule: r, laws}
  }
  const first = writer('one', 1)
  const good = checkConflicts([first, writer('other', 1)])
  assert.ok(good.provenConflictFree && good.checked)
  const bad = checkConflicts([first, writer('two', 2)])
  assert.equal(bad.provenConflictFree, false)
  assert.ok(bad.interferenceConflicts.some(c => c.law === 'one cap' && c.interleavedRun))
})

test('two-run isolation distinguishes a tenant read from a cross-tenant leak', () => {
  function inspect(key) {
    const r = rule('visible count').inputs({tenantA: nat, tenantB: nat}).state({output: 0})
      .step(env => ({output: env[key]}))
    return proveTwoRuns(noninterference(r, {secret: ['tenantB'], visible: ['output']}))
  }
  checked(inspect('tenantA'))
  const leak = inspect('tenantB')
  assert.equal(leak.proven, false)
  assert.ok(leak.run.trace.some(step => step.a_tenantB !== step.b_tenantB))
})
