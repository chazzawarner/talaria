// Shared by any project: import this, or let run.mjs use it.
import babel from '@babel/eslint-parser'
import css from '@eslint/css'
import deslop, { cssRules, jsxRules } from './deslop.mjs'

export default [
  { ignores: ['**/{node_modules,dist,build,out,target,coverage,vendor,.next}/**', '**/*.min.*', '**/*.d.ts'] },
  {
    files: ['**/*.{js,jsx,ts,tsx}'],
    languageOptions: { parser: babel, parserOptions: { requireConfigFile: false, babelOptions: { babelrc: false, configFile: false, parserOpts: { plugins: ['typescript', 'jsx'] } } } },
    linterOptions: { reportUnusedDisableDirectives: 'off' },
    plugins: { deslop },
    rules: jsxRules,
  },
  { files: ['**/*.css'], language: 'css/css', languageOptions: { tolerant: true }, plugins: { css, deslop }, rules: cssRules },
]
