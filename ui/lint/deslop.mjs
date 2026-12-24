// ESLint rules for common faults in AI-written interfaces. No dependencies: copy this one file into a
// project, or run it anywhere with run.mjs. The idea for each rule comes from
// https://github.com/gwevans/skills (deslop-ui). Rules that need judgement are in its SKILL.md.

const name = (n) => (n?.type === 'JSXMemberExpression' ? name(n.property) : n?.name?.name ?? n?.name ?? '')
const attr = (el, key) => el.attributes.find((a) => a.type === 'JSXAttribute' && name(a.name) === key)
const literal = (v) => {
  if (!v) return undefined
  if (v.type === 'JSXExpressionContainer') return literal(v.expression)
  if (v.type === 'Literal' || v.type === 'StringLiteral') return typeof v.value === 'string' ? v.value : undefined
  if (v.type === 'TemplateLiteral') return v.quasis.map((q) => q.value.cooked).join(' ')
}
const rule = (description, create) => ({ meta: { type: 'suggestion', docs: { description }, schema: [] }, create })

/** Calls check(text, node) for words a person will read: JSX text, and strings placed in JSX. */
const copy = (check) => ({
  JSXText: (n) => n.value.trim() && check(n.value.trim(), n),
  'JSXExpressionContainer > Literal': (n) => n.parent.parent.type !== 'JSXAttribute' && typeof n.value === 'string' && check(n.value, n),
  'JSXElement > JSXExpressionContainer TemplateLiteral': (n) => check(n.quasis.map((q) => q.value.cooked).join('x'), n),
  'JSXAttribute[name.name=/^(title|label|placeholder|alt|aria-label)$/]': (n) => { const t = literal(n.value); if (t) check(t, n) },
})
const text = (description, pattern, message) =>
  rule(description, (c) => copy((t, node) => pattern.test(t) && c.report({ node, message })))
const classes = (check) => ({ 'JSXAttribute[name.name=/^(class|className)$/]': (n) => { const t = literal(n.value); if (t) check(t.split(/\s+/), n) } })

const SEPARATOR = /\s[·•|]\s|^[·•|]$/
const jsx = {
  'no-separator-characters': rule('Lay facts out; do not join them with · • or |', (c) => ({
    ...copy((t, node) => SEPARATOR.test(t) && c.report({ node, message: 'Use layout, not a separator character.' })),
    "CallExpression[callee.property.name='join'] > Literal": (n) => SEPARATOR.test(n.value) && c.report({ node: n, message: 'Use layout, not a separator character.' }),
  })),
  'no-zero-padded-numbering': text('No 01, 02, 03 as decoration', /^0\d\.?$/, 'Drop the decorative number.'),
  'no-all-caps': rule('No shouting', (c) => ({
    ...copy((t, node) => /[A-Z]{3,}[^a-z]*\s[^a-z]*[A-Z]{3,}/.test(t) && !/[a-z]/.test(t) && c.report({ node, message: 'No all caps.' })),
    ...classes((cs, node) => cs.includes('uppercase') && c.report({ node, message: 'No all caps.' })),
  })),
  'title-case-labels': rule('Labels, headings, buttons and statuses start every word with a capital', (c) => {
    const LOWER = /(?:^|\s)[a-z][a-z'’-]+(?=[\s:,]|$)/
    const check = (t, node) => t && !/[.!?]$/.test(t.trim()) && LOWER.test(t.trim()) && c.report({ node, message: `Start each word of "${t.trim()}" with a capital.` })
    const walk = (n) => {
      if (n.type === 'JSXText') return check(n.value, n)
      if (n.type === 'JSXExpressionContainer') return walk(n.expression)
      if (n.type === 'ConditionalExpression') { walk(n.consequent); walk(n.alternate) }
      else if (n.type === 'LogicalExpression') walk(n.right)
      else check(literal(n), n)
    }
    return {
      JSXElement: (n) => /^(h[1-6]|legend|th|dt|option|summary|label)$|button$/i.test(name(n.openingElement.name)) && n.children.forEach(walk),
      JSXAttribute(n) {
        const component = /^[A-Z]/.test(name(n.parent.name)) && !/button$/i.test(name(n.parent.name))
        if (n.value && component && /^(label|title|heading)$/.test(name(n.name))) walk(n.value)
      },
      'Property[key.name=/^(label|title|heading)$/]': (n) => walk(n.value),
    }
  }),
  'no-subtitles': rule('A heading stands alone; secondary text goes in a tooltip or details', (c) => ({
    JSXElement(n) {
      if (!/^h[1-4]$/.test(name(n.openingElement.name)) || !n.parent.children) return
      for (let p = n.parent; p; p = p.parent) if (p.type === 'JSXElement' && name(p.openingElement.name) === 'article') return
      const after = n.parent.children.slice(n.parent.children.indexOf(n) + 1).find((k) => k.type !== 'JSXText' || k.value.trim())
      let next = after?.type === 'JSXExpressionContainer' ? after.expression : after
      if (next?.type === 'LogicalExpression') next = next.right
      if (next?.type === 'JSXElement' && /^(p|small)$/.test(name(next.openingElement.name))) c.report({ node: next, message: 'No subtitle under or beside a heading. Delete it, or move it to a tooltip or details.' })
    },
    'JSXAttribute[name.name=/^(subtitle|sublabel|subheading|tagline|eyebrow)$/]': (n) => c.report({ node: n, message: 'No subtitles. Delete it, or move it to a tooltip or details.' }),
    ...classes((cs, node) => cs.some((k) => /(^|[-_])(subtitle|sublabel|subheading|tagline|eyebrow)$/i.test(k)) && c.report({ node, message: 'No subtitles. Delete it, or move it to a tooltip or details.' })),
  })),
  'no-contrast-slogans': text('Say what a thing is, without "X, not Y"', /\b(not just|isn't just|not only)\b|,\s+not\s+(a|an|the|your|another)?\s*\w+[.!]?$/i, 'State it plainly, without "X, not Y".'),
  'specific-button-text': rule('Buttons name the action', (c) => ({
    JSXElement(n) {
      if (!/button$/i.test(name(n.openingElement.name))) return
      const t = n.children.map((k) => (k.type === 'JSXText' ? k.value : literal(k) ?? (k.type === 'JSXExpressionContainer' ? '' : ''))).join('').trim()
      if (/^(submit|ok|okay|go|click here|continue|proceed|confirm|yes|no)$/i.test(t)) c.report({ node: n, message: `Name the action instead of "${t}".` })
    },
  })),
  'one-primary-button': rule('One filled primary button per view', (c) => { const seen = new Map(); return {
    JSXOpeningElement(n) {
      if (!/button$/i.test(name(n.name))) return
      const primary = ['kind', 'variant', 'color', 'type'].some((k) => /^(primary)$/.test(literal(attr(n, k)?.value) ?? '')) || /\b(btn-)?primary\b/.test(literal(attr(n, 'className')?.value) ?? '')
      if (!primary) return
      // Buttons in different branches of one condition are never on screen together.
      let p = n.parent, branch
      while (p && !/Function/.test(p.type)) { if (p.type === 'ConditionalExpression') branch = p; p = p.parent }
      const others = seen.get(p) ?? []
      if (others.some((b) => !b || b !== branch)) c.report({ node: n, message: 'This view already has a primary button.' })
      seen.set(p, [...others, branch])
    },
  } }),
  'no-nested-modals': rule('Never open a modal inside a modal', (c) => ({
    JSXElement(n) {
      const modal = (e) => /^(dialog|modal|sheet|drawer|alertdialog)$/i.test(name(e.openingElement.name))
      if (!modal(n)) return
      for (let p = n.parent; p; p = p.parent) if (p.type === 'JSXElement' && modal(p)) return c.report({ node: n, message: 'Do not nest modals.' })
    },
  })),
  'no-sparkle-icons': rule('Pick an icon that matches the meaning', (c) => ({
    'JSXOpeningElement': (n) => /sparkle/i.test(name(n.name)) && c.report({ node: n, message: 'No sparkle icons.' }),
    ...copy((t, node) => /[✨🚀]/u.test(t) && c.report({ node, message: 'No decorative emoji.' })),
  })),
  'no-curved-charts': rule('Join data with straight lines', (c) => ({
    "JSXAttribute[name.name='type']": (n) => /^(monotone[XY]?|natural|basis|cardinal|catmullRom)$/.test(literal(n.value) ?? '') && c.report({ node: n, message: 'A curve invents values between points. Use "linear".' }),
    'Identifier[name=/^curve(Monotone|Natural|Basis|Cardinal|CatmullRom)/]': (n) => c.report({ node: n, message: 'A curve invents values between points. Use curveLinear.' }),
    "MemberExpression[property.name='spline']": (n) => c.report({ node: n, message: 'A curve invents values between points. Use straight lines.' }),
  })),
  'no-decorative-classes': rule('The Tailwind forms of the CSS rules', (c) => classes((cs, node) => {
    const bare = cs.map((k) => k.replace(/^.*:/, ''))
    if (bare.some((k) => /^bg-(gradient|linear|radial|conic)/.test(k))) c.report({ node, message: 'No gradients.' })
    if (bare.some((k) => /^border-[ls]-([2-9]|\[)/.test(k))) c.report({ node, message: 'No coloured left border as an accent.' })
    if (bare.includes('rounded-full') && bare.some((k) => /^animate-(pulse|ping)$/.test(k))) c.report({ node, message: 'No pulsing dots.' })
    if (cs.some((k) => /^(hover|focus|active|aria-[\w-]+|data-\[?[\w=-]+\]?):font-(medium|semibold|bold)$/.test(k))) c.report({ node, message: 'Changing weight on a state shifts the layout.' })
  })),
}

const css = (description, check) => rule(description, (c) => ({
  Declaration(n) {
    const value = c.sourceCode.getText(n.value).trim()
    const message = check(n.property.toLowerCase(), value, () => {
      const r = c.sourceCode.getAncestors(n).findLast((p) => p.type === 'Rule')
      return r ? c.sourceCode.getText(r.prelude) : ''
    })
    if (message) c.report({ node: n, message })
  },
}))
const styles = {
  'css-no-uppercase': css('No all caps', (p, v) => p === 'text-transform' && v === 'uppercase' && 'No all caps.'),
  'css-no-gradient': css('No gradients', (p, v) => /^background/.test(p) && /-gradient\(/.test(v) && 'No gradients.'),
  'css-no-glow': css('No glows', (p, v) => /^(box|text)-shadow$/.test(p) && /(^|,\s*)(inset\s+)?0(px)?\s+0(px)?\s+[1-9]/.test(v) && 'No glows.'),
  'css-no-accent-border': css('No coloured left border as an accent', (p, v) => /^border-(left|inline-start)(-width)?$/.test(p) && parseFloat(v) >= 2 && !/transparent/.test(v) && 'No coloured left border as an accent.'),
  'css-no-pulse': css('No pulsing', (p, v) => /^animation/.test(p) && /\b(pulse|ping|glow|blink)/i.test(v) && 'No pulsing.'),
  'css-no-weight-shift': css('Never change weight on hover or selection', (p, v, selector) =>
    p === 'font-weight' && /:(hover|focus|active|checked)|\[(aria-(selected|current|pressed|checked)|data-(state|active|selected))|\.(is-)?(active|selected)\b/.test(selector()) && 'Changing weight on a state shifts the layout.'),
}

const plugin = { meta: { name: 'deslop' }, rules: { ...jsx, ...styles } }
const all = (rules) => Object.fromEntries(Object.keys(rules).map((r) => [`deslop/${r}`, 'error']))
export default plugin
export const jsxRules = all(jsx)
export const cssRules = all(styles)
