// Pure wizard logic (no SDK imports) so it can be unit-tested with plain Node.
//
// The pane DISPLAYS the backend. The backend (qa_core.py workflow ...) persists every state change and writes the view the
// wizard shows (controls, enabled/disabled, short prompt) into the workflow file. This module only parses that file, shortens
// text, maps a pressed control to the answer the coordinator skill expects, and decides whether the backend has confirmed it.

export type ControlStyle = 'primary' | 'primary-complete' | 'secondary' | 'secondary-visible' | 'warning'
export type ControlId = 'go_ahead' | 'skip' | 'finish' | 'cancel' | 'refresh'

export type BackendControl = { id: ControlId; label: string; style: ControlStyle; enabled: boolean; tooltip: string; disabledReason: string }
export type BackendInput = { name: string; artifactType?: string; status?: string; urlStatus?: string; format?: string; id?: string; retrieval?: string; cacheStatus?: string; freshness?: string; authoritative?: boolean; duplicateOf?: string; removed?: boolean; extractedAt?: string; removedAt?: string }
export type BackendView = {
  cancelRequested?: boolean
  heartbeatAt?: string | null // last sign of life of the running skill (written by the backend)
  staleAfterSeconds?: number | null
  health?: Record<string, string> // ACTIVE | STALE | WAITING per running or waiting skill, as of the last write
  workflow: string
  status: string
  rev: number
  currentSkill: string | null
  skillState: string | null
  inputs: BackendInput[]
  prompt: { id: string; text: string; options: string[]; questionId?: string; askedAt?: string; kind?: string; stage?: string; details?: string[] } | null
  chromeCheckpoint?: { state: string; reasons?: string[]; decidedAt?: string; verified?: boolean } | null // NOT_NEEDED | WAITING | USER_CONFIRMED | SKIPPED | CANCELLED
  warnings: string[]
  approvalRequest: string | null
  progress: Record<string, string>
  milestones?: Record<string, { key: string; label: string }[]> // declared operational milestones per skill (skills_contract.json), sent by the backend
  controls: BackendControl[]
  retryable?: string[] // skills that failed for a TEMPORARY reason: the backend's `workflow retry` applies to exactly these
  traceability?: { status: string | null; summary?: string | null; revision?: number | null; error?: string | null; file?: string | null; detail?: string[] | null; artifacts?: number | null; runId?: string | null } | null // the backend's reconciliation result: the pane only presents it
  capabilities?: Record<string, { options: { key: string; label: string; description?: string }[]; chosen: string | null }> // per skill, from the skill contract
  inputValidation?: { ok: boolean; inputs: { id?: string; name?: string; kind?: string; source: string; retrieval: string; state: string; problems: string[]; limitations: string[] }[]; ready: string[]; eligible?: Record<string, string> } | null
}
export type BackendHistory = {
  seq: number; event: string; skill?: string; reason?: string; error?: string; status?: string; answer?: string; text?: string; at?: string; validation?: string; approval?: boolean
  // inputs_validated (the step after the inputs are selected)
  ok?: boolean; needsLogin?: string[]; needsBrowser?: string[]; ready?: string[]; results?: { id?: string; name?: string; ok?: boolean; problems?: string[]; needsLogin?: boolean; needsBrowser?: boolean }[]
}
// `representations`: the readable copies (CSV / Markdown / Word) the backend wrote for this output when its skill completed (only formats the user chose); linked to it, never approved on their own.
export type BackendRepresentation = { format: string; path: string; sha256?: string; at?: string; artifactType?: string; derivedFrom?: { path?: string; sha256?: string } }
export type BackendArtifact = { skill: string; path: string; at?: string; label?: string; representations?: BackendRepresentation[] }
// The workflow file as the backend writes it. `skills` and `artifacts` are the backend's own records (an artifact is recorded only once it exists on disk).
export type BackendState = {
  view: BackendView; rev: number; status: string; history: BackendHistory[]
  inputs?: BackendInput[] // every input ever registered in the run, removed ones included (flagged `removed`, with `removedAt`); view.inputs holds only the live ones
  skills?: Record<string, { state: string; error?: string; facts?: Record<string, string>; validation?: string; reason?: string; produced?: { path: string; at?: string }[]; representationErrors?: { at?: string; error: string; source?: string }[] }>
  artifacts?: BackendArtifact[]
  mode?: string
  project?: { name?: string; classification?: string; confidence?: string; detected?: { classification?: string; confidence?: string } }
  outputDir?: string
  report?: { path?: string }
  summary?: { path?: string }
  order?: string[]
  parent?: { file?: string; runId?: string }
  children?: { file: string; runId: string; skill: string; at?: string }[]
  dailyReport?: { path?: string } // the one consolidated Markdown report of the day (the backend rebuilds this run's section of it from the run record)
}

export const CONTROL_ORDER: ControlId[] = ['go_ahead', 'skip', 'finish', 'cancel', 'refresh']
export const PROMPT_LIMIT = 240

// The event the backend writes when it has applied a control. A press is confirmed only when the state file shows it.
export const CONFIRMING_EVENT: Record<Exclude<ControlId, 'refresh'>, string[]> = {
  go_ahead: ['go_ahead', 'begin'],
  skip: ['skip'],
  finish: ['finish'],
  cancel: ['cancel', 'cancel_operation', 'cancel_wizard'],
}

export function parseBackend(text: string): { ok: true; state: BackendState } | { ok: false; error: string } {
  let raw: unknown
  try { raw = JSON.parse(text.replace(/^\uFEFF/, '')) } catch (e) { return { ok: false, error: `workflow file is not valid JSON (${String(e)})` } }
  const s = raw as Partial<BackendState>
  if (!s || typeof s !== 'object' || !s.view || typeof s.view !== 'object') return { ok: false, error: 'workflow file has no wizard view yet' }
  if (!s.view.progress || typeof s.view.progress !== 'object') return { ok: false, error: 'workflow view has no progress record' }
  // Required: view + progress. Controls are optional (older files, or a control the backend no longer has); a missing one is simply not offered.
  const view = { ...s.view, controls: Array.isArray(s.view.controls) ? s.view.controls : [], inputs: Array.isArray(s.view.inputs) ? s.view.inputs : [], warnings: Array.isArray(s.view.warnings) ? s.view.warnings : [] }
  return { ok: true, state: { ...(s as BackendState), view, history: Array.isArray(s.history) ? s.history : [] } }
}

export function truncate(text: string, n: number = PROMPT_LIMIT): string {
  const t = text.replace(/\s+/g, ' ').trim()

  return t.length <= n ? t : `${t.slice(0, n - 1).trimEnd()}…`
}

// One short line per selected input: file name/URL, type and extraction/access status. Never content.
export function inputLine(i: BackendInput): string {
  const parts = [i.name]
  if (i.artifactType) parts.push(i.artifactType)
  if (i.urlStatus) parts.push(i.urlStatus.replace(/_/g, ' ').toLowerCase())
  else if (i.status) parts.push(i.status.replace(/_/g, ' ').toLowerCase())

  return parts.join(' · ')
}

// What the run shows for one input. A run recorded before inputs had ids shows just the name, exactly as before.
// With an id: `IN-001 name · read | partly read | not read | sign-in needed | no permission | could not be reached | format not supported · reused | new | updated`
// (how much of the source was really obtained, and whether an earlier extraction was reused).
const RETRIEVAL_WORDS: Record<string, string> = {
  COMPLETE: 'read', PARTIAL: 'partly read', METADATA_ONLY: 'not read', AUTH_REQUIRED: 'sign-in needed', PERMISSION_DENIED: 'no permission',
  INACCESSIBLE: 'could not be reached', UNSUPPORTED: 'format not supported',
}
const CACHE_WORDS: Record<string, string> = { HIT: 'reused', MISS: 'new', STALE: 'updated', UNKNOWN: 'not verified current' }

export function inputLabel(i: BackendInput): string {
  if (!i.id) return i.name
  const parts = [`${i.id} ${i.name}`]
  const state = i.retrieval ?? i.status
  if (state) parts.push(RETRIEVAL_WORDS[state] ?? state.replace(/_/g, ' ').toLowerCase())
  if (i.cacheStatus) parts.push(CACHE_WORDS[i.cacheStatus] ?? i.cacheStatus.toLowerCase())
  if (i.authoritative) parts.push('authoritative')

  return parts.join(' · ')
}

export function orderedControls(view: BackendView): BackendControl[] {
  return CONTROL_ORDER.map(id => view.controls.find(c => c.id === id)).filter((c): c is BackendControl => c !== undefined)
}

// What a pressed control does. A control is a control, never an answer: only when the open question itself offers an option with that name (a "Start X?" question with
// Go Ahead / Skip) is the press that option's answer. For any other question Go Ahead / Skip / Finish / Cancel never become free text for it (that is how "Skip" once
// came back as the answer to a project question): Skip, Finish and Cancel act on the workflow, and Go Ahead has nothing to continue until an option is chosen.
export type ControlRoute =
  | { route: 'answer'; value: string }
  | { route: 'control'; control: 'skip' | 'finish' | 'cancel' }
  | { route: 'none'; why: string }
export function routeControl(id: Exclude<ControlId, 'refresh'>, optionLabels: string[]): ControlRoute {
  const rx: Record<string, RegExp> = { go_ahead: /^go ahead\b/i, skip: /^skip\b/i, finish: /^finish\b/i, cancel: /^cancel\b/i }
  const own = optionLabels.find(l => rx[id]?.test(l))
  if (own) return { route: 'answer', value: own }
  if (id === 'go_ahead') return { route: 'none', why: 'Choose one of the options for this question.' }

  return { route: 'control', control: id }
}

// The controls drawn under an open question. Go Ahead is not part of answering a question: choosing an option IS the answer, so Go Ahead is
// dropped from every question box. The one exception is a question that itself offers "Go Ahead" as its answer (the Next-step gate), where the
// button is that answer. Skip, Finish and Cancel stay as they were.
export function questionControls<T extends Exclude<ControlId, 'refresh'>>(ids: readonly T[], optionLabels: readonly string[]): T[] {
  const offersGoAhead = optionLabels.some(l => /^go ahead\b/i.test(l))
  return ids.filter(id => id !== 'go_ahead' || offersGoAhead)
}

// A question's id is the same every time the same question is asked, so a question that timed out, was refreshed or was asked again re-attaches to the SAME pending
// question (and a decision already made for it is found) instead of becoming a new one. The backend's own question id (run, execution, prompt) is used when it exists.
export function hashText(s: string): string {
  let h = 5381
  for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0

  return (h >>> 0).toString(36)
}
export function questionKey(backendId: string | null | undefined, text: string, index: number): string {
  return backendId ? `${backendId}#${index}` : `q-${hashText(text.replace(/\s+/g, ' ').trim())}-${index}`
}

// What the question hook does at each poll. A decision for THIS question always wins (even one made just as the limit passed); a decision for another question is ignored;
// the wait limit never answers, discards or resolves anything: it only releases the hook with the question left pending.
export type WaitStep = 'decided' | 'aborted' | 'pending' | 'wait'
export function waitStep(o: { decision: { id?: string } | null | undefined; questionId: string; aborted: boolean; startedAt: number; now: number; limitMs: number }): WaitStep {
  if (o.decision && typeof o.decision === 'object' && o.decision.id === o.questionId) return 'decided'
  if (o.aborted) return 'aborted'
  if (o.now - o.startedAt > o.limitMs) return 'pending'

  return 'wait'
}

// The question the pane shows is the backend's own. When the backend has an open prompt, ITS text and options are displayed (the model's AskUserQuestion can only
// repeat them), and `matches` says whether the model asked the same thing. With no open prompt the question is shown but flagged as not registered with the workflow.
export type QuestionView = { text: string; options: string[]; registered: boolean; matches: boolean; kind: string; backendId: string | null }
export function reconcileQuestion(asked: { text: string; options: string[] }, prompt: BackendView['prompt'] | undefined): QuestionView {
  if (!prompt) return { text: asked.text, options: asked.options, registered: false, matches: false, kind: 'choice', backendId: null }
  const norm = (s: string) => s.replace(/\s+/g, ' ').trim().toLowerCase()
  const options = prompt.options.length > 0 ? prompt.options : asked.options
  const sameOptions = prompt.options.length === asked.options.length && prompt.options.every((o, i) => norm(o) === norm(asked.options[i] ?? ''))

  return { text: prompt.text, options, registered: true, matches: norm(prompt.text) === norm(asked.text) && sameOptions, kind: prompt.kind ?? 'choice', backendId: prompt.questionId ?? null }
}

// The Chrome checkpoint of input retrieval, as the pane reports it after a press. Resume is the person's own confirmation: the plugin never claims it verified the connection.
export function checkpointStatus(cp: BackendView['chromeCheckpoint'] | undefined): string {
  switch (cp?.state) {
    case 'WAITING': return 'Chrome connection: waiting for your choice'
    case 'USER_CONFIRMED': return 'Chrome connection: Resumed. You confirmed Chrome is connected; the inputs that need the browser will be read in it.'
    case 'SKIPPED': return 'Chrome connection: Skipped. The run continues with the documents only; a step that really needs the browser will ask again.'
    case 'CANCELLED': return 'Chrome connection: Cancelled. The run was stopped.'
    default: return ''
  }
}
// "Show details" of the checkpoint: what made the browser connection necessary and why the question was raised.
export function checkpointDetails(details: string[] | undefined): string[] {
  const list = (details ?? []).filter(d => d.trim() !== '')
  return [
    list.length > 0 ? 'Raised because these inputs can only be read in your Chrome tab:' : 'Raised because an input can only be read in your Chrome tab.',
    ...list.map(d => `- ${d}`),
    'Resume: you confirm Chrome with Claude in Chrome is connected (the plugin does not verify it). Skip: continue with the documents only. Cancel: stop the run.',
  ]
}

// How long a question has been waiting, and what the pane says about it. A wait never silently ends a question: after the warning the person can Resume.
export const PENDING_WARN_S = 45
export const PENDING_TIMEOUT_S = 120
export const PENDING_PAUSE_S = 180   // an unanswered question pauses the run; the backend derives the same limit (QA_PAUSE_SECONDS)
export type Pending = { seconds: number; level: 'ok' | 'warn' | 'timeout' | 'paused'; text: string }
export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  if (s < 60) return `${s} s`
  if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`

  return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`
}
export function pendingStatus(askedAtMs: number, nowMs: number): Pending {
  const seconds = Math.max(0, Math.floor((nowMs - askedAtMs) / 1000))
  const t = formatDuration(seconds)
  if (seconds >= PENDING_PAUSE_S) return { seconds, level: 'paused', text: `Run paused: no answer for ${t}. The question is still open and nothing was answered for you. Choose how to resume.` }
  if (seconds >= PENDING_TIMEOUT_S) return { seconds, level: 'timeout', text: `No answer for ${t}. The question is still open: press Resume to ask it again, or Cancel.` }
  if (seconds >= PENDING_WARN_S) return { seconds, level: 'warn', text: `Still waiting for your answer (${t}). If you cannot see the question, press Resume.` }

  return { seconds, level: 'ok', text: `Waiting for your answer (${t})` }
}

// The ways back into a paused run. The question stays exactly as it was; each choice resumes it AND gives that answer, so nothing is answered unless the person picks it.
// An approval offers Resume & Approve and Resume & Keep as draft; any other question offers its own first options (for example Resume & Keep open); a plain Resume is always there.
const CONTROL_WORD = /^(go ahead|skip|finish|cancel)\b/i   // the backend's own controls are never offered as a resume answer
export type ResumeChoice = { label: string; answer: string | null; approves: boolean }
export function resumeChoices(q: { approval: boolean; options: { label: string }[] }): ResumeChoice[] {
  const plain: ResumeChoice = { label: 'Resume', answer: null, approves: false }
  if (q.approval) return [{ label: 'Resume & Approve', answer: 'Approve', approves: true }, { label: 'Resume & Keep as draft', answer: 'Keep as draft', approves: false }, plain]
  const own = q.options.map(o => o.label).filter(l => !CONTROL_WORD.test(l) && l.trim() !== '').slice(0, 3)

  return [...own.map((l): ResumeChoice => ({ label: `Resume & ${l.replace(/\s*\(Recommended\)\s*$/i, '')}`, answer: l, approves: false })), plain]
}

// A run found at start-up. Whether it is stale is the BACKEND's call (`workflow status`: untouched for the inactivity limit); the pane only offers the choice.
export type RunStatus = { runId: string; status: string; lifecycle: string; active: boolean; stale: boolean; paused: boolean; staleReason: string | null; idleSeconds: number; currentSkill: string | null; ownedByAnotherSession: boolean }
export function parseRunStatus(stdout: string): RunStatus | null {
  try {
    const o = JSON.parse(stdout) as Partial<RunStatus>
    if (typeof o !== 'object' || o === null || typeof o.runId !== 'string' || typeof o.active !== 'boolean') return null

    return { runId: o.runId, status: String(o.status ?? ''), lifecycle: String(o.lifecycle ?? ''), active: o.active, stale: o.stale === true, paused: o.paused === true, staleReason: typeof o.staleReason === 'string' ? o.staleReason : null, idleSeconds: Number(o.idleSeconds ?? 0), currentSkill: o.currentSkill ?? null, ownedByAnotherSession: o.ownedByAnotherSession === true }
  } catch { return null }
}
export function staleRunNotice(idleSeconds: number, currentSkill: string | null, reason: string | null = null): string {
  const why = reason === 'waiting_for_user' ? ' It was waiting for your answer: Resume brings the same question back.'
    : reason === 'paused' ? ' It is paused on a question nobody answered: Resume brings the same question back, nothing was answered for you.'
    : reason === 'open' ? ' It is still open: Resume continues it, or close it and start a new run.' : ''

  return `A previous run was left open ${formatDuration(idleSeconds)} ago${currentSkill ? ` (at ${currentSkill.replace(/-/g, ' ')})` : ''}.${why} Resume it, or close it and start fresh: its reports and records are kept either way.`
}

export type Sent = { control: Exclude<ControlId, 'refresh'>; baseRev: number; baseSeq: number }

// 'confirmed' only when the persisted state advanced AND recorded the matching event after the press.
export function confirmation(sent: Sent | null, state: BackendState | null): 'none' | 'sent' | 'confirmed' {
  if (!sent) return 'none'
  if (!state || state.rev <= sent.baseRev) return 'sent'
  const wanted = CONFIRMING_EVENT[sent.control]
  const seen = state.history.some(h => h.seq > sent.baseSeq && wanted.includes(h.event))

  return seen ? 'confirmed' : 'sent'
}

// What a button press may do right now, from the backend's own enabled flag (the pane never decides this itself).
export function canPress(view: BackendView | null, id: ControlId): { ok: boolean; why: string } {
  if (!view) return id === 'refresh' ? { ok: true, why: '' } : { ok: false, why: 'no workflow state to act on' }
  const c = view.controls.find(x => x.id === id)
  if (!c) return { ok: false, why: 'unknown control' }

  return c.enabled ? { ok: true, why: '' } : { ok: false, why: c.disabledReason || 'not available now' }
}

export function conciseScreen(view: BackendView, questionText?: string): string[] {
  const lines = [`Skill: ${view.currentSkill ?? 'none selected'}${view.skillState ? ` (${view.skillState.replace(/_/g, ' ').toLowerCase()})` : ''}`]
  for (const i of view.inputs.slice(0, 6)) lines.push(`Input: ${inputLine(i)}`)
  if (view.inputs.length > 6) lines.push(`…and ${view.inputs.length - 6} more input(s)`)
  const q = questionText ?? view.prompt?.text
  if (q) lines.push(truncate(q))
  for (const w of warningSummary(view.warnings)) lines.push(w.text)
  if (view.approvalRequest) lines.push(`Approval requested: ${truncate(view.approvalRequest, 160)}`)

  return lines
}

// ---------------------------------------------------------------------------------------------------------------------
// User-facing skill list. Names are the plugin's own skill titles; the ids are the real skill folder names (a test checks both
// against the skills on disk). Plain language only: no file names, no formats. The list is in the RECOMMENDED order, which is a
// suggestion: no skill requires another skill to have run. Prerequisites mirror each skill's own "Prerequisites" table.
export type SkillInfo = { id: string; name: string; purpose: string; requires: string; e2eRequired: boolean }
export const SKILLS: SkillInfo[] = [
  { id: 'requirements-discovery', name: 'Requirements Discovery & Clarification', purpose: 'Find gaps, conflicts and open questions in requirements.', requires: 'Requirement sources', e2eRequired: false },
  { id: 'requirements-analysis', name: 'Specification Analysis', purpose: 'Review requirements for clarity, completeness and testability.', requires: 'Requirement sources', e2eRequired: true },
  { id: 'user-story-finalization', name: 'User Story & Acceptance Criteria Finalization', purpose: 'Create user stories and acceptance criteria.', requires: 'Requirement sources', e2eRequired: false },
  { id: 'test-scenario-design', name: 'Test Scenario Design', purpose: 'Create test scenarios.', requires: 'Requirements or acceptance criteria', e2eRequired: true },
  { id: 'test-case-generation', name: 'Test Case Generation', purpose: 'Create detailed test cases.', requires: 'Scenarios, requirements or acceptance criteria', e2eRequired: true },
  { id: 'test-data-generation', name: 'Test Data Generation & Validation', purpose: 'Generate test data for existing test cases.', requires: 'Test cases (or requirements)', e2eRequired: false },
  { id: 'deduplication-validation', name: 'Deduplication Validation', purpose: 'Find duplicate or overlapping QA artifacts.', requires: 'QA artifacts to compare', e2eRequired: false },
  { id: 'playwright-generation', name: 'Playwright Generation', purpose: 'Generate browser automation.', requires: 'Test cases or application screens', e2eRequired: true },
  { id: 'test-failure-analysis', name: 'Test Failure Analysis', purpose: 'Analyze actual execution failures.', requires: 'Actual execution results', e2eRequired: true },
  { id: 'requirements-traceability', name: 'Requirements Traceability', purpose: 'Map requirements to test cases and show coverage.', requires: 'Two artifacts, such as requirements and test cases', e2eRequired: true },
]
export const RECOMMENDED: string[] = SKILLS.map(s => s.id)

// Short names shown in the wizard's skill blocks (display only; SKILLS keeps each skill's own title, purpose and prerequisites).
export const WIZARD_LABELS: Record<string, string> = {
  'requirements-discovery': 'Requirements Discovery',
  'requirements-analysis': 'Specification Analysis',
  'user-story-finalization': 'User Story Generation',
  'test-scenario-design': 'Test Scenario Design',
  'test-case-generation': 'Test Case Generation',
  'test-data-generation': 'Test Data Generation',
  'deduplication-validation': 'Deduplication Validation',
  'requirements-traceability': 'Requirements Traceability',
  'playwright-generation': 'Playwright Generation',
  'test-failure-analysis': 'Test Failure Analysis',
}
// The canonical order (skills_contract.json, which tests compare this catalog with): one list, SKILLS is already in that order.
export const WIZARD_ORDER: string[] = SKILLS.map(k => k.id)
export const wizardLabel = (s: SkillInfo): string => WIZARD_LABELS[s.id] ?? s.name

// The E-2-E flow's phases. The phase ORDER is the E2E skill's own recommended order (the steps the pane read from its SKILL.md); each step is
// matched, by skill id, to the existing catalog entry (SKILLS) for its name, functionality and prerequisites. Nothing is invented:
//  - a step whose id is not in the catalog is reported in `unmatched` and gets no node;
//  - a repeated id is drawn once;
//  - only when no steps could be read at all does the flow use the catalog's display order (`source: 'catalog'`), and the pane says so.
export type FlowResolution = { skills: SkillInfo[]; source: 'workflow' | 'catalog'; unmatched: string[] }
export function resolveFlow(steps: { skill: string }[]): FlowResolution {
  const find = (id: string): SkillInfo | undefined => SKILLS.find(k => k.id === id)
  if (steps.length === 0) {
    return { skills: WIZARD_ORDER.map(find).filter((k): k is SkillInfo => k !== undefined), source: 'catalog', unmatched: [] }
  }
  const skills: SkillInfo[] = []
  const unmatched: string[] = []
  for (const s of steps) {
    const k = find(s.skill)
    if (!k) unmatched.push(s.skill)
    else if (!skills.includes(k)) skills.push(k)
  }

  return { skills, source: 'workflow', unmatched }
}
export const SHARED_NOTE = 'Inputs are chosen after Start; prerequisites are checked then.'

export type SkillStatus = 'Ready' | 'Missing prerequisite' | 'Warning' | 'Waiting for approval' | 'Completed'

// What each skill needs among the selected inputs: from skills_contract.json (acceptedTypes, minInputs); tests compare them.
const NEEDS: Record<string, { types: string[]; min: number }> = {
  'requirements-discovery': { types: ['api-spec', 'architecture', 'document', 'requirements', 'specification', 'ui-design', 'user-stories'], min: 1 },
  'requirements-analysis': { types: ['api-spec', 'architecture', 'document', 'requirements', 'specification', 'ui-design', 'user-stories'], min: 1 },
  'user-story-finalization': { types: ['api-spec', 'architecture', 'document', 'requirements', 'specification', 'ui-design', 'user-stories'], min: 1 },
  'test-scenario-design': { types: ['api-spec', 'architecture', 'document', 'requirements', 'specification', 'test-cases', 'ui-design', 'user-stories'], min: 1 },
  'test-case-generation': { types: ['api-spec', 'architecture', 'document', 'requirements', 'specification', 'test-cases', 'ui-design', 'user-stories'], min: 1 },
  'test-data-generation': { types: ['api-spec', 'architecture', 'document', 'requirements', 'specification', 'test-cases', 'test-data', 'ui-design', 'user-stories'], min: 1 },
  'deduplication-validation': { types: ['api-spec', 'architecture', 'document', 'execution-results', 'playwright-tests', 'requirements', 'specification', 'test-cases', 'test-data', 'ui-design', 'user-stories'], min: 1 },
  'playwright-generation': { types: ['playwright-tests', 'specification', 'test-cases', 'ui-design'], min: 1 },
  'test-failure-analysis': { types: ['execution-results'], min: 1 },
  'requirements-traceability': { types: ['api-spec', 'architecture', 'document', 'execution-results', 'playwright-tests', 'requirements', 'specification', 'test-cases', 'test-data', 'test-scenario', 'ui-design', 'user-stories'], min: 2 },
}

// An input counts only when the backend actually read it (never a URL that was not opened, never an unanalysed image).
const usable = (i: BackendInput): boolean => (i.urlStatus ? i.urlStatus === 'UI_EXTRACTED' || i.urlStatus === 'ANALYSIS_COMPLETED' : i.status === 'EXTRACTED')

export function prerequisiteMet(id: string, inputs: BackendInput[]): boolean {
  const need = NEEDS[id]
  if (!need) return false
  return inputs.filter(i => usable(i) && i.artifactType !== undefined && need.types.includes(i.artifactType)).length >= need.min
}

// Ready only when the inputs the backend read really satisfy the skill. Missing prerequisite when inputs exist and do not.
// Warning when it cannot be judged yet (no inputs chosen: they are picked after Start) or a soft gap exists.
export function skillStatus(id: string, view: BackendView | null): SkillStatus {
  const state = view?.progress?.[id]
  if (state === 'COMPLETED') return 'Completed'
  if (view && view.currentSkill === id && state === 'WAITING_FOR_USER' && view.approvalRequest) return 'Waiting for approval'
  const inputs = view?.inputs ?? []
  if (inputs.length === 0) return 'Warning'
  if (!prerequisiteMet(id, inputs)) return 'Missing prerequisite'
  if (id === 'playwright-generation' && !inputs.some(i => usable(i) && i.artifactType === 'ui-design')) return 'Warning'

  return 'Ready'
}

// Compact per-phase indicator for the E2E flow. It only reports what the backend's workflow state says (never an invented status):
// without a workflow the phase is Pending; a phase the run does not include is shown as such. Blocked only when the backend says so (the skill's progress is
// BLOCKED, or its recorded prerequisite check is BLOCKED); Failed only for a skill the backend marked FAILED.
export type PhaseTone = 'neutral' | 'active' | 'blocked'
export type PhaseIcon = 'pending' | 'in-progress' | 'completed' | 'failed' | 'skipped' | 'blocked' | 'stopped'
export type PhaseStatus = { label: string; icon: PhaseIcon; tone: PhaseTone }
const ENDED = ['COMPLETED', 'PARTIALLY_COMPLETED', 'BLOCKED', 'FAILED', 'STOPPED', 'CANCELLED']
// Required statuses: Not Started, Skill not invoked, Checking prerequisites, Ready, Running, Waiting for user, Completed, Skipped, Blocked, Failed, Cancelled.
// Running means the backend recorded the skill's invocation (begin); Completed only a recorded completion; nothing here is inferred.
export function phaseStatus(id: string, view: BackendView | null, history: BackendHistory[] = []): PhaseStatus {
  const progress = view?.progress ?? {}
  const state = progress[id]
  if (state === 'COMPLETED') return { label: 'Completed', icon: 'completed', tone: 'neutral' }
  if (state === 'PARTIALLY_COMPLETED') return { label: 'Partially Completed', icon: 'completed', tone: 'neutral' }
  if (state === 'IN_PROGRESS') return { label: 'In Progress', icon: 'in-progress', tone: 'active' }
  // Waiting only for its own Next-step gate (Go Ahead / Skip) and never begun: the flow has not entered this skill yet.
  const gatedOnly = state === 'WAITING_FOR_USER' && view?.currentSkill === id && isGatePrompt(view?.prompt) && !history.some(h => h.event === 'begin' && h.skill === id)
  if (state === 'WAITING_FOR_USER' && !gatedOnly) return { label: 'Waiting for User', icon: 'in-progress', tone: 'active' }
  if (state === 'SKIPPED') return { label: 'Skipped', icon: 'skipped', tone: 'neutral' }
  if (state === 'FAILED') return { label: 'Failed', icon: 'failed', tone: 'blocked' }
  if (state === 'BLOCKED') return { label: 'Blocked', icon: 'blocked', tone: 'blocked' }
  if (state === 'READY') return { label: 'Ready', icon: 'pending', tone: 'neutral' }                       // the backend's own READY: prerequisites passed, waiting to be started
  if (state === 'STOPPED' || state === 'CANCELLED') return { label: 'Cancelled', icon: 'stopped', tone: 'neutral' }
  if (view && state === undefined && Object.keys(progress).length > 0) return { label: 'Not in run', icon: 'pending', tone: 'neutral' }
  if (view && ENDED.includes(view.status)) return { label: 'Skill not invoked', icon: 'pending', tone: 'neutral' }   // the workflow ended and this skill was never started
  const last = [...history].reverse().find(h => h.event === 'prerequisite' && h.skill === id)
  if (last?.status === 'READY') return { label: 'Ready', icon: 'pending', tone: 'neutral' }
  if (last?.status === 'NEEDS CLARIFICATION') return { label: 'Waiting for User', icon: 'in-progress', tone: 'active' }   // the input is already this skill's own output: the Mode question is pending
  if (last?.status === 'BLOCKED') return { label: 'Blocked', icon: 'blocked', tone: 'blocked' }   // only the backend's own prerequisite result: a phase later in the workflow is never marked blocked from the inputs alone
  if (last) return { label: 'Checking Prerequisites', icon: 'pending', tone: 'neutral' }

  return { label: 'Not Started', icon: 'pending', tone: 'neutral' }
}

// ---------------------------------------------------------------------------------------------------------------------
// Workflow nodes. A node shows exactly one of eight states, every one read from the backend's run record (phaseStatus above); the pane keeps no status of
// its own. Waiting for the user is Running (the detail says it is waiting); "Skill not invoked", "Checking Prerequisites" and "Not in run" are Not Started,
// each with its own detail. Completed is the backend's own recorded outcome (it refuses a completion whose output is not on disk unless a reason is stated; the
// orchestration records a failed validation as Failed); the pane never promotes a phase to Completed itself, and says "No output file" when none was recorded.
// What each skill needs, in words short enough for the two detail rows of a node (the full text stays in the details card: SKILLS[].requires).
export const NEEDS_SHORT: Record<string, string> = {
  'requirements-discovery': 'Needs: requirements', 'requirements-analysis': 'Needs: requirements', 'user-story-finalization': 'Needs: requirements', 'test-scenario-design': 'Needs: requirements',
  'test-case-generation': 'Needs: requirements', 'test-data-generation': 'Needs: test cases', 'deduplication-validation': 'Needs: QA artifacts', 'playwright-generation': 'Needs: test cases',
  'test-failure-analysis': 'Needs: test results', 'requirements-traceability': 'Needs: two artifacts',
}
export type NodeLabel = 'Not Started' | 'Inputs Added' | 'Ready' | 'In Progress' | 'Completed' | 'Partially Completed' | 'Blocked' | 'Failed' | 'Cancelled' | 'Skipped'
export type NodeInfo = { label: NodeLabel; detail: string; reason: string; waiting: boolean }
export const NODE_LABELS: NodeLabel[] = ['Not Started', 'Inputs Added', 'Ready', 'In Progress', 'Completed', 'Partially Completed', 'Blocked', 'Failed', 'Cancelled', 'Skipped']
// Inputs this phase can start from. The backend's own record wins (removed ones never count; an input whose type the skill does not accept is not
// counted for it). Before the backend has recorded any input, `pending` is the number the pane has just handed over: their types are not known yet, so
// they count only for the phases that start from requirement sources (the contract's own accepted types), never for the others.
export function inputsFor(id: string, state: BackendState | null, pending = 0): number {
  const need = NEEDS[id]
  const recorded = (state?.view.inputs ?? []).filter(i => !i.removed)
  if (recorded.length > 0) return recorded.filter(i => i.artifactType === undefined || !need || need.types.includes(i.artifactType)).length
  return need?.types.includes('requirements') ? Math.max(0, pending) : 0
}
export function nodeInfo(id: string, state: BackendState | null, pending = 0): NodeInfo {
  const hist = state?.history ?? []
  const nIn = inputsFor(id, state, pending)
  const added = `${nIn} input${nIn === 1 ? '' : 's'} added`
  const ps = phaseStatus(id, state?.view ?? null, hist)
  const pre = [...hist].reverse().find(h => h.event === 'prerequisite' && h.skill === id) as (BackendHistory & { detail?: string }) | undefined
  const sk = state?.skills?.[id]
  const info = (label: NodeLabel, detail: string, reason = '', waiting = false): NodeInfo => ({ label, detail, reason, waiting })
  switch (ps.label) {
    case 'Completed': {
      const n = artifactsFor(state, id).length
      // Completed with limitations: the backend accepted the completion without any output file (it only does so with a stated reason).
      if (n === 0) { const why = skillRun(id, state).summary || sk?.reason || 'No output file was recorded.'; return info('Partially Completed', 'No output file', why) }
      return info('Completed', `${n} output${n === 1 ? '' : 's'}`)
    }
    case 'Partially Completed': { const why = sk?.reason || skillRun(id, state).summary || 'Completed with limitations.'; return info('Partially Completed', why, why) }
    case 'In Progress': {
      // The status word already says In Progress: the detail line is the real activity, or empty (never the same words again).
      const a = activityFor(state, id)
      const last = a[a.length - 1]
      return info('In Progress', last ? last.description : '')
    }
    case 'Waiting for User': return info('In Progress', state?.view.approvalRequest && state.view.currentSkill === id ? 'Waiting for your approval' : 'Waiting for your answer', '', true)
    case 'Skipped': return info('Skipped', 'Skipped')
    case 'Cancelled': return info('Cancelled', 'Cancelled')
    case 'Failed': { const why = skillRun(id, state).error || sk?.reason || 'The phase did not complete.'; return info('Failed', why, why) }
    case 'Blocked': { const why = sk?.reason || pre?.detail || (NEEDS_SHORT[id] ?? 'Required information is missing.'); return info('Blocked', why, why) }
    case 'Ready': return info('Ready', 'Prerequisites met')
    case 'Checking Prerequisites': return nIn > 0 ? info('Inputs Added', 'Checking prerequisites') : info('Not Started', 'Checking prerequisites')
    case 'Skill not invoked': return info('Not Started', 'Not run')
    case 'Not in run': return info('Not Started', 'Not in this run')
    default: return nIn > 0 ? info('Inputs Added', added) : info('Not Started', '')
  }
}
// The status a skill shows once the run has started executing it. The run record keeps the skill at READY / NOT_STARTED until `begin`, while its steps
// (inputs validated, prerequisites checked) are already done: that skill is being executed, so it is In Progress. The evidence is the run record alone
// (never the pane's own phase, which a reload or a missed turn event resets): the backend names it as the current skill, its prerequisite check passed
// (or its start or an activity was recorded), the run has not ended, and it is not merely waiting on its own Next-step gate (Go Ahead / Skip), which is
// the decision to start it, not its execution. Every other label is left exactly as nodeInfo gave it.
export function liveNodeLabel(id: string, label: NodeLabel, state: BackendState | null, _phase?: string): NodeLabel {
  if (label !== 'Ready' && label !== 'Inputs Added' && label !== 'Not Started') return label
  const view = state?.view
  if (!view || view.currentSkill !== id || ENDED.includes(view.status)) return label
  const hist = state?.history ?? []
  const begun = hist.some(h => h.event === 'begin' && h.skill === id) || activityFor(state, id).length > 0
  if (begun) return 'In Progress'
  const pre = [...hist].reverse().find(h => h.event === 'prerequisite' && h.skill === id)
  const gateOpen = isGatePrompt(view.prompt) && !(view.prompt as { answered?: boolean } | null)?.answered
  if (pre?.status === 'READY' && !gateOpen) return 'In Progress'
  return label
}
// The workflow header word, kept in step with the skills it contains: while the run record still says Ready / Not started but a skill of the run is
// already In Progress (liveNodeLabel), the header says "In progress". Every other header word is workflowLabel's own.
export function workflowHeaderLabel(view: BackendView | null, phase: string, skillLabels: NodeLabel[]): string {
  const base = workflowLabel(view, phase)
  return (base === 'Ready' || base === 'Not started') && skillLabels.includes('In Progress') ? 'In progress' : base
}
// An Individual Skill step shown as a node, in the same eight states.
export const stepNodeLabel = (s: StepState): NodeLabel => ({ Pending: 'Not Started', Current: 'In Progress', Completed: 'Completed', Partial: 'Partially Completed', Skipped: 'Skipped', Cancelled: 'Cancelled', Blocked: 'Blocked', Failed: 'Failed' } as Record<StepState, NodeLabel>)[s]

// Where the wizard is, for one-time notices: the chosen mode, the chosen skill, the skill being drilled into, the linked run and the backend's current skill.
// A notice (the Refresh Plugin confirmation) is drawn only while this stays the same as at its first draw; anywhere else it is cleared, never repeated.
export function noticeContext(v: { mode: string; selected: readonly string[]; focusSkill: string; workflowFile: string }, currentSkill: string): string {
  return JSON.stringify([v.mode, v.selected[0] ?? '', v.focusSkill, v.workflowFile, currentSkill])
}

// Refresh must never disturb a running workflow: it is active while a question is open, the pane's own turn is working/asking, or the run file says so.
export const ACTIVE_STATUSES = ['IN_PROGRESS', 'WAITING_FOR_USER']
// The backend decides when it has an answer: IN_PROGRESS / WAITING_FOR_USER is active, a finished status is not (whatever the pane's own turn says), and a run that was
// only created (NOT_STARTED) or cannot be read follows the pane's turn. An open question is always active.
export function isRunActive(phase: string, hasQuestion: boolean, backendStatus: string | undefined): boolean {
  if (hasQuestion) return true
  if (backendStatus !== undefined) {
    if (ACTIVE_STATUSES.includes(backendStatus)) return true
    if (ENDED.includes(backendStatus)) return false
  }

  return phase === 'working' || phase === 'asking'
}
// After a reload or a restart the pane has lost its link to the run file. The newest run the backend still reports as active is the one to show again;
// finished, failed, blocked or cancelled runs are history and are never reattached.
export const OPEN_STATUSES = [...ACTIVE_STATUSES, 'STALE']   // a STALE run is still open (never history): the person decides whether to resume it
export function pickActiveRun<T extends { state: BackendState }>(newestFirst: T[]): T | null {
  return newestFirst.find(c => OPEN_STATUSES.includes(c.state.view.status)) ?? null
}

// ---- Refresh Plugin starts a new run --------------------------------------------------------------------------------------------------------------------------
// Refresh never resumes the run that was on screen: that run is DETACHED (its record, reports and outputs stay on disk exactly as they are; the wizard simply
// never links to it again) and the wizard opens a clean new run with a new run identity (`runGen`). The backend run record of the new run is created by
// `workflow create` when the person presses Continue with inputs, as the orchestration guide says.
const norm = (p: string) => p.replace(/\\/g, '/').toLowerCase()
export const DETACHED_MAX = 50
// The detached run files after a refresh: the old ones plus `files` (empty paths ignored, no duplicates, newest kept when the list is full).
export function detachRuns(prev: readonly string[] | null | undefined, files: readonly string[]): string[] {
  const out = [...(prev ?? [])]
  for (const f of files) if (f !== '' && !out.some(x => norm(x) === norm(f))) out.push(f)
  return out.slice(-DETACHED_MAX)
}
export function isDetached(list: readonly string[] | null | undefined, file: string): boolean {
  return file !== '' && (list ?? []).some(x => norm(x) === norm(file))
}
// The run a reload or reopen may reconnect to: the newest open run that was not detached by Refresh.
export function recoverableRun<T extends { path: string; state: BackendState }>(newestFirst: T[], detached: readonly string[] | null | undefined): T | null {
  return pickActiveRun(newestFirst.filter(c => !isDetached(detached, c.path)))
}
// One accepted Refresh at a time: a press while a refresh is under way is ignored (no second run identity, no second reload).
export function beginRefresh<V extends { refreshing: boolean; refreshSeq: number }>(s: V): { accepted: boolean; next: V } {
  return s.refreshing ? { accepted: false, next: s } : { accepted: true, next: { ...s, refreshing: true, refreshSeq: s.refreshSeq + 1 } }
}
// The wizard after Refresh: the initial state of a new run (no run linked, no question, no progress, no history), with the next run identity.
// Only the host turn id, the skill list and the refresh sequence are carried over (they belong to the session, not to a run).
export function refreshedView<V extends { runGen?: number; turnId: string; refreshSeq: number; steps: S; chrome?: SessionChrome }, S>(empty: V, current: V, steps: S): V {
  return withChrome({ ...empty, steps, turnId: current.turnId, refreshSeq: current.refreshSeq, runGen: (current.runGen ?? 0) + 1 }, current.chrome)   // the Chrome connection is the session's
}
// A question hook started under one run identity must not touch the wizard once Refresh has started another one.
export function sameRun(hookGen: number, currentGen: number | null | undefined): boolean {
  return hookGen === (currentGen ?? 0)
}

// One short line under the status: what the user has to provide, or why it is only a warning.
export function statusHint(s: SkillInfo, status: SkillStatus, view: BackendView | null): string {
  if (status === 'Missing prerequisite') return `Provide: ${s.requires.charAt(0).toLowerCase()}${s.requires.slice(1)}.`
  if (status === 'Warning') {
    return (view?.inputs ?? []).length === 0
      ? 'Inputs are chosen after Start; prerequisites are checked then.'
      : 'No application screens provided: selectors will be unverified.'
  }

  return ''
}
export const missingHint = (s: SkillInfo): string => statusHint(s, 'Missing prerequisite', null)

// Start is refused only when inputs are already known and a selected skill cannot run on them. With no inputs yet it is allowed:
// the coordinator collects them and checks each skill's prerequisites again before running it.
export function startCheck(selected: string[], view: BackendView | null): { ok: boolean; problems: string[] } {
  const problems: string[] = []
  if ((view?.inputs ?? []).length > 0) {
    for (const s of SKILLS) {
      if (selected.includes(s.id) && skillStatus(s.id, view) === 'Missing prerequisite') problems.push(`${s.name}: ${statusHint(s, 'Missing prerequisite', view)}`)
    }
  }

  return { ok: problems.length === 0, problems }
}

// Recommended sequence selector: all ten, or none when they are all ticked already. Individual skills stay selectable.
export function toggleRecommended(selected: string[]): string[] {
  return RECOMMENDED.every(id => selected.includes(id)) ? [] : [...RECOMMENDED]
}

// One workflow status, never repeated. Waiting for approval is not Completed.
// A skill's "Waiting for your answer / approval" detail is shown only while the pane really shows a question. While the pane is working with no question
// (an answer was just given and is being recorded) the same moment reads "Processing your answer".
export function liveDetail(detail: string, hasQuestion: boolean, phase: string): string {
  return !hasQuestion && phase === 'working' && /^Waiting for your (answer|approval)/.test(detail) ? 'Processing your answer' : detail
}
export function workflowLabel(view: BackendView | null, phase: string): string {
  if (view) {
    // The backend still says WAITING_FOR_USER in the moment after an answer was given (until the answer is recorded and the next question is put).
    // The pane is then working with no question on screen: never tell the person to give input that nothing is asking for.
    if (view.status === 'WAITING_FOR_USER' && phase === 'working') return 'In progress'
    if (view.approvalRequest && view.status === 'WAITING_FOR_USER') return 'Waiting for approval'
    // The run record stays NOT_STARTED / READY until its first skill begins, while the steps below (inputs validated, prerequisites checked) are already
    // running. The header follows what is really happening: a skill that is under way, or a run the wizard is driving, is not "Not started".
    if (view.status === 'NOT_STARTED' || view.status === 'READY') {
      const states = Object.values(view.progress ?? {})
      if (states.includes('WAITING_FOR_USER') || phase === 'asking') return 'Waiting for your input'
      if (states.some(st => st !== 'NOT_STARTED' && st !== 'READY') || phase === 'working') return 'In progress'
    }
    const m: Record<string, string> = {
      NOT_STARTED: 'Not started', READY: 'Ready', STALE: 'Stale', IN_PROGRESS: 'In progress', WAITING_FOR_USER: 'Waiting for your input', COMPLETED: 'Completed',
      FAILED: 'Failed', STOPPED: 'Stopped', CANCELLED: 'Cancelled', SKIPPED: 'Skipped', PARTIALLY_COMPLETED: 'Partially completed', BLOCKED: 'Blocked',
    }

    return m[view.status] ?? view.status.replace(/_/g, ' ').toLowerCase()
  }

  return ({ idle: 'Not started', working: 'In progress', asking: 'Waiting for your input', ended: 'Finished', failed: 'Failed' } as Record<string, string>)[phase] ?? 'Not started'
}

// Output formats. Every skill answers in ONE canonical JSON (always written; it is the file that is approved and handed on), and the plugin writes ONE run report
// (an Excel workbook by default). The user may also ask for each skill's output as CSV, Markdown or a Word document: one readable file per skill and chosen format,
// written by the backend as soon as that skill completes; the choice is handed to the run as `--formats` values (csv, markdown, docx). The Playwright suite stays a zip.
export const EXTRA_FORMATS: string[] = ['CSV', 'Markdown', 'Document (.docx)']
const FORMAT_FLAG: Record<string, string> = { 'CSV': 'csv', 'Markdown': 'markdown', 'Document (.docx)': 'docx' }
export function outputFormatsText(formats: string[] = [], other = ''): string {
  const flags = formats.map(f => FORMAT_FLAG[f]).filter((f): f is string => f !== undefined)
  const typed = other.split(/[,;]+/).map(x => x.trim()).filter(x => x !== '')
  if (flags.length === 0 && typed.length === 0) return 'Output formats: JSON and the run report (Excel) only (default); pass --formats "" .'
  return `Output formats: JSON (always) and the run report (Excel), plus each skill's output as ${[...formats, ...typed].join(', ')} (one file per skill, written when the skill completes). Pass --formats "${flags.join(',')}" to workflow create.${typed.length > 0 ? ` Other formats asked for (say which could not be produced): ${typed.join(', ')}.` : ''}`
}

const FORMAT_NAMES: Record<string, string> = { csv: 'CSV', markdown: 'Markdown', docx: 'Word (.docx)' }
const FORMAT_LABEL: Record<string, string> = { csv: 'CSV', markdown: 'Markdown', docx: 'Word' }
function chosenFormats(state: BackendState): string[] {
  const raw = String((state as unknown as { project?: { outputFormats?: string } }).project?.outputFormats ?? (state.view as unknown as { project?: { outputFormats?: string } }).project?.outputFormats ?? '')
  return [...new Set(raw.split(',').map(x => x.trim().toLowerCase()))].filter(f => FORMAT_NAMES[f] !== undefined)
}
// The readable copies the backend RECORDED for each skill's output (BackendArtifact.representations), in the run's skill order, as soon as each skill has completed.
// Nothing is constructed from a file name; the pane still checks each path exists before it shows a link.
export function formatCopies(state: BackendState | null): ResultLink[] {
  if (!state || chosenFormats(state).length === 0) return []
  const bySkill = new Map<string, BackendRepresentation[]>()
  for (const a of state.artifacts ?? []) if (a.skill && (a.representations ?? []).length > 0) bySkill.set(a.skill, a.representations ?? [])
  const order = [...Object.keys(state.skills ?? {}).filter(k => bySkill.has(k)), ...[...bySkill.keys()].filter(k => !(k in (state.skills ?? {})))]
  return order.flatMap(skill => {
    const info = SKILLS.find(k => k.id === skill); const name = info ? wizardLabel(info) : skill
    return (bySkill.get(skill) ?? []).filter(r => typeof r.path === 'string' && r.path !== '')
      .map(r => ({ label: `${name} (${FORMAT_LABEL[r.format] ?? r.format})`, name: r.path.split(/[\\/]/).pop() ?? r.path, path: r.path }))
  })
}
// What happened to the chosen formats so far: how many copies were written, and any skill whose copies could not be written (shown, never hidden).
export function formatsNotice(state: BackendState | null): { text: string; color: 'yellow' | 'green' | 'red' } | null {
  if (!state) return null
  const chosen = chosenFormats(state)
  if (chosen.length === 0) return null
  const names = chosen.map(f => FORMAT_NAMES[f]).join(', ')
  const failed = Object.entries(state.skills ?? {}).filter(([, s]) => (s.representationErrors ?? []).length > 0)
  if (failed.length > 0) {
    const first = failed[0]; const info = SKILLS.find(k => k.id === first[0])
    return { text: `${names} copy could not be written for ${info ? wizardLabel(info) : first[0]}${failed.length > 1 ? ` and ${failed.length - 1} other skill(s)` : ''}: ${first[1].representationErrors?.[0]?.error ?? ''}`, color: 'red' }
  }
  const n = formatCopies(state).length
  if (ENDED.includes(state.view.status)) return { text: n > 0 ? `Skill outputs in ${names} format: ${n} file(s) written` : `Skill outputs in ${names} format: no skill output to convert`, color: 'green' }
  if (n > 0) return { text: `Skill outputs in ${names} format: ${n} file(s) written so far (each skill's files are written when it completes)`, color: 'yellow' }
  return null
}

// Skills the user ticked are passed to the coordinator as a hint, in the recommended order; it still asks, resolves and checks everything itself.
export function startPrompt(base: string, selected: string[]): string {
  const names = SKILLS.filter(s => selected.includes(s.id)).map(s => s.id)
  if (names.length === 0) return base
  if (names.length > 1) return `${base} The user pre-selected these skills, to run in this recommended order (still confirm inputs and prerequisites; none requires another): ${names.join(', ')}.`
  // Individual Skill mode: the coordinator runs exactly this skill in a one-skill workflow (--mode individual); no earlier or later skill is run.
  return `${base} Individual Skill mode: run ONLY ${names.join(', ')} (create a one-skill workflow with --mode individual, still confirm inputs and prerequisites); do not run any other skill.`
}

// The artifact an approval is about is the one the backend names; an approval is refused when it changed after the pane showed it.
export function approvalArtifact(view: BackendView | null, questionText: string): string {
  return truncate(view?.approvalRequest ?? questionText, 160)
}
export function artifactStillCurrent(shown: string, fresh: BackendView | null, questionText: string): boolean {
  return approvalArtifact(fresh, questionText) === shown
}

// What the backend itself recorded for an answer or approval the pane sent: an approval is confirmed only by an approval record the backend read back
// (`confirmed: true`); any other answer only by a `go_ahead` event carrying the same answer. Neither the pane's own "sent" flag nor a later
// question or the end of a turn proves it.
export function answerConfirmed(entry: { answer: string }, state: BackendState | null): boolean {
  if (!state) return false
  if (entry.answer === 'Approved') {
    const cur = state.view?.currentSkill   // the approval just given belongs to the skill the run is on; another skill's older approval does not confirm it
    const recs = cur && state.skills?.[cur] ? [state.skills[cur]] : Object.values(state.skills ?? {})
    return recs.some(sk => ((sk as { approvals?: { confirmed?: boolean }[] }).approvals ?? []).some(a => a.confirmed === true))
  }
  return state.history.some(h => h.event === 'go_ahead' && h.answer !== undefined && h.answer !== null && String(h.answer) === entry.answer)
}

// Approval shown on a result card, always read per skill from that skill's own approval record (`skills[id].approvals[].confirmed`). With no skill id the
// card is the whole run: only the skills that finished with output count, and a single approved skill never makes the run "Approved".
export type ApprovalLabel = { approved: number; total: number; label: string; ok: boolean }
export function approvalLabel(state: BackendState | null, skill?: string): ApprovalLabel {
  const isApproved = (id: string) => ((state?.skills?.[id] as { approvals?: { confirmed?: boolean }[] } | undefined)?.approvals ?? []).some(a => a.confirmed === true)
  const ids = skill ? [skill] : Object.entries(state?.view?.progress ?? {}).filter(([, st]) => st === 'COMPLETED' || st === 'PARTIALLY_COMPLETED').map(([id]) => id)
  const approved = ids.filter(isApproved).length
  const total = ids.length
  if (total > 0 && approved === total) return { approved, total, label: 'Approved', ok: true }
  if (approved > 0) return { approved, total, label: `${approved} of ${total} approved`, ok: false }
  return { approved, total, label: 'Not approved (draft)', ok: false }
}

// Backend-confirmed approval line from the pane's own history: confirmed only once the backend continued past it. No approver name is typed.
export function approvalStatus(history: { answer: string; confirmed: boolean }[]): { confirmed: boolean } | null {
  for (let i = history.length - 1; i >= 0; i--) {
    const h = history[i]
    if (h && h.answer === 'Approved') return { confirmed: h.confirmed }
  }

  return null
}

// ---------------------------------------------------------------------------------------------------------------------
// Run results. Everything here is read from the backend's workflow file; nothing is invented. A path is shown only when the backend recorded it.
export const fileName = (path: string): string => path.split(/[\\/]/).filter(Boolean).pop() ?? path
export type ShownArtifact = { skill: string; path: string; name: string }
export function artifactsFor(state: BackendState | null, skill?: string): ShownArtifact[] {
  return (state?.artifacts ?? []).filter(a => a && typeof a.path === 'string' && (skill === undefined || a.skill === skill)).map(a => ({ skill: a.skill, path: a.path, name: fileName(a.path) }))
}

// The files a skill really generated: the outputs registered when it completed, plus the files its engine wrote and the backend recorded as produced
// (so a skill that was stopped before completion still lists what it wrote). Each path once.
export function generatedFiles(state: BackendState | null, skill: string): ResultLink[] {
  const seen = new Set<string>()
  const out: ResultLink[] = []
  const add = (path: string) => {
    if (!path || seen.has(path)) return
    seen.add(path)
    out.push({ label: (state?.artifacts ?? []).find(x => x.path === path)?.label || fileName(path), name: fileName(path), path })
  }
  for (const a of artifactsFor(state, skill)) add(a.path)
  for (const f of state?.skills?.[skill]?.produced ?? []) add(f.path)

  return out
}
// The inputs added to a skill, each with where it came from:
//   'user'  - an input the person supplied: registered in the run when the skill last started and not removed before that moment (a skill not started yet: the live inputs);
//   'skill' - the output of an earlier skill of this run, handed on as the backend's `workflow handoff` does: every skill before it in the run order (Requirements Traceability: every
//             other skill), written no later than the skill started. `from` names that skill's id.
// Read only from the run record; when both kinds exist both are listed, user inputs first.
export type SkillInputSource = { name: string; origin: 'user' | 'skill'; from: string }
export function skillInputSources(state: BackendState | null, skill: string, order: readonly string[] = []): SkillInputSource[] {
  if (!state) return []
  const begin = [...(state.history ?? [])].reverse().find(h => h.event === 'begin' && h.skill === skill)?.at
  const all = begin ? (state.inputs ?? state.view.inputs) : state.view.inputs
  const out: SkillInputSource[] = all.filter(i => !begin || ((!i.extractedAt || i.extractedAt <= begin) && (!i.removed || (i.removedAt !== undefined && i.removedAt > begin))))
    .map(i => ({ name: inputLabel(i), origin: 'user' as const, from: '' }))
  const at = order.indexOf(skill)
  const upstream = skill === 'requirements-traceability' ? order.filter(o => o !== skill) : at > 0 ? order.slice(0, at) : []
  for (const other of upstream) {
    for (const f of generatedFiles(state, other)) {
      const when = (state.artifacts ?? []).find(x => x.path === f.path)?.at ?? state.skills?.[other]?.produced?.find(x => x.path === f.path)?.at
      if (!begin || when === undefined || when <= begin) out.push({ name: f.name, origin: 'skill', from: other })
    }
  }

  return out
}

// After Cancel: may the pane tell the backend that the running operation was really stopped (`workflow cancel --stopped`)? Only when nothing was executing (no active
// turn) or the host confirmed that it interrupted the turn. When the interrupt failed the step is still running: the run stays "cancellation requested" and the backend
// finishes the cancel when that step records its result (or when it is detected as stale), never while it may still be writing.
export function mayConfirmStopped(activeTurn: boolean, interrupted: boolean): boolean {
  return !activeTurn || interrupted
}

// The one result line under a finished run: whether output exists. Once the run has ended nothing is still being generated, so a run that ended (cancelled, failed,
// blocked) without any output says so instead of "Generating output…".
export function outputLine(hasOutput: boolean, kind: string | null | undefined): string {
  if (hasOutput) return 'Output generated.'

  return kind === 'cancelled' || kind === 'stopped' ? 'Cancelled before any output was generated.' : 'No output was generated.'
}

// The six states an individual skill run is shown in. Waiting for a decision is still In Progress (the prompt says what is awaited).
export type SkillRunLabel = 'Not Started' | 'In Progress' | 'Completed' | 'Failed' | 'Skipped' | 'Stopped' | 'Blocked'
export type SkillRun = { label: SkillRunLabel; done: boolean; error: string; summary: string }
export function skillRun(id: string, state: BackendState | null): SkillRun {
  const raw = state?.view.progress[id]
  const label: SkillRunLabel = raw === 'COMPLETED' ? 'Completed' : raw === 'IN_PROGRESS' || raw === 'WAITING_FOR_USER' ? 'In Progress'
    : raw === 'FAILED' ? 'Failed' : raw === 'BLOCKED' ? 'Blocked' : raw === 'SKIPPED' ? 'Skipped' : raw === 'STOPPED' || raw === 'CANCELLED' ? 'Stopped' : 'Not Started'
  const done = label === 'Completed' || label === 'Failed' || label === 'Skipped' || label === 'Stopped' || label === 'Blocked'
  const error = state?.skills?.[id]?.error ?? ''
  // The stated reason of the skill's own completion event, only when the backend recorded one (a skill with no artifact gives a reason instead).
  const ev = [...(state?.history ?? [])].reverse().find(h => h.event === 'complete' && h.skill === id)

  return { label, done, error, summary: ev?.reason ?? '' }
}

export type Outcome = {
  done: boolean
  kind: 'completed' | 'partial' | 'blocked' | 'failed' | 'stopped' | 'cancelled' | null
  completed: string[]; partial: string[]; failed: string[]; skipped: string[]; blocked: string[]; stopped: string[]; unfinished: string[]
}
// The workflow has ended only when the backend says so, and its status IS the outcome (the backend's Finish never reports COMPLETED while a
// mandatory phase is open). Defensive: a COMPLETED status with a failed, stopped or unfinished phase is still shown as partial, never as success.
export function workflowOutcome(state: BackendState | null, order: string[]): Outcome {
  const prog = state?.view.progress ?? {}
  const pick = (...states: string[]) => order.filter(id => states.includes(prog[id] ?? ''))
  const limited = (id: string) => prog[id] === 'PARTIALLY_COMPLETED' || (prog[id] === 'COMPLETED' && artifactsFor(state, id).length === 0)   // the same rule nodeInfo uses
  const partial = pick('COMPLETED', 'PARTIALLY_COMPLETED').filter(limited)
  const completed = pick('COMPLETED').filter(id => !limited(id)); const failed = pick('FAILED'); const skipped = pick('SKIPPED'); const blocked = pick('BLOCKED'); const stopped = pick('STOPPED', 'CANCELLED')
  const unfinished = order.filter(id => id in prog && ['NOT_STARTED', 'READY', 'IN_PROGRESS', 'WAITING_FOR_USER'].includes(prog[id] ?? ''))
  const st = state?.view.status ?? ''
  const done = ['COMPLETED', 'PARTIALLY_COMPLETED', 'BLOCKED', 'FAILED', 'STOPPED', 'CANCELLED'].includes(st)
  const kind: Outcome['kind'] = !done ? null : st === 'FAILED' ? 'failed' : st === 'STOPPED' ? 'stopped' : st === 'CANCELLED' ? 'cancelled' : st === 'BLOCKED' ? 'blocked'
    : st === 'PARTIALLY_COMPLETED' || partial.length > 0 || failed.length > 0 || stopped.length > 0 || blocked.length > 0 || unfinished.length > 0 ? 'partial' : 'completed'

  return { done, kind, completed, partial, failed, skipped, blocked, stopped, unfinished }
}

// ---------------------------------------------------------------------------------------------------------------------
// Individual Skill: the actual execution path as connected steps. Every step reads a recorded event or state field; a step with no evidence is Pending,
// and a future step is never shown as completed. Steps with nothing to show for this run (no project record, no questions) are left out.
export type StepState = 'Pending' | 'Current' | 'Completed' | 'Partial' | 'Skipped' | 'Cancelled' | 'Blocked' | 'Failed'
export type ExecStep = { key: string; label: string; state: StepState; icon: PhaseIcon; detail: string }
const STEP_ICON: Record<StepState, PhaseIcon> = { Pending: 'pending', Current: 'in-progress', Completed: 'completed', Partial: 'completed', Skipped: 'skipped', Cancelled: 'stopped', Blocked: 'blocked', Failed: 'failed' }
// The step after the inputs are selected: every input is checked (readable, usable content, not a duplicate, not changed, sign-in). Evidence is the backend's own
// `inputs_validated` event; without it the step is Pending. A link that needs a sign-in is Current ("Sign in, then continue") until the person has signed in.
export function inputCheckStep(val: BackendHistory | undefined, mk: (key: string, label: string, st: StepState, detail?: string) => ExecStep): ExecStep {
  const label = 'Inputs validated'
  if (!val) return mk('inputcheck', label, 'Pending')
  const names = (flag: 'needsLogin' | 'needsBrowser') => (val.results ?? []).filter(r => r[flag]).map(r => r.name ?? r.id ?? 'input')
  const login = names('needsLogin')
  if (login.length > 0) return mk('inputcheck', label, 'Current', `Sign in to ${login.join(', ')} in the Claude in Chrome tab, then press Refresh.`)
  if (val.ok === true) {
    const n = (val.results ?? []).length

    return mk('inputcheck', label, 'Completed', `${n} input${n === 1 ? '' : 's'} usable`)
  }
  const browser = names('needsBrowser')
  if (browser.length > 0) return mk('inputcheck', label, 'Current', `Connect the Claude in Chrome extension so ${browser.join(', ')} can be read, then press Refresh.`)
  const first = (val.results ?? []).find(r => (r.problems ?? []).length > 0)

  return mk('inputcheck', label, 'Blocked', first ? `${first.name ?? first.id ?? 'An input'}: ${(first.problems ?? [])[0]}` : 'no usable input')
}
// `live` (a run the pane knows is going on, even before the backend has written its record) makes the first step that has no evidence yet read In Progress:
// the step the run is working on now. `asking` says the run is waiting for an answer in the pane. A step that is already In Progress is left alone.
export function executionSteps(state: BackendState | null, skill: string, live?: { active: boolean; asking: boolean }, pending = 0): ExecStep[] {
  const hist = state?.history ?? []
  const has = (e: string, sk?: string) => hist.some(h => h.event === e && (sk === undefined || h.skill === sk))
  const raw = state?.view.progress[skill]
  const rec = state?.skills?.[skill] as ({ executions?: number; approvals?: { approvedBy?: string; confirmed?: boolean }[] } & NonNullable<BackendState['skills']>[string]) | undefined
  const ended = ENDED.includes(state?.view.status ?? '')
  const step = (key: string, label: string, st: StepState, detail = ''): ExecStep => ({ key, label, state: st, icon: STEP_ICON[st], detail })
  // Every stage reads the persisted record two ways and accepts either: the event the backend logged, or the skill's own recorded state. A stage whose
  // event is missing (a skill resumed by an answered question never logged `begin`) therefore still follows the real state, and a stage with no evidence
  // at all stays Pending: nothing is inferred for a future stage.
  // A skill refused at its prerequisite check (BLOCKED, SKIPPED, cancelled before it began) never ran: it is not "started" and not "invoked".
  const started = raw !== undefined && raw !== 'NOT_STARTED' && raw !== 'READY' && raw !== 'BLOCKED' && raw !== 'SKIPPED'
  const out: ExecStep[] = []
  // The workflow has started once the backend has a record, or once the wizard has handed inputs to the run (the start message was sent): inputs can never be
  // "selected" for a workflow that has not started.
  out.push(step('initiated', 'Workflow initiated', has('created') || state !== null || pending > 0 ? 'Completed' : 'Pending'))
  const inputs = (state?.view.inputs ?? []).map(inputLabel)   // the backend's view already lists only live inputs (contract.live_inputs)
  const pre = [...hist].reverse().find(h => h.event === 'prerequisite' && h.skill === skill)
  const val = [...hist].reverse().find(h => h.event === 'inputs_validated')
  // Inputs the prerequisite check rejected (no usable requirement/specification/story/design among them) are not "selected" for analysis.
  const inputsRejected = pre?.status === 'BLOCKED' || raw === 'BLOCKED'
  out.push(step('inputs', 'Inputs selected', inputsRejected ? 'Blocked' : inputs.length > 0 || pending > 0 ? 'Completed' : 'Pending', inputsRejected ? 'no usable input for this skill' : inputs.length > 0 ? inputs.join(', ') : pending > 0 ? `${pending} handed to the run` : ''))
  if (inputs.length > 0 || pending > 0 || val) out.push(inputCheckStep(val, step))
  out.push(step('prereq', 'Prerequisites checked', pre ? (pre.status === 'READY' ? 'Completed' : pre.status === 'BLOCKED' ? 'Blocked' : 'Current') : (has('begin', skill) ? 'Completed' : 'Pending')))
  // Mode: only when the supplied input is already what this skill produces (or a Mode answer was recorded). Never assumed: it stays Current until the user answers.
  const modeEv = [...hist].reverse().find(h => h.event === 'mode' && h.skill === skill) as ({ mode?: string; answer?: string } & (typeof hist)[number]) | undefined
  if (modeEv || pre?.status === 'NEEDS CLARIFICATION') out.push(step('mode', 'Mode chosen', modeEv ? 'Completed' : 'Current', modeEv ? String(modeEv.answer ?? modeEv.mode ?? '') : 'Refine, review, validate or generate: your choice'))
  const asks = hist.filter(h => h.event === 'ask' && h.skill === skill)
  if (asks.length > 0) {
    const goes = hist.filter(h => h.event === 'go_ahead' && h.skill === skill)   // an answered question is a go_ahead, whether or not it carried text
    const answers = goes.filter(h => h.answer !== undefined && h.answer !== null).map(h => truncate(String(h.answer), 60))
    out.push(step('decisions', 'Your answers', asks.length > goes.length && !ended ? 'Current' : 'Completed', answers.join(', ')))
  }
  const finishedRaw = raw === 'COMPLETED' || raw === 'PARTIALLY_COMPLETED' || raw === 'FAILED'
  const begun = has('begin', skill) || finishedRaw
  out.push(step('invoked', 'Skill invoked', begun ? 'Completed' : 'Pending'))
  const running = raw === 'IN_PROGRESS' || raw === 'WAITING_FOR_USER'
  const arts = artifactsFor(state, skill)
  // The engine has finished its work once it recorded the files it wrote (`produced`), even while the skill still waits for the person's approval
  // (the backend refuses `complete` before an approval is recorded). Execution is therefore not "Current" while only the approval is open.
  const lastProduced = hist.filter(h => h.event === 'produced' && h.skill === skill).slice(-1)    // a re-run replaces the earlier output: only the latest run's files count
  const producedFiles = lastProduced.flatMap(h => ((h as unknown as { files?: string[] }).files ?? []))
  const produced = producedFiles.length > 0
  const done = has('complete', skill) || raw === 'COMPLETED' || raw === 'PARTIALLY_COMPLETED'
  const limited = done && (raw === 'PARTIALLY_COMPLETED' || arts.length === 0)   // the same rule as the node status: completed with no output file is partial
  out.push(step('running', 'Skill execution', raw === 'COMPLETED' ? (limited ? 'Partial' : 'Completed') : raw === 'PARTIALLY_COMPLETED' ? 'Partial' : raw === 'FAILED' ? 'Failed' : raw === 'BLOCKED' ? 'Blocked' : raw === 'SKIPPED' ? 'Skipped' : running ? (produced ? 'Completed' : begun ? 'Current' : 'Pending') : (raw === 'CANCELLED' || raw === 'STOPPED') ? 'Skipped' : 'Pending'))
  // Outputs generated is its own evidence: the output records the backend registered for this skill (state.artifacts), not the completion event. A skill that
  // ended with no recorded output shows Skipped ("no output recorded"), never Completed; a skill that has not ended shows Pending.
  const ended_ = done || raw === 'FAILED' || raw === 'BLOCKED' || raw === 'SKIPPED' || raw === 'CANCELLED' || raw === 'STOPPED'
  out.push(step('outputs', 'Outputs generated', arts.length > 0 || produced ? 'Completed' : ended_ ? 'Skipped' : 'Pending', arts.length > 0 || produced ? `${arts.length || producedFiles.length} file${(arts.length || producedFiles.length) === 1 ? '' : 's'}` : ended_ ? 'no output recorded' : ''))
  if (done) {
    const v = state?.skills?.[skill]?.validation
    out.push(step('validated', 'Outputs validated', v ? 'Completed' : 'Skipped', v ? '' : 'not recorded'))
  }
  // Business approval is its own stage and never part of the execution outcome: a DRAFT / NOT APPROVED result is still a successful execution.
  const approvals = rec?.approvals ?? []
  const approvalPending = !!state?.view.approvalRequest && state.view.currentSkill === skill
  if (approvalPending || approvals.length > 0 || asks.some(h => h.approval === true)) {
    const confirmed = approvals.filter(x => x.confirmed)
    out.push(step('approval', 'Approval', approvalPending ? 'Current' : confirmed.length > 0 ? 'Completed' : 'Pending', approvalPending ? 'Waiting for your approval' : confirmed.length > 0 ? 'Approved' : 'not approved'))
  }
  const st = state?.view.status ?? ''
  const skillEnd: StepState | null = raw === 'COMPLETED' ? (limited ? 'Partial' : 'Completed') : raw === 'PARTIALLY_COMPLETED' ? 'Partial' : raw === 'FAILED' ? 'Failed' : raw === 'BLOCKED' ? 'Blocked' : raw === 'SKIPPED' ? 'Skipped' : raw === 'CANCELLED' || raw === 'STOPPED' ? 'Cancelled' : null
  // The outcome is the backend's own once the workflow has ended; before that, a skill that has itself finished already has an execution outcome.
  const outcomeState: StepState = ended ? (st === 'COMPLETED' ? (limited ? 'Partial' : 'Completed') : st === 'FAILED' ? 'Failed' : st === 'BLOCKED' ? 'Blocked' : st === 'PARTIALLY_COMPLETED' ? 'Partial' : st === 'STOPPED' || st === 'CANCELLED' ? 'Cancelled' : 'Skipped') : (skillEnd ?? 'Pending')
  const execution = outcomeState === 'Completed' ? 'Execution succeeded' : outcomeState === 'Partial' ? 'Execution completed with limitations' : outcomeState === 'Failed' ? 'Execution failed' : outcomeState === 'Blocked' ? 'Execution blocked' : outcomeState === 'Cancelled' ? (st === 'STOPPED' || raw === 'STOPPED' ? 'Execution stopped' : 'Execution cancelled') : outcomeState === 'Skipped' ? 'Not run' : approvalPending ? 'Approval pending' : ''
  const approval = outcomeState === 'Completed' || outcomeState === 'Partial' ? (approvalPending ? ' · approval pending' : approvals.some(x => x.confirmed) ? ' · approved' : ' · draft, not approved') : ''
  out.push(step('outcome', 'Final outcome', outcomeState, `${execution}${approval}`))
  if (live?.active && !ended && outcomeState === 'Pending') {
    const at = out.findIndex(x => x.state === 'Current')
    const i = at >= 0 ? at : out.findIndex(x => x.state === 'Pending')
    if (i >= 0) {
      const x = out[i]!
      out[i] = { ...x, state: 'Current', icon: STEP_ICON.Current, detail: live.asking ? 'Waiting for your answer' : x.detail }
    }
  }

  return out
}

// ---------------------------------------------------------------------------------------------------------------------
// The seven steps one skill goes through, as the card shows them: workflow started, inputs selected, inputs validated, prerequisites checked, skill invoked,
// skill executed, output generated. Every state is read from executionSteps (the recorded events and skill state); a step with no evidence is `todo`, and exactly one
// step is `current` while the run is live (the first one not done yet). `done` is shown green, `current` highlighted, `todo` shaded; a completed skill shows no steps.
export type SkillStepState = 'done' | 'current' | 'todo' | 'failed' | 'skipped'
export type SkillStep = { key: string; label: string; state: SkillStepState; detail: string }
const SEVEN: [string, string][] = [['initiated', 'Workflow started'], ['inputs', 'Inputs selected'], ['inputcheck', 'Inputs validated'], ['prereq', 'Prerequisites checked'], ['invoked', 'Skill invoked'], ['running', 'Skill executed'], ['outputs', 'Output generated']]
export function skillSteps(state: BackendState | null, id: string, pending = 0): SkillStep[] {
  const ex = executionSteps(state, id, undefined, pending)
  const out: SkillStep[] = SEVEN.map(([key, label]) => {
    const x = ex.find(e => e.key === key)
    const st: SkillStepState = !x ? 'todo' : x.state === 'Completed' || x.state === 'Partial' ? 'done' : x.state === 'Current' ? 'current' : x.state === 'Failed' || x.state === 'Blocked' ? 'failed' : x.state === 'Skipped' ? 'skipped' : 'todo'
    return { key, label, state: st, detail: x?.detail ?? '' }
  })
  // The steps are sequential: a step can only be reached after every step before it. Once a later step is done (or current, failed, skipped), an earlier
  // step still marked `todo` has necessarily happened (its own event was simply not logged, e.g. a run whose record was written after the inputs were handed
  // over), so it is shown done. This makes the green progress run in order, for every skill; a future step is still never marked done. A `skipped` step is
  // not evidence that the steps before it ran (a skipped skill was never invoked), so it does not count.
  let reached = -1
  out.forEach((x, i) => { if (x.state === 'done' || x.state === 'current' || x.state === 'failed') reached = i })
  for (let i = 0; i < reached; i++) if (out[i]!.state === 'todo') out[i]!.state = 'done'
  // Live: the backend reports an active run, or the wizard has handed inputs to a run whose record does not exist yet.
  const live = ACTIVE_STATUSES.includes(state?.view.status ?? '') || (state === null && pending > 0)
  const ended = ENDED.includes(state?.view.status ?? '')
  if (live && !ended && !out.some(x => x.state === 'current' || x.state === 'failed')) {
    const first = out.find(x => x.state === 'todo')
    if (first) first.state = 'current'
  }
  return out
}
// The flow header's progress counter. It is read from the SAME data the cards and the step list draw, so it moves when they do:
// - skills: every phase whose node reads Completed or Partially Completed (both have finished executing; the outcome sheet tells them apart);
// - steps: while a skill is under way (its card shows green steps but it has not finished), how many of its seven steps are done, so the counter does not
//   sit at "0 of 10" while the highlighted steps advance. A finished skill is counted in the skills figure only, never twice.
export function progressCounter(labels: readonly NodeLabel[], active?: { name: string; label: NodeLabel; steps: readonly SkillStep[] } | null): string {
  const done = labels.filter(l => l === 'Completed' || l === 'Partially Completed').length
  const base = `${done} of ${labels.length} completed`
  if (!active || active.label === 'Completed' || active.label === 'Partially Completed' || active.steps.length === 0) return base
  const stepsDone = active.steps.filter(s => s.state === 'done').length
  if (stepsDone === 0) return base

  return `${base} · ${active.name}: ${stepsDone} of ${active.steps.length} steps`
}
// The five status words the skill box shows: Not started / Ready / In progress / Completed / Failed (Blocked and Skipped keep their own word).
export function skillStatusWord(label: NodeLabel): string {
  switch (label) {
    case 'Not Started': return 'Not started'
    case 'Inputs Added': case 'Ready': return 'Ready'
    case 'In Progress': return 'In progress'
    case 'Completed': return 'Completed'
    case 'Partially Completed': return 'Completed with limitations'
    case 'Failed': return 'Failed'
    case 'Blocked': return 'Blocked'
    case 'Skipped': return 'Skipped'
    default: return 'Cancelled'
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// The final result, in plain terms: what ran, what it produced, whether the outputs were validated, where they are. Nothing is described as approved here.
const FACT_LABELS: Record<string, string> = { statements: 'Statements extracted', openQuestions: 'Open questions', gaps: 'Additional gaps identified', embeddedImage: 'Embedded image', requirements: 'Requirements', findings: 'Findings' }
const humanize = (k: string) => FACT_LABELS[k] ?? (k.charAt(0).toUpperCase() + k.slice(1).replace(/([A-Z])/g, ' $1').toLowerCase())
export type ResultLink = { label: string; name: string; path: string }
export type ResultSummary = {
  inputs: string[]; facts: [string, string][]; validation: string; outputs: ResultLink[]; runReport: ResultLink | null; outputFolder: ResultLink | null; classification: string
}
export function resultSummary(state: BackendState | null, skill?: string): ResultSummary {
  const sk = skill ? state?.skills?.[skill] : undefined
  const outputs = artifactsFor(state, skill).map(a => ({ label: (state?.artifacts ?? []).find(x => x.path === a.path)?.label || a.name, name: a.name, path: a.path }))
  const rp = state?.dailyReport?.path || state?.report?.path   // the consolidated Markdown report is THE report; the workbook is only the fallback when no Markdown report exists
  const dir = state?.outputDir
  const proj = state?.project
  let classification = ''
  if (proj?.classification) {
    const detected = proj.detected?.classification
    classification = proj.confidence?.startsWith('stated') ? `${proj.classification} (user-confirmed${detected && detected !== proj.classification ? `; automatic discovery had classified it as ${detected}` : ''})` : proj.classification
  }

  return {
    inputs: (state?.view.inputs ?? []).map(inputLabel),
    facts: Object.entries(sk?.facts ?? {}).map(([k, v]) => [humanize(k), String(v)] as [string, string]),
    validation: sk?.validation ?? '',
    outputs,
    runReport: rp ? { label: 'Run Report', name: fileName(rp), path: rp } : null,
    outputFolder: dir ? { label: 'Output folder', name: fileName(dir), path: dir } : null,
    classification,
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// The All Skills summary shown once the workflow has ended: one row per skill of the run, in the run's order, with its status (the same NodeLabel and
// colour as the flow nodes), the decision recorded on its output, the reason it did not complete (when the backend gave one) and its own output files.
// Everything is read from the run record; a skill the run does not include is left out, and no decision is shown unless the backend recorded it.
export type SkillDecision = { text: string; tone: 'approved' | 'draft' | 'changes' | 'none' }
export type SkillSummaryRow = { id: string; label: string; status: NodeLabel; decision: SkillDecision; reason: string; outputs: ResultLink[] }
type Approval = { approvedBy?: string; confirmed?: boolean }
type Decision = { decision?: string; decidedBy?: string | null }
export function skillDecision(state: BackendState | null, id: string, hasOutputs: boolean): SkillDecision {
  const rec = state?.skills?.[id] as ({ approvals?: Approval[]; decisions?: Decision[] } | undefined)
  if ((rec?.approvals ?? []).some(a => a.confirmed === true)) return { text: 'Approved', tone: 'approved' }
  const last = (rec?.decisions ?? []).slice(-1)[0]
  if (last?.decision === 'Draft') return { text: 'Kept as draft', tone: 'draft' }
  if (last?.decision) return { text: `${last.decision}${last.decidedBy ? ` by ${last.decidedBy}` : ''}`, tone: 'changes' }
  return hasOutputs ? { text: 'Not approved', tone: 'draft' } : { text: '', tone: 'none' }
}
export function allSkillsSummary(state: BackendState | null, order: string[]): SkillSummaryRow[] {
  const prog = state?.view.progress ?? {}
  return order.filter(id => id in prog).map(id => {
    const info = SKILLS.find(s => s.id === id)
    const nd = nodeInfo(id, state)
    const outputs = resultSummary(state, id).outputs
    const reason = ['Blocked', 'Failed', 'Skipped', 'Partially Completed', 'Cancelled'].includes(nd.label) ? (state?.skills?.[id]?.reason || nd.reason || '') : ''
    return { id, label: info ? wizardLabel(info) : id, status: nd.label, decision: skillDecision(state, id, outputs.length > 0), reason: reason === nd.label ? '' : reason, outputs }
  })
}
// "10 skills: 9 completed · 1 blocked": the counts by status word, in the order they first appear in the rows.
export function allSkillsCounts(rows: SkillSummaryRow[]): string {
  const counts = new Map<string, number>()
  for (const r of rows) { const w = skillStatusWord(r.status).toLowerCase(); counts.set(w, (counts.get(w) ?? 0) + 1) }
  return `${rows.length} skill${rows.length === 1 ? '' : 's'}: ${[...counts].map(([w, n]) => `${n} ${w}`).join(' · ')}`
}

// ---------------------------------------------------------------------------------------------------------------------
// One phase in detail: everything comes from the run record (state and events). Nothing is inferred from a file being present.
export type PhaseActivity = { description: string; status: 'running' | 'completed' | 'failed'; ref: string; error: string; at: string }
export function activityFor(state: BackendState | null, skill: string, limit = 8): PhaseActivity[] {
  return (state?.history ?? []).filter(h => h.event === 'activity' && h.skill === skill).slice(-limit).map(h => {
    const x = h as unknown as { description?: string; status?: string; ref?: string | null; error?: string | null; at?: string }
    return { description: x.description ?? '', status: (x.status === 'completed' || x.status === 'failed' ? x.status : 'running'), ref: x.ref ?? '', error: x.error ?? '', at: x.at ?? '' }
  })
}
export type PhaseDetails = {
  prerequisites: string; inputs: string[]; activity: string; result: string; outputs: ResultLink[]; validation: string; details: string
}
export function phaseDetails(state: BackendState | null, id: string, pending = 0): PhaseDetails {
  const hist = state?.history ?? []
  const pre = [...hist].reverse().find(h => h.event === 'prerequisite' && h.skill === id) as (BackendHistory & { detail?: string }) | undefined
  const status = phaseStatus(id, state?.view ?? null, hist)
  const acts = activityFor(state, id)
  const last = acts[acts.length - 1]
  const run = skillRun(id, state)
  const sk = state?.skills?.[id]
  const reason = sk?.reason ?? ''
  const prerequisites = pre ? (pre.status === 'READY' ? 'Ready' : pre.status === 'BLOCKED' ? `Blocked${pre.detail ? `: ${pre.detail}` : ''}` : pre.status === 'NEEDS CLARIFICATION' ? `Needs your decision${pre.detail ? `: ${pre.detail}` : ''}` : `Checking Prerequisites${pre.detail ? `: ${pre.detail}` : ''}`) : (hist.some(h => h.event === 'begin' && h.skill === id) ? 'Ready' : 'Not checked yet')
  const node = nodeInfo(id, state, pending)
  const failedText = status.label === 'Failed' ? (run.error || reason || 'The phase did not complete.') : status.label === 'Blocked' ? (reason || 'Required information is missing.') : ''

  return {
    prerequisites,
    inputs: (state?.view.inputs ?? []).map(inputLabel),
    activity: last ? `${last.status === 'running' ? 'Now' : last.status === 'failed' ? 'Failed' : 'Last'}: ${last.description}` : '',
    result: node.label === 'Completed' || node.label === 'Partially Completed' ? (run.summary !== '' ? `${node.label}: ${run.summary}` : node.label) : node.label,
    outputs: artifactsFor(state, id).map(a => ({ label: (state?.artifacts ?? []).find(x => x.path === a.path)?.label || a.name, name: a.name, path: a.path })),
    validation: node.label === 'Completed' || node.label === 'Partially Completed' ? (sk?.validation ?? 'Not recorded') : '',
    details: failedText,
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// Revision guard: a read older than one already shown (same run file, lower revision) is a stale copy and never replaces the newer state.
export function pickState(prev: { file: string; rev: number; state: BackendState } | null, file: string, next: BackendState): { rev: number; state: BackendState; stale: boolean } {
  if (prev && prev.file === file && next.rev < prev.rev) return { rev: prev.rev, state: prev.state, stale: true }

  return { rev: next.rev, state: next, stale: false }
}

// Cancellation is shown only from what the persisted state says: confirmed once the run is CANCELLED with its cancel event recorded; otherwise, while only
// requested, the actual state is shown and nothing is claimed stopped.
export const CANCELLED_TEXT = 'Workflow Cancelled. Execution has stopped. Completed outputs have been preserved.'
export const CANCEL_REQUESTED_TEXT = 'Cancellation has been requested. The current step is still finishing; no new phase will start.'
export function cancelNotice(state: BackendState | null): 'confirmed' | 'requested' | 'none' {
  if (!state) return 'none'
  if (state.view.status === 'CANCELLED' && state.history.some(h => h.event === 'cancel')) return 'confirmed'
  if (state.view.cancelRequested && state.view.status !== 'CANCELLED') return 'requested'

  return 'none'
}

// A running skill that has shown no sign of life for longer than its stale timeout. Judged from the persisted heartbeat and the host clock, so the
// notice is right even when the backend has not written anything since. It only informs: recovery is a manual backend step and nothing is changed here.
export function stalledNotice(state: BackendState | null, nowMs: number): string {
  if (!state) return ''
  const v = state.view
  if (['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIALLY_COMPLETED', 'BLOCKED', 'STOPPED'].includes(v.status)) return ''
  if (v.skillState !== 'IN_PROGRESS' || !v.heartbeatAt || !v.staleAfterSeconds) return ''
  const last = Date.parse(v.heartbeatAt)
  if (!Number.isFinite(last)) return ''
  const idle = Math.floor((nowMs - last) / 1000)
  if (idle < v.staleAfterSeconds) return ''
  return `No progress has been recorded for ${Math.floor(idle / 60)} min: this step may have stalled. You can cancel it, or ask Claude to recover the run (outputs found are inspected first and nothing is deleted).`
}

// After a plugin reload (session.start runs again) the wizard returns to its first screen and drops transient selections and stale content,
// unless a question or a running phase is on screen: a reload must never disturb an active workflow. Saved runs (run.json) are never touched here.
// `linkedEnded`: the run file the wizard is linked to has finished (cancelled, completed, failed...) or can no longer be read. Such a run is history, so a
// reload goes back to the first screen even if the wizard still thought it was working (the run was ended outside the wizard, e.g. from the terminal).
export function viewAfterReload<V extends { phase: string; question: unknown; chrome?: SessionChrome; refreshing?: boolean }, S>(current: V, empty: V, steps: S, linkedEnded = false): V & { steps: S } {
  const busy = current.question !== null || (!linkedEnded && (current.phase === 'working' || current.phase === 'asking'))
  const next = busy ? { ...current, steps } : { ...empty, steps }
  // A Refresh that was running when the plugins reloaded cannot finish: its code was unloaded. Its flag is not carried over, or the button would stay
  // "Refreshing..." and ignore every later press until Claude Code restarts.
  if (next.refreshing) next.refreshing = false
  return withChrome(next, current.chrome)   // a busy run is kept, but never a stale in-flight Chrome check
}

// The Claude in Chrome connection belongs to the session, not to a run, in E2E and Individual Skill alike: a reload, a Refresh or a new run keeps what is
// known about it, so the "Connecting..." indicator is not shown again for every skill, step or phase. A check still in flight ('connecting') is not carried
// over (its answer may never arrive after the reset; the next real attempt sets the state again), and a "not connected" warning that was already shown is
// not announced again (`announce` is cleared), so a reset never repeats a notification.
export type SessionChrome = { state: 'connecting' | 'connected' | 'failed'; note: string; seq: number; announce?: boolean }
export function withChrome<V extends { chrome?: SessionChrome }>(next: V, chrome: SessionChrome | undefined): V {
  if (!chrome || chrome.state === 'connecting') { const { chrome: _drop, ...rest } = next; return rest as V }
  return { ...next, chrome: { state: chrome.state, note: chrome.note, seq: chrome.seq } }
}
// What the wizard draws for the connection: the indicator only during a real attempt, and a lost/refused connection only while it is being announced.
export function chromeLine(chrome: SessionChrome | undefined): 'connecting' | 'failed' | null {
  if (chrome?.state === 'connecting') return 'connecting'
  if (chrome?.state === 'failed' && chrome.announce === true) return 'failed'
  return null
}
// The notice a Refresh leaves (decided 16 Dec 2026): a successful refresh is confirmed once and then cleared (`expires`), whether or not it stopped a running workflow;
// an incomplete refresh is a failure that stays until it is acted on, and still says when it stopped a workflow.
export function refreshOutcome(problem: string, stopped: boolean, okText: string, stoppedText: string): { text: string; kind: 'ok' | 'fail'; expires: boolean } {
  if (problem !== '') return { text: `${stopped ? `${stoppedText} ` : ''}Refresh incomplete.${problem}`, kind: 'fail', expires: false }
  return { text: stopped ? stoppedText : okText, kind: 'ok', expires: true }
}

// An input that is a web link and so may need the browser. Same rule as the backend's resolver.looks_like_url (http(s)://, www., localhost,
// 127.0.0.1); a local path, a folder, pasted text and a file:// link (the local file it names) are never links.
const WEB_LINK = /^(?:https?:\/\/|www\.|(?:localhost|127\.0\.0\.1)(?::\d+)?(?:\/|$))/i
export function inputsMayNeedBrowser(inputs: readonly string[]): boolean {
  return inputs.some(i => i.split(/\s+/).some(t => WEB_LINK.test(t.replace(/^["'<(\[]+|["'>)\],;]+$/g, ''))))
}
// Start (both modes) makes a connection attempt only when an input is a web link AND nothing is known about Chrome yet in this session. Local files
// never need Chrome, so they never raise the check. A live connection is reused; a known failure is not retried by every Start (the next real Chrome
// call the workflow makes is the reconnection attempt, and shows the indicator itself).
export function startNeedsChromeCheck(chrome: SessionChrome | undefined, inputs: readonly string[]): boolean {
  return chrome === undefined && inputsMayNeedBrowser(inputs)
}

// A line of a card is a Button whose text is padded to the card's inner width, so a click anywhere on the row (not only on the words) presses it.
export function padLine(text: string, width: number): string {
  const w = Math.max(1, Math.floor(width))
  return text.length >= w ? text.slice(0, w) : text + ' '.repeat(w - text.length)
}

// Wraps node text into at most `maxLines` rows of at most `width` characters. Unlike wrapText a word longer than a row (a file name) is broken across rows
// instead of cut off; only text that still does not fit ends its last row with an ellipsis.
export function hardWrap(text: string, width: number, maxLines: number): string[] {
  const w = Math.max(3, Math.floor(width))
  const rows: string[] = []
  let line = ''
  for (const word of text.split(/\s+/).filter(x => x !== '')) {
    let rest = word
    while (rest.length > 0) {
      const room = line === '' ? w : w - line.length - 1
      if (rest.length <= room) { line = line === '' ? rest : `${line} ${rest}`; rest = ''; break }
      if (line !== '' && rest.length <= w) { rows.push(line); line = ''; continue }   // the word fits a row of its own: start a new row
      if (line !== '') { rows.push(line); line = '' }
      rows.push(rest.slice(0, w)); rest = rest.slice(w)
    }
  }
  if (line !== '') rows.push(line)
  if (rows.length <= maxLines) return rows
  const kept = rows.slice(0, maxLines)
  const last = kept[maxLines - 1] ?? ''
  kept[maxLines - 1] = `${last.slice(0, Math.max(0, w - 1)).trimEnd()}…`

  return kept
}

// Word-wraps a description into at most `maxLines` rows of at most `width` characters; the last row ends with "..." when text had to be cut.
export function wrapText(text: string, width: number, maxLines: number): string[] {
  const w = Math.max(4, Math.floor(width))
  const out: string[] = []
  let line = ''
  for (const word of text.split(/\s+/).filter(x => x !== '')) {
    const next = line === '' ? word : `${line} ${word}`
    if (next.length <= w) { line = next; continue }
    if (line !== '') out.push(line)
    line = word.length > w ? word.slice(0, w) : word
  }
  if (line !== '') out.push(line)
  if (out.length <= maxLines) return out
  const kept = out.slice(0, maxLines)
  const last = kept[maxLines - 1] ?? ''
  kept[maxLines - 1] = `${last.slice(0, Math.max(0, w - 3)).trimEnd()}...`

  return kept
}


// ---------------------------------------------------------------------------------------------------------------------
// ONE status colour mapping for E2E and Individual: status text, badges, node borders and progress marks all read it.
// Failed/Blocked red, Ready blue, In Progress yellow, Completed green, Skipped purple (a real purple, not magenta). Partially Completed (not in the
// requested list) reads as the Completed family, green; its label says it is partial. Not Started and Cancelled have no colour.
export const SKIPPED_PURPLE = '#a855f7'
export const STATE_COLOR: Record<NodeLabel, string | undefined> = {
  'Not Started': undefined, 'Inputs Added': 'blue', Ready: 'blue', 'In Progress': 'yellow', Completed: 'green', 'Partially Completed': 'green',
  Blocked: 'red', Failed: 'red', Cancelled: undefined, Skipped: SKIPPED_PURPLE,
}
// The workflow header's status word (workflowLabel) in the same colour family as the nodes and steps: in progress and waiting yellow, ready blue,
// completed green, failed/blocked red, skipped purple. Not started, stale, stopped and cancelled have no colour.
export function workflowStatusColor(label: string): string | undefined {
  const l = label.toLowerCase()
  if (l === 'in progress' || l.startsWith('waiting')) return STATE_COLOR['In Progress']
  if (l === 'ready') return STATE_COLOR.Ready
  if (l === 'completed' || l === 'partially completed' || l === 'finished') return STATE_COLOR.Completed
  if (l === 'failed' || l === 'blocked') return STATE_COLOR.Failed
  if (l === 'skipped') return STATE_COLOR.Skipped
  return undefined
}
// The icon tone that matches a status label, so a status icon never shows a colour its status does not have.
export function statusTone(label: NodeLabel): 'neutral' | 'ready' | 'progress' | 'done' | 'skipped' | 'blocked' {
  switch (STATE_COLOR[label]) {
    case 'blue': return 'ready'
    case 'yellow': return 'progress'
    case 'green': return 'done'
    case 'red': return 'blocked'
    case SKIPPED_PURPLE: return 'skipped'
    default: return 'neutral'
  }
}
export function workflowTone(label: string): 'neutral' | 'ready' | 'progress' | 'done' | 'skipped' | 'blocked' {
  switch (workflowStatusColor(label)) {
    case 'blue': return 'ready'
    case 'yellow': return 'progress'
    case 'green': return 'done'
    case 'red': return 'blocked'
    case SKIPPED_PURPLE: return 'skipped'
    default: return 'neutral'
  }
}

// ---------------------------------------------------------------------------------------------------------------------
// Operational milestones of one skill (declared in skills_contract.json, sent in view.milestones). Each row's state comes from a recorded event that
// carries its key (`workflow activity --milestone <key>`), or, for `artifacts` and `approval`, from the backend's own output and approval records.
// A milestone with no evidence stays Not Started: nothing is inferred, no percentage exists.
export type MilestoneRow = { key: string; label: string; state: NodeLabel; detail: string; active: boolean }
export function milestoneFlow(state: BackendState | null, skill: string): MilestoneRow[] {
  const declared = state?.view.milestones?.[skill] ?? []
  const hist = state?.history ?? []
  const rec = state?.skills?.[skill] as ({ approvals?: { approvedBy?: string; confirmed?: boolean }[] } & NonNullable<BackendState['skills']>[string]) | undefined
  const rows: MilestoneRow[] = declared.map(m => {
    let label: NodeLabel = 'Not Started'
    let detail = ''
    if (m.key === 'artifacts') {
      const n = artifactsFor(state, skill).length
      if (n > 0) { label = 'Completed'; detail = `${n} file${n === 1 ? '' : 's'} registered` }
    } else if (m.key === 'approval') {
      const confirmed = (rec?.approvals ?? []).filter(x => x.confirmed)
      if (confirmed.length > 0) { label = 'Completed'; detail = 'Approved' }
      else if (state?.view.approvalRequest && state.view.currentSkill === skill) { label = 'In Progress'; detail = 'Waiting for your approval' }
    } else {
      const ev = [...hist].reverse().find(h => h.event === 'activity' && h.skill === skill && (h as unknown as { milestone?: string }).milestone === m.key) as unknown as { status?: string; description?: string; error?: string } | undefined
      if (ev) {
        label = ev.status === 'completed' ? 'Completed' : ev.status === 'failed' ? 'Failed' : 'In Progress'
        detail = ev.status === 'failed' && ev.error ? `${ev.description ?? ''} - ${ev.error}` : (ev.description ?? '')
      }
    }
    // A skill that has COMPLETED never leaves a step it did not need looking as if it were still to come: no evidence means it was not needed in this run.
    if (label === 'Not Started' && (state?.view.progress?.[skill] === 'COMPLETED' || state?.view.progress?.[skill] === 'PARTIALLY_COMPLETED')) {
      label = 'Skipped'
      detail = m.key === 'approval' ? 'No approval requested' : 'Not needed in this run'
    }
    return { key: m.key, label: m.label, state: label, detail, active: label === 'In Progress' || label === 'Failed' }
  })
  return rows
}

// ---------------------------------------------------------------------------------------------------------------------
// Automatic drill-down. The skill to show open is derived from the backend state only:
//   a failed/blocked current skill stays open (never silently advanced past) > the running or waiting skill > the next skill not started yet > none.
// A completed skill is therefore no longer the focus (its details close) and the next applicable skill takes the highlight. A manual pick holds only
// while the automatic target is unchanged; the next real transition (a skill starting, ending or failing) takes over again.
// The Next-step gate (Go Ahead / Skip) is asked BEFORE the flow moves into the next skill. While that gate is open for a skill that has not begun, the flow
// stays on the skill that just finished: its card stays open and holds the question, and the next skill is not entered (no card, no steps) until the answer.
// Returns that finished skill, or '' when no such gate is open (or the gate is for the first skill, which has nothing before it).
const GATE_WORD = /^(go ahead|skip|finish|cancel|stop)\b/i
export function isGatePrompt(p: BackendView['prompt'] | null | undefined): boolean {
  if (!p) return false
  if (p.kind !== undefined) return p.kind === 'gate'
  return p.options.length > 0 && p.options.every(o => GATE_WORD.test(String(o).trim()))
}
// The skill a Next-step gate is open for, while that skill has not begun ('' otherwise). A run written before the backend kept such a skill NOT_STARTED
// recorded it as WAITING_FOR_USER: without a `begin` event it has still not been entered, so it is treated the same way.
export function gatedSkill(state: BackendState | null): string {
  const cur = state?.view.currentSkill ?? ''
  const st = state?.view.progress?.[cur] ?? ''
  if (!isGatePrompt(state?.view.prompt) || cur === '') return ''
  if (['NOT_STARTED', 'READY'].includes(st)) return cur
  const begun = (state?.history ?? []).some(h => h.event === 'begin' && h.skill === cur)
  return st === 'WAITING_FOR_USER' && !begun ? cur : ''
}
export function gateHost(state: BackendState | null, order: string[]): string {
  const cur = gatedSkill(state)
  const prog = state?.view.progress ?? {}
  if (cur === '') return ''
  const before = order.slice(0, Math.max(0, order.indexOf(cur))).reverse()
  return before.find(id => ['COMPLETED', 'PARTIALLY_COMPLETED', 'SKIPPED'].includes(prog[id] ?? '')) ?? ''
}
// The skill whose card shows the pending question: the gate's host while a Next-step gate is open, otherwise the skill that asked.
export function questionHost(state: BackendState | null, order: string[]): string {
  return gateHost(state, order) || (state?.view.currentSkill ?? '')
}
export function drillFocus(state: BackendState | null, order: string[]): string {
  const host = gateHost(state, order)
  if (host !== '') return host
  const prog = state?.view.progress ?? {}
  const cur = state?.view.currentSkill ?? ''
  if (cur !== '' && order.includes(cur) && (prog[cur] === 'FAILED' || prog[cur] === 'BLOCKED')) return cur
  const live = order.find(id => prog[id] === 'IN_PROGRESS' || prog[id] === 'WAITING_FOR_USER')
  if (live) return live
  const stuck = [...order].reverse().find(id => prog[id] === 'FAILED' || prog[id] === 'BLOCKED')   // nothing is running: the latest failed/blocked skill stays open, the run is not shown as having moved on
  if (stuck) return stuck
  return order.find(id => prog[id] === 'NOT_STARTED' || prog[id] === 'READY') ?? ''
}
export const effectiveFocus = (manual: string, manualFor: string, auto: string): string => (manual !== '' && manualFor === auto ? manual : auto)

// ---------------------------------------------------------------------------------------------------------------------
// The whole workflow as a flowchart model, for any viewer (the Editor-area view reads it through hooks/flow-cli.mjs; the terminal pane draws from the same
// functions). Every field comes from the backend record: skill states, declared milestones with the events that carry their key, registered outputs.
// `open` follows the automatic drill-down (running/waiting, failed or blocked stays open; a completed skill is closed and its outputs listed);
// `manualOpen` lets a viewer expand or collapse any skill by hand.
export type FlowNode = {
  id: string; label: string; purpose: string; requires: string; state: NodeLabel; color: string | null; reason: string; focus: boolean; open: boolean
  milestones: MilestoneRow[]; steps: SkillStep[]; status: string; outputs: ShownArtifact[]; canRunChild: boolean
}
export type FlowModel = { status: string; mode: string; runId: string; focus: string; question: string | null; approval: string | null; parent: string; children: number; inputs: string[]; nodes: FlowNode[] }
export function flowModel(state: BackendState | null, manualOpen: string[] = [], manualClosed: string[] = []): FlowModel {
  const order = state?.order ?? Object.keys(state?.view.progress ?? {})
  const focus = drillFocus(state, order)
  const live = ['IN_PROGRESS', 'WAITING_FOR_USER']
  const idle = !live.includes(state?.view.status ?? '') && !order.some(id => live.includes(state?.view.progress[id] ?? ''))
  const nodes: FlowNode[] = order.map(id => {
    const info = SKILLS.find(s => s.id === id)
    const nd = nodeInfo(id, state)
    const open = (id === focus || manualOpen.includes(id)) && !manualClosed.includes(id)
    return {
      id, label: info ? wizardLabel(info) : id, purpose: info?.purpose ?? '', requires: info?.requires ?? '', state: nd.label, color: STATE_COLOR[nd.label] ?? null, reason: nd.reason,
      focus: id === focus, open, milestones: open && nd.label !== 'Completed' ? milestoneFlow(state, id) : [], steps: open && nd.label !== 'Completed' && nd.label !== 'Partially Completed' ? skillSteps(state, id) : [], status: skillStatusWord(nd.label), outputs: artifactsFor(state, id),
      canRunChild: !!state && state.mode !== 'individual' && idle && ['Completed', 'Failed', 'Blocked', 'Skipped', 'Cancelled', 'Not Started'].includes(nd.label),
    }
  })
  return { status: state?.view.status ?? '', mode: state?.mode ?? 'e2e', runId: (state?.view as unknown as { runId?: string })?.runId ?? '', focus,
    question: state?.view.prompt?.text ?? null, approval: state?.view.approvalRequest ?? null, parent: state?.parent?.file ?? '', children: (state?.children ?? []).length, inputs: resultSummary(state).inputs, nodes }
}

// ---------------------------------------------------------------------------------------------------------------------
// Presentation of backend facts. Nothing here decides anything: the backend validated the inputs, owns the capability list and says which failure may be retried.

// Skills the Retry button applies to: only what the backend lists as a temporary failure (a permanent failure is a result, not retried).
export function retryableSkills(view: BackendView | null | undefined): string[] {
  return Array.isArray(view?.retryable) ? (view?.retryable ?? []) : []
}

// The capability options for ONE skill execution: exactly the contract's list, never another skill's and never an option the contract does not name. `chosen` is its own answer.
export function capabilityFor(view: BackendView | null | undefined, skill: string | null | undefined): { options: string[]; chosen: string | null } | null {
  const c = skill ? view?.capabilities?.[skill] : undefined
  if (!c || !Array.isArray(c.options) || c.options.length === 0) return null

  return { options: c.options.map(o => o.label), chosen: c.chosen ? (c.options.find(o => o.key === c.chosen)?.label ?? c.chosen) : null }
}

// The input-validation result as ONE short line: what is wrong and what to do about it, or that all is well. Details stay in the run record and the report.
export function validationLines(view: BackendView | null | undefined): string[] {
  const v = view?.inputValidation
  if (!v) return []
  const short = (s: string) => (s.length > 40 ? `${s.slice(0, 39)}…` : s)
  const name = (i: { name?: string; id?: string }) => short(i.name ?? i.id ?? 'input')
  const login = v.inputs.filter(i => i.state === 'login required')
  if (login.length > 0) return [`Sign in to ${name(login[0]!)} in the Claude in Chrome tab, then press Refresh.`]
  const browser = v.inputs.filter(i => i.state === 'browser needed')
  if (browser.length > 0) return [`Connect the Claude in Chrome extension so ${name(browser[0]!)} can be read, then press Refresh.`]
  const bad = v.inputs.find(i => i.state === 'invalid')
  if (bad) return [`${name(bad)}: ${short(bad.problems[0] ?? 'cannot be used')}`]

  return []   // ready inputs need no line: the Steps list already says "Inputs validated"
}

// The skill card's warnings, at most TWO short lines: the blocker first (what stops approval), then one line that counts the rest.
// The full wording stays in the run report; the pane never lists every warning.
const BLOCKER_RX = /not available|cannot be approved|cannot|refused|blocked|blocks/i
export function warningSummary(warnings: readonly string[] | null | undefined): { text: string; blocker: boolean }[] {
  const ws = (warnings ?? []).map(w => String(w).replace(/\s+/g, ' ').trim()).filter(w => w !== '')
  if (ws.length === 0) return []
  const shorten = (w: string) => {
    const tail = w.includes(': ') ? w.slice(w.indexOf(': ') + 2) : w            // "Approve is not available for this file yet: 155 of 185 stories ..." -> the fact itself
    const core = tail.split(/\s\(|;\s/)[0]!.replace(/\[MISSING\]\s*/g, 'open ').replace(/[.\s]+$/, '')
    return truncate(core, 90)
  }
  const blockerAt = ws.findIndex(w => BLOCKER_RX.test(w))
  const out: { text: string; blocker: boolean }[] = []
  if (blockerAt >= 0) out.push({ text: `Cannot be approved yet: ${shorten(ws[blockerAt]!)}.`, blocker: true })
  const rest = ws.filter((_, i) => i !== blockerAt)
  if (rest.length === 1 && out.length === 0) out.push({ text: `Warning: ${shorten(rest[0]!)}.`, blocker: false })
  else if (rest.length > 0) out.push({ text: `${rest.length} warning${rest.length === 1 ? '' : 's'} to check before approving (details in the run report).`, blocker: false })
  return out
}



// ---------------------------------------------------------------------------------------------------------------------
// The backend is the authority on whether a question is open. These two pure decisions take the backend's snapshot (read from the run record) and the question the pane
// is holding, and say what the pane may do: it never decides from its own copy.
export type BackendSnapshot = { ok: boolean; prompt: BackendView['prompt'] | null; status: string }
export type ResumeDecision = { action: 'send' | 'closed' | 'replaced' | 'unreadable' | 'none'; text: string }
// The question the pane holds: a registered question's pane id is the backend question id plus '#<index>' (questionKey); an unregistered one has no backend id.
export type ShownQuestion = { id?: string; registered?: boolean; backendId?: string | null }
const backendIdOf = (q: ShownQuestion): string | null => q.backendId ?? (q.registered && q.id ? q.id.replace(/#\d+$/, '') : null)
const ENDED_RUN = ['COMPLETED', 'PARTIALLY_COMPLETED', 'FAILED', 'BLOCKED', 'CANCELLED', 'STOPPED']
export function resumeDecision(shown: ShownQuestion | null | undefined, snap: BackendSnapshot | null | undefined): ResumeDecision {
  if (!shown) return { action: 'none', text: 'There is no question to resume.' }
  if (!snap || !snap.ok) return { action: 'unreadable', text: 'The workflow record could not be read, so the question was not asked again. Press Refresh and try again.' }
  if (ENDED_RUN.includes(snap.status)) return { action: 'closed', text: `This run has ended (${snap.status.toLowerCase().replace(/_/g, ' ')}): there is nothing to resume.` }
  if (!snap.prompt) return { action: 'closed', text: 'That question is no longer open: the workflow has already recorded it as answered, skipped or closed.' }
  const own = backendIdOf(shown)
  if (own && snap.prompt.questionId && own !== snap.prompt.questionId) return { action: 'replaced', text: 'The workflow is now asking a different question. It will appear here.' }

  return { action: 'send', text: '' }
}

// A timeout is reported to the backend only for the question the backend still holds open: the prompt id to report, or null.
export function timeoutTarget(shown: ShownQuestion | null | undefined, snap: BackendSnapshot | null | undefined): string | null {
  if (!shown || !snap || !snap.ok || !snap.prompt || ENDED_RUN.includes(snap.status)) return null
  const own = backendIdOf(shown)
  if (own && snap.prompt.questionId && own !== snap.prompt.questionId) return null

  return snap.prompt.id
}


// The traceability reconciliation result, as the backend reports it, in one short line plus actionable details. The pane never computes or repairs it: a missing result is
// "not performed", never success. States: reconciled / partial / failed / blocked / not performed.
export type TraceLine = { state: 'ok' | 'partial' | 'failed' | 'blocked' | 'not-performed'; text: string; details: string[] }
export function traceabilityLine(view: BackendView | null | undefined): TraceLine {
  const t = view?.traceability
  const file = t?.file ? t.file.split(/[\\/]/).pop() ?? '' : ''
  const where = [t?.runId ? `run ${t.runId}` : '', file, t?.artifacts ? `${t.artifacts} artifact${t.artifacts === 1 ? '' : 's'}` : ''].filter(Boolean).join(' · ')
  if (!t || !t.status) return { state: 'not-performed', text: 'Traceability: not performed yet (it starts when two skills with output have completed).', details: [] }
  const details = [...(t.detail ?? []), ...(where ? [where] : [])]
  switch (t.status) {
    case 'OK': return { state: 'ok', text: `Traceability reconciled${t.revision ? ` (revision ${t.revision})` : ''}.`, details: [...(t.summary ? [t.summary] : []), ...details] }
    case 'PARTIAL': return { state: 'partial', text: 'Traceability partly reconciled: some references could not be resolved.', details: [...(t.summary ? [t.summary] : []), ...details] }
    case 'BLOCKED': return { state: 'blocked', text: 'Traceability blocked: no completed output could be read.', details: details }
    case 'FAILED': return { state: 'failed', text: `Traceability reconciliation FAILED${t.error ? `: ${t.error}` : ''}. Ask the assistant to retry it.`, details: [...details, 'The outputs of the completed skills are unchanged.'] }
    default: return { state: 'failed', text: `Traceability status not recognised (${t.status}).`, details }
  }
}

// ---- which Python runs the backend (WZ-003) ---------------------------------------------------------------------------------------------------------------
// `python` can exist and still not run Python: the Windows Store alias stub, a missing runtime behind `py`, a broken install. A spawn that does not throw proves nothing, so each candidate is PROBED once
// and the first one that really prints its major version 3 is used.
export const PYTHON_CANDIDATES: readonly (readonly string[])[] = [['python'], ['py', '-3']]
export const PYTHON_PROBE: readonly string[] = ['-c', 'import sys;print(sys.version_info[0])']
/** True only when the probe shows a working Python 3: exit code 0 and the output `3`. A launcher stub (exit 9009 or no output), a missing runtime (103) or a broken install all fail it. */
export function pythonProbeOk(r: { exitCode: number; stdout: string } | undefined): boolean {
  return r !== undefined && r.exitCode === 0 && r.stdout.trim() === '3'
}
