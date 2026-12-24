export type PaneRow = { n: string; marker: string; label: string; name: string }

export type PaneOption = { label: string; description: string }

// One backend question exactly as the E2E skill's AskUserQuestion call produced it.
export type PaneQuestion = {
  id: string // unique per asked question; a decision for any other id is stale and ignored
  header: string
  text: string
  kind: 'choice' | 'text' | 'number'
  multiSelect: boolean
  approval: boolean // a formal approval question: the pane shows Approve / Keep as draft / Cancel; no name is asked for (the backend records the session user)
  options: PaneOption[]
  index: number // 0-based position inside the AskUserQuestion call
  total: number
  askedAt?: number // epoch ms the question was first shown: the pane shows how long it has been waiting; kept when the same question is asked again
  timedOut?: boolean // the wait limit passed with no answer: the question STAYS open (never discarded) and the person can Resume
  auth?: boolean // the backend's prompt is an authentication wait: no free-text box (never collect passwords, OTPs or tokens); the only way on is Resume
  registered?: boolean // the backend has this question open (its text, options and id are what is shown); false = the model asked it without registering it with the workflow
  checkpoint?: boolean // the backend's prompt is the Chrome checkpoint of input retrieval: Resume / Skip / Cancel only, no free-text box, no phase line
  details?: string[] // why the checkpoint was raised: each input that can only be read in the browser (from the backend's prompt)
}

// What the person decided in the pane. The waiting backend hook consumes it once.
export type PaneDecision = {
  id: string
  kind: 'answer' | 'cancel' | 'control' // 'control': Skip or Finish acted on the workflow itself; it is never an answer to the question
  value: string
  approved?: boolean // set only by an explicit Approve press; the answer value is then 'Approve'
}

// One wizard question and the answer the person submitted. `confirmed` flips only once the backend
// is observed to have continued (it asked its next question or finished its turn).
export type PaneHistory = { id: string; header: string; question: string; answer: string; confirmed: boolean }

// Set only after a control press; cleared once the backend's workflow file shows the matching event.
export type PaneSent = { control: 'go_ahead' | 'skip' | 'finish' | 'cancel'; baseRev: number; baseSeq: number }

export type PaneStep = { n: string; skill: string; optional: string; needs: string }

export type PaneView = {
  title: string
  rows: PaneRow[]
  steps: PaneStep[] // read from the E2E skill's own phase table; empty when it cannot be read
  // idle: no run seen. working: the backend turn is running. asking: backend waits on `question`.
  // failed: the pane could not complete an interaction (see `error`). ended: the backend turn finished (the pane does not claim the pipeline completed).
  phase: 'idle' | 'working' | 'asking' | 'ended' | 'failed'
  runGen?: number // the wizard's run identity: Refresh Plugin starts a new run by moving to the next one (older saved views have none = 0)
  question: PaneQuestion | null
  picked: string[] // multi-select toggles for the current question
  submitting: boolean // a press was accepted (double-click guard); not shown as sent
  mode: 'none' | 'e2e' | 'specific' // welcome-screen choice: the end-to-end workflow, or individually chosen skills (the skill list is shown only for 'specific')
  notice: string // what the last Refresh Plugin press actually did (and did not do); '' until pressed
  noticeKind: '' | 'ok' | 'warn' | 'fail' // how the notice is drawn: done, needs attention (a run is active), or could not be done
  noticeFor?: string // the backend's current skill when the notice was set ('' = none); kept for older saved views, no longer used for drawing
  noticeSeen?: { text: string; ctx: string } // where the notice was first drawn (mode, chosen skill, run, current skill). Once the wizard moves anywhere else the notice is cleared for good, so it is shown once and never repeated under later skills
  refreshing: boolean // a Refresh Plugin press is in progress; further presses are ignored until it ends (idempotent)
  refreshSeq: number // bumped by every accepted refresh; an older refresh can never overwrite the notice of a newer one
  focusSkill: string // E2E flow: the phase whose details are open ('' = none); display only, never starts anything
  focusManualFor?: string // the automatic drill-down target a manual expand/collapse overrode; the manual choice holds only while that target is unchanged
  checkpointDetails?: boolean // the Chrome checkpoint's "Show details" section is open
  detailsOpen?: boolean // the open phase card also shows its secondary details (prerequisites, inputs, result...); compact by default; optional so saved views still read
  selected: string[] // skills ticked on the welcome screen; only a hint to the coordinator, which still confirms inputs and prerequisites
  sent: boolean // true only once the decision was written to state
  status: string
  answer: string
  error: string
  turnId: string
  // True once the E2E skill has been invoked in this session; only then does the pane answer
  // AskUserQuestion. Any other skill's questions keep the normal terminal dialog.
  engaged: boolean
  history: PaneHistory[]
  // Path of the backend workflow file (learned from the coordinator's own qa_core.py workflow calls). The pane reads it; it never writes it.
  workflowFile: string
  parentRun?: string // set while a linked child run (Run this skill) is being set up or shown: the E2E run.json it came from; '' otherwise
  sentControl: PaneSent | null
  resultNote: string // what the last Open Report / Copy Path press did; '' until pressed
  inputsOpen: boolean // the Inputs step is shown (after Start, before anything runs)
  inputKind: '' | 'folder' | 'files' | 'other' // where the inputs come from
  inputText: string // typed paths or links
  tick: number // bumped after every backend call so the pane re-reads the run file
  review: boolean // the discovered-files review (Current project folder) is shown
  found: PaneFile[] // what discovery found (read-only listing)
  picks: string[] // paths the user selected as inputs
  versionPicks: Record<string, string> // authoritative version chosen per group of versions
  findNote: string // short message about the listing
  formats?: string[] // extra output formats the user ticked (default: none = JSON and run report only)
  formatsOther?: string // other output formats typed by the user
  sessionLoaded?: boolean // set once the plugin has loaded in this session: a later session.start is a plugin reload, not a launch (shows "Refresh successful")
  staleRun?: { file: string; idleSeconds: number; currentSkill: string | null; reason?: string | null } | null // a run left open and untouched past the inactivity limit (the backend's call): the first screen offers Resume Previous Run or Start Fresh
  chrome?: PaneChrome // live Claude in Chrome connection status for the current run; absent before any run (older saved views have none)
}

// Live Claude in Chrome status, shown in the wizard from the moment a workflow or individual skill starts.
// connecting: the connection check (or a backend browser call) is in flight. connected: Chrome answered. failed: Chrome did not answer or refused (`note` says why).
// seq: one per connection attempt, so a late answer from an earlier attempt never overwrites the current one. announce: a fresh "not connected" result is
// being shown; cleared after a few seconds and on any reset, so the warning is never repeated for later skills, steps or runs.
export type PaneChrome = { state: 'connecting' | 'connected' | 'failed'; note: string; seq: number; announce?: boolean }


export type PaneFile = { path: string; name: string; kind: string; group: string }

declare module 'claude-code' {
  interface PluginState {
    'qa-pipeline': { view: Shaped<PaneView> }
  }
}
