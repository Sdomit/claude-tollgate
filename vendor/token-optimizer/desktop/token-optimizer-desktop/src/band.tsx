import type { Elements } from 'claude-code'
import { dashboardStatus } from './actions.ts'
import { LIGHT, type Palette } from './clawd.ts'
import type { Snapshot } from './contracts.ts'
import { savingsRetryNote, type FormatOptions } from './format.ts'
import { ICON_ALT, iconSvg, type IconName } from './icons.ts'
import { QUALITY_FLOOR, sentence, type ActionId, type Run } from './ladder.ts'
import { cards, marks, row, savingsPill, type Card, type Mark, type MarkTone, type SavingsPill } from './marks.ts'
import { slimSide } from './size.ts'

export type Desktop = Elements['desktop']
type Tones = { good: string; caution: string; bad: string; cold: string; ink: string; track: string; card: string; line: string }

/** The design page's tone colours (light; each picture follows dark mode itself, see DARK_STYLE). */
export function tonesFor(p: Palette): Tones {
  return { good: '#2f9e55', caution: '#c98a1b', bad: p.bad, cold: p.cold, ink: p.ink, track: '#d9d6cd', card: p.card, line: '#e2dfd6' }
}

// ---- drawing ----

const HEX = /^#[0-9a-f]{6}$/i
/** `hex` moved toward `to` by `w` (0 to 1); a colour that is not `#rrggbb` comes back as it is. */
function mix(hex: string, to: string, w: number): string {
  if (!HEX.test(hex) || !HEX.test(to)) return hex
  const a = parseInt(hex.slice(1), 16)
  const b = parseInt(to.slice(1), 16)
  return '#' + [16, 8, 0].map(s => Math.round(((a >> s) & 255) * (1 - w) + ((b >> s) & 255) * w).toString(16).padStart(2, '0')).join('')
}
/** `#rrggbb` with an alpha, for a tint that reads on the app's light and dark grounds alike. */
const alpha = (hex: string, a: number): string => (HEX.test(hex) ? hex + Math.round(a * 255).toString(16).padStart(2, '0') : hex)

/**
 * The glass card the band sits on: the prompt's own edge colour and a faint neutral tint. The desktop gives
 * the band no light/dark signal, so the fill is a grey that lifts a dark ground as much as it shades a light one.
 */
const GLASS = { borderStyle: 'round', borderColor: 'promptBorder', backgroundColor: '#7878800f', paddingY: 0.5 } as const
/** The drop shadow under the main action (the app draws it black in light mode, light in dark). */
const SHADOW = '#0000004d'

/**
 * The ring lit from the upper left: the arc runs from a lighter tint to its full colour, and one soft
 * reflection sits on the ring. `id` names the gradient, unique per mark in case pictures share a page.
 */
const ring = (p: number, color: string, track: string, cold: boolean, id: string): string => {
  const c = 2 * Math.PI * 7
  const bg = cold ? `stroke="${color}" stroke-dasharray="2.2 2.2"` : `class="t" stroke="${track}"`
  return (
    `<circle cx="10" cy="10" r="7" fill="none" stroke-width="3.2" ${bg}/>` +
    (p > 0
      ? `<defs><linearGradient id="${id}" x1="1" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${mix(color, '#ffffff', 0.42)}"/><stop offset="1" stop-color="${color}"/></linearGradient></defs>` +
        `<circle cx="10" cy="10" r="7" fill="none" stroke-width="3.2" stroke="url(#${id})" stroke-linecap="round" stroke-dasharray="${((c * p) / 100).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 10 10)"/>`
      : '') +
    (cold ? '' : '<path d="M3.94 6.5A7 7 0 0 1 7.04 3.66" fill="none" stroke="#ffffff" stroke-opacity="0.5" stroke-width="1.1" stroke-linecap="round"/>')
  )
}

/** A grade tile with depth: a top-lit gradient, a sheen over its upper part and a fine inner edge. */
const tile = (color: string, id: string): string =>
  `<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${mix(color, '#ffffff', 0.28)}"/><stop offset="1" stop-color="${mix(color, '#000000', 0.1)}"/></linearGradient></defs>` +
  `<rect x="1" y="1" width="18" height="18" rx="5" fill="url(#${id})"/>` +
  '<path d="M1 6a5 5 0 0 1 5-5h8a5 5 0 0 1 5 5v1.6c-5.4 1.9-12.6 1.9-18 0z" fill="#ffffff" fill-opacity="0.24"/>' +
  '<rect x="1.5" y="1.5" width="17" height="17" rx="4.5" fill="none" stroke="#ffffff" stroke-opacity="0.28"/>'

/**
 * The desktop gives the band no light/dark signal (the config's theme is the
 * terminal's), so the marks and icons follow the app's own appearance through their
 * colour-scheme query; the drawn colours are the light ones, the fallback.
 * Classes: k = ink stroke, kf = ink fill, t = track stroke, tf = track fill.
 */
const DARK_STYLE = '<style>@media (prefers-color-scheme: dark){.k{stroke:#f3f1ea}.kf{fill:#f3f1ea}.t{stroke:#4b4a46}.tf{fill:#4b4a46}}</style>'

function themed(svg: string, rootClass?: string): string {
  const open = svg.indexOf('>') + 1
  const head = rootClass ? svg.slice(0, open - 1).replace('<svg ', `<svg class="${rootClass}" `) + '>' : svg.slice(0, open)
  return head + DARK_STYLE + svg.slice(open)
}

const esc = (v: string): string => v.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

/** A mark's ring or grade badge, as the artifact draws it: the colour lives here, the text stays ink. */
function markSvg(mark: Mark, t: Tones): string {
  const color = toneColor(mark.tone, t)
  const id = `to-${mark.id}`
  const right =
    mark.badge !== undefined
      ? (mark.tone === 'none' ? `<rect x="1" y="1" width="18" height="18" rx="5" class="tf" fill="${t.track}"/>` : tile(color, id)) +
        `<text x="10" y="14" text-anchor="middle" font-family="system-ui, sans-serif" font-size="11.5" font-weight="700" fill="${t.card}">${esc(mark.badge)}</text>`
      : ring(mark.ringPercent ?? 0, color, t.track, mark.tone === 'cold', id)
  return themed(`<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20" role="img" aria-label="${esc(mark.alt)}"><title>${esc(mark.alt)}</title>${right}</svg>`)
}

function toneColor(tone: MarkTone, t: Tones): string {
  return tone === 'none' ? t.track : t[tone]
}

/** `inCard`: a loss keeps its bold but takes the card's own text colour, since the app paints the card's fill. */
function runsOf(D: Desktop, runs: Run[], t: Tones, inCard = false) {
  const { Text } = D
  return runs.map(r => (r.lose ? <Text bold color={inCard ? undefined : t.bad}>{r.text}</Text> : r.strong ? <Text bold>{r.text}</Text> : r.text))
}

function icon(D: Desktop, name: IconName, color: string, alt?: string) {
  const { Svg } = D
  const label = alt ?? ICON_ALT[name]
  const svg = iconSvg(name, color, { alt: label })
  return <Svg source={color === LIGHT.ink ? themed(svg, 'k') : svg} alt={label} width={16} height={16} />
}

export type Model = {
  snap: Snapshot
  tones: Tones
  sheetOpen: boolean
  /** The marks' hover cards; off, the marks are plain (the engine has no hover delay, so this is the only way to quiet them). */
  hoverCards?: boolean
  /** The green savings chip on the title row; TOKEN_OPTIMIZER_STATUS_BAR_SAVINGS=0 hides it. */
  showSavingsChip?: boolean
  savingsReason: string | null
  keepwarmNote: string | null
  savingsComputedAt: number | null
  savingsRefreshFailed: boolean
  /** Keep warm can run now (the one guard): only then does the row offer it. */
  canWarm: boolean
  /** Tollgate's auto-cleanup switch in the unfolded row: on, off, or null to hide it (Tollgate not installed). */
  autoCleanup?: boolean | null
  /** Clawd's pictures, bottom first: the previous pose stays beneath a new one while it fades in. */
  clawd: ClawdLayer[]
  /** The soft glows under the savings chip and the main action. Off when the band shares its row with another mod's, since a tree holding another's drawing refuses a blur. */
  glow?: boolean
}

export type ClawdLayer = { key: string; source: string; alt: string }
export type Handlers = { act: (id: ActionId) => void; dashboard: () => void; details: () => void; size: () => void; autoCleanup?: () => void }

/**
 * A soft shadow or glow under a control, offset down so it reads as depth: a blurred fill placed first, the
 * control drawn sharp over it. Where the app draws no blur (reduced transparency, no GPU) it stays a faint tint.
 */
function glowUnder(D: Desktop, fill: string) {
  const { Box } = D
  return <Box position="absolute" top={0.45} bottom={-0.25} left={1} right={1} blur={1} backgroundColor={fill} />
}

/** The green savings chip right after the sentence: the shared headline's own words, a press opens the dashboard like `Dashboard ↗` does. */
function savingsChip(D: Desktop, pill: SavingsPill, t: Tones, on: Handlers, glow = false) {
  const { Box, Button, Text } = D
  return (
    <Box position="relative" flexDirection="row" alignItems="center" columnGap={1} flexShrink={1} paddingX={1} borderStyle="round" borderColor={alpha(t.good, 0.45)} backgroundColor={alpha(t.good, 0.1)}>
      {glow ? glowUnder(D, alpha(t.good, 0.22)) : ''}
      {icon(D, 'saved', t.good)}
      {/* In a narrow window the words wrap inside the outline instead of running off the edge (#356). */}
      <Button key="savings-pill" plain label={`${pill.text} ↗`} onPress={() => on.dashboard()}>
        <Text wrap="wrap">{`${pill.text} ↗`}</Text>
      </Button>
    </Box>
  )
}

/** The five marks with their hover cards: one line while it fits; in a narrow window whole marks move to a second line, a mark never breaks (#356). A second-line mark's card opens over the first line while pointed at. `Dashboard ↗` caps the row; `status` is the slim band's dashboard progress, which has no sentence line to carry it. */
function markRow(D: Desktop, markList: Mark[], cardList: Card[], t: Tones, on: Handlers, status: string | null = null) {
  const { Box, Text, Svg, Button } = D
  return (
    <Box flexDirection="row" flexWrap="wrap" columnGap={3} rowGap={1}>
      {markList.map((mark, i) => (
        <Box key={`mark-${mark.id}`} position="relative" flexDirection="row" alignItems="center" columnGap={1} flexShrink={0}>
          <Svg source={markSvg(mark, t)} alt={mark.alt} width={20} height={20} />
          <Text weight="semibold" tabular>{mark.value}</Text>
          {/* Always labelled: without the word, nobody knows which number is which. */}
          <Text>{mark.label}</Text>
          {(() => {
            // Matched by id, not position: a missing limit never shifts a card under the wrong mark.
            const card = cardList.find(c => c.id === mark.id)
            return card ? cardBox(D, card, i, t, on) : ''
          })()}
        </Box>
      ))}
      <Box flexDirection="row" alignItems="center" columnGap={1} flexShrink={0}>
        {status !== null ? (
          <Box key="dashboard-status">
            <Text>{status}</Text>
          </Box>
        ) : (
          ''
        )}
        <Button key="dashboard" plain label="Dashboard ↗" onPress={() => on.dashboard()} />
      </Box>
    </Box>
  )
}

function cardBox(D: Desktop, card: Card, index: number, t: Tones, on: Handlers) {
  const { Box, Text, Button } = D
  const side = index < 2 ? { left: 0 } : { right: 0 }
  return (
    <Box
      position="absolute"
      bottom={1}
      {...side}
      display="none"
      hover={{ display: 'flex' }}
      flexDirection="column"
      width={44}
      paddingX={1}
      borderStyle="round"
    >
      {/* The desktop draws a hover card as its own floating surface in the app's theme, so the words keep the app's text colour: a fixed fill or fixed ink came out white on white, then dark on dark (#367). */}
      <Text bold>{card.title}</Text>
      <Text wrap="wrap">
        <Text bold>What it means: </Text>
        {runsOf(D, card.means, t, true)}
      </Text>
      <Text wrap="wrap">
        <Text bold>What to do: </Text>
        {runsOf(D, card.todo, t, true)}
      </Text>
      {card.actions.length > 0 ? (
        <Box flexDirection="row" columnGap={1} marginTop={1}>
          {card.actions.map(a => (
            <Button key={`card-${card.id}-${a.id}`} label={a.label} onPress={() => on.act(a.id)} />
          ))}
        </Box>
      ) : (
        ''
      )}
    </Box>
  )
}

/** The unfolded row, shared by both sizes: the facts and any card action the moment calls for. Savings live on the title-row chip; behind the arrow only an unavailable reason remains. */
function detailRow(D: Desktop, m: Model, on: Handlers, timeOpts: FormatOptions) {
  const { Box, Text, Button } = D
  const { snap, tones: t } = m
  const say = sentence(snap, timeOpts)
  const cardList = cards(snap, timeOpts)
  const detail = row(snap)
  // A card action joins the row only when the moment calls for it (quality sagging, the cache
  // about to drop) and the sentence's own button is not already offering it.
  const q = snap.quality
  const sagging = q !== null && (q.score < QUALITY_FLOOR || q.recoveryStatus === 'needs_attention')
  const rowActions = [
    ...(sagging ? cardList.find(c => c.id === 'quality')?.actions ?? [] : []),
    ...(m.canWarm && snap.cache.state === 'warning' ? [{ id: 'warm' as const, label: 'Keep warm' }] : []),
  ].filter(a => a.id !== say.action?.id && !(a.id === 'clean' && say.action?.id === 'clean-first'))

  const savingsNote =
    detail.savings.state === 'unavailable' || (snap.savingsLoading && !snap.savings) ? (
      <Box flexDirection="row" alignItems="center" columnGap={1}>
        {icon(D, 'saved', t.ink)}
        <Text>{m.savingsReason ?? (snap.savingsLoading ? 'Still counting savings.' : detail.savings.reason) ?? 'Savings appear once Tollgate has measured some.'}</Text>
      </Box>
    ) : savingsRetryNote(m.savingsRefreshFailed, m.savingsComputedAt, snap.now) ? <Text>{savingsRetryNote(m.savingsRefreshFailed, m.savingsComputedAt, snap.now)}</Text> : ''

  return (
    <Box key="row" flexDirection="row" flexWrap="wrap" alignItems="center" justifyContent="space-between" columnGap={2} rowGap={1}>
      <Box flexDirection="row" flexWrap="wrap" alignItems="center" columnGap={2} rowGap={1}>
        {detail.facts.map(f => (
          <Box flexDirection="row" alignItems="center" columnGap={1}>
            {icon(D, f.icon, t.ink)}
            <Text>{runsOf(D, f.runs, t)}</Text>
          </Box>
        ))}
        {rowActions.length > 0 ? (
          <Box flexDirection="row" alignItems="center" columnGap={1}>
            {rowActions.map(a => (
              <Button key={`row-${a.id}`} label={a.label} onPress={() => on.act(a.id)} />
            ))}
          </Box>
        ) : (
          ''
        )}
        {typeof m.autoCleanup === 'boolean' && on.autoCleanup ? (
          <Button key="auto-cleanup" label={`Auto-cleanup: ${m.autoCleanup ? 'on' : 'off'}`} onPress={() => on.autoCleanup?.()} />
        ) : (
          ''
        )}
      </Box>
      <Box flexDirection="row" flexWrap="wrap" alignItems="center" columnGap={2} rowGap={1}>{savingsNote}{m.keepwarmNote ? <Text>{m.keepwarmNote}</Text> : ''}</Box>
    </Box>
  )
}

export function drawBand(D: Desktop, m: Model, on: Handlers, timeOpts: FormatOptions) {
  const { Box, Text, Button, Svg } = D
  const { snap, tones: t } = m
  const say = sentence(snap, timeOpts)
  const markList = marks(snap, timeOpts)
  const cardList = m.hoverCards === false ? [] : cards(snap, timeOpts)
  const pill = m.showSavingsChip === false ? null : savingsPill(snap, say, 'full')
  // The artifact's layout: Clawd and his arrow beside the sentence and the marks; the
  // unfolded row under all of it, from Clawd's left edge.
  return (
    // Keyed: the whole band is one hover zone (the desktop reveals within a keyed Box,
    // not across separate hover groups), so a pointer anywhere on it reveals a mark's card.
    <Box key="band" flexDirection="column" paddingX={1} rowGap={1} {...GLASS}>
      <Box flexDirection="row" alignItems="center" columnGap={2}>
        <Box flexDirection="row" alignItems="center" columnGap={1} flexShrink={0}>
          {/* Box sizes count text cells on desktop, so the bottom picture sizes the stack and the new one sits over it.
              Only a Button can be pressed, and its label is text, so the arrow beside him opens the row. */}
          {/* No hover on this Box: the desktop rebuilds a hover box's pictures on every redraw (Clawd blanked once a second). */}
          <Box position="relative">
            {m.clawd.map((c, i) => (
              <Box key={c.key} {...(i === 0 ? {} : { position: 'absolute' as const, top: 0, left: 0 })}>
                {/* Not isInteractive: the desktop reloads an interactive picture on every redraw (a blank frame); a plain one keeps its animation. */}
                <Svg source={c.source} alt={c.alt} width={72} height={57} />
              </Box>
            ))}
          </Box>
          <Box flexDirection="row" columnGap={1}>
            {/* A native button, not a bare glyph: its frame says "press me". */}
            <Button
              key="details"
              label={m.sheetOpen ? '▴' : '▾'}
              onPress={() => on.details()}
            />
            {/* One line instead of the band: vertical space is at a premium. */}
            <Button key="size" label="–" onPress={() => on.size()} />
          </Box>
        </Box>
        <Box flexDirection="column" flexGrow={1} flexShrink={1} rowGap={1}>
          <Box flexDirection="row" alignItems="center" justifyContent="space-between" columnGap={2}>
            <Box flexDirection="row" flexWrap="wrap" alignItems="center" columnGap={1} rowGap={1} flexShrink={1}>
              <Text weight="semibold">Tollgate</Text>
              {icon(D, say.icon, toneColor(say.tone, t))}
              <Text wrap="wrap">{runsOf(D, say.runs, t)}</Text>
              {pill !== null ? savingsChip(D, pill, t, on, m.glow) : ''}
            </Box>
            {say.action ? (
              <Box position="relative" flexShrink={0}>
                {m.glow ? glowUnder(D, SHADOW) : ''}
                <Button key="action" variant="primary" label={say.action.label} onPress={() => on.act(say.action!.id)} />
              </Box>
            ) : (
              ''
            )}
          </Box>
          {/* One line while it fits; narrow, whole marks wrap (see markRow). */}
          {markRow(D, markList, cardList, t, on)}
        </Box>
      </Box>
      {m.sheetOpen ? detailRow(D, m, on, timeOpts) : ''}
    </Box>
  )
}

/** The slim band: one line, plus the unfolded row when open. Tiny Clawd, the arrow and + buttons, the five marks, and what the sentence earns on the right. */
export function drawSlim(D: Desktop, m: Model, on: Handlers, timeOpts: FormatOptions) {
  const { Box, Text, Button, Svg } = D
  const { snap, tones: t } = m
  const say = sentence(snap, timeOpts)
  const side = slimSide(say)
  const pill = side.kind === 'none' && m.showSavingsChip !== false ? savingsPill(snap, say, 'slim') : null
  return (
    // Keyed like the full band: the same one hover zone for the marks' cards.
    <Box key="band" flexDirection="column" paddingX={1} rowGap={1} {...GLASS}>
    <Box flexDirection="row" flexWrap="nowrap" alignItems="center" columnGap={2}>
      {/* The same layered pictures as the full band (same poses and fades), just small. */}
      <Box position="relative" flexShrink={0}>
        {m.clawd.map((c, i) => (
          <Box key={c.key} {...(i === 0 ? {} : { position: 'absolute' as const, top: 0, left: 0 })}>
            <Svg source={c.source} alt={c.alt} width={24} height={19} />
          </Box>
        ))}
      </Box>
      <Box flexDirection="row" columnGap={1} flexShrink={0}>
        {/* The same arrow as the full band: the unfolded row is where the detail lives. */}
        <Button key="details" label={m.sheetOpen ? '▴' : '▾'} onPress={() => on.details()} />
        <Button key="size" label="+" onPress={() => on.size()} />
      </Box>
      <Box flexGrow={1} flexShrink={1}>
        {markRow(D, marks(snap, timeOpts), m.hoverCards === false ? [] : cards(snap, timeOpts), t, on, (snap.busy === 'warming' ? 'Keeping the cache warm.' : dashboardStatus(snap.busy, snap.note)))}
      </Box>
      {side.kind === 'action' ? (
        <Box flexDirection="row" alignItems="center" columnGap={1} flexShrink={0}>
          {icon(D, side.icon, toneColor(side.tone, t))}
          <Box position="relative" flexShrink={0}>
            {m.glow ? glowUnder(D, SHADOW) : ''}
            <Button key="action" variant="primary" label={side.action.label} onPress={() => on.act(side.action!.id)} />
          </Box>
        </Box>
      ) : side.kind === 'warn' ? (
        <Box flexDirection="row" alignItems="center" columnGap={1} flexShrink={0}>
          {icon(D, side.icon, toneColor(side.tone, t))}
          <Text>{runsOf(D, side.runs, t)}</Text>
        </Box>
      ) : pill !== null ? (
        savingsChip(D, pill, t, on, m.glow)
      ) : (
        ''
      )}
    </Box>
    {m.sheetOpen ? detailRow(D, m, on, timeOpts) : ''}
    </Box>
  )
}
