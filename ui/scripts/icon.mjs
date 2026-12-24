// Makes the app icon from the logo: node scripts/icon.mjs
// Apple's 1024 grid: an 824 tile with 185.4 corners. The logo keeps its place inside its own canvas.
import { chromium } from '@playwright/test'
import { readFileSync } from 'node:fs'

const [CANVAS, TILE, LOGO] = [1024, 824, 0.9 * 824]
const logo = readFileSync('brand/talaria-colour-on-dark.svg', 'utf8').replace('width="64" height="64"', `x="${(CANVAS - LOGO) / 2}" y="${(CANVAS - LOGO) / 2}" width="${LOGO}" height="${LOGO}"`)
const edge = (CANVAS - TILE) / 2
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: CANVAS, height: CANVAS } })
await page.setContent(`<body style="margin:0"><svg xmlns="http://www.w3.org/2000/svg" width="${CANVAS}" height="${CANVAS}" style="display:block"><rect x="${edge}" y="${edge}" width="${TILE}" height="${TILE}" rx="185.4" fill="#17191a"/>${logo}</svg>`)
await page.screenshot({ path: 'src-tauri/icons/icon.png', omitBackground: true })
await browser.close()
