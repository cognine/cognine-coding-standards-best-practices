// Vector icons for the wizard pane. Pure strings (no SDK imports) so they can be unit-tested with plain Node.
//
// The plugin SDK has no icon table (no ThemeIcon / codicons). Its `Svg` element, drawn by the desktop, VS Code and mobile
// surfaces, is the supported way to draw an icon or a connector; the terminal surface draws nothing for `Svg`, so the pane
// uses words and borders there (see register.tsx). Colours are explicit (an SVG shown as an image cannot inherit the text
// colour); tones follow the pane's rules: neutral for normal states, blue for selection and activity, red only for blocked
// or failed. The workflow nodes are not icons: they are bordered text cards (register.tsx), identical on every surface.
export type IconName =
  | 'workflow' | 'skill' | 'radio-on' | 'radio-off' | 'refresh'
  | 'pending' | 'in-progress' | 'completed' | 'failed' | 'skipped' | 'blocked' | 'stopped'
// Status tones follow the one status colour mapping (wizard-model STATE_COLOR): ready blue, progress yellow, done green, skipped purple, blocked red.
export type IconTone = 'neutral' | 'active' | 'blocked' | 'ready' | 'progress' | 'done' | 'skipped'

export const TONE_COLOR: Record<IconTone, string> = {
  neutral: '#8b949e', active: '#3b82f6', blocked: '#ef4444', ready: '#3b82f6', progress: '#eab308', done: '#22c55e', skipped: '#a855f7',
}

const body = (name: IconName, c: string): string => {
  switch (name) {
    case 'workflow': return `<circle cx="3" cy="8" r="2"/><circle cx="13" cy="3.5" r="2"/><circle cx="13" cy="12.5" r="2"/><path d="M5 8h2.5l3.5-3.5M7.5 8l3.5 3.5"/>`
    case 'skill': return `<path d="M9 1.5L3.5 9h4l-.5 5.5L12.5 7h-4z"/>`
    case 'radio-off': return `<circle cx="8" cy="8" r="5.5"/>`
    case 'radio-on': return `<circle cx="8" cy="8" r="5.5"/><circle cx="8" cy="8" r="2.5" fill="${c}"/>`
    case 'refresh': return `<path d="M13 8a5 5 0 1 1-1.6-3.7"/><path d="M13 2.5v3h-3"/>`
    case 'pending': return `<circle cx="8" cy="8" r="5.5"/>`
    case 'in-progress': return `<circle cx="8" cy="8" r="5.5"/><path d="M8 2.5a5.5 5.5 0 0 1 0 11z" fill="${c}"/>`
    case 'completed': return `<circle cx="8" cy="8" r="5.5"/><path d="M5.5 8l2 2 3-4"/>`
    case 'failed': return `<circle cx="8" cy="8" r="5.5"/><path d="M6 6l4 4M10 6l-4 4"/>`
    case 'skipped': return `<circle cx="8" cy="8" r="5.5"/><path d="M6 6l2 2-2 2M9 6l2 2-2 2"/>`
    case 'blocked': return `<circle cx="8" cy="8" r="5.5"/><path d="M4.2 11.8l7.6-7.6"/>`
    case 'stopped': return `<circle cx="8" cy="8" r="5.5"/><rect x="6" y="6" width="4" height="4" fill="${c}"/>`
  }
}

const open = (w: number, h: number, c: string): string =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" fill="none" stroke="${c}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">`

export function icon(name: IconName, tone: IconTone = 'neutral'): string {
  const c = TONE_COLOR[tone]

  return `${open(16, 16, c)}${body(name, c)}</svg>`
}

export const ICON_NAMES: IconName[] = [
  'workflow', 'skill', 'radio-on', 'radio-off', 'refresh',
  'pending', 'in-progress', 'completed', 'failed', 'skipped', 'blocked', 'stopped',
]
