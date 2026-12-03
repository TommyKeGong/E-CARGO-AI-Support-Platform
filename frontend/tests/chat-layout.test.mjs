import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8')
const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')

test('conversation auto-scroll stays inside the message area and preserves the composer', () => {
  assert.match(app, /const chatScrollRef = useRef<HTMLDivElement>\(null\)/)
  assert.match(app, /scrollArea\.scrollTo\(\{ top: scrollArea\.scrollHeight, behavior: 'smooth' \}\)/)
  assert.match(app, /className="chat-scroll-area" ref=\{chatScrollRef\}/)
  assert.doesNotMatch(app, /scrollIntoView\(/)

  assert.match(css, /\.workspace\s*\{[^}]*min-height:\s*0;/)
  assert.match(css, /\.workspace-body-chat\s*\{[^}]*min-height:\s*0;[^}]*flex:\s*1 1 0;/)
  assert.match(css, /\.chat-view\s*\{[^}]*min-height:\s*0;[^}]*flex:\s*1 1 0;/)
  assert.match(css, /\.chat-scroll-area\s*\{[^}]*flex:\s*1 1 0;[^}]*overflow-x:\s*hidden;[^}]*overflow-y:\s*auto;/)
  assert.match(css, /\.composer-dock\s*\{[^}]*flex:\s*0 0 auto;/)
})
