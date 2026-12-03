import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8')
const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')

test('theme preference is persisted and can be changed accessibly', () => {
  assert.match(app, /localStorage\.getItem\('ecargo-theme'\)/)
  assert.match(app, /localStorage\.setItem\('ecargo-theme', theme\)/)
  assert.match(app, /data-theme=\{theme\}/)
  assert.match(app, /aria-label=\{theme === 'dark' \? 'Switch to light mode' : 'Switch to dark mode'\}/)
  assert.match(app, /aria-pressed=\{theme === 'dark'\}/)
  assert.match(app, /<Icon name=\{theme === 'dark' \? 'sun' : 'moon'\}/)
})

test('dark palette covers chat, evidence, and document-library surfaces', () => {
  assert.match(css, /\.app-shell\[data-theme="dark"\][\s\S]*?color-scheme:\s*dark/)
  assert.match(css, /\.app-shell\[data-theme="dark"\] \.composer-wrap[\s\S]*?background:\s*var\(--app-surface\)/)
  assert.match(css, /\.app-shell\[data-theme="dark"\] \.evidence-item[\s\S]*?background:\s*var\(--app-surface-soft\)/)
  assert.match(css, /\.app-shell\[data-theme="dark"\] \.panel[\s\S]*?background:\s*var\(--app-surface\)/)
  assert.match(css, /\.app-shell\[data-theme="dark"\] \.button-primary\s*\{[^}]*color:\s*#fff/)
})
