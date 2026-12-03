import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

const require = createRequire(import.meta.url)
const source = readFileSync(new URL('../src/AssistantAvatar.tsx', import.meta.url), 'utf8')
const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
const tailwindConfig = readFileSync(new URL('../tailwind.config.ts', import.meta.url), 'utf8')
const gif = readFileSync(new URL('../public/network_loading_reversed_transparent.gif', import.meta.url))
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    jsx: ts.JsxEmit.ReactJSX,
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText
const avatarModule = { exports: {} }
new Function('require', 'module', 'exports', compiled)(require, avatarModule, avatarModule.exports)

const React = require('react')
const { renderToStaticMarkup } = require('react-dom/server')
const { AssistantAvatar } = avatarModule.exports

function renderAvatar(isThinking) {
  return renderToStaticMarkup(React.createElement(AssistantAvatar, { isThinking }))
}

test('pending avatar uses the provided animated GIF and keeps a static reduced-motion fallback', () => {
  const html = renderAvatar(true)

  assert.match(html, /src="\/network_loading_reversed_transparent\.gif"/)
  assert.match(html, /src="\/e-cargo-graph-avatar\.png\?v=2"/)
  assert.match(html, /aria-label="E-CARGO Research Copilot is preparing a response"/)
  assert.equal(gif.toString('ascii', 0, 6), 'GIF89a')
})

test('completed avatar renders only the original static image', () => {
  const html = renderAvatar(false)

  assert.match(html, /src="\/e-cargo-graph-avatar\.png\?v=2"/)
  assert.doesNotMatch(html, /network_loading_reversed_transparent\.gif/)
  assert.equal((html.match(/<img\b/g) ?? []).length, 1)
})

test('reduced-motion preference hides the GIF and shows the original avatar', () => {
  assert.match(
    css,
    /@media \(prefers-reduced-motion: reduce\)[\s\S]*?\.assistant-avatar-thinking-static \{ display: block; \}[\s\S]*?\.assistant-avatar-thinking-image \{ display: none; \}/,
  )
})

test('avatar frame stays white in dark mode for the transparent GIF', () => {
  const darkAvatarRule = css.match(/\.app-shell\[data-theme="dark"\] \.assistant-avatar\s*\{([^}]*)\}/)

  assert.ok(darkAvatarRule)
  assert.match(darkAvatarRule[1], /background:\s*#fff\b/i)
})

test('primary controls, source actions, and loading spinner use the avatar blue', () => {
  assert.match(css, /--ecargo-blue:\s*#4249a4/i)
  assert.match(tailwindConfig, /signal:\s*'rgb\(var\(--ecargo-blue-rgb\) \/ <alpha-value>\)'/)
  assert.match(css, /\.loading-indicator[^\n]*border-top-color:\s*var\(--ecargo-blue\)/)
  assert.match(css, /\.evidence-source[^\n]*color:\s*var\(--ecargo-blue\)/)
})
