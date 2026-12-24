import onDark from '../../brand/talaria-colour-on-dark.svg'
import onLight from '../../brand/talaria-colour-on-light.svg'
import { useTheme } from './theme'

/** The drawings in icons/, placed inline so they take the text's colour. Rules: ICONS.md. */
const files = import.meta.glob<string>('./icons/*.svg', { query: '?raw', import: 'default', eager: true })
export type IconName = 'arrow-loop' | 'arrows-out' | 'cross' | 'minus' | 'pause' | 'play' | 'plus' | 'sidebar' | 'step-back' | 'step-forward' | 'tick'

/** Shown at the size it was drawn for. The button or text beside it gives the meaning. */
export const Icon = ({ name }: { name: IconName }) => <span className="glyph" aria-hidden dangerouslySetInnerHTML={{ __html: files[`./icons/${name}.svg`]!.trim() }} />

/** An image, not inline: its gradient has an id, which must not appear twice on a page. */
export const Logo = () => <img className="logo" alt="" src={useTheme() === 'dark' ? onDark : onLight} />
