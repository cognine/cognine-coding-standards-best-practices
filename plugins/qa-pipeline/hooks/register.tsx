import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { PaneDecision, PaneFile, PaneHistory, PaneQuestion, PaneRow, PaneStep, PaneView } from '../types'
import { approvalLabel, type ApprovalLabel, warningSummary } from './wizard-model'
import { chromeLine, refreshOutcome, startNeedsChromeCheck } from './wizard-model'
import { PYTHON_CANDIDATES, PYTHON_PROBE, pythonProbeOk, SKIPPED_PURPLE, formatsNotice, formatCopies, ACTIVE_STATUSES, activityFor, answerConfirmed, routeControl, questionKey, pendingStatus, resumeChoices, parseRunStatus, staleRunNotice, formatDuration, waitStep, reconcileQuestion, retryableSkills, capabilityFor, validationLines, resumeDecision, timeoutTarget, traceabilityLine, type BackendSnapshot, type BackendView, approvalArtifact, approvalStatus, artifactsFor, CANCEL_REQUESTED_TEXT, CANCELLED_TEXT, cancelNotice, stalledNotice, artifactStillCurrent, canPress, conciseScreen, fileName, hardWrap, isRunActive, nodeInfo, orderedControls, parseBackend, phaseDetails, pickActiveRun, pickState, resolveFlow, resultSummary, checkpointStatus, checkpointDetails, SKILLS, skillRun, padLine, startCheck, startPrompt, truncate, viewAfterReload, wrapText, WIZARD_ORDER, wizardLabel, workflowLabel, workflowOutcome, STATE_COLOR, drillFocus, effectiveFocus, questionHost, gatedSkill, skillSteps, progressCounter, questionControls, skillStatusWord, EXTRA_FORMATS, outputFormatsText, noticeContext, skillInputSources, outputLine, mayConfirmStopped, detachRuns, isDetached, recoverableRun, beginRefresh, refreshedView, sameRun, liveDetail, liveNodeLabel, workflowHeaderLabel, allSkillsSummary, allSkillsCounts, type SkillSummaryRow, workflowStatusColor, statusTone, workflowTone } from './wizard-model'
import type { BackendState, ControlId, NodeLabel, ResultLink, SkillInfo } from './wizard-model'
import { icon } from './icons'
import type { IconName, IconTone } from './icons'

// Interactive pane for the QA Pipeline wizard: an optional UI adapter over the existing E2E skill.
//
// The orchestration guide (scripts/ORCHESTRATION.md, not a skill) stays the only engine. It asks its wizard
// questions with AskUserQuestion. Once the skill has been invoked in this session, this module answers
// that tool call itself: the real question and options are drawn in the pane, the person presses a
// button, and the hook returns the chosen label as the tool's result. The terminal dialog is never
// opened for those questions, and there is NO fallback to it: if the pane cannot show or receive a
// question the pane shows an error and the question is denied, so the wizard stops safely instead of
// waiting or asking in the terminal. Without this plugin the skill uses its normal terminal dialog.
//
// Waiting: a hook's own time is capped (10 s) but `$` calls are free, so the hook waits for the press
// through `$.process.run` sleeps and polls the decision in $.store (a press written after the hook started is invisible to $.state), up to WAIT_LIMIT_MS.
const PANE = 'qa-pipeline'
const EMPTY: PaneView = {
  title: 'QA Pipeline', rows: [], steps: [], phase: 'idle', question: null, picked: [], submitting: false, sent: false, mode: 'none', notice: '', noticeKind: '', refreshing: false, refreshSeq: 0, focusSkill: '', selected: [],
  status: 'Not started', answer: '', error: '', turnId: '', engaged: false, history: [], workflowFile: '', sentControl: null, resultNote: '', inputsOpen: false, inputKind: '', inputText: '', tick: 0, review: false, found: [], picks: [], versionPicks: {}, findNote: '', staleRun: null,
}
const view = atom({ plugin: 'qa-pipeline', key: 'view' } as const, EMPTY, { shape: 'view-16' })
// The pane -> hook handoff goes through $.store, not $.state: the SDK says every $.state.get of one dispatch reads ONE moment,
// so a hook that polls state for as long as it waits can never see a press written after it started (proven by bridge.test.tsx).
const DECISION_KEY = 'qa-pipeline.decision'
const DIAG_KEY = 'qa-pipeline.lastReadProblem' // the exact reason progress could not be read; diagnostics only, never drawn

const SHORT_ERROR = 'The selected action could not be completed. Please try again.'
const WAIT_LIMIT_MS = 2 * 60 * 1000 // short on purpose: a press that never arrives is reported within 2 minutes

// Off by default so nothing is written into the installed plugin; set TRACE = true to diagnose.
const TRACE = false
// Runtime trace of the question hook (diagnostic only): one line per event in <plugin root>/trace.log.
// Append-only (read, add, write) because the render handler and the question hook may run in separate environments.
async function trace($: { fs: { read: (p: string) => Promise<unknown>; write: (p: string, t: string) => Promise<void> }; plugin: { root: string } }, msg: string): Promise<void> {
  if (!TRACE) return
  const file = `${$.plugin.root}/trace.log`
  try {
    let old = ''
    try { old = String(await $.fs.read(file)) } catch { /* first line */ }
    await $.fs.write(file, `${old}${new Date().toISOString()} ${msg}
`)
  } catch { /* tracing never breaks the hook */ }
}
// The action is already chosen (E2E pipeline), so the wizard's own rule "skip any question the request answers" applies and it opens with the project-folder question.
// The start message names the internal orchestration guide (a file of this plugin, not a registered skill) and the plugin root it refers to.
const startText = (root: string): string => `Start the QA workflow: follow the orchestration guide. Read ${root}/scripts/ORCHESTRATION.md first and follow it exactly; wherever it says \${CLAUDE_PLUGIN_ROOT} use ${root}.`

// Approval is one mechanism for every stage: the person presses Approve. No name is asked for or typed; the backend records the session
// user and the time. A question is a formal approval when it talks about approval and is not the pipeline's own Go Ahead / Skip gate.
// The pane never approves anything itself and never writes an artifact. Go Ahead, Skip, Keep as draft, Needs changes, a timeout
// or a cancel never approve.
const isGateOption = (label: string) => /^go ahead\b/i.test(label)
const CONTROL_WORD = /^(go ahead|skip|finish|cancel)\b/i // these four are the backend's own controls and are drawn once, in the control bar; any other option (Stop, Reject, Needs changes...) is an ordinary answer button
const isApproveOption = (label: string) => /^approve\b/i.test(label) && !/not approved/i.test(label)
function isApprovalQuestion(header: string, text: string, labels: string[]): boolean {
  if (labels.some(isGateOption)) return false
  return /\bapprov/i.test(header) || /\bapprov(e|al|ed|er)\b/i.test(text) || labels.some(isApproveOption)
}
// The one line an approval question shows: which output to review. The backend's approval text names the item; the file name is taken from it when it has one.
function reviewLine(item: string, artifact: string): string {
  const named = /[\w.-]+\.(?:json|zip|xlsx|csv|md|docx)\b/i.exec(`${artifact} ${item}`)?.[0]
  return named ? `Please review ${named} and approve.` : 'Please review the generated output and approve.'
}


const LABEL: Record<string, string> = {
  '▶': 'CURRENT', '✔': 'COMPLETED', '⏭': 'SKIPPED', '⛔': 'BLOCKED', '✖': 'FAILED', '■': 'STOPPED', '·': 'PENDING',
}
const ROW = /^\W*(\d+(?:-\d+)?)\s+(▶|✔|⏭|⛔|✖|■|·)️?\s+(.*?)\s*$/u

function parse(text: string): { title: string; rows: PaneRow[] } {
  const rows: PaneRow[] = []
  let title = ''
  for (const line of text.split('\n')) {
    const head = /E2E PIPELINE\s+(.*)$/.exec(line)
    if (head) title = `E2E PIPELINE ${(head[1] ?? '').trim()}`
    const m = ROW.exec(line.replace('<-- current', ''))
    if (m) {
      const marker = m[2] ?? ''
      rows.push({ n: m[1] ?? '', marker, label: LABEL[marker] ?? '', name: m[3] ?? '' })
    }
  }
  return { title, rows }
}

// The workflow steps come from the E2E skill's own "Phases" table, never from a list kept here.
function parseSteps(skill: string): PaneStep[] {
  const steps: PaneStep[] = []
  const line = skill.split('\n').find(l => /^Skills \(recommended order/.test(l)) ?? ''
  for (const m of line.matchAll(/(\d+)\s*`([^`]+)`/g)) steps.push({ n: m[1] ?? '', skill: m[2] ?? '', optional: 'yes', needs: 'its own supplied inputs' })
  return steps
}

const SLEEPERS: readonly (readonly string[])[] = [
  ['python', '-c', 'import time;time.sleep(1)'],
  ['py', '-c', 'import time;time.sleep(1)'],
  ['powershell', '-NoProfile', '-Command', 'Start-Sleep -Milliseconds 1000'],
  ['sleep', '1'],
]

type Runner = { process: { run: (argv: readonly string[], init?: { timeoutMs?: number }) => Promise<{ exitCode: number }> } }
let sleeper: readonly string[] | undefined

// Resolves with a working one-second sleep command, or undefined when none can run.
async function pickSleeper($: Runner): Promise<readonly string[] | undefined> {
  if (sleeper) return sleeper
  for (const argv of SLEEPERS) {
    try {
      const r = await $.process.run(argv, { timeoutMs: 15000 })
      if (r.exitCode === 0) { sleeper = argv; return argv }
    } catch { /* try the next one */ }
  }

  return undefined
}

// The backend's own open prompt (its id binds run, skill execution and prompt; its text and options are what the pane displays): the backend is the one source of a question.
async function backendPrompt($: { fs: { read: (p: string) => Promise<unknown> } }, file: string): Promise<BackendView['prompt']> {
  if (file === '') return null
  try {
    const parsed = parseBackend(String(await $.fs.read(file)))

    return parsed.ok === true ? (parsed.state.view.prompt ?? null) : null
  } catch { return null }
}

// What the backend holds right now: readable or not, its open prompt (if any) and the run status. The pane decides nothing about a question from its own copy.
async function backendSnapshot($: { fs: { read: (p: string) => Promise<unknown> } }, file: string): Promise<BackendSnapshot> {
  if (file === '') return { ok: false, prompt: null, status: '' }
  try {
    const parsed = parseBackend(String(await $.fs.read(file)))

    return parsed.ok === true ? { ok: true, prompt: parsed.state.view.prompt ?? null, status: parsed.state.view.status } : { ok: false, prompt: null, status: '' }
  } catch { return { ok: false, prompt: null, status: '' } }
}

const LAST_GOOD_KEY = 'qa-pipeline.lastGoodState' // the newest state already shown: an older read of the same run never replaces it
const EXISTS_KEY = 'qa-pipeline.existingFiles'
const PAUSE_KEY = 'qa-pipeline.pausedPrompt'   // the question whose pause was already recorded in the backend (it is recorded once)
const RESUME_KEY = 'qa-pipeline.lastResume'   // when Resume last asked for a pending question to be asked again (epoch ms): a double press asks once
const RELOAD_KEY = 'qa-pipeline.lastReloadRequest'   // when Refresh last asked the host to reload the plugins (epoch ms)
const RELOAD_GAP_MS = 5000
const PY_EXISTS = 'import os,sys;print("".join("1" if os.path.exists(p) else "0" for p in sys.argv[1:]))'
type Proc = { process: { run: (argv: readonly string[], init?: { timeoutMs?: number }) => Promise<{ exitCode: number; stdout: string }> }; plugin: { root: string }; store: { get: (k: string) => Promise<unknown>; set: (k: string, v: unknown) => Promise<unknown>; delete: (k: string) => Promise<unknown> } }
// The interpreter that passed the probe (see pythonProbeOk): chosen once per session, chosen again if it later stops spawning.
let workingPython: readonly string[] | undefined
async function findPython($: Pick<Proc, 'process'>): Promise<readonly string[] | undefined> {
  if (workingPython) return workingPython
  for (const py of PYTHON_CANDIDATES) {
    try {
      if (pythonProbeOk(await $.process.run([...py, ...PYTHON_PROBE], { timeoutMs: 10000 }))) { workingPython = py; return py }
    } catch { /* this candidate cannot be spawned at all: try the next one */ }
  }

  return undefined
}
// Runs `python <args>` with the first interpreter that really runs Python (python, then the Windows launcher). Resolves undefined when none can.
async function runPython($: Pick<Proc, 'process'>, args: readonly string[], timeoutMs = 60000): Promise<{ exitCode: number; stdout: string } | undefined> {
  const py = await findPython($)
  if (!py) return undefined
  try { return await $.process.run([...py, ...args], { timeoutMs }) } catch { workingPython = undefined; return undefined }
}
// The plugin's own backend CLI (marketplace layout, then dev layout).
async function runBackend($: Proc, args: readonly string[]): Promise<{ exitCode: number; stdout: string } | undefined> {
  for (const rel of ['scripts/qa_core.py']) {
    const r = await runPython($, [`${$.plugin.root}/${rel}`, ...args], 30000)
    if (r !== undefined && (r.exitCode === 0 || r.exitCode === 3)) return r
  }

  return undefined
}
// A file is offered as an output only when it exists. Files seen to exist are remembered; a missing one is looked up again.
async function verifyPaths($: Proc, paths: readonly string[]): Promise<Record<string, boolean>> {
  const known = ((await $.store.get(EXISTS_KEY)) ?? {}) as Record<string, boolean>
  const todo = [...new Set(paths)].filter(x => known[x] !== true)
  if (todo.length === 0) return known
  const r = await runPython($, ['-c', PY_EXISTS, ...todo], 20000)
  const out = (r?.stdout ?? '').trim()
  todo.forEach((x, i) => { known[x] = out[i] === '1' })
  try { await $.store.set(EXISTS_KEY, known) } catch { /* the answer is still used for this drawing */ }

  return known
}
// A usable run-file path is a plain, absolute path to a JSON file: never a shell variable ("$F", "%F%"), a substitution or a relative path.
// Only the run record itself: run_<time>_<id>.json (or run.json). Any other .json a backend command prints (a skill's output file, the evidence file) is NOT the run;
// linking the pane to one made it lose the real run and show "not linked yet".
const isRunFile = (p: string) => p !== '' && !/[$%`"<>|*?]/.test(p) && /^(?:[A-Za-z]:[\\/]|\/)/.test(p) && /(?:^|[\\/])run(?:_[^\\/]*)?\.json$/i.test(p)
// The first "stdout" string found anywhere in a tool result (its shape differs between the built-in tools and the test host).
function stdoutOf(x: unknown, depth = 0): string {
  if (depth > 4 || x === null || typeof x !== 'object') return ''
  const o = x as Record<string, unknown>
  if (typeof o.stdout === 'string') return o.stdout
  for (const k of Object.keys(o)) { const r = stdoutOf(o[k], depth + 1); if (r !== '') return r }

  return ''
}
// Declared at the top of the file (a hook must be a top-level function). Learns the run file from the backend's own output (`workflow create` prints
// its absolute "file"), falling back to a plain absolute --file in the command, and redraws the pane after every backend call.
async function learnWorkflow($: Parameters<typeof update>[0], e: { command?: unknown }, next: (e: never) => unknown) {
  const text = String(e.command ?? '')
  const result = await next(e as never)
  let found = ''
  // the path may be quoted and may contain spaces ("C:/My Project/outputs/.../run.json"); a shell variable or a relative path is ignored
  const m = /qa_core\.py"?\s+workflow\s+\w+[^\n]*?--file\s+(?:"([^"]+)"|'([^']+)'|(\S+))/.exec(text)
  const given = m?.[1] ?? m?.[2] ?? m?.[3] ?? ''
  if (given !== '' && isRunFile(given)) found = given
  let created = false
  try {
    const out = JSON.parse(stdoutOf(result)) as { file?: unknown }
    if (/qa_core\.py"?\s+workflow\b/.test(text) && typeof out.file === 'string' && isRunFile(out.file)) { found = out.file; created = /qa_core\.py"?\s+workflow\s+create\b/.test(text) }
  } catch { /* not a JSON answer: nothing to learn from it */ }
  // A command that only NAMES an older run (a status check, a refused call on a cancelled run) must not pull the wizard back to it after the person pressed
  // Continue: a run that has ended and was created before this start is history. A run created now, or one still open, is linked as before.
  if (found !== '' && !created && await olderEndedRun($ as never, found)) found = ''
  if (found !== '' && isDetached(await detachedRuns($ as never), found)) found = ''   // a run that Refresh Plugin left behind never comes back
  // a backend call has probably changed the run file: redraw (only while a run is being shown) so the status follows it
  await update($, view, (v): PaneView => (found === '' && !v.engaged ? v : { ...v, workflowFile: found !== '' ? found : v.workflowFile, tick: v.tick + 1 }))
  if (found === '') await adoptRun($ as never)   // a backend call with no usable path in it: find the run record another way

  return result
}

const GEN_KEY = 'qa-pipeline.runGen'             // the wizard's run identity, mirrored in $.store so a waiting question hook can see Refresh start a new run
const DETACHED_KEY = 'qa-pipeline.detachedRuns' // run files Refresh left behind: never linked, adopted or reconnected again (their files are never touched)
async function detachedRuns($: { store: { get: (k: string) => Promise<unknown> } }): Promise<string[]> {
  try { const v = await $.store.get(DETACHED_KEY); return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [] } catch { return [] }
}
async function storedGen($: { store: { get: (k: string) => Promise<unknown> } }): Promise<number> {
  try { return Number((await $.store.get(GEN_KEY)) ?? 0) || 0 } catch { return 0 }
}
const STARTED_KEY = 'qa-pipeline.startedAt'   // when this pane handed the inputs to the run (epoch ms): a run created before it is never adopted
// Everything the pane remembers about a finished run: the pending decision, the last state it drew, the file-exists cache, the read diagnostics and the
// start time that narrows which run record may be adopted. Cleared when a run ends (New Run), before a new run starts and on Refresh, so a stale answer
// or an older run's state can never be shown for, or answer a question of, the next run. The run records in outputs/ are never touched.
async function clearRunCaches($: Proc): Promise<void> {
  for (const k of [DECISION_KEY, LAST_GOOD_KEY, EXISTS_KEY, DIAG_KEY, STARTED_KEY]) {
    try { await $.store.delete(k) } catch { /* a cache that cannot be cleared is simply re-read */ }
  }
}
// The pane reads ONE source for every status: the run record (run.json). It learns the record's path from the coordinator's own backend commands; when it
// cannot (the path was passed as a shell variable or a relative path, or the command's answer was not plain JSON) every status would read "Not Started" although
// the run is going on. So, while a run is engaged and no record is linked, the pane asks the backend for the saved runs (the same read-only `reports` call
// recovery uses) and links the newest record created after this run was started. It only links; it never writes, starts or changes a run.
// Links the run from the backend's active-run pointer (a plain file read: cheap, never starts a process). A pointer is accepted when the run was touched since the
// pane handed the inputs over (its last update, not its creation: a run created a moment before, or resumed, is still this run). Returns true when linked.
const RUN_ENDED = ['COMPLETED', 'PARTIALLY_COMPLETED', 'BLOCKED', 'FAILED', 'STOPPED', 'CANCELLED']
// True when the run the pane is linked to has finished (or cannot be read): such a link must not hide the run the backend is working on now.
async function linkedRunEnded($: { fs: { read: (p: string) => Promise<unknown> } }, file: string): Promise<boolean> {
  try {
    const parsed = parseBackend(String(await $.fs.read(file)))
    return parsed.ok === true ? RUN_ENDED.includes(parsed.state.view.status) : true
  } catch { return true }
}
// True when `file` is a run that has ended (cancelled, completed, failed...) and was created before the pane's current start: such a run never replaces the one being started.
async function olderEndedRun($: { fs: { read: (p: string) => Promise<unknown> }; store: { get: (k: string) => Promise<unknown> } }, file: string): Promise<boolean> {
  try {
    const since = Number(((await $.store.get(STARTED_KEY)) ?? 0) as number)
    if (!(since > 0)) return false
    const parsed = parseBackend(String(await $.fs.read(file)))
    if (parsed.ok !== true || !RUN_ENDED.includes(parsed.state.view.status)) return false
    const createdAt = Date.parse(String((parsed.state as unknown as { createdAt?: string }).createdAt ?? ''))
    return Number.isFinite(createdAt) && createdAt < since - 5000
  } catch { return false }
}
async function adoptPointer($: Parameters<typeof update>[0] & { session: { root: () => Promise<string> }; fs: { read: (p: string) => Promise<unknown> }; store: { get: (k: string) => Promise<unknown> } }): Promise<boolean> {
  const cur = await read($, view)
  if (!cur.engaged) return false
  if (cur.workflowFile !== '' && !(await linkedRunEnded($, cur.workflowFile))) return false
  try {
    const root = await $.session.root()
    const since = Number(((await $.store.get(STARTED_KEY)) ?? 0) as number)
    const ptr = JSON.parse(String(await $.fs.read(`${root}/outputs/.active-run.json`)).replace(/^﻿/, '')) as { file?: unknown; createdAt?: unknown; updatedAt?: unknown }
    const file = typeof ptr.file === 'string' ? ptr.file : ''
    const touched = Math.max(Date.parse(String(ptr.updatedAt ?? '')) || 0, Date.parse(String(ptr.createdAt ?? '')) || 0)
    const fresh = !(since > 0 && touched > 0 && touched < since - 5000)
    if (file !== '' && isRunFile(file) && fresh && !isDetached(await detachedRuns($ as never), file)) {
      const ok = parseBackend(String(await $.fs.read(file)))
      // A finished run (cancelled, completed, failed...) is history: adopting it showed an old "Workflow cancelled" card for a run that had just been started.
      if (ok.ok === true && !RUN_ENDED.includes(ok.state.view.status)) {
        if (file === cur.workflowFile) return true
        await update($, view, (v): PaneView => (v.workflowFile !== '' && v.workflowFile !== cur.workflowFile ? v : { ...v, workflowFile: file, tick: v.tick + 1 }))
        return true
      }
    }
  } catch { /* no pointer yet */ }

  return false
}
async function adoptRun($: Proc & Parameters<typeof update>[0] & { session: { root: () => Promise<string> }; fs: { read: (p: string) => Promise<unknown> }; clock: { now: () => Promise<number> | number } }): Promise<void> {
  const cur = await read($, view)
  if (!cur.engaged) return
  if (cur.workflowFile !== '' && !(await linkedRunEnded($, cur.workflowFile))) return
  try {
    const root = await $.session.root()
    const since = Number(((await $.store.get(STARTED_KEY)) ?? 0) as number)
    // The backend writes outputs/.active-run.json with the path of the run it last touched. It is the most reliable link: it works even when the coordinator
    // passed the run file through a shell variable or piped the answer, which the command-text reader cannot see.
    if (await adoptPointer($)) return
    const r = await runBackend($, ['reports', '--root', root])
    if (r === undefined || r.exitCode !== 0) return
    const list = (JSON.parse(r.stdout) as { path?: string; name?: string; modified?: number }[]).filter(x => /^(run\.json|run_.+\.json)$/.test(x.name ?? '') && typeof x.path === 'string').sort((a, b) => (b.modified ?? 0) - (a.modified ?? 0)).slice(0, 3)
    for (const x of list) {
      const abs = /^(?:[A-Za-z]:[\\/]|\/)/.test(x.path ?? '')
      const path = abs ? String(x.path) : `${root}/${String(x.path).replace(/^\.[\\/]/, '')}`
      if (isDetached(await detachedRuns($ as never), path)) continue   // left behind by Refresh Plugin: never adopted
      let parsed: ReturnType<typeof parseBackend> | null = null
      try { parsed = parseBackend(String(await $.fs.read(path))) } catch { parsed = null }
      if (!parsed || parsed.ok !== true) continue
      if (RUN_ENDED.includes(parsed.state.view.status)) continue   // a finished run is history: never adopted as the run being started
      const created = Date.parse(String((parsed.state as unknown as { createdAt?: string }).createdAt ?? ''))
      if (since > 0 && Number.isFinite(created) && created < since - 5000) continue   // older than this run: someone else's record
      await update($, view, (v): PaneView => (v.workflowFile !== '' ? v : { ...v, workflowFile: path, tick: v.tick + 1 }))
      return
    }
  } catch { /* the backend is not reachable: the pane says the record is not linked yet */ }
}

// Reads the orchestration guide's recommended-order line. Read-only: it never runs anything. Used at session start and by Refresh Plugin.
async function loadSteps($: { fs: { read: (p: string) => Promise<unknown> }; plugin: { root: string } }): Promise<PaneStep[]> {
  // The orchestration guide lives in this plugin's own scripts folder.
  for (const rel of ['scripts']) {
    try {
      const steps = parseSteps(String(await $.fs.read(`${$.plugin.root}/${rel}/ORCHESTRATION.md`)))
      if (steps.length > 0) return steps
    } catch { /* try the next location; the pane then uses its own skill list */ }
  }

  return []
}

// Skill discovery: the skill folders that really exist in this plugin (a folder holding a SKILL.md), compared with the ten the wizard lists.
const PY_SKILLS = 'import os,sys;r=sys.argv[1];print(",".join(sorted(d for d in os.listdir(r) if os.path.isfile(os.path.join(r,d,"SKILL.md")))))'
async function discoverSkills($: Proc): Promise<string[] | null> {
  const r = await runPython($, ['-c', PY_SKILLS, `${$.plugin.root}/skills`], 20000)
  if (r === undefined || r.exitCode !== 0) return null
  const out = r.stdout.trim()

  // A skill folder may carry the skill's newer name (specification-analysis, user-story-generation) while the contract keeps its original ID: both count as the same skill.
  return out === '' ? [] : out.split(',').map(d => FOLDER_ALIAS[d] ?? d)
}
const FOLDER_ALIAS: Record<string, string> = { 'specification-analysis': 'requirements-analysis', 'user-story-generation': 'user-story-finalization' }
const RECOVER_WINDOW_S = 12 * 3600 // only a run touched within the last 12 hours can be reattached: an older "active" file is an abandoned one
// After a reload or a restart the pane has lost its link to the run file. When the backend still reports a run as active (IN_PROGRESS or WAITING_FOR_USER)
// the pane reconstructs its display from that run file; finished, failed, blocked and cancelled runs are history and stay on disk untouched.
async function recoverRun($: Proc & Parameters<typeof update>[0] & { session: { root: () => Promise<string> }; fs: { read: (p: string) => Promise<unknown> }; clock: { now: () => Promise<number> | number } }): Promise<void> {
  const cur = await read($, view)
  if (cur.engaged || cur.workflowFile !== '' || cur.phase !== 'idle' || cur.question !== null) return
  try {
    const root = await $.session.root()
    const r = await runBackend($, ['reports', '--root', root])
    if (r === undefined || r.exitCode !== 0) return
    const list = (JSON.parse(r.stdout) as { path?: string; name?: string; modified?: number }[]).filter(x => /^(run\.json|run_.+\.json)$/.test(x.name ?? '') && typeof x.path === 'string')
    const now = Number(await $.clock.now())
    const recent = list.filter(x => !(now > 1e12 && typeof x.modified === 'number' && now / 1000 - x.modified > RECOVER_WINDOW_S)).sort((a, b) => (b.modified ?? 0) - (a.modified ?? 0)).slice(0, 3)
    const found: { path: string; state: BackendState }[] = []
    for (const x of recent) {
      const abs = /^(?:[A-Za-z]:[\\/]|\/)/.test(x.path ?? '')
      const path = abs ? String(x.path) : `${root}/${String(x.path).replace(/^\.[\\/]/, '')}`
      try {
        const parsed = parseBackend(String(await $.fs.read(path)))
        if (parsed.ok === true) found.push({ path, state: parsed.state })
      } catch { /* an unreadable run file is simply not a candidate */ }
    }
    const hit = recoverableRun(found, await detachedRuns($ as never))   // a run that Refresh Plugin left behind is never resumed
    if (!hit) return
    // Whether the run is still live or left open and forgotten is the BACKEND's call (inactivity limit, from `workflow status`). A stale run is never reattached silently:
    // the first screen offers Resume Previous Run or Start Fresh. Either way its records stay.
    const sr = await runBackend($, ['workflow', 'reconcile', '--file', hit.path])   // records STALE once (idempotent); the run's skills and pending question are untouched
    const rs = sr !== undefined && sr.exitCode === 0 ? parseRunStatus(sr.stdout) : null
    if (rs !== null && (rs.stale || rs.paused)) {   // a stale run, or one paused on a question nobody answered, is never reattached silently: the person chooses
      await update($, view, (v): PaneView => (v.engaged || v.workflowFile !== '' ? v : { ...v, staleRun: { file: hit.path, idleSeconds: rs.idleSeconds, currentSkill: rs.currentSkill, reason: rs.stale ? rs.staleReason : 'paused' } }))
      return
    }
    const individual = hit.state.mode === 'individual'
    const skill = hit.state.view.currentSkill ?? Object.keys(hit.state.view.progress)[0] ?? ''
    await update($, view, (v): PaneView => (v.engaged || v.workflowFile !== '' ? v : {
      ...v, workflowFile: hit.path, engaged: true, phase: 'working', status: 'Reconnected to the running workflow', mode: individual ? 'specific' : 'e2e', selected: individual && skill !== '' ? [skill] : [],
      notice: 'Reconnected to a workflow that is still running.', noticeKind: 'warn', noticeFor: hit.state.view.currentSkill ?? '', tick: v.tick + 1,
    }))
  } catch { /* the backend is not reachable: the wizard simply opens on its first screen */ }
}

// After a refresh or a plugin reload the pane shows only "Refresh successful", then clears it after REFRESH_OK_MS. A failure message is never replaced.
const REFRESH_OK = 'Refresh successful'
const PREVIOUS_CLOSED = 'The previous run was closed and its records were kept. You can start a new workflow.'
const REFRESH_STOPPED = 'The running workflow was stopped and the wizard was refreshed. Everything completed so far is kept.'
const REFRESH_OK_MS = 30000   // every confirmation notice (refresh, run closed, run resumed) is shown for 30 s, then cleared
// A confirmation notice that clears itself after REFRESH_OK_MS when nothing has replaced it meanwhile.
function expireNotice($: Parameters<typeof update>[0] & { clock: { after: (ms: number, fn: () => void) => unknown } }, text: string): void {
  try {
    $.clock.after(REFRESH_OK_MS, () => { void update($, view, (s): PaneView => (s.notice === text ? { ...s, notice: '', noticeKind: '', noticeFor: undefined, noticeSeen: undefined } : s)).catch(() => { /* the next draw clears it */ }) })
  } catch { /* no timer: the notice clears when the wizard moves on */ }
}
async function showRefreshOk($: Parameters<typeof update>[0] & { clock: { after: (ms: number, fn: () => void) => unknown } }): Promise<void> {
  await update($, view, (s): PaneView => (s.noticeKind === 'fail' || s.refreshing ? s : { ...s, notice: REFRESH_OK, noticeKind: 'ok', noticeFor: '', noticeSeen: undefined }))
  try {
    $.clock.after(REFRESH_OK_MS, () => { void update($, view, (s): PaneView => (s.notice === REFRESH_OK ? { ...s, notice: '', noticeKind: '', noticeFor: undefined, noticeSeen: undefined } : s)).catch(() => { /* the next refresh clears it */ }) })
  } catch { /* no timer: the notice clears when the wizard moves on */ }
}

// Live Claude in Chrome status. When a workflow or an individual skill starts, the wizard shows "Connecting to Claude in Chrome..." and runs one read-only check
// (tabs_context_mcp without createIfEmpty: it only lists the tab group, opens nothing). The answer, or the backend's own later Chrome calls, turn the line into
// Connected / Not connected. Every status carries the run's seq, so a late answer from an earlier run never overwrites the current one.
const CHROME_TOOL = /^mcp__claude-in-chrome__/
const CHROME_PROBE = 'mcp__claude-in-chrome__tabs_context_mcp'
const CHROME_WAIT_MS = 8_000   // the Start press waits at most this long for Chrome before the run starts anyway
const CHROME_CONNECTING = 'Connecting to Claude in Chrome...'
// An error that means the browser connection itself is gone (not a page or element problem): only such an error turns a live connection into "not connected".
const CHROME_LOST = /not connected|disconnect|no (?:browser|extension|connected)|extension (?:is )?(?:not|un)|connection (?:lost|closed|refused|failed)|unavailable|not (?:running|available)|no such tool|unknown tool|timed? ?out/i
type ChromeHost = Parameters<typeof update>[0] & { clock: { after: (ms: number, fn: () => void) => unknown } }
function chromeOutcome(r: unknown): { ok: boolean; note: string } {
  const x = r as { deny?: unknown; isError?: unknown; text?: unknown } | null | undefined
  const clean = (t: unknown, fallback: string) => (typeof t === 'string' && t.trim() !== '' ? truncate(t.replace(/\s+/g, ' ').trim(), 110) : fallback)
  if (!x || typeof x !== 'object') return { ok: false, note: 'Claude in Chrome did not answer.' }
  if (typeof x.deny === 'string') return { ok: false, note: clean(x.deny, 'The browser check was refused.') }
  if (x.isError === true) return { ok: false, note: clean(x.text, 'The Claude in Chrome extension reported an error.') }
  return { ok: true, note: '' }
}
// A fresh "not connected" result is shown for this long, then the warning clears itself (the state stays known; it is not repeated for later skills).
const CHROME_ANNOUNCE_MS = 8_000
function clearChromeAnnounce($: ChromeHost, seq: number): void {
  try {
    $.clock.after(CHROME_ANNOUNCE_MS, () => {
      void update($, view, (s): PaneView => (s.chrome && s.chrome.seq === seq && s.chrome.announce === true ? { ...s, chrome: { state: s.chrome.state, note: s.chrome.note, seq } } : s)).catch(() => { /* the next reset clears it */ })
    })
  } catch { /* no timer: the next reset clears it */ }
}
// Applies a status to attempt `seq` only. `onlyFrom` limits the change to those current states (a timeout must not overwrite an answer that already came).
// A new failure is announced once (and cleared after CHROME_ANNOUNCE_MS); a success or an in-flight attempt never carries an announcement.
async function setChrome($: ChromeHost, seq: number, state: 'connecting' | 'connected' | 'failed', note: string, onlyFrom?: readonly string[]): Promise<void> {
  let announced = false
  await update($, view, (s): PaneView => {
    const cur = s.chrome
    if (!cur || cur.seq !== seq) return s
    if (onlyFrom && !onlyFrom.includes(cur.state)) return s
    if (cur.state === state && cur.note === note) return s
    announced = state === 'failed'
    return { ...s, chrome: announced ? { state, note, seq, announce: true } : { state, note, seq } }
  })
  if (announced) clearChromeAnnounce($, seq)
}
// Runs the check for run `seq` and SETTLES the status before it returns: the Start press awaits it (bounded by CHROME_WAIT_MS), so the "Connecting..." line
// is replaced by the press handler itself, never by a late callback, and it is never left on screen once the connection is made. The run starts after it.
async function probeChrome($: ChromeHost & { tool: { call: (i: never) => Promise<unknown> } }, seq: number): Promise<void> {
  let outcome: { ok: boolean; note: string }
  try {
    const call = $.tool.call({ tool: CHROME_PROBE, consent: 'The user pressed Start in the QA Workflow Wizard, which checks the Claude in Chrome connection.' } as never)
    const timeout = new Promise<'timeout'>(resolve => { try { $.clock.after(CHROME_WAIT_MS, () => resolve('timeout')) } catch { /* no timer: wait for the answer */ } })
    const r = await Promise.race([call, timeout])
    outcome = r === 'timeout' ? { ok: false, note: 'Claude in Chrome did not answer. Links that need the browser cannot be read until it is connected.' } : chromeOutcome(r)
  } catch (err) {
    outcome = chromeOutcome({ deny: err instanceof Error ? err.message : '' })
  }
  try { await setChrome($, seq, outcome.ok ? 'connected' : 'failed', outcome.note, ['connecting']) } catch { /* display only */ }
}

// ONE pane, always: the pane id is fixed, so there is never a second one. An unrequested pane waits undrawn on a narrow terminal, so the pane is asked for again
// whenever the person acts (a prompt, a command): a person's action counts as asking and it is then drawn at any width. Never starts a run.
let paneHinted = false
async function ensurePane($: { ui: { open: (a: { id: string; title: string }) => Promise<{ isPlaced: boolean }>; panes: () => Promise<readonly { id: string; isPlaced: boolean }[]>; toast: (t: string) => unknown } }): Promise<void> {
  try {
    if ((await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)) return
    const r = await $.ui.open({ id: PANE, title: 'QA Pipeline' })
    if (!r.isPlaced && !paneHinted) { paneHinted = true; void $.ui.toast('The QA Pipeline pane is waiting for room: widen the terminal or type /qa-pane.') }
  } catch { /* the pane is a convenience: a failed open never blocks the session */ }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    try {
      await $.command.register({ name: 'qa-pane', description: 'Open (or reopen) the QA Pipeline wizard pane' })
    } catch {
      // Another plugin (the old qa-pipeline-pane) already owns /qa-pane: keep this plugin working and say what to do, once.
      void $.ui.toast('The old qa-pipeline-pane plugin is also installed. Uninstall it (/plugin uninstall qa-pipeline-pane) so /qa-pane is registered once.')
    }
    const steps = await loadSteps($)
    // back to the first screen after a reload, unless a workflow is active; the outcome of the Refresh that asked for this reload stays readable.
    // A run that ended outside the wizard (cancelled from the terminal, finished in another session) is not active: it must not keep its old card on screen.
    const before = await read($, view)
    const reloaded = before.sessionLoaded === true   // the view lives for the session: already loaded once means this start is a plugin reload, not a launch
    const linkedEnded = before.workflowFile !== '' && before.question === null && await linkedRunEnded($, before.workflowFile)
    if (linkedEnded) await clearRunCaches($ as unknown as Proc)
    await update($, view, (v): PaneView => { const r = { ...viewAfterReload(v, EMPTY, steps, linkedEnded && v.workflowFile === before.workflowFile), runGen: v.runGen, sessionLoaded: true }; return v.noticeKind === '' ? r : { ...r, notice: v.notice, noticeKind: v.noticeKind, noticeFor: v.noticeFor, noticeSeen: v.noticeSeen, refreshSeq: v.refreshSeq } })
    await recoverRun($ as never)   // a run that is still active is shown again from its run file
    // A reload shows only "Refresh successful", briefly. A failed refresh keeps its own message instead.
    if (reloaded) await showRefreshOk($ as never)
    await ensurePane($ as never) // the pane appears on every launch and reload; it never starts a run

    return next(e)
  })

  on('prompt.submit', async ($, e, next) => {
    void ensurePane($ as never)   // the person's own prompt is an ask: a pane that waited undrawn is placed now
    return next(e)
  })

  on('command.run', { command: 'qa-pane' }, async $ => {
    await recoverRun($ as never)   // reopening the wizard rebuilds the display of a run that is still active from the backend
    // $.ui.open resolves { isPlaced, reason }: report what actually happened, never a bare "opened".
    const r = await $.ui.open({ id: PANE, title: 'QA Pipeline', focus: true }) as { isPlaced: boolean; reason?: unknown }
    await trace($, `qa-pane ui.open isPlaced=${r.isPlaced} reason=${String(r.reason)}`)
    if (!r.isPlaced) return { text: `QA Pipeline pane was NOT drawn (reason: ${String(r.reason ?? 'unknown')}).` }

    return { text: 'QA Pipeline pane opened.' }
  })

  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {
      await update($, view, (v): PaneView => v.engaged && !v.question
        ? { ...v, turnId: e.turnId, phase: 'working', status: 'Backend is processing', error: '' }
        : { ...v, turnId: e.turnId })
    }

    return next(e)
  }).catch(($, e, next) => next(e))

  on('turn.complete', async ($, e, next) => {
    if (e.agentId === undefined) {
      await adoptRun($ as never)
      await update($, view, (v): PaneView => v.engaged && !v.question
        ? { ...v, phase: 'ended', status: 'Backend turn finished. Final report is in the transcript.', history: v.history.map((h): PaneHistory => ({ ...h, confirmed: true })) }
        : v)
    }

    return next(e)
  }).catch(($, e, next) => next(e))

  on('tool.call', { tool: 'Bash' }, learnWorkflow as never).catch(($, e, next) => next(e))
  on('tool.call', { tool: 'PowerShell' }, learnWorkflow as never).catch(($, e, next) => next(e))

  // Watches (never changes) every Claude in Chrome call, so the session's connection state stays true without a check of its own:
  //  - connected: the call is reused silently, no indicator; it stays connected unless the call fails because the CONNECTION is gone (a page or element
  //    error is not a lost connection), which marks it not connected;
  //  - not connected (lost, refused, or never answered): this call IS a reconnection attempt, so "Connecting..." shows (new seq) until it answers;
  //  - unknown (no attempt yet this session): the call's answer sets the state; no indicator, since nothing was shown waiting for it.
  on('tool.call', { tool: CHROME_TOOL }, async ($, e, next) => {
    let before: PaneView['chrome']
    let seq = 0
    try {
      before = (await read($, view)).chrome
      if (before?.state === 'failed') {
        seq = before.seq + 1
        await update($, view, (s): PaneView => (s.chrome?.state === 'failed' ? { ...s, chrome: { state: 'connecting', note: '', seq } } : s))
      } else {
        seq = before?.seq ?? 0
      }
    } catch { /* display only: the call itself is never affected */ }
    const r = await next(e)
    try {
      const o = chromeOutcome(r)
      let announced = false
      await update($, view, (s): PaneView => {
        const cur = s.chrome
        if (cur && cur.seq !== seq) return s                                     // a newer attempt owns the line
        if (o.ok) return cur?.state === 'connected' ? s : { ...s, chrome: { state: 'connected', note: '', seq } }
        if (cur?.state === 'connected' && !CHROME_LOST.test(o.note)) return s   // a page/element error: the connection itself is fine
        if (cur?.state === 'failed') return s                                    // already known as not connected: never announced twice
        announced = true                                                         // a new loss, or a reconnection attempt that failed
        return { ...s, chrome: { state: 'failed', note: o.note, seq, announce: true } }
      })
      if (announced) clearChromeAnnounce($ as never, seq)
    } catch { /* display only */ }

    return r
  }).catch(($, e, next) => next(e))   // everything after next(e) is wrapped, so this only runs before the call was passed on

  on('tool.call', { tool: 'AskUserQuestion' }, async ($, e, next) => {
    const state = await read($, view)
    await trace($, `AskUserQuestion hook entered engaged=${state.engaged} budgetMs=${next.budget.ms} remainingMs=${next.budget.remainingMs} aborted=${next.signal.aborted}`)
    if (!state.engaged) return next(e) // the QA wizard is not running: some other skill's own dialog
    // The run identity this question belongs to. Refresh Plugin moves the wizard to a new run: from then on this hook never writes to the wizard again
    // (the old question can never reappear in the new run) and it is released with an instruction to stop driving the old run.
    const myGen = await storedGen($)
    const leftBehind = async () => !sameRun(myGen, await storedGen($))
    const detachedDeny = { deny: 'The person pressed Refresh Plugin in the QA pane, which starts a new run. The run this question belonged to was left open and detached: nothing was answered, cancelled or deleted. Stop working on that run now (no more questions or backend calls for it) and tell the user in one short sentence that a new run can be started from the pane.' }
    if (state.workflowFile === '') await adoptRun($ as never)   // the run exists by the time it asks: link its record so the stages follow it
    // Reaching this call proves the backend received every earlier answer and continued.
    await update($, view, (v): PaneView => ({ ...v, history: v.history.map((h): PaneHistory => ({ ...h, confirmed: true })) }))

    // The wizard cannot continue without the pane: report it in the pane and deny the question.
    const fail = async (why: string) => {
      if (await leftBehind()) return detachedDeny
      await update($, view, (v): PaneView => ({
        ...v, phase: 'failed', question: null, submitting: false, status: 'Wizard interaction stopped', error: SHORT_ERROR,
      }))
      await trace($, `FAIL ${why}`)
      $.ui.toast(SHORT_ERROR)

      return { deny: `The QA pipeline pane could not complete this question (${why}). Stop the pipeline now and tell the user; do not ask the question in the terminal.` }
    }

    // A wait that passes the limit does NOT end the question: it stays open in the pane (marked as waiting too long) and the hook is released with a message that says so,
    // so nothing is answered, skipped or discarded on the person's behalf. Asking the same question again re-attaches to it (same id).
    const stillPending = async (qn: PaneQuestion) => {
      if (await leftBehind()) return detachedDeny
      await update($, view, (v): PaneView => ({ ...v, phase: 'asking', submitting: false, sent: false, question: { ...qn, askedAt: v.question?.askedAt ?? qn.askedAt, timedOut: true }, status: 'Still waiting for your answer', error: '' }))
      await trace($, `PENDING_TIMEOUT id=${qn.id}`)
      // The wait limit is an explicit lifecycle event: report it to the backend (it records it once; the question stays open and is never answered or discarded).
      try {
        const file = (await read($, view)).workflowFile
        const prompt = timeoutTarget(qn, await backendSnapshot($, file))
        if (prompt) {
          const r = await runBackend($, ['workflow', 'question-timeout', '--file', file, '--prompt', prompt])
          await trace($, `TIMEOUT_REPORTED ${prompt} ${r === undefined ? 'no-answer' : `exit=${r.exitCode}`}`)
        }
      } catch { /* reporting a timeout never blocks the pane */ }
      void $.ui.toast('The question is still open in the QA pane. Answer it there, or press Resume.')

      return { deny: `The question is still open in the QA pane (id ${qn.id}); it was NOT answered, skipped or cancelled. Tell the user it is waiting in the pane. When they say to continue, call AskUserQuestion again with exactly the same question: it re-attaches to this one and keeps any answer already given. Do not answer it yourself, do not skip it and do not restart the run.` }
    }

    try {
      const wait = await pickSleeper($)
      if (!wait) return await fail('no command (python, py, powershell, sleep) could run to wait for your answer')
      const drawn = await $.ui.open({ id: PANE, title: 'QA Pipeline', focus: true })
      // $.ui.open resolves an object ({ isPlaced, reason }), which is always truthy: test isPlaced itself.
      await trace($, `ui.open isPlaced=${drawn.isPlaced}${drawn.isPlaced ? '' : ` reason=${String((drawn as { reason?: unknown }).reason)}`}`)
      if (!drawn.isPlaced) return await fail(`the pane is not drawn (${String((drawn as { reason?: unknown }).reason ?? 'no surface')}); widen the terminal to 144+ columns or run /qa-pane, then start the workflow again`)

      const answers: Record<string, string> = {}
      const total = e.questions.length
      for (let i = 0; i < total; i++) {
        const raw = e.questions[i] as (typeof e.questions)[number] & { kind?: 'choice' | 'text' | 'number'; options?: { label: string; description?: string }[] }
        // The backend is the one source of a question: when it has an open prompt, ITS text, options and id are displayed (the model's call can only repeat them).
        const bp = await backendPrompt($, (await read($, view)).workflowFile)
        const qv = reconcileQuestion({ text: raw.question, options: (raw.options ?? []).map(o => o.label) }, bp)
        const id = questionKey(qv.backendId, qv.text, i)   // the same question always has the same id
        const parsed = parse(qv.text)
        const question: PaneQuestion = {
          id, header: raw.header ?? '', text: qv.text, kind: raw.kind ?? 'choice', multiSelect: Boolean(raw.multiSelect), registered: qv.registered, auth: qv.kind === 'auth',
          checkpoint: qv.kind === 'checkpoint', details: qv.kind === 'checkpoint' ? (bp?.details ?? []) : undefined,
          approval: qv.registered ? qv.kind === 'approval' : isApprovalQuestion(raw.header ?? '', qv.text, qv.options), // a question the backend registered is an approval only when the backend says so, never because its wording mentions approval
          options: qv.options.map(label => ({ label, description: (raw.options ?? []).find(o => o.label === label)?.description ?? '' })), index: i, total,
        }
        if (qv.registered && !qv.matches) await trace($, `QUESTION_MISMATCH id=${id} (the model asked something other than the backend's open prompt; the backend's is shown)`)
        await trace($, `QUESTION_STORED id=${id} (${i + 1}/${total})`)
        const prior = (await $.store.get(DECISION_KEY)) as PaneDecision | null | undefined
        if (!(prior && typeof prior === 'object' && prior.id === id)) await $.store.delete(DECISION_KEY)   // a decision already made for THIS question is kept: a re-asked question finds it
        const before = (await read($, view)).question
        const reattached = before !== null && before.id === id                                              // the same question asked again: its wait time and its picks are kept
        question.askedAt = reattached ? (before?.askedAt ?? Number(await $.clock.now())) : Number(await $.clock.now())
        await update($, view, (v): PaneView => ({
          ...v,
          title: parsed.title || v.title,
          rows: parsed.rows.length > 0 ? parsed.rows : v.rows,
          phase: 'asking', question: { ...question, timedOut: false }, picked: reattached ? v.picked : [], submitting: false, sent: false, error: '',
          status: 'Waiting for your decision in this pane', answer: '',
        }))

        let got: PaneDecision | null = null
        let failures = 0
        let lastSeen = ''
        const startedAt = await $.clock.now() // host clock: a `$` call, free of the hook's 10 s budget
        while (!got) {
          if (next.signal.aborted) {
            await trace($, `ABORT seen: reason=${String((next.signal as { reason?: unknown }).reason)} remainingMs=${next.budget.remainingMs}`)

            return await fail('the host aborted the waiting question hook (next.signal)')
          }
          if (await leftBehind()) { await trace($, `DETACHED_BY_REFRESH id=${id}`); return detachedDeny }
          const d = (await $.store.get(DECISION_KEY)) as PaneDecision | null | undefined
          const seen = JSON.stringify(d)
          if (seen !== lastSeen) { lastSeen = seen; await trace($, `POLL_SAW id=${id} decision=${seen}`) }
          if (d && typeof d === 'object' && d.id === id) { got = d; await trace($, `HOOK_DECISION_RECEIVED id=${id} kind=${d.kind} value=${d.value}`); break }
          if (waitStep({ decision: d, questionId: id, aborted: false, startedAt, now: Number(await $.clock.now()), limitMs: WAIT_LIMIT_MS }) === 'pending') return await stillPending(question)
          try { await $.process.run(wait, { timeoutMs: 15000 }); failures = 0 } catch {
            failures += 1
            if (failures >= 5) return await fail('waiting for your answer failed repeatedly')
          }
        }

        if (got.kind === 'control') {
          // Skip / Finish pressed on a question that has no such option: the pane already acted on the workflow through the backend. It is NOT an answer to this question.
          await update($, view, (v): PaneView => ({ ...v, phase: 'working', question: null, submitting: false, status: `${got.value === 'finish' ? 'Finish' : 'Skip'} recorded by the workflow`, answer: '' }))

          return { deny: `The user pressed ${got.value === 'finish' ? 'Finish' : 'Skip'} in the pane and the backend already recorded it: read the run record for the new state. This is NOT an answer to the question you asked: do not ask it again and do not record it as an answer; continue from the run record.` }
        }
        if (got.kind === 'cancel') {
          await update($, view, (v): PaneView => ({ ...v, phase: 'ended', question: null, submitting: false, status: 'Cancelled in the pane', answer: '' }))

          return { deny: 'The user cancelled the QA pipeline from the pane. Stop the pipeline and report that it was stopped by the user.' }
        }
        answers[raw.question] = got.value
        await update($, view, (v): PaneView => ({
          ...v, history: [...v.history, { id, header: question.header, question: question.text, answer: got.approved ? 'Approved' : (question.multiSelect && got.value === '[]' ? 'none selected' : got.value), confirmed: false }],
        }))
      }

      await update($, view, (v): PaneView => ({
        ...v, phase: 'working', question: null, picked: [], submitting: false,
        status: 'Answer sent to the wizard; backend is processing', answer: Object.values(answers).join(' | ').slice(0, 160),
      }))

      await trace($, `HOOK_ANSWER_RETURNED answers=${JSON.stringify(answers)}`)

      return { result: { questions: e.questions, answers } } as never
    } catch (err) {
      return await fail(`unexpected error: ${String(err)}`)
    }
  }).catch(async ($, e, next) => {
    // A hook failure or overrun must not reopen the terminal dialog for the QA wizard.
    const state = await read($, view)
    await trace($, `AskUserQuestion .catch entered kind=${next.error.kind} message=${next.error.message ?? ''} engaged=${state.engaged}`)
    if (!state.engaged) return next(e) // not the QA wizard: another skill's own dialog
    await update($, view, (v): PaneView => ({ ...v, phase: 'failed', question: null, submitting: false, status: 'Wizard interaction stopped', error: SHORT_ERROR }))

    return { deny: 'The QA pipeline pane failed. Stop the pipeline and tell the user; do not ask in the terminal.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const els = $.ui.resolve(e)
    const { Box, Text, Button, Input } = els
    // Svg is drawn by the desktop, VS Code and mobile surfaces. The terminal's table holds a placeholder that draws nothing, so the choice is made
    // on the surface name: on the terminal the pane falls back to words and borders (never text glyphs posing as icons).
    const Svg = e.surface === 'terminal' ? undefined : (els as unknown as { Svg?: (p: { source: string; alt: string; width?: number; height?: number }) => never }).Svg
    const ic = (name: IconName, tone: IconTone = 'neutral', alt: string = name) => (Svg ? <Svg source={icon(name, tone)} alt={alt} width={16} height={16} /> : null)
    // A real checkbox: a Button whose face is a small square of colour (a Button may hold only text; Text can carry a background). Pressing it is the only
    // way it changes; blue means checked.
    const checkButton = (key: string, isChecked: boolean, onPress: () => void) => (
      <Button key={key} plain onPress={onPress}><Text color={isChecked ? 'white' : 'gray'} backgroundColor={isChecked ? 'blue' : undefined}>{isChecked ? ' ✓ ' : ' · '}</Text></Button>
    )
    // Engaged but not linked: every redraw retries the pointer file, so the stages never stay "not linked yet" when no further command arrives to trigger a link.
    // A render hook never writes $.state (the engine denies it and the whole pane fails to draw). State changes a draw discovers are made just after it,
    // from a timer callback, which is its own event; that write redraws the pane.
    const afterDraw = (fn: () => Promise<unknown>) => {
      try { $.clock.after(1, () => { void fn().catch(() => { /* the next draw retries */ }) }) } catch { /* the next draw retries */ }
    }
    const v = await read($, view)
    if (v.engaged && v.workflowFile === '') afterDraw(() => adoptPointer($ as never))
    const q = v.question
    let backend: BackendState | null = null
    let backendNote = ''
    let readProblem = ''
    if (v.workflowFile) {
      const prev = ((await $.store.get(LAST_GOOD_KEY)) ?? null) as { file: string; rev: number; state: BackendState } | null
      try {
        const parsed = parseBackend(String(await $.fs.read(v.workflowFile)))
        if (parsed.ok === true) {
          const chosen = pickState(prev, v.workflowFile, parsed.state)
          backend = chosen.state
          if (chosen.stale) readProblem = `a stale copy was read (revision ${parsed.state.rev} is older than the revision ${chosen.rev} already shown) and was ignored`
          else await $.store.set(LAST_GOOD_KEY, { file: v.workflowFile, rev: chosen.rev, state: chosen.state })
        } else readProblem = (parsed as { error: string }).error
      } catch (err) { readProblem = `the run file could not be read (${String(err)})` }
      if (readProblem !== '') {
        if (!/^a stale copy/.test(readProblem)) backendNote = 'Progress is temporarily unavailable.'   // a stale copy is ignored quietly: the newer state stays
        if (backend === null && prev && prev.file === v.workflowFile) backend = prev.state   // the newest state already persisted and shown, never an invented one
      }
      try { await $.store.set(DIAG_KEY, readProblem === '' ? null : { file: v.workflowFile, problem: readProblem }) } catch { /* diagnostics only */ }
    }
    if (q) await trace($, `PANE_RENDERED id=${q.id}`)
    // A notice (e.g. the Refresh Plugin confirmation) is drawn once: in the place it was produced. The first draw records that place; as soon as the wizard is
    // anywhere else (another mode, skill, run or stage) the notice is cleared for good, so it never reappears under each later skill.
    const noticeCtx = noticeContext(v, backend?.view.currentSkill ?? '')
    let noticeShown = v.notice !== ''
    if (noticeShown && !v.refreshing) {
      if (v.noticeSeen === undefined || v.noticeSeen.text !== v.notice) {
        const seen = { text: v.notice, ctx: noticeCtx }
        afterDraw(() => update($, view, (s): PaneView => (s.notice === v.notice && !s.refreshing ? { ...s, noticeSeen: seen } : s)))
      } else if (v.noticeSeen.ctx !== noticeCtx) {
        noticeShown = false
        afterDraw(() => update($, view, (s): PaneView => (s.notice === v.notice && !s.refreshing ? { ...s, notice: '', noticeKind: '', noticeFor: undefined, noticeSeen: undefined } : s)))
      }
    }

    // Every handler below writes real state or hands a real decision to the waiting backend hook.
    const decide = async (kind: PaneDecision['kind'], value: string, approved?: boolean) => {
      await trace($, `PRESS_CALLBACK_ENTERED id=${q?.id ?? 'none'} kind=${kind} value=${value}${approved ? ' (approval)' : ''}`)
      if (!q) return
      let accepted = false
      await update($, view, (s): PaneView => {
        accepted = s.question?.id === q.id && !s.submitting // stale id or double click: refused
        return accepted ? { ...s, submitting: true, error: '' } : s
      })
      await trace($, `${accepted ? 'DECISION_ACCEPTED' : 'DECISION_REJECTED'} id=${q.id}`)
      if (!accepted) return
      try {
        await $.store.set(DECISION_KEY, approved ? { id: q.id, kind, value, approved: true } : { id: q.id, kind, value })
      } catch (err) {
        await trace($, `DECISION_WRITE_FAILED id=${q.id} ${String(err)}`)
        await update($, view, (s): PaneView => ({ ...s, submitting: false, sent: false, error: 'Your answer could not be recorded. Please choose it again.' }))

        return
      }
      await trace($, `DECISION_WRITTEN id=${q.id}`)
      await update($, view, (s): PaneView => (s.question?.id === q.id ? { ...s, sent: true } : s))
      // An approval typed in the pane is recorded by the pane itself, at once: the backend binds it to the exact file and reads it back (`confirmed`).
      // It no longer waits for the model's next turn. Only the Approve press, or the explicit Keep as draft button, is recorded; the backend
      // still refuses a changed file, and an answer it already holds is reported as a duplicate, so the model's own call is harmless.
      if (q.approval && kind === 'answer' && v.workflowFile !== '') {
        const now = await readNow(v.workflowFile)
        const promptId = now?.view.prompt?.id ?? ''
        if (promptId !== '' && now?.view.approvalRequest) {
          const args = approved ? ['--answer', 'Approve'] : value === 'Keep as draft' ? ['--decision', 'Draft'] : []
          if (args.length > 0) {
            const r = await runBackend($, ['workflow', 'go', '--file', v.workflowFile, '--prompt', promptId, ...args, '--via', 'pane'])
            await trace($, `APPROVAL_RECORDED id=${q.id} prompt=${promptId} ${r === undefined ? 'no-answer' : `exit=${r.exitCode}`}`)
            await update($, view, (s): PaneView => ({ ...s, tick: s.tick + 1 }))
          }
        }
      }
      // The Chrome checkpoint is recorded by the pane itself on the press (Resume or Skip), so the action happens at once and its status shows; the backend refuses a repeat.
      if (q.checkpoint && kind === 'answer' && v.workflowFile !== '') {
        const now = await readNow(v.workflowFile)
        const promptId = now?.view.prompt?.kind === 'checkpoint' ? now.view.prompt.id : ''
        if (promptId !== '') {
          const r = await runBackend($, ['workflow', 'go', '--file', v.workflowFile, '--prompt', promptId, '--answer', value])
          await trace($, `CHECKPOINT_RECORDED id=${q.id} prompt=${promptId} answer=${value} ${r === undefined ? 'no-answer' : `exit=${r.exitCode}`}`)
          await update($, view, (s): PaneView => ({ ...s, tick: s.tick + 1 }))
        }
      }
      if (kind === 'cancel' && v.turnId !== '') {
        try { await $.turn.abort({ turnId: v.turnId }) } catch (err) {
          await update($, view, (s): PaneView => ({ ...s, error: SHORT_ERROR }))
        }
      }
    }
    const readNow = async (file: string): Promise<BackendState | null> => {
      try { const r = parseBackend(String(await $.fs.read(file))); return r.ok === true ? r.state : null } catch { return null }
    }
    const cancelRun = async () => {
      const file = v.workflowFile
      let req = await runBackend($, ['workflow', 'cancel', '--file', file])     // 1. the request: from now on no new phase can start
      const refusal = (r: typeof req) => { try { const o = JSON.parse(r?.stdout ?? '') as { ok?: boolean; refused?: string }; return o.ok === false && typeof o.refused === 'string' ? o.refused : '' } catch { return '' } }
      // The run belongs to an earlier Claude Code session (for example the conversation was cleared): the person pressed Cancel here, so take it over, then cancel.
      if (/another Claude Code session/i.test(refusal(req))) {
        await runBackend($, ['workflow', 'resume', '--file', file])
        req = await runBackend($, ['workflow', 'cancel', '--file', file])
      }
      const refused = refusal(req)
      if (refused !== '' && !/is CANCELLED/i.test(refused)) {
        await update($, view, (s): PaneView => ({ ...s, resultNote: `Cancel was refused: ${refused}`, tick: s.tick + 1 }))
        return
      }
      let st = await readNow(file)                                                // read it back
      let interrupted = false
      if (q) { await decide('cancel', ''); interrupted = true }                   // ends the waiting question: nothing is executing while a question waits (decide also asks the host to abort the turn)
      else if (v.turnId !== '' && cancelNotice(st) !== 'confirmed') {
        try { await $.turn.abort({ turnId: v.turnId }); interrupted = true } catch { await update($, view, (s): PaneView => ({ ...s, resultNote: 'The current step could not be interrupted and is still running. The workflow will be cancelled when it finishes.' })) }
      }
      st = await readNow(file)
      // `--stopped` declares the running operation interrupted: only when nothing was executing (no active turn: a stalled run must not stay "requested" forever) or the
      // host really interrupted it. If the interrupt failed, the run stays "cancellation requested" until the step records its result.
      if (cancelNotice(st) !== 'confirmed' && mayConfirmStopped(v.turnId !== '' && !q, interrupted)) {
        const r = await runBackend($, ['workflow', 'cancel', '--file', file, '--stopped'])   // the host stopped the operation: the backend confirms
        if (r === undefined) await update($, view, (s): PaneView => ({ ...s, resultNote: 'Cancellation has been requested.' }))
      }
      if (cancelNotice(st) === 'confirmed') await update($, view, (s): PaneView => ({ ...s, question: null, submitting: false, sent: false, phase: s.phase === 'asking' ? 'ended' : s.phase }))
      await update($, view, (s): PaneView => ({ ...s, tick: s.tick + 1 }))        // redraw from what the backend persisted
    }
    const toggle = (label: string) => update($, view, (s): PaneView => ({
      ...s, picked: s.picked.includes(label) ? s.picked.filter(x => x !== label) : [...s.picked, label],
    }))
    const setText = (text: string) => update($, view, (s): PaneView => ({ ...s, picked: [text] }))
    const submitText = async (raw: string) => {
      const text = raw.trim()
      if (text === '') return update($, view, (s): PaneView => ({ ...s, error: 'An answer is required.' }))
      if (q?.kind === 'number' && !Number.isFinite(Number(text))) return update($, view, (s): PaneView => ({ ...s, error: 'Enter a number.' }))

      return decide('answer', text)
    }
    // Explicit approval: the Approve button. No name is asked for; the backend records the session user.
    const approve = async () => {
      if (!q) return
      // The approval is about the artifact the pane showed. Re-read the backend: if the workflow moved on to something else, refuse.
      let current: BackendState | null = null
      if (v.workflowFile) {
        try { const again = parseBackend(String(await $.fs.read(v.workflowFile))); if (again.ok === true) current = again.state } catch { /* keep null: the shown artifact is then compared with the question text */ }
      }
      if (!artifactStillCurrent(shownArtifact, current?.view ?? null, q.text)) {
        await trace($, `APPROVAL_ARTIFACT_CHANGED id=${q.id}`)

        return update($, view, (s): PaneView => ({ ...s, error: 'The item waiting for approval changed. Please review it and approve again.' }))
      }
      await trace($, `APPROVAL_ACCEPTED id=${q.id}`)

      return decide('answer', 'Approve', true)
    }
    // Start opens the Inputs step only: nothing runs until the inputs are confirmed.
    const openInputs = () => update($, view, (s): PaneView => (v.mode === 'specific' && s.selected.length === 0 ? { ...s, error: 'Please select a skill first.' } : { ...s, inputsOpen: true, inputKind: '', inputText: '', error: '' }))
    const backToSelection = () => update($, view, (s): PaneView => ({ ...s, inputsOpen: false, inputKind: '', inputText: '', review: false, error: '' }))
    let scanNow: () => Promise<void> = async () => undefined
    const pickInput = async (kind: 'folder' | 'files' | 'other') => {
      await update($, view, (s): PaneView => ({ ...s, inputKind: kind, review: false, error: '' }))
      if (kind === 'folder') await scanNow()          // checking the box is the action: the files are listed at once
    }
    const KIND_LABEL: Record<string, string> = { 'requirements-doc': 'Requirements', specification: 'Specification', 'user-stories': 'User stories', 'test-cases': 'Test cases', 'test-data': 'Test data', automation: 'Automation', 'automation-config': 'Automation setup', 'execution-results': 'Execution results', 'execution-results (folder)': 'Execution results', rtm: 'Traceability matrix', document: 'Other document' }
    const SOURCE_KINDS = ['requirements-doc', 'specification', 'user-stories']
    // Lists what the project holds, read-only, through the plugin's own discovery (its plugin folders are excluded there). Each file is listed once.
    const listFiles = async () => {
      let found: PaneFile[] | null = null
      let note = ''
      let shownRoot = ''
      try {
        const root = await $.session.root()
        shownRoot = root
        // Said only now that it is true: the folder is resolved and the scan starts next.
        await update($, view, (s): PaneView => ({ ...s, review: true, found: [], picks: [], findNote: `Project folder: ${root}\nScanning project files...`, error: '' }))
        outer: for (const rel of ['scripts/qa_core.py']) {
          for (const py of PYTHON_CANDIDATES) {
            try {
              const r = await $.process.run([...py, `${$.plugin.root}/${rel}`, 'discover-project', '--root', root, '--rows'], { timeoutMs: 60000 })
              if (r.exitCode !== 0 || !r.stdout.trim().startsWith('{')) continue
              const d = JSON.parse(r.stdout) as { rows?: { path: string; kind: string }[]; versions?: { kind: string; name: string; paths: string[] }[] }
              const groupOf: Record<string, string> = {}
              for (const g of d.versions ?? []) for (const gp of g.paths) groupOf[gp] = `${g.kind}:${g.name}`
              found = (d.rows ?? []).map(x => ({ path: x.path, name: fileName(x.path), kind: x.kind, group: groupOf[x.path] ?? '' }))
              break outer
            } catch { /* try the next interpreter */ }
          }
        }
      } catch { /* no session root: reported below */ }
      if (found === null) note = 'The project files could not be listed. Choose Other and type the paths.'
      else if (found.length === 0) note = 'No requirement or QA files were found in this project. Choose Specific files or links.'
      const list = found ?? []
      const header = shownRoot !== '' ? `Project folder: ${shownRoot}` : ''
      await update($, view, (s): PaneView => ({ ...s, review: true, found: list, picks: list.filter(f => f.group === '' && SOURCE_KINDS.includes(f.kind)).map(f => f.path), versionPicks: {}, findNote: [header, note].filter(x => x !== '').join('\n'), error: '' }))
    }
    scanNow = listFiles
    // Checking a file selects it; unchecking removes it. Among several versions of one artifact exactly one can be chosen, and none is assumed.
    const togglePick = (f: PaneFile) => update($, view, (s): PaneView => {
      if (f.group !== '') {
        const sameGroup = s.found.filter(x => x.group === f.group).map(x => x.path)
        const chosenNow = s.versionPicks[f.group] === f.path
        const vp = { ...s.versionPicks }
        if (chosenNow) delete vp[f.group]
        else vp[f.group] = f.path
        return { ...s, versionPicks: vp, picks: [...s.picks.filter(x => !sameGroup.includes(x)), ...(chosenNow ? [] : [f.path])], error: '' }
      }

      return { ...s, picks: s.picks.includes(f.path) ? s.picks.filter(x => x !== f.path) : [...s.picks, f.path], error: '' }
    })
    const start = async () => {
      const kind = v.inputKind
      const text = v.inputText.trim()
      if (kind === '') return update($, view, (s): PaneView => ({ ...s, error: 'Please choose where the inputs come from.' }))
      if (kind !== 'folder' && text === '') return update($, view, (s): PaneView => ({ ...s, error: 'Please provide the required inputs.' }))
      if (kind === 'folder' && !v.review) return listFiles()
      if (kind === 'folder') {
        if (v.picks.length === 0) return update($, view, (s): PaneView => ({ ...s, error: 'Please select at least one file.' }))
        const groups = [...new Set(v.found.filter(f => f.group !== '').map(f => f.group))]
        const open = groups.find(g => v.versionPicks[g] === undefined)
        if (open) return update($, view, (s): PaneView => ({ ...s, error: `Please choose which version of ${open.split(':').slice(1).join(':')} to use.` }))
      }
      const check = startCheck(v.selected, backend?.view ?? null)
      if (!check.ok) return update($, view, (s): PaneView => ({ ...s, error: `Some required information is missing. ${check.problems.join(' ')}` }))
      let go = false
      let chromeSeq = 0
      let connect = false
      await update($, view, (s): PaneView => {
        go = !s.submitting && !s.question && s.phase !== 'working' && s.phase !== 'asking'
        // An established connection is reused: a new run or skill shows no indicator. Only a first connection, or one after the connection was lost,
        // is a real attempt; that alone shows "Connecting..." (and gets a new seq).
        connect = go && startNeedsChromeCheck(s.chrome, kind === 'folder' ? v.picks : [text])   // same rule for E2E and Individual Skill: only for a web link, and only when nothing is known yet this session
        chromeSeq = connect ? (s.chrome?.seq ?? 0) + 1 : (s.chrome?.seq ?? 0)
        const chrome = connect ? { state: 'connecting' as const, note: '', seq: chromeSeq } : s.chrome
        return go ? { ...s, submitting: true, engaged: true, phase: 'working', status: 'Starting', error: '', inputsOpen: false, workflowFile: '', parentRun: s.parentRun, chrome } : s
      })
      if (!go) return
      if (connect) await probeChrome($ as never, chromeSeq)   // "Connecting..." shows only while this real attempt runs (at most CHROME_WAIT_MS); settled before the run starts
      // The input source is handed to `workflow create` (--input-source): only inputs chosen from the project folder ask about other project documents found there.
      const inputs = kind === 'folder'
        ? `Inputs: use these project files, read-only: ${v.picks.map(x => `"${x}"`).join(' ')}. Never treat the plugin\'s own folders as project content. Pass --input-source project to workflow create.`
        : `Inputs: ${text}. Pass --input-source files to workflow create.`
      try {
        await clearRunCaches($ as unknown as Proc)
        try { await $.store.set(STARTED_KEY, Number(await $.clock.now())) } catch { /* only narrows which record may be adopted */ }
        const link = v.parentRun ? ` This is a linked child run of the E2E run file '${v.parentRun}': create it with --parent and that path (the parent run is never changed; if the backend answers existing: true use that child run, never create a second).` : ''
        await $.prompt.submit({ text: `${startPrompt(startText($.plugin.root), v.selected)}${link} ${inputs} ${outputFormatsText(v.formats, v.formatsOther)}` })
        await update($, view, (s): PaneView => ({ ...s, submitting: false }))
      } catch {
        await update($, view, (s): PaneView => ({ ...s, submitting: false, phase: 'idle', engaged: false, inputsOpen: true, error: SHORT_ERROR }))
      }
    }
    const cancelTurn = async () => {
      if (v.turnId === '') return update($, view, (s): PaneView => ({ ...s, error: 'There is nothing to cancel right now.' }))
      try {
        await $.turn.abort({ turnId: v.turnId })
        await update($, view, (s): PaneView => ({ ...s, phase: 'ended', status: 'Cancelled' }))
      } catch (err) {
        await update($, view, (s): PaneView => ({ ...s, error: SHORT_ERROR }))
      }
    }
    // E2E Workflow runs the whole recommended workflow (no pre-selected skills); Invoke Specific Skill reveals the skill blocks.
    // Choosing a mode never starts anything: Start Workflow is the only action that submits.
    const chooseMode = (mode: 'e2e' | 'specific') => update($, view, (s): PaneView => (s.mode === mode ? { ...s, error: '' } : { ...s, mode, selected: [], focusSkill: '', error: '' }))
    // Clicking a phase node selects it and shows its details (another phase replaces it); display only, never executes.
    const focusPhase = (id: string) => update($, view, (s): PaneView => (s.focusSkill === id && s.focusManualFor === autoFocus ? s : { ...s, focusSkill: id, focusManualFor: autoFocus, detailsOpen: false }))
    const closeDetails = () => update($, view, (s): PaneView => ({ ...s, focusSkill: '(none)', focusManualFor: autoFocus, detailsOpen: false }))   // manual collapse holds until the next real transition
    // From a node's details, before any run: switch to Individual Skill with that one skill chosen. It only selects; Start Skill is a separate press.
    const runOnly = (id: string) => update($, view, (s): PaneView => {
      if (s.submitting) return s                                                  // double click: ignored
      if (!s.engaged && s.phase === 'idle') return { ...s, mode: 'specific', selected: [id], focusSkill: '', error: '' }
      if (s.question || s.phase === 'working' || s.phase === 'asking') return { ...s, error: 'A phase is running. Run this skill when the workflow is waiting or has ended.' }
      // A linked child run: the E2E run stays exactly as it is (nothing is restarted or changed); the child gets its own Inputs step and Start, in Individual mode.
      return { ...s, mode: 'specific', selected: [id], focusSkill: '', parentRun: s.workflowFile, engaged: false, phase: 'idle', question: null, workflowFile: '', history: [], status: 'Not started',
        inputsOpen: true, inputKind: '', inputText: '', review: false, found: [], picks: [], versionPicks: {}, findNote: '', resultNote: '', error: '' }
    })
    // Back from a finished child run to the E2E run it came from (display only: the parent's record was never changed).
    const backToParent = () => update($, view, (s): PaneView => (s.parentRun === undefined || s.parentRun === '' || s.phase === 'working' || s.phase === 'asking' ? s
      : { ...s, mode: 'e2e', selected: [], focusSkill: '', focusManualFor: '', workflowFile: s.parentRun, parentRun: '', engaged: true, phase: 'ended', question: null, error: '' }))
    // Invoke Specific Skill: exactly one skill at a time (clicking it again clears it); selecting never starts it.
    const toggleSkill = (id: string) => update($, view, (s): PaneView => ({ ...s, selected: s.selected[0] === id ? [] : [id], error: '' }))
    // Refresh Plugin. One accepted press at a time (a second press while one is in progress is ignored: no second reload, listener or record). It
    //  1. re-reads the skill list (the orchestration guide's order and the skill folders that really exist) and asks the backend for the saved runs;
    //  1a. STOPS a workflow or individual skill that is executing: releases its waiting question, aborts the running turn (the terminal stops too) and records
    //      the cancel in the backend (completed work is kept, as with Cancel); a paused run is not stopped, it is offered to resume or close;
    //  2. starts a NEW run: the run on screen (and the backend's active run) is detached, never resumed; a question still waiting for it is released and never
    //     shown again; the wizard gets a new run identity (runGen) and returns to the initial state of a new run (no mode, no skill, no progress, no question);
    //  3. asks the host to reload the plugins. Saved runs, outputs, reports and the backend's history are never touched or deleted; the new run's record is
    //     created by `workflow create` when the person presses Continue with inputs (the orchestration guide), so repeated presses create no run at all.
    // The notice says what was done, never that a reload finished. If the backend cannot be reached nothing is changed and the notice says so.
    const refresh = async () => {
      let mine = 0
      const noticeFor = backend?.view.currentSkill ?? ''   // the notice belongs to the skill shown when Refresh was pressed: drawn once, not under every later skill
      await update($, view, (s): PaneView => {
        if (s.refreshing) return s
        mine = s.refreshSeq + 1

        return { ...s, refreshing: true, refreshSeq: mine, notice: '', noticeKind: '', noticeFor }
      })
      if (mine === 0) return                                                      // already refreshing: idempotent
      const finish = (patch: (s: PaneView) => PaneView) => update($, view, (s): PaneView => (s.refreshSeq !== mine ? s : patch(s)))   // an older refresh never overwrites a newer one
      const fail = (text: string) => finish((s): PaneView => ({ ...s, refreshing: false, notice: text, noticeKind: 'fail' }))
      try {
        const cur = await read($, view)
        const fresh = await loadSteps($)
        const skills = await discoverSkills($ as unknown as Proc)
        const root = await $.session.root().catch(() => '')
        const reports = await runBackend($ as unknown as Proc, ['reports', '--root', root])
        if (reports === undefined) return await fail('The QA backend could not be reached, so nothing was refreshed or changed. Check that Python is installed and try again.')
        const missing = skills === null ? [] : WIZARD_ORDER.filter(x => !skills.includes(x))
        // Refresh first STOPS whatever is executing (a workflow or an individual skill), in the wizard and in the terminal:
        //  - a question waiting in the pane is released as a cancel, so the backend hook holding the tool call returns at once;
        //  - the running Claude Code turn is aborted, which stops the model and the command it is running in the terminal;
        //  - the backend records the cancel (request, then confirmed as stopped), so the run is CANCELLED, not left open as if still running.
        // Everything completed so far is kept, exactly as the Cancel button keeps it. A run that is PAUSED (its question got no answer) is not executing:
        // it is not stopped, it is offered below to resume or close.
        let running = cur.engaged && (cur.phase === 'working' || cur.phase === 'asking' || cur.question !== null)
        if (running && cur.workflowFile !== '' && isRunFile(cur.workflowFile)) {
          const ps = await runBackend($ as unknown as Proc, ['workflow', 'status', '--file', cur.workflowFile])
          const prs = ps !== undefined && ps.exitCode === 0 ? parseRunStatus(ps.stdout) : null
          if (prs !== null && (prs.paused || !prs.active)) running = false
        }
        let stopped = false
        if (running) {
          if (cur.question) {
            try { await $.store.set(DECISION_KEY, { id: cur.question.id, kind: 'cancel', value: '' }) } catch { /* the new run identity below also releases it */ }
          }
          if (cur.turnId !== '') {
            try { await $.turn.abort({ turnId: cur.turnId }); stopped = true } catch { /* the turn had already ended */ }
          }
          if (cur.workflowFile !== '' && isRunFile(cur.workflowFile)) {
            const req = await runBackend($ as unknown as Proc, ['workflow', 'cancel', '--file', cur.workflowFile])
            if (req !== undefined) await runBackend($ as unknown as Proc, ['workflow', 'cancel', '--file', cur.workflowFile, '--stopped'])
            stopped = true
          }
        }
        // Refresh starts a NEW run; it never resumes the previous one. The run on screen (and the backend's active run, if another one is open) is detached:
        // its record, reports, logs and outputs stay on disk untouched, and the wizard never links, adopts or reconnects to it again.
        let pointer = ''
        try {
          const ptr = JSON.parse(String(await $.fs.read(`${root}/outputs/.active-run.json`)).replace(/^﻿/, '')) as { file?: unknown; active?: unknown }
          if (typeof ptr.file === 'string' && ptr.active !== false && isRunFile(ptr.file)) pointer = ptr.file
        } catch { /* no active run pointer */ }
        // A run that is still open is NOT dropped silently: the person is asked to resume it or close it (the previous-run choice below). Only when there is none is the old one detached.
        const openFile = cur.workflowFile !== '' ? cur.workflowFile : pointer
        let keep: { file: string; idleSeconds: number; currentSkill: string | null; reason: string | null } | null = null
        if (openFile !== '') {
          const sr = await runBackend($ as unknown as Proc, ['workflow', 'status', '--file', openFile])
          const rs = sr !== undefined && sr.exitCode === 0 ? parseRunStatus(sr.stdout) : null
          if (rs !== null && rs.active) keep = { file: openFile, idleSeconds: rs.idleSeconds, currentSkill: rs.currentSkill, reason: rs.paused ? 'paused' : rs.stale ? rs.staleReason : 'open' }
        }
        if (keep === null) await $.store.set(DETACHED_KEY, detachRuns(await detachedRuns($ as never), [cur.workflowFile, cur.parentRun ?? '', pointer]))
        // The new run identity. A question hook still waiting for the old run sees it change, releases its question and never writes to the wizard again.
        const nextGen = Math.max(cur.runGen ?? 0, await storedGen($ as never)) + 1
        await $.store.set(GEN_KEY, nextGen)
        await clearRunCaches($ as unknown as Proc)   // the old run's pending decision, last drawn state and read diagnostics: never shown in the new run
        const problem = skills === null ? ' Skills could not be listed.' : missing.length > 0 ? ` Missing skill folders: ${missing.join(', ')}.` : ''
        const outcome = refreshOutcome(problem, stopped, REFRESH_OK, REFRESH_STOPPED)
        await finish((s): PaneView => ({ ...refreshedView(EMPTY, { ...s, steps: fresh.length > 0 ? fresh : s.steps }, fresh.length > 0 ? fresh : s.steps), runGen: nextGen, staleRun: keep, noticeFor: '', notice: outcome.text, noticeKind: outcome.kind }))
        if (outcome.expires && outcome.text === REFRESH_OK) await showRefreshOk($ as never)
        else if (outcome.expires) expireNotice($ as never, outcome.text)
        try {
          const names = (await $.command.list()).map(c => String((c as { name?: unknown }).name ?? ''))
          if (!names.some(n => /^\/?reload-plugins$/.test(n))) {
            return   // no reload command on this host: the wizard was refreshed; nothing more to say
          }
          // one reload request per RELOAD_GAP_MS: pressing Refresh again straight away re-reads everything but asks the host for nothing more
          const last = Number(((await $.store.get(RELOAD_KEY)) ?? -1e12) as number)
          const now = Number(await $.clock.now())
          if (now - last < RELOAD_GAP_MS) return   // a reload was requested a moment ago: nothing more to ask or say
          await $.store.set(RELOAD_KEY, now)
          await $.command.run({ command: 'reload-plugins' })
        } catch {
          await finish((s): PaneView => ({ ...s, notice: 'The plugin reload could not be requested; run /reload-plugins in the prompt.', noticeKind: 'fail' }))
        }
      } catch {
        await fail('The refresh could not be completed. Run /reload-plugins in the prompt if the wizard looks out of date.')
      }
    } // re-renders, which re-reads the backend's run file: no new execution; answers and approvals are untouched
    const warn = (text: string) => update($, view, (s): PaneView => ({ ...s, error: text }))
    const press = async (id: Exclude<ControlId, 'refresh'>) => {
      if (v.submitting) return warn('Please wait a moment.')
      const gate = canPress(backend?.view ?? null, id)
      if (backend && !gate.ok) return warn('That action is not available right now.')
      if (id === 'cancel' && v.workflowFile !== '' && backend) return cancelRun()
      if (id === 'cancel' && (v.workflowFile === '' || !backend)) return newRun()
      if (!q) {
        if (id === 'cancel') return cancelTurn() // nothing is asking: only the running backend turn can be cancelled
        return warn('Please wait; this is available at the next step.')
      }
      if (q.approval && id === 'go_ahead') return warn('Press Approve to approve, or Keep as draft.')
      // A control is a control, never an answer: it becomes the question's answer only when the question itself offers that option.
      const route = routeControl(id, q.options.map(o => o.label))
      if (route.route === 'none') return warn(route.why)
      await update($, view, (s): PaneView => ({ ...s, sentControl: { control: id, baseRev: backend?.rev ?? -1, baseSeq: backend?.history.length ?? 0 } }))
      if (route.route === 'answer') return decide('answer', route.value)
      // Skip / Finish / Cancel on a question that has no such option act on the workflow through the backend, then release the waiting question as a control.
      if (route.control === 'cancel') return cancelRun()
      if (v.workflowFile === '') return warn('There is no run to act on yet.')
      const skillNow = backend?.view.currentSkill ?? ''
      const args = route.control === 'skip' ? ['workflow', 'skip', '--file', v.workflowFile, ...(skillNow !== '' ? ['--skill', skillNow] : [])] : ['workflow', 'finish', '--file', v.workflowFile]
      const r = await runBackend($, args)
      await trace($, `CONTROL_${route.control.toUpperCase()} ${r === undefined ? 'no-answer' : `exit=${r.exitCode}`}`)
      if (r === undefined || r.exitCode !== 0) return warn('That action could not be completed right now. The question is still open.')
      await update($, view, (s): PaneView => ({ ...s, tick: s.tick + 1 }))

      return decide('control', route.control)
    }

    // Retry: only for a skill the backend lists as a TEMPORARY failure; the backend re-opens that same skill (a new attempt), the pane never re-runs anything itself.
    const retrySkill = async (skill: string) => {
      if (v.submitting || v.workflowFile === '') return warn('Please wait a moment.')
      const r = await runBackend($, ['workflow', 'retry', '--file', v.workflowFile, '--skill', skill])
      await trace($, `RETRY ${skill} ${r === undefined ? 'no-answer' : `exit=${r.exitCode}`}`)
      if (r === undefined || r.exitCode !== 0) return warn('Retry is not available for this skill right now.')
      await update($, view, (s): PaneView => ({ ...s, tick: s.tick + 1, error: '' }))
    }
    const retryable = retryableSkills(backend?.view ?? null)
    const capability = capabilityFor(backend?.view ?? null, backend?.view.currentSkill)
    const checkLines = v.engaged || v.phase !== 'idle' ? validationLines(backend?.view ?? null) : []
    const traceRaw = v.engaged || v.phase !== 'idle' ? traceabilityLine(backend?.view ?? null) : null   // the backend's reconciliation result, presented as it is
    const traceLine = traceRaw && traceRaw.state !== 'not-performed' ? traceRaw : null   // no "not performed yet" note: the line appears only once traceability has a result
    const picked = v.picked
    const CONTROL_LABEL: Record<Exclude<ControlId, 'refresh'>, string> = { go_ahead: 'Go Ahead', skip: 'Skip', finish: 'Finish', cancel: 'Cancel' }
    const fromOptions = (q?.options ?? []).map(o => (/^go ahead\b/i.test(o.label) ? 'go_ahead' : /^skip\b/i.test(o.label) ? 'skip' : /^finish\b/i.test(o.label) ? 'finish' : null)).filter((x): x is 'go_ahead' | 'skip' | 'finish' => x !== null)
    const nothingLeft = backend ? Object.values(backend.view.progress).every(st => !['NOT_STARTED', 'READY', 'IN_PROGRESS', 'WAITING_FOR_USER'].includes(st)) : false
    const controlsShown: Exclude<ControlId, 'refresh'>[] = !q ? ['cancel'] : questionControls(backend
      ? orderedControls(backend.view).filter(c => c.enabled && c.id !== 'refresh' && (c.id !== 'finish' || nothingLeft) && !(q.approval && c.id !== 'cancel')).map(c => c.id as Exclude<ControlId, 'refresh'>)
      : [...fromOptions.filter(() => !q.approval), 'cancel'], q.options.map(o => o.label))   // no Go Ahead in a question box unless the question offers it (the Next-step gate)
    const shownArtifact = q ? approvalArtifact(backend?.view ?? null, q.text) : ''
    const approved0 = approvalStatus(v.history)
    // 'Approved' only when the backend read the approval back; what the pane itself sent is shown as submitted, never as confirmed.
    const approved = approved0 ? { ...approved0, confirmed: answerConfirmed({ answer: 'Approved' }, backend) } : null
    // The ten catalog skills in the wizard's display order, for the Invoke Specific Skill list (name, functionality and prerequisites come from SKILLS).
    const listed: SkillInfo[] = WIZARD_ORDER.map(id => SKILLS.find(k => k.id === id)).filter((k): k is SkillInfo => k !== undefined)
    const started = v.engaged || v.phase !== 'idle' // a run has been started (or is being answered): before that the pane is only the selection screen
    const columns = (e as unknown as { props?: { bodyColumns?: number } }).props?.bodyColumns ?? 100
    const stacked = columns < 50 // narrow pane: the two entry options stack instead of overflowing
    // One colour per node state, used for the node's border, status word and connector: the same everywhere (E2E nodes, Individual steps, details).

    // Output links exist only when the file is there: every recorded path is checked once a result is on screen. Nothing is constructed or guessed.
    const showsResult = backend !== null && Object.values(backend.view.progress).some(st => ['COMPLETED', 'FAILED', 'BLOCKED', 'CANCELLED', 'SKIPPED'].includes(st))
    const recorded = backend ? [backend.outputDir, v.workflowFile, backend.report?.path, backend.summary?.path, backend.dailyReport?.path, ...formatCopies(backend).map(l => l.path), ...(backend.artifacts ?? []).map(a => a.path), ...Object.values(backend.skills ?? {}).flatMap(k => (k.produced ?? []).map(f => f.path))].filter((x): x is string => typeof x === 'string' && x !== '') : []
    const exist: Record<string, boolean> = showsResult || v.detailsOpen === true ? await verifyPaths($ as unknown as Proc, recorded) : {}
    const present = (links: ResultLink[]) => links.filter(l => exist[l.path] === true)
    const extrasFor = (): ResultLink[] => {
      if (!backend) return []
      const all: ResultLink[] = []
      // The run record (run.json) is not listed: the owner wants only the reports under Run files.
      if (backend.dailyReport?.path) all.push({ label: 'Consolidated Report', name: fileName(backend.dailyReport.path), path: backend.dailyReport.path })
      if (backend.report?.path && !backend.dailyReport?.path) all.push({ label: 'Run Report', name: fileName(backend.report.path), path: backend.report.path })
      all.push(...formatCopies(backend))   // the CSV / Markdown / Word copies the user chose, recorded by the backend as each skill completes
      if (backend.summary?.path) all.push({ label: 'Execution Summary', name: fileName(backend.summary.path), path: backend.summary.path })

      return present(all)
    }
    const cancelText = cancelNotice(backend)
    const stalledText = stalledNotice(backend, Date.now())
    // Report actions. A path is offered only when the backend recorded it (artifactsFor); Open and Copy act on that exact path.
    const note = (text: string) => update($, view, (s): PaneView => ({ ...s, resultNote: text }))
    const openReport = async (path: string) => {
      const known = artifactsFor(backend).some(a => a.path === path) || Object.values(backend?.skills ?? {}).some(k => (k.produced ?? []).some(f => f.path === path)) || v.found.some(f => f.path === path) || path === backend?.outputDir || path === backend?.report?.path || path === backend?.summary?.path || path === backend?.dailyReport?.path || path === v.workflowFile
      if (!known) return note('That file is not part of this run.')
      const quoted = `'${path.replace(/'/g, "''")}'`
      for (const argv of [['powershell', '-NoProfile', '-Command', `Start-Process -LiteralPath ${quoted}`], ['open', path], ['xdg-open', path]]) {
        try { if ((await $.process.run(argv, { timeoutMs: 15000 })).exitCode === 0) return note(`Open requested for ${fileName(path)}.`) } catch { /* try the next opener */ }
      }

      return note('The file could not be opened from here. Use Copy Path.')
    }
    const copyPath = async (path: string) => {
      try {
        const r = await $.ui.copy({ text: path, surface: e.surface })
        return note(r.isCopied ? (e.surface === 'terminal' ? 'Copy requested; the terminal does not confirm clipboard writes.' : 'Path copied.') : 'The path could not be copied.')
      } catch { return note('The path could not be copied.') }
    }
    // Back to the selection screen after a run has ended; never starts anything.
    const newRun = async () => { await clearRunCaches($ as unknown as Proc); await update($, view, (s): PaneView => ({
      ...s, question: null, mode: 'none', selected: [], focusSkill: '', phase: 'idle', engaged: false, picked: [], submitting: false, sent: false, status: 'Not started', answer: '', error: '', history: [], workflowFile: '', parentRun: '', sentControl: null, resultNote: '', inputsOpen: false, inputKind: '', inputText: '', review: false, found: [], picks: [], versionPicks: {}, findNote: '', staleRun: null,
    })) }
    // A run left open and untouched past the inactivity limit (the backend decided): the person chooses. Neither choice deletes anything.
    const resumePrevious = async () => {
      const s0 = v.staleRun
      if (!s0 || v.submitting) return
      await update($, view, (s): PaneView => ({ ...s, submitting: true, error: '' }))
      const r = await runBackend($, ['workflow', 'resume', '--file', s0.file])
      if (r === undefined || r.exitCode !== 0) return update($, view, (s): PaneView => ({ ...s, submitting: false, error: 'The previous run could not be resumed. You can start fresh instead.' }))
      await clearRunCaches($ as unknown as Proc)
      await update($, view, (s): PaneView => ({ ...s, submitting: false, staleRun: null, workflowFile: s0.file, engaged: true, phase: 'working', status: 'Resumed the previous run', notice: 'Resumed the previous run.', noticeKind: 'ok', tick: s.tick + 1 }))
      expireNotice($ as never, 'Resumed the previous run.')
      // A question the run was waiting on stays open in the backend: ask the assistant to put it to the person again (same wording, same id) so the run continues.
      let pending = false
      try { pending = Boolean((JSON.parse(r.stdout) as { pendingPrompt?: unknown }).pendingPrompt) } catch { /* no question to bring back */ }
      if (pending) {
        try { await $.prompt.submit({ text: 'Resume the QA workflow: the previous run was resumed and its question is still open. Run `workflow next` for the run, then ask that question again with AskUserQuestion exactly as before (same wording and options). Do not answer it, skip it or restart the run.' }) } catch { /* the person can press Resume on the question */ }
      }
    }
    const startFresh = async () => {
      const s0 = v.staleRun
      if (!s0 || v.submitting) return
      await update($, view, (s): PaneView => ({ ...s, submitting: true, error: '' }))
      const r = await runBackend($, ['workflow', 'abandon', '--file', s0.file, '--reason', 'Start Fresh chosen in the wizard'])
      if (r === undefined || r.exitCode !== 0) return update($, view, (s): PaneView => ({ ...s, submitting: false, error: 'The previous run could not be closed. Its records are unchanged.' }))
      await clearRunCaches($ as unknown as Proc)
      await update($, view, (s): PaneView => ({ ...s, submitting: false, staleRun: null, notice: PREVIOUS_CLOSED, noticeKind: 'ok', tick: s.tick + 1 }))
      expireNotice($ as never, PREVIOUS_CLOSED)
    }

    // Result card shared by the E2E and the individual-skill views: a plain summary, then the outputs as clickable names (Open acts on the real path recorded by
    // the backend; Copy Path is the fallback), then the run report and output folder separately. Only names are shown, never paths.
    // showName false: the file name is left out because the full path is printed right below it (All Skills), so it is not shown twice.
    const linkRow = (l: ResultLink, showName = true) => (
      <Box key={`link-${l.path}`} flexDirection="row" alignItems="center" gap={1}>
        <Button key={`open-${l.path}`} label={l.label} onPress={() => openReport(l.path)} />
        {showName && l.label !== l.name && <Text dimColor>{l.name}</Text>}
        <Button key={`copy-${l.path}`} label="Copy Path" onPress={() => copyPath(l.path)} />
      </Box>
    )
    const pathLine = (l: ResultLink) => <Text key={`path-${l.path}`} dimColor>{l.path}</Text>
    // Approval shown on a card: per skill, from that skill's own approval record (never "any skill approved" for the whole run).
    const approverOf = (skill?: string): ApprovalLabel => approvalLabel(backend, skill)
    // All Skills: once the workflow has ended, every skill of the run with its status (the flow's own colours), the decision on its output, the reason it
    // did not complete and its own output files (Open / Copy Path), so the whole run reads in one place. Read from the run record only (allSkillsSummary).
    const STATUS_GLYPH: Record<string, string> = { Completed: '✔', 'Partially Completed': '✔', Failed: '✖', Blocked: '⊘', Skipped: '⏭', Cancelled: '■', 'In Progress': '▶' }
    const allSkillsBlock = (rows: SkillSummaryRow[]) => (
      <Box key="all-skills" flexDirection="column">
        <Text bold>All Skills</Text>
        <Text dimColor>{allSkillsCounts(rows)}</Text>
        {rows.map(r => {
          const color = STATE_COLOR[r.status]
          const shown = present(r.outputs)
          return (
            <Box key={`sk-${r.id}`} flexDirection="column" borderStyle="single" borderColor={color ?? 'gray'} paddingX={1}>
              <Box flexDirection="row" alignItems="center" gap={1}>
                {ic('skill', statusTone(r.status), r.label)}
                <Text bold color={color}>{`${STATUS_GLYPH[r.status] ?? '○'} ${r.label}`}</Text>
                <Text color={color} dimColor={color === undefined}>{skillStatusWord(r.status)}</Text>
                {r.decision.text !== '' && <Text color={r.decision.tone === 'approved' ? 'green' : r.decision.tone === 'none' ? undefined : 'yellow'}>{`· ${r.decision.text}`}</Text>}
              </Box>
              {r.reason !== '' && <Text color={color}>{truncate(`Reason: ${r.reason}`, 160)}</Text>}
              {r.outputs.length === 0
                ? <Text dimColor>No output file</Text>
                : shown.length === 0 ? <Text dimColor>The recorded output files could not be found.</Text>
                : shown.map(l => <Box key={`sko-${r.id}-${l.path}`} flexDirection="column">{linkRow(l, false)}{pathLine(l)}</Box>)}
              {shown.length > 0 && shown.length < r.outputs.length && <Text dimColor>Some recorded output files could not be found.</Text>}
            </Box>
          )
        })}
      </Box>
    )
    const resultCard = (title: string, tone: 'ok' | 'warn' | 'bad', linesIn: string[], outputsIn: ResultLink[], extrasIn: ResultLink[], approval: ApprovalLabel = { approved: 0, total: 0, label: 'Not approved (draft)', ok: false }, skills?: SkillSummaryRow[]) => {
      // One link per file: a file recorded twice (same path) is shown once, and a run file that is already a skill output is not repeated under Run files.
      const samePath = (a: string, b: string) => a.replace(/\//g, '\\').toLowerCase() === b.replace(/\//g, '\\').toLowerCase()
      const uniq = (ls: ResultLink[]) => ls.filter((l, i) => ls.findIndex(o => samePath(o.path, l.path)) === i)
      const outputsAll = uniq(outputsIn)
      const extras = uniq(extrasIn).filter(l => !outputsAll.some(o => samePath(o.path, l.path)))
      const outputs = present(outputsAll)
      // A good result shows only the output, whether it is approved and where it is: no counts, phases or details.
      const lines = tone === 'ok' ? [] : linesIn

      return (
      <Box key="result" flexDirection="column" borderStyle="single" borderColor={tone === 'ok' ? 'green' : tone === 'warn' ? 'yellow' : 'red'} paddingX={1} marginTop={1}>
        <Box flexDirection="row" alignItems="center" gap={1}>
          {ic(tone === 'ok' ? 'completed' : tone === 'warn' ? 'skipped' : 'failed', tone === 'bad' ? 'blocked' : 'neutral', title)}
          <Text bold color={tone === 'ok' ? 'green' : tone === 'warn' ? 'yellow' : 'red'}>{title}</Text>
        </Box>
        {lines.map((l, i) => <Text key={`rl-${i}`}>{l}</Text>)}
        {skills && skills.length > 0 ? allSkillsBlock(skills) : <Box key="flat-outputs" flexDirection="column">
        {outputsAll.length === 0 ? <Text dimColor>No output file was produced.</Text> : outputs.length === 0 ? <Text dimColor>The recorded output files could not be found.</Text> : <Text bold>Generated outputs</Text>}
        {outputs.map(l => <Box key={`out-${l.path}`} flexDirection="column">{linkRow(l, false)}{pathLine(l)}</Box>)}
        {outputs.length > 0 && <Text color={approval.ok ? 'green' : 'yellow'}>{approval.label}</Text>}
        {outputsAll.length > outputs.length && outputs.length > 0 && <Text dimColor>Some recorded output files could not be found.</Text>}
        </Box>}
        {extras.length > 0 && <Text bold>Run files</Text>}
        {extras.map(l => <Box key={`run-${l.path}`} flexDirection="column">{linkRow(l, false)}{pathLine(l)}</Box>)}
        {v.resultNote !== '' && <Text dimColor>{v.resultNote}</Text>}
        <Box flexDirection="row"><Button key="new-run" variant="primary" label="New Run" onPress={newRun} /></Box>
      </Box>
      )
    }

    const detailLine = (label: string, value: string) => (
      <Box key={`detail-${label}`} flexDirection="row" gap={1}>
        <Text dimColor>{label}</Text>
        <Text>{value}</Text>
      </Box>
    )
    // "Inputs added to the skill": one clickable line on every skill card; pressing it lists each input and where it came from (provided by the person, or the output of an
    // earlier skill of this run). Read from the run record only (skillInputSources).
    const inputsField = (skill: string) => {
      const ins = skillInputSources(backend, skill, WIZARD_ORDER)
      const from = (id: string) => { const k = SKILLS.find(x => x.id === id); return k ? wizardLabel(k) : id }
      return (
        <Box key={`inputs-${skill}`} flexDirection="column">
          {ins.map((x, i) => (   /* the file names added to the skill, shown directly */
            <Text key={`din-${skill}-${i}`} dimColor>{truncate(`Input: ${x.name}${x.origin === 'user' ? '' : ` (from ${from(x.from)})`}`, 110)}</Text>
          ))}
        </Box>
      )
    }
    // E-2-E flow. Phase order is the E2E skill's own recommended order (v.steps, read from its SKILL.md), matched by skill id to the catalog
    // (resolveFlow); it is never a second, separate phase list unless no steps could be read, and then the pane says so.
    const flowView = backend?.view ?? null
    const resolved = resolveFlow(v.steps)
    // Every skill gets a card, in the canonical order, whatever the workflow's own step list says (resolveFlow only reports skills it could not match).
    const phases = SKILLS.filter(k => WIZARD_ORDER.includes(k.id))
    void resolved
    // Inputs the pane has handed to the run (before the backend has recorded its own list): the chosen project files plus the typed ones. Counted from the
    // pane's own live selection, so adding, removing or replacing an input changes the status at the next draw; never a stored or hardcoded status.
    const pendingInputs = started ? (v.inputKind === 'folder' ? v.picks.length : 0) + (v.inputKind !== 'folder' && v.inputText.trim() !== '' ? 1 : 0) : 0
    // Automatic drill-down (derived from backend state only): the running/waiting skill opens, a failed or blocked one stays open, a completed one closes and
    // the next applicable skill takes the highlight. A manual expand/collapse holds until the next real transition.
    const autoFocus = started ? drillFocus(backend, phases.map(s => s.id)) : ''
    // A question (and every approval) is answered in the box of the skill that asked it, so that box is always the open one while the question is pending.
    // A Next-step gate (Go Ahead / Skip) is asked in the card of the skill that just finished, BEFORE the flow moves into the next skill (questionHost).
    const hostId = questionHost(backend, phases.map(s => s.id))
    const askId = q && hostId !== '' && phases.some(s => s.id === hostId) ? hostId : ''
    // Between two skills nothing is running: the next skill still to run takes the card, so the wizard always shows ONE skill (its steps, its question, its output)
    // and the remaining ones stay hidden until the flow reaches them.
    const progressNow = backend?.view.progress ?? {}
    const nextPendingId = phases.find(s => ['IN_PROGRESS', 'WAITING_FOR_USER', 'NOT_STARTED', 'READY'].includes(progressNow[s.id] ?? ''))?.id ?? ''
    const focusId = started ? (askId !== '' ? askId : (effectiveFocus(v.focusSkill, v.focusManualFor ?? '', autoFocus) || nextPendingId)) : v.focusSkill
    const open = phases.find(s => s.id === focusId)
    // The "Processing" milestone list is no longer shown in the E2E flow or in an individual skill's view (the milestones are still recorded in the run record).
    const milestoneBlock = (_id: string) => null
    // The seven steps of one skill. Done steps are green (the selected inputs are listed in green under their step), the current step is highlighted, the remaining ones are shaded.
    // A completed skill shows no steps at all: only Completed and its outputs.
    const stepsBlock = (id: string) => {
      if (!started) return null
      const rows = skillSteps(backend, id, pendingInputs)
      const inputNames = (backend?.view.inputs ?? []).filter(i => !i.removed).map(i => i.name)
      return (
        <Box flexDirection="column" marginTop={1}>
          <Text bold>Steps</Text>
          {rows.map(r => (
            <Box key={`st-${id}-${r.key}`} flexDirection="column">
              <Text color={r.state === 'done' ? 'green' : r.state === 'failed' ? 'red' : r.state === 'current' ? 'yellow' : r.state === 'skipped' ? SKIPPED_PURPLE : undefined} dimColor={r.state === 'todo'}>
                {`${r.state === 'done' ? '✔' : r.state === 'failed' ? '✖' : r.state === 'current' ? '▶' : r.state === 'skipped' ? '⏭' : '○'} ${r.label}${r.detail !== '' && r.key !== 'inputs' ? ` - ${truncate(r.detail, 70)}` : ''}`}
              </Text>
              {r.key === 'inputs' && r.state === 'done' && inputNames.map(n => <Text key={`stin-${id}-${n}`} color="green">{`    ${n}`}</Text>)}
            </Box>
          ))}
        </Box>
      )
    }
    // A skill's status as drawn: the backend's own (nodeInfo), kept in step with the workflow header while the wizard is driving it (liveNodeLabel).
    const liveNode = (id: string) => {
      const nd = nodeInfo(id, backend, pendingInputs)
      const label = liveNodeLabel(id, nd.label, backend, v.phase)
      if (label === nd.label) return nd
      const a = activityFor(backend, id)
      return { ...nd, label, detail: a[a.length - 1]?.description || 'Starting' }
    }
    const openNode = open ? liveNode(open.id) : null
    const nameOf = (ids: string[]) => ids.map(id => phases.find(p => p.id === id)).filter((p): p is SkillInfo => p !== undefined).map(wizardLabel).join(', ')
    const isLive = (id: string) => ['IN_PROGRESS', 'WAITING_FOR_USER'].includes(flowView?.progress[id] ?? '')
    const currentId = flowView?.currentSkill && isLive(flowView.currentSkill) ? flowView.currentSkill : (phases.find(p => isLive(p.id))?.id ?? '')   // the active phase: the backend's current skill, else the one it records as running
    type NodeItem = { key: string; n: string; label: string; state: NodeLabel; detail: string; reason: string; selected: boolean; current: boolean; press?: () => void }
    // The connected process flow. Every node is a bordered card of one size: name (one or two rows), status (one row) and one detail (one or two rows: the activity, the reason a
    // phase is blocked or failed, or what it needs; the row counts are the longest in the flow, so every node is the same size); a connector joins each node to the next one in execution order. The border carries the state colour; the
    // running node has a heavy border and the one being inspected a double border, both in its status colour. Nodes fill rows (five across when the pane is wide, down to one
    // column when it is narrow); a row that continues the one above starts with a turn arrow. A node with `press` is clickable on every row of the card: it opens
    // the node's details and never starts anything. The same drawing serves the terminal and the Svg surfaces. The order is the orchestration's own: only the
    // sequence is drawn, because the orchestration has no other dependency between phases (an optional phase is skipped, never branched around).
    const grid = (items: NodeItem[], width: number) => {
      const CONN = 3
      const GUTTER = 3
      const MIN = 16
      const widest = Math.max(1, Math.min(5, Math.floor((width - GUTTER + CONN) / (MIN + CONN))))
      const rowsNeeded = Math.max(1, Math.ceil(items.length / widest))
      const perRow = Math.max(1, Math.ceil(items.length / rowsNeeded))            // balanced rows: 10 nodes are 5 + 5, never 4 + 4 + 2
      const gutter = perRow > 1 && rowsNeeded > 1 ? GUTTER : 0
      const nodeW = perRow === 1 ? Math.min(Math.max(MIN, width), 46) : Math.max(MIN, Math.floor((width - gutter - (perRow - 1) * CONN) / perRow))
      const textW = nodeW - 3
      // One size for every node of the flow: as many name and detail rows (one or two) as the longest name and detail need.
      const nameRows = Math.max(1, ...items.map(it => hardWrap(it.label, textW, 2).length))
      const detailRows = Math.max(1, ...items.map(it => hardWrap(it.detail, textW, 2).length))
      const rowsOf = (lines: string[], n: number): string[] => Array.from({ length: n }, (_, i) => lines[i] ?? '')
      const card = (it: NodeItem) => {
        const color = STATE_COLOR[it.state]
        const row = (k: string, label: string, text: string, el: { bold?: boolean; color?: string; dim?: boolean }) => {
          const face = <Text bold={el.bold} color={el.color} dimColor={el.dim}>{padLine(` ${text}`, nodeW - 2)}</Text>
          return it.press ? <Button key={k} plain label={label} onPress={it.press}>{face}</Button> : <Box key={k}>{face}</Box>
        }
        const names = rowsOf(hardWrap(it.label, textW, 2), nameRows)
        const details = rowsOf(hardWrap(it.detail, textW, 2), detailRows)
        const bad = it.state === 'Failed' || it.state === 'Blocked'
        // The status colour always wins (failed/blocked red, ready blue, in progress yellow, completed green, skipped purple); selection and "current" are shown
        // by the border style only (double / bold), never by repainting a red, purple or green node blue. A node with no status colour (Not Started) is drawn white when selected: blue only ever means Ready.
        const hl = color !== undefined

        return (
          <Box key={`node-${it.key}`} width={nodeW} flexDirection="column" borderStyle={it.selected ? 'double' : it.current || it.state === 'In Progress' ? 'bold' : 'single'} borderColor={hl ? color : it.selected || it.current ? 'white' : 'gray'}>
            {names.map((t, i) => row(i === 0 ? (it.press ? `phase-${it.key}` : `step-${it.key}`) : `nname-${it.key}`, i === 0 ? it.label : `${it.label} name`, t, { bold: true, color: hl ? color : it.selected || it.current ? 'white' : undefined }))}
            {row(`nstate-${it.key}`, `${it.label}: ${it.state}`, `${it.n !== '' ? `${it.n} ` : ''}${it.state}`, { bold: it.state === 'In Progress', color, dim: it.state === 'Not Started' })}
            {details.map((t, i) => row(`ndet${i + 1}-${it.key}`, i === 0 ? `${it.label} details` : `${it.label} more details`, t, { color: bad ? color : undefined, dim: !bad }))}
          </Box>
        )
      }
      const link = (from: NodeItem) => (from.state === 'Completed' ? 'green' : from.state === 'In Progress' ? 'yellow' : from.state === 'Skipped' ? SKIPPED_PURPLE : from.state === 'Failed' || from.state === 'Blocked' ? 'red' : undefined)
      const rows: NodeItem[][] = []
      for (let i = 0; i < items.length; i += perRow) rows.push(items.slice(i, i + perRow))
      if (perRow === 1) {
        return items.map((it, i) => (
          <Box key={`vrow-${it.key}`} flexDirection="column">
            {card(it)}
            {i < items.length - 1 && <Text key={`vconn-${it.key}`} color={link(it)} dimColor={link(it) === undefined}>{'  ↓'}</Text>}
          </Box>
        ))
      }

      return rows.map((row, r) => (
        <Box key={`flow-row-${r}`} flexDirection="row">
          {gutter > 0 && <Box key={`gutter-${r}`} width={gutter} flexDirection="column" justifyContent="center"><Text dimColor>{r > 0 ? '↪ ' : '   '}</Text></Box>}
          {row.flatMap((it, j) => [
            j > 0 ? <Box key={`conn-${it.key}`} width={CONN} flexDirection="column" justifyContent="center"><Text color={link(row[j - 1] as NodeItem)} dimColor={link(row[j - 1] as NodeItem) === undefined}>{'──→'}</Text></Box> : null,
            card(it),
          ])}
        </Box>
      ))
    }
    const phaseItems: NodeItem[] = phases.map((s, i) => { const nd = liveNode(s.id); return { key: s.id, n: '', label: wizardLabel(s), state: nd.label, detail: liveDetail(nd.detail, q !== null, v.phase), reason: nd.reason, selected: s.id === v.focusSkill, current: s.id === currentId, press: () => focusPhase(s.id) } })
    const flowBody = grid(phaseItems, columns - 4)
    // The header word follows the skills: a skill already being executed makes the workflow In progress, never Ready (workflowHeaderLabel).
    const headerLabel = workflowHeaderLabel(flowView, v.phase, phaseItems.map(x => x.state))
    // The counter follows the card on screen: finished skills, plus the steps of the skill whose green steps are shown (see progressCounter).
    const activeItem = started && open ? phaseItems.find(x => x.key === open.id) : undefined
    const counterText = progressCounter(phaseItems.map(x => x.state), activeItem ? { name: activeItem.label, label: activeItem.state, steps: skillSteps(backend, activeItem.key, pendingInputs) } : null)
    const nowItem = phaseItems.find(x => x.current)
    const outcome = workflowOutcome(backend, phases.map(p => p.id))
    const flowEnded = v.mode !== 'specific' && outcome.done && outcome.kind !== null
    const flow = () => (
      <Box flexDirection="column" borderStyle="single" borderColor="gray" paddingX={1} marginTop={1}>
        {/* Title and status on one line, the counter on its own line below: three side-by-side columns squeezed each part into a narrow, two-line column. */}
        <Box flexDirection="row" alignItems="center" gap={1}>
          {ic('workflow', workflowTone(headerLabel), 'Workflow')}
          <Text><Text bold>E-2-E Workflow</Text><Text dimColor={workflowStatusColor(headerLabel) === undefined} color={workflowStatusColor(headerLabel)}>{` · ${headerLabel}`}</Text></Text>
        </Box>
        {(backend || started) && phases.length > 0 && <Text dimColor>{counterText}</Text>}
        {phases.length === 0 && <Text color="yellow">The workflow phases are not available right now.</Text>}
        {backend && conciseScreen(backend.view).filter(l => l.startsWith('Warning') || l.startsWith('Approval')).map((line, i) => <Text key={`cs-${i}`} color={line.startsWith('Warning') ? 'yellow' : undefined}>{line}</Text>)}
        {backendNote !== '' && <Text color="yellow">{backendNote}</Text>}
        {(!started ? phaseItems.filter(x => x.reason !== '') : []).map(x => <Text key={`why-${x.key}`} color={STATE_COLOR[x.state]}>{truncate(`${x.label} ${x.state.toLowerCase()}: ${x.reason}`, 110)}</Text>)}
        {nowItem && <Text bold color="yellow">{`Now: ${nowItem.label}${nowItem.detail !== '' ? ` - ${truncate(nowItem.detail, 70)}` : ''}`}</Text>}
        {/* The E2E node grid stays on screen for every skill of a run, with the running skill's card and steps below it. Before a run it gives way to an opened card. */}
        {(started || !(open && openNode)) && flowBody}
        {cancelText === 'requested' && <Text color="yellow">{CANCEL_REQUESTED_TEXT}</Text>}
        {stalledText !== '' && <Text color="yellow">{stalledText}</Text>}
        {open && openNode ? (() => {
          const d = phaseDetails(backend, open.id, pendingInputs)
          const completed = started && (openNode.label === 'Completed' || openNode.label === 'Partially Completed')
          const questionHere = !!q && askPhase?.id === open.id   // the question is answered inside the box of the skill it belongs to
          const canStartAlone = !started && v.mode === 'e2e'   // before any run: this skill can be chosen to run on its own (still needs its own Start)
          const canRunChild = started && v.workflowFile !== '' && !q && v.phase !== 'working' && v.phase !== 'asking' && !v.submitting && ['Completed', 'Failed', 'Blocked', 'Skipped', 'Cancelled', 'Not Started'].includes(openNode.label)

          return (
            <Box flexDirection="column" borderStyle="single" borderColor={STATE_COLOR[openNode.label] ?? 'gray'} paddingX={1} marginTop={1}>
              <Box flexDirection="row" alignItems="center" gap={1}>
                {ic('skill', statusTone(openNode.label), 'Skill')}
                <Text bold color={STATE_COLOR[openNode.label]}>{wizardLabel(open)}</Text>
              </Box>
              <Text>{open.purpose}</Text>
              <Box flexDirection="row" gap={1}><Text dimColor>Status:</Text><Text bold color={STATE_COLOR[openNode.label]}>{skillStatusWord(openNode.label)}</Text></Box>
              {detailLine('Prerequisites:', open.requires)}
              {openNode.reason !== '' && <Text color={STATE_COLOR[openNode.label]}>{`Reason: ${openNode.reason}`}</Text>}
              {completed
                ? <Text bold color="green">Completed</Text>
                : <Box flexDirection="column">{stepsBlock(open.id)}{milestoneBlock(open.id)}</Box>}
              {questionHere && questionArea}
              {present(d.outputs).length > 0 && <Box flexDirection="column"><Text bold>Outputs</Text>{present(d.outputs).map(l => linkRow(l))}</Box>}
              {approverOf(open.id).ok && <Text color="green">Approved</Text>}
              {inputsField(open.id)}
              <Box flexDirection="row" gap={1}>
                {(canStartAlone || canRunChild) && <Button key={`only-${open.id}`} label={canRunChild ? 'Run this skill' : 'Run only this skill'} onPress={() => runOnly(open.id)} />}
                {!started && <Button key="details-close" label="Close" onPress={closeDetails} />}
              </Box>
              {canStartAlone && <Text dimColor>Nothing runs from this card until you Start.</Text>}
              {canRunChild && <Text dimColor>Opens this skill's own individual run, linked to this workflow. This workflow's record is not changed.</Text>}
            </Box>
          )
        })() : phases.length > 0 && !started && <Text dimColor>Select a phase to view its details.</Text>}
      </Box>
    )
    const flowResult = flowEnded ? (() => {
      const title = { completed: 'Workflow completed', partial: 'Workflow partially completed', blocked: 'Workflow blocked', failed: 'Workflow failed', stopped: 'Workflow stopped', cancelled: 'Workflow cancelled' }[outcome.kind ?? 'failed']
      const count = (ids: string[]) => `${ids.length}${ids.length > 0 ? ` (${nameOf(ids)})` : ''}`
      const lines = [`Completed: ${outcome.completed.length} of ${phases.length} phases${outcome.completed.length > 0 ? ` (${nameOf(outcome.completed)})` : ''}`, `Failed: ${count(outcome.failed)}`, `Skipped: ${count(outcome.skipped)}`]
      if (outcome.partial.length > 0) lines.splice(1, 0, `Partially completed: ${count(outcome.partial)}`)
      if (outcome.blocked.length > 0) lines.push(`Blocked: ${count(outcome.blocked)}`)
      if (outcome.stopped.length > 0) lines.push(`Stopped: ${count(outcome.stopped)}`)
      if (outcome.unfinished.length > 0) lines.push(`Not finished: ${count(outcome.unfinished)}`)

      const all = resultSummary(backend)
      if (cancelText === 'confirmed') lines.unshift(CANCELLED_TEXT)
      // Same for every outcome: the skills and remaining phases are hidden once the flow has stopped; this line says whether the output is ready, then the files follow.
      lines.push(outputLine(present(extrasFor()).length > 0 || present(all.outputs).length > 0, outcome.kind))

      return resultCard(title, outcome.kind === 'completed' ? 'ok' : outcome.kind === 'partial' ? 'warn' : 'bad', lines, all.outputs, extrasFor(), approverOf(), allSkillsSummary(backend, phases.map(p => p.id)))
    })() : null

    // Individual skill: only the selected skill and its own execution path (never the E2E workflow). Every status and step is read from the recorded run.
    const runSkill = listed.find(s => s.id === v.selected[0])
    const run = runSkill ? skillRun(runSkill.id, backend) : null
    const skillSt = runSkill ? liveNode(runSkill.id) : null
    const summary = runSkill ? resultSummary(backend, runSkill.id) : null
    const skillResult = runSkill && run && skillSt && summary && run.done ? (() => {
      // Short result card: the skill's own counts only (for example "Statements extracted", "Open questions"), then the files.
      const lines: string[] = []
      for (const [k, val] of summary.facts) lines.push(`${k}: ${val}`)
      if (skillSt.label === 'Failed') lines.push('The selected action could not be completed.')
      if (skillSt.label === 'Blocked') lines.push('Some required information is missing.')
      if (cancelText === 'confirmed') lines.unshift(CANCELLED_TEXT)
      lines.push(outputLine(present(summary.outputs).length > 0 || present(extrasFor()).length > 0, skillSt.label === 'Cancelled' || cancelText === 'confirmed' ? 'cancelled' : skillSt.label.toLowerCase()))

      return resultCard(`${wizardLabel(runSkill)} \u2014 ${skillSt.label}`, skillSt.label === 'Completed' ? 'ok' : skillSt.label === 'Skipped' || skillSt.label === 'Cancelled' || skillSt.label === 'Partially Completed' ? 'warn' : 'bad', lines, summary.outputs, extrasFor(), approverOf(runSkill.id))
    })() : null
    const skillView = () => runSkill && run && skillSt && run.done && skillResult ? (
      <Box flexDirection="column" marginTop={1}>
        {skillResult}
        {v.parentRun !== undefined && v.parentRun !== '' && <Box flexDirection="row" marginTop={1}><Button key="back-to-parent" label="Back to E2E workflow" onPress={backToParent} /></Box>}
      </Box>
    ) : runSkill && run && skillSt ? (
      <Box flexDirection="column" marginTop={1}>
        <Box flexDirection="column" borderStyle="single" borderColor={STATE_COLOR[skillSt.label] ?? 'gray'} paddingX={1}>
          <Box flexDirection="row" alignItems="center" gap={1}>
            {ic('skill', statusTone(skillSt.label), 'Skill')}
            <Text bold color={STATE_COLOR[skillSt.label]}>{wizardLabel(runSkill)}</Text>
            <Text bold color={STATE_COLOR[skillSt.label]} dimColor={skillSt.label === 'Not Started'}>{skillSt.label}</Text>
          </Box>
          <Text>{runSkill.purpose}</Text>
          {q && questionArea}
          {milestoneBlock(runSkill.id)}
          {backend && warningSummary(backend.view.warnings).map((w, i) => <Text key={`sw-${i}`} color="red" bold={w.blocker}>{w.text}</Text>)}
          {backendNote !== '' && <Text color="yellow">{backendNote}</Text>}
          {inputsField(runSkill.id)}
        </Box>
        {!(run && run.done) && stepsBlock(runSkill.id)}   {/* same Steps list as a skill card in the E2E flow */}
        {cancelText === 'requested' && <Text color="yellow">{CANCEL_REQUESTED_TEXT}</Text>}
        {stalledText !== '' && <Text color="yellow">{stalledText}</Text>}
        {skillResult}
        {(() => { const fn = formatsNotice(backend); return fn ? <Text color={fn.color}>{fn.text}</Text> : null })()}
        {v.parentRun !== undefined && v.parentRun !== '' && run?.done === true && <Box flexDirection="row" marginTop={1}><Button key="back-to-parent" label="Back to E2E workflow" onPress={backToParent} /></Box>}
      </Box>
    ) : null

    // The Inputs step: the only thing shown after Start until the inputs are confirmed. Nothing runs here.
    const fileRow = (f: PaneFile, i: number) => (
      <Box key={`file-${f.path}`} flexDirection="row" alignItems="center" gap={1}>
        {checkButton(`pick-${i}`, v.picks.includes(f.path), () => togglePick(f))}
        <Button key={`openf-${i}`} label={f.name} onPress={() => openReport(f.path)} />
        {KIND_LABEL[f.kind] !== undefined && <Text dimColor>{KIND_LABEL[f.kind]}</Text>}
      </Box>
    )
    const indexed = v.found.map((f, i) => ({ f, i }))
    const usingNow = indexed.filter(x => v.picks.includes(x.f.path))
    const notUsed = indexed.filter(x => !v.picks.includes(x.f.path))
    const reviewSection = (
      <Box flexDirection="column">
        {v.findNote !== '' && <Text>{v.findNote}</Text>}
        {usingNow.length > 0 && <Text bold>Inputs to use</Text>}
        {usingNow.map(x => fileRow(x.f, x.i))}
        {notUsed.length > 0 && <Text bold>{usingNow.length > 0 ? 'Other files found' : 'Files found'}</Text>}
        {notUsed.map(x => fileRow(x.f, x.i))}
        {v.found.some(f => f.group !== '') && <Text dimColor>Several versions of some files exist: choose exactly one of each.</Text>}
      </Box>
    )
    const toggleFormat = (f: string) => update($, view, (s): PaneView => ({ ...s, formats: (s.formats ?? []).includes(f) ? (s.formats ?? []).filter(x => x !== f) : [...(s.formats ?? []), f], error: '' }))
    // Output formats question, beneath the inputs: by default the plugin writes JSON and the run report; anything else is chosen here and handed to the run.
    const formatsSection = (
      <Box flexDirection="column" marginTop={1}>
        <Text bold>Output formats</Text>
        <Text>Every skill answers in JSON and the plugin writes one run report (Excel) and playwright test suites in zip format.</Text>
        <Text>do you want output in any other format?</Text>
        {EXTRA_FORMATS.map((f, i) => (
          <Box key={`fmt-${i}`} flexDirection="row" alignItems="center" gap={1}>
            {checkButton(`chk-fmt-${i}`, (v.formats ?? []).includes(f), () => toggleFormat(f))}
            <Button key={`fmt-${i}`} variant={(v.formats ?? []).includes(f) ? 'primary' : undefined} label={f} onPress={() => toggleFormat(f)} />
          </Box>
        ))}
      </Box>
    )
    const inputsSection = (
      <Box flexDirection="column" marginTop={1}>
        <Text bold>Inputs</Text>
        <Box flexDirection="column">
          {([['folder', 'Current project folder'], ['files', 'Specific files or links'], ['other', 'Other: custom file paths or URLs']] as const).map(([id, label]) => (
            <Box key={`input-${id}`} flexDirection="row" alignItems="center" gap={1}>
              {checkButton(`chk-inputsrc-${id}`, v.inputKind === id, () => pickInput(id))}
              <Button key={`inputsrc-${id}`} variant={v.inputKind === id ? 'primary' : undefined} label={label} onPress={() => pickInput(id)} />
            </Box>
          ))}
        </Box>
        {v.inputKind === 'folder' && v.review && reviewSection}
        {(v.inputKind === 'files' || v.inputKind === 'other') && (
          <Input
            key="inputs-text"
            label="Paths or links: "
            placeholder="Type file paths or links, separated by spaces"
            value={v.inputText}
            onInput={(text: string) => update($, view, (s): PaneView => ({ ...s, inputText: text, error: '' }))}
            onSubmit={() => start()}
          />
        )}
        {formatsSection}
        <Box flexDirection="row" gap={1}>
          <Button key="inputs-continue" variant="primary" label="Continue" onPress={start} />
          <Button key="inputs-back" label="Back" onPress={backToSelection} />
        </Box>
      </Box>
    )

    // Entry options: two equal cards in one row (stacked on a narrow pane). Choosing one never starts anything.
    // A Button can hold only text and a Box has no click handler, so a card is built from full-width rows: the checkbox, the title row, the description row and a
    // spacer row are all Buttons padded to the card's inner width and all raise the same choice. Only the one-character border line is not clickable.
    const modeInner = stacked ? Math.max(12, columns - 4) : Math.max(12, Math.floor((columns - 1) / 2) - 4)
    const modeOptions = [
      ['e2e', 'Run E-2-E workflow', 'Run the complete QA workflow.'],
      ['specific', 'Run individual skill', 'Choose any skill you want to run independently.'],
    ] as const
    // Each description wraps in full (never cut); side by side, both cards get the same number of rows so they stay the same height.
    const modeDescRows = (text: string) => hardWrap(text, modeInner - 1, Number.MAX_SAFE_INTEGER)
    const modeDescHeight = stacked ? 0 : Math.max(...modeOptions.map(([, , t]) => modeDescRows(t).length))
    const entry = (
      <Box flexDirection={stacked ? 'column' : 'row'} gap={1} marginTop={1}>
        {modeOptions.map(([id, title, text]) => {
          const descRows: string[] = [...modeDescRows(text)]
          while (descRows.length < modeDescHeight) descRows.push('')
          const isOn = v.mode === id
          const choose = () => chooseMode(id)
          return (
            <Box key={`option-${id}`} width={stacked ? undefined : '50%'} flexGrow={stacked ? 0 : 1} flexDirection="column" borderStyle="single" borderColor={isOn ? 'blue' : 'gray'}>
              <Box flexDirection="row">
                {checkButton(`chk-mode-${id}`, isOn, choose)}
                <Button key={`mode-${id}`} plain label={title} onPress={choose}><Text bold={isOn} color={isOn ? 'blue' : undefined}>{padLine(` ${title}`, modeInner - 3)}</Text></Button>
              </Box>
              {descRows.map((line, n) => (
                <Button key={`desc-${id}-${n}`} plain label={n === 0 ? text : `${title} description`} onPress={choose}><Text dimColor>{padLine(line === '' ? '' : ` ${line}`, modeInner)}</Text></Button>
              ))}
              <Button key={`pad-${id}`} plain label={`${title} card`} onPress={choose}><Text>{padLine('', modeInner)}</Text></Button>
            </Box>
          )
        })}
      </Box>
    )

    // The pending question, drawn ONCE, as the first thing in the pane (above the phase cards and results) so it is seen without scrolling to find it.
    // It carries the whole question, the phase it belongs to, its state (pending, then sent) and every response action; it is the only place a question is drawn.
    const hostOfQuestion = questionHost(backend, SKILLS.filter(k => WIZARD_ORDER.includes(k.id)).map(k => k.id))
    // The Chrome checkpoint belongs to input retrieval, not to a skill: it is drawn on its own, above the phase cards.
    const askPhase = hostOfQuestion !== '' && !q?.checkpoint ? SKILLS.find(k => k.id === hostOfQuestion) : undefined
    // While a Next-step gate is open, the question names the skill it would start; the flow has not entered that skill yet.
    const gateFor = gatedSkill(backend) !== '' ? SKILLS.find(k => k.id === gatedSkill(backend)) : undefined
    const qState = q ? (v.submitting || v.sent ? 'Answer sent: waiting for the workflow to confirm' : q.approval ? 'Pending: waiting for your approval' : 'Pending: waiting for your answer') : ''
    // No "Last answer" line: once a question is answered the pane shows only the next step (17 Dec 2026, user request).
    // After the checkpoint is decided, its outcome stays on screen until the first skill starts.
    const cpState = backend?.view.chromeCheckpoint?.state ?? ''
    const checkpointJustDecided = !q && ['USER_CONFIRMED', 'SKIPPED', 'CANCELLED'].includes(cpState)
      && !Object.values(backend?.view.progress ?? {}).some(s => !['NOT_STARTED', 'READY', 'WAITING_FOR_USER'].includes(s))
    // How long the question has been waiting. It never ends on its own: past the warning the person can Resume (the question is asked again, same id), or Cancel.
    const pend = q && !v.submitting && !v.sent && q.askedAt !== undefined
      ? (() => { const p = pendingStatus(q.askedAt, Date.now()); return q.timedOut && p.level !== 'timeout' ? { ...p, level: 'timeout' as const, text: `No answer for ${formatDuration(p.seconds)}. The question is still open: press Resume to ask it again, or Cancel.` } : p })()
      : null
    // A question nobody answered for PENDING_PAUSE_S pauses the run: the backend records it once (idempotent) and the pane offers Resume & <answer>. Nothing is answered for the person.
    if (q && pend && pend.level === 'paused' && v.workflowFile !== '') {
      const file = v.workflowFile
      afterDraw(async () => {
        if (((await $.store.get(PAUSE_KEY)) ?? '') === q.id) return
        await $.store.set(PAUSE_KEY, q.id)
        const r = await runBackend($, ['workflow', 'pause', '--file', file])
        await trace($, `RUN_PAUSED ${q.id} ${r === undefined ? 'no-answer' : `exit=${r.exitCode}`}`)
      })
    }
    // Resume & Approve / Resume & Keep as draft / Resume & Keep open ...: restart the question's wait in the backend, then give the answer the person chose (the same path as pressing that
    // button). A plain Resume only asks the question again.
    const resumeAndAnswer = async (choice: { label: string; answer: string | null; approves: boolean }) => {
      if (!q || v.submitting) return
      if (choice.answer === null) return resumeQuestion()
      const snap = await backendSnapshot($, v.workflowFile)
      const decision = resumeDecision(q, snap)
      if (decision.action !== 'send') return resumeQuestion()                     // the backend says the question is closed or replaced: say so, change nothing
      const r = await runBackend($, ['workflow', 'resume-prompt', '--file', v.workflowFile, ...(snap?.prompt?.id ? ['--prompt', snap.prompt.id] : [])])
      await trace($, `RESUME_PROMPT ${r === undefined ? 'no-answer' : `exit=${r.exitCode}`}`)
      try { await $.store.set(PAUSE_KEY, '') } catch { /* only lets a later pause be recorded again */ }
      if (choice.approves) return approve()
      return decide('answer', choice.answer)
    }
    const resumeQuestion = async () => {
      if (!q) return
      // The backend decides whether this question is still open. A question it has closed is never re-created from the pane's stored copy.
      const decision = resumeDecision(q, await backendSnapshot($, v.workflowFile))
      if (decision.action !== 'send') {
        await trace($, `RESUME_REFUSED ${decision.action}`)
        await update($, view, (s): PaneView => ({ ...s, question: decision.action === 'unreadable' ? s.question : null, submitting: false, sent: false, phase: decision.action === 'unreadable' ? s.phase : 'working',
                                                   status: decision.text, error: '', tick: s.tick + 1 }))

        return
      }
      const last = Number(((await $.store.get(RESUME_KEY)) ?? 0) as number)
      const at = Number(await $.clock.now())
      if (at - last < 8000) return warn('Resume was just requested. Please wait a moment.')   // idempotent: a double press asks once
      try { await $.store.set(RESUME_KEY, at) } catch { /* only narrows double presses */ }
      try {
        await $.prompt.submit({ text: `Resume the QA workflow: the question "${truncate(q.text.replace(/\s+/g, ' ').trim(), 120)}" is still open in the pane. Ask it again with AskUserQuestion exactly as before (same wording and options). Do not answer it, skip it or restart the run.` })
        await update($, view, (s): PaneView => ({ ...s, status: 'Resume requested: waiting for the question to be asked again', error: '' }))
      } catch { await warn(SHORT_ERROR) }
    }
    const questionArea = q ? (
      <Box key="question-area" flexDirection="column" borderStyle="bold" borderColor={v.submitting || v.sent ? 'gray' : 'yellow'} paddingX={1} marginBottom={1}>
        <Box flexDirection="row" gap={1}>
          {!q.approval && <Text bold color={v.submitting || v.sent ? undefined : 'yellow'}>{q.total > 1 ? `Question ${q.index + 1} of ${q.total}` : 'Question'}</Text>}
          <Text bold color={v.submitting || v.sent ? undefined : 'yellow'}>{pend && pend.level === 'paused' ? 'Run paused: waiting for your answer' : qState}</Text>
        </Box>
        {/* No "Next step: <skill>" line: the question sits in that skill's own card and its text already names the step. The phase line is only for ordinary questions. */}
        {q.checkpoint && <Text dimColor>Step: Inputs retrieval</Text>}
        {!gateFor && askPhase && !q.approval && !q.checkpoint && <Text dimColor>{`Phase: ${wizardLabel(askPhase)}`}</Text>}
        {!q.approval && <Text bold>{q.checkpoint ? 'Chrome connection' : q.header}</Text>}
        <Text>{q.approval ? reviewLine(backend?.view.approvalRequest ?? q.text, shownArtifact) : q.text.replace(/\s+/g, ' ').trim()}</Text>
            {q.registered === false && <Text color="yellow">This question is not registered with the workflow, so an answer cannot be recorded against it. Ask Claude to register it.</Text>}
            {/* The checkpoint has its own Resume / Skip / Cancel: no wait timer, no second Resume, no paused block. */}
            {pend && !q.checkpoint && <Text color={pend.level === 'ok' ? undefined : pend.level === 'warn' ? 'yellow' : 'red'} dimColor={pend.level === 'ok'}>{pend.text}</Text>}
            {pend && !q.checkpoint && pend.level !== 'ok' && pend.level !== 'paused' && <Button key="resume" variant="primary" label="Resume" onPress={resumeQuestion} />}
            {q.checkpoint && <Text>{v.submitting || v.sent ? 'Status: choice sent, waiting for the workflow to confirm' : checkpointStatus(backend?.view.chromeCheckpoint)}</Text>}
            {q.checkpoint && v.checkpointDetails === true && checkpointDetails(q.details).map((line, n) => <Text key={`cp-detail-${n}`} dimColor>{line}</Text>)}
            {q.checkpoint && <Box flexDirection="row"><Button key="cp-details" label={v.checkpointDetails === true ? 'Hide details' : 'Show details'} onPress={() => update($, view, (s): PaneView => ({ ...s, checkpointDetails: s.checkpointDetails !== true }))} /></Box>}
            {pend && !q.checkpoint && pend.level === 'paused' && !v.submitting && (
              <Box flexDirection="column" borderStyle="single" borderColor="red" paddingX={1}>
                <Text bold color="red">Paused</Text>
                <Box flexDirection="row" gap={1}>
                  {resumeChoices(q).map((c, i) => <Button key={`resume-${c.label}`} variant={i === 0 ? 'primary' : undefined} label={c.label} onPress={() => resumeAndAnswer(c)} />)}
                </Box>
              </Box>
            )}
            {/* The checkpoint's Skip is its own answer (continue without the browser), not the skill's Skip control: both of its options are drawn as answer buttons. */}
            {!v.submitting && !q.approval && q.kind === 'choice' && q.options.filter(o => q.checkpoint === true || !CONTROL_WORD.test(o.label)).map(o => (
              <Button
                key={`opt-${o.label}`}
                label={`${o.label}${/\(Recommended\)/i.test(o.label) ? '  (recommended)' : ''}`}
                variant={q.multiSelect && picked.includes(o.label) ? 'primary' : undefined}
                onPress={() => (q.multiSelect ? toggle(o.label) : decide('answer', o.label))}
              />
            ))}
            {!v.submitting && q.kind === 'choice' && q.multiSelect && (
              <Button key="continue" variant="primary" label="Continue" onPress={() => decide('answer', picked.length > 0 ? picked.join(', ') : '[]')} />
            )}
            {q.approval && (
              <Box flexDirection="column">
                <Text>Status: {v.submitting || v.sent ? 'Submitted' : 'Waiting for approval'}</Text>
                {!v.submitting && (
                  <Box flexDirection="column">
                    {v.error !== '' && <Text color="red">{v.error}</Text>}
                    <Box flexDirection="row" gap={1}>
                      <Button key="approve" variant="primary" label="Approve" onPress={() => approve()} />
                      <Button key="approval-draft" label="Keep as draft" onPress={() => decide('answer', 'Keep as draft')} />
                      <Button key="approval-cancel" label="Cancel" onPress={() => press('cancel')} />
                    </Box>
                  </Box>
                )}
                {v.submitting && <Text dimColor>Submitting the approval.</Text>}
              </Box>
            )}
            {v.error !== '' && !q.approval && <Text color="red">{v.error}</Text>}
            {q.auth && !v.submitting && <Text color="yellow">Sign in in the open Claude in Chrome tab, then select Resume. Do not type passwords, codes or tokens here.</Text>}
            {!v.submitting && !q.approval && !q.auth && !q.checkpoint && (
              <Input
                key="custom"
                label={q.kind === 'choice' ? 'Custom answer: ' : 'Answer: '}
                placeholder={q.kind === 'choice' ? 'Type your own answer and press Enter' : ''}
                value={picked.length === 1 && !q.options.some(o => o.label === picked[0]) ? picked[0] : ''}
                onInput={setText}
                onSubmit={submitText}
              />
            )}
            {!q.approval && <Box flexDirection="row" gap={1}>
              {/* Only controls that apply: Skip only for an optional phase, Finish only when nothing is left to run. Go Ahead, Skip, Finish and Cancel are the backend's own. */}
              {controlsShown.filter(id => !q.checkpoint || id === 'cancel').map(id => (
                <Button key={`ctl-${id}`} label={CONTROL_LABEL[id]} variant={id === 'go_ahead' || id === 'finish' ? 'primary' : undefined} onPress={() => press(id)} />
              ))}
            </Box>}
      </Box>
    ) : checkpointJustDecided ? (
      <Text key="checkpoint-status" color="green">{checkpointStatus(backend?.view.chromeCheckpoint)}</Text>
    ) : null

    return (
      <Box flexDirection="column">
        {!(q && started && (v.mode === 'specific' ? runSkill !== undefined : askPhase !== undefined && askPhase.id === focusId)) && questionArea}
        <Box flexDirection="column">
          <Text bold>QA Workflow Wizard</Text>
          <Box flexDirection="row" alignSelf="flex-start" gap={1} alignItems="center" borderStyle="single" borderColor="gray" paddingX={1}>
            {ic('refresh', 'neutral', 'Refresh')}
            <Button key="refresh" label={v.refreshing ? 'Refreshing...' : 'Refresh Plugin'} onPress={refresh} />
          </Box>
          {noticeShown && <Text color={v.refreshing ? 'blue' : v.noticeKind === 'ok' ? 'green' : v.noticeKind === 'warn' ? 'yellow' : v.noticeKind === 'fail' ? 'red' : undefined} dimColor={!v.refreshing && v.noticeKind === ''}>{v.notice}</Text>}
        </Box>

        {/* Live Claude in Chrome status: "Connecting..." only while the connection is being established; once Chrome answers the line disappears (no lasting
            "Connected" line). A failed connection stays as one warning, since the person has to act on it. Hidden once the result card replaces the run view. */}
        {started && chromeLine(v.chrome) !== null && !flowEnded && !(v.mode === 'specific' && run?.done) && (
          <Box key="chrome-status" flexDirection="column" marginTop={1}>
            {chromeLine(v.chrome) === 'connecting' && <Text color="blue">{CHROME_CONNECTING}</Text>}
            {chromeLine(v.chrome) === 'failed' && <Text color="yellow">Claude in Chrome is not connected</Text>}
            {chromeLine(v.chrome) === 'failed' && (v.chrome?.note ?? '') !== '' && <Text dimColor>{v.chrome?.note}</Text>}
          </Box>
        )}

        {!started && !v.inputsOpen && v.staleRun && (
          <Box key="stale-run" flexDirection="column" borderStyle="single" borderColor="yellow" paddingX={1} marginTop={1}>
            <Text bold color="yellow">{v.staleRun.reason === 'paused' ? 'Previous run paused' : 'Previous run still open'}</Text>
            <Text>{staleRunNotice(v.staleRun.idleSeconds, v.staleRun.currentSkill, v.staleRun.reason ?? null)}</Text>
            <Box flexDirection="row" gap={1}>
              <Button key="stale-resume" variant="primary" label="Resume Previous Run" onPress={resumePrevious} />
              <Button key="stale-fresh" label="Close Previous Run" onPress={startFresh} />
            </Box>
            {v.error !== '' && <Text color="red">{v.error}</Text>}
          </Box>
        )}

        {started && backend && (retryable.length > 0 || capability !== null || checkLines.length > 0 || traceLine !== null) && (
          <Box key="run-facts" flexDirection="column" marginTop={1}>
            {checkLines.map((l, i) => <Text key={`vl-${i}`} color={i === 0 ? (backend.view.inputValidation?.ok ? 'green' : 'yellow') : undefined} dimColor={i > 0}>{truncate(l, 110)}</Text>)}
            {traceLine && <Text color={traceLine.state === 'ok' ? 'green' : traceLine.state === 'not-performed' ? undefined : traceLine.state === 'partial' ? 'yellow' : 'red'} dimColor={traceLine.state === 'not-performed'}>{truncate(traceLine.text, 110)}</Text>}
            {capability && capability.chosen && <Text dimColor>{`Mode: ${capability.chosen}`}</Text>}   {/* nothing while not chosen: the mode is asked as a question only when there is a real choice */}
            {retryable.map(s => <Box key={`retry-${s}`} flexDirection="row" gap={1}><Text color="red">{`${s} failed temporarily.`}</Text><Button key={`retry-btn-${s}`} variant="primary" label="Retry" onPress={() => retrySkill(s)} /></Box>)}
          </Box>
        )}

        {!started && v.inputsOpen && inputsSection}

        {!started && !v.inputsOpen && entry}

        {!started && !v.inputsOpen && v.mode === 'e2e' && (
          <Box flexDirection="row" marginTop={1}><Button key="start" variant="primary" label="Start Workflow" onPress={openInputs} /></Box>
        )}

        {!started && !v.inputsOpen && v.mode === 'e2e' && flow()}

        {!started && !v.inputsOpen && v.mode === 'specific' && (
          <Box flexDirection="column" marginTop={1}>
            <Text dimColor>Click anywhere on a skill to select it. Click again to unselect.</Text>
            {listed.map(s => {
              const isOn = v.selected[0] === s.id
              const toggle = () => toggleSkill(s.id)
              const inner = Math.max(12, columns - 4)
              // No line cap: the full description (and prerequisites) always wraps onto as many rows as the pane width needs, never cut with "...".
              const desc = hardWrap(s.purpose, inner - 1, Number.MAX_SAFE_INTEGER)
              const prereq = isOn ? hardWrap(`Prerequisites: ${s.requires}`, inner - 1, Number.MAX_SAFE_INTEGER) : []
              return (
                <Box key={`skill-${s.id}`} flexDirection="column" borderStyle="single" borderColor={isOn ? 'blue' : 'gray'}>
                  <Box flexDirection="row">
                    {checkButton(`sel-${s.id}`, isOn, toggle)}
                    <Button key={`name-${s.id}`} plain label={wizardLabel(s)} onPress={toggle}><Text bold={isOn} color={isOn ? 'blue' : undefined}>{padLine(` ${wizardLabel(s)}`, isOn ? Math.max(8, inner - 20) : inner - 3)}</Text></Button>
                    {isOn && <Button key="start" variant="primary" label="Start Skill" onPress={openInputs} />}
                  </Box>
                  {desc.map((line, n) => (
                    <Button key={`desc-${s.id}-${n}`} plain label={`${wizardLabel(s)} description`} onPress={toggle}><Text dimColor={!isOn}>{padLine(` ${line}`, inner)}</Text></Button>
                  ))}
                  {prereq.map((line, n) => (
                    <Button key={`req-${s.id}-${n}`} plain label={`${wizardLabel(s)} prerequisites`} onPress={toggle}><Text color="red">{padLine(` ${line}`, inner)}</Text></Button>
                  ))}
                </Box>
              )
            })}
          </Box>
        )}

        {started && v.mode !== 'specific' && !flowEnded && flow()}
        {started && v.mode !== 'specific' && flowResult}
        {started && v.mode === 'specific' && skillView()}
        {started && v.mode !== 'specific' && !flowEnded && (() => { const fn = formatsNotice(backend); return fn ? <Text color={fn.color}>{fn.text}</Text> : null })()}

        {started && !q && v.phase === 'working' && (
          <Box flexDirection="row" gap={1} marginTop={1}>
            {/* Only controls that apply: decisions exist while a question is open (Skip only for an optional phase, Finish only when nothing is left to run); otherwise Cancel alone. */}
            {controlsShown.map(id => (
              <Button key={`ctl-${id}`} label={CONTROL_LABEL[id]} variant={id === 'go_ahead' || id === 'finish' ? 'primary' : undefined} onPress={() => press(id)} />
            ))}
          </Box>
        )}
        {started && (v.phase === 'ended' || v.phase === 'failed') && !flowEnded && !(v.mode === 'specific' && run?.done) && (
          <Box flexDirection="column">
            <Text dimColor>{v.phase === 'failed' ? 'The workflow could not continue.' : backend && ['IN_PROGRESS', 'WAITING_FOR_USER', 'NOT_STARTED'].includes(backend.view.status) ? backend.view.status === 'WAITING_FOR_USER' ? 'This run is paused and waiting for your answer. If no question is shown, press Refresh, or tell the assistant to continue.' : 'The run is still open. Press Refresh to update.' : 'The workflow has ended.'}</Text>
            <Box flexDirection="row"><Button key="new-run" variant="primary" label="New Run" onPress={newRun} /></Box>
          </Box>
        )}

        {v.error !== '' && !q && <Text color="red">{v.error}</Text>}
      </Box>
    )
  }).catch(async ($, e, next) => {
    await trace($, `RENDER_ERROR kind=${next.error.kind} message=${next.error.message ?? ''}`)
    return next(e)
  })
}
