import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import ts from 'typescript'

const source = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8')
const ast = ts.createSourceFile('App.tsx', source, ts.ScriptTarget.ES2022, true, ts.ScriptKind.TSX)

function attr(opening, name) {
  const field = opening.attributes.properties.find(
    (prop) => ts.isJsxAttribute(prop) && prop.name.getText(ast) === name,
  )
  return field?.initializer && ts.isStringLiteral(field.initializer) ? field.initializer.text : null
}

function entry() {
  const matches = []
  function visit(node) {
    if (ts.isJsxElement(node) && node.openingElement.tagName.getText(ast) === 'nav'
      && attr(node.openingElement, 'aria-label') === 'Solution Advisor preview') {
      matches.push(node)
    }
    ts.forEachChild(node, visit)
  }
  visit(ast)
  assert.equal(matches.length, 1)
  return matches[0]
}

test('the Advisor navigation is limited to the Copilot welcome screen on an explicitly enabled Cloudflare homepage', () => {
  const nav = entry()
  const gate = nav.parent.parent
  assert.ok(ts.isParenthesizedExpression(nav.parent))
  assert.ok(ts.isBinaryExpression(gate))
  assert.equal(gate.operatorToken.kind, ts.SyntaxKind.AmpersandAmpersandToken)
  assert.equal(gate.right, nav.parent)
  assert.equal(gate.left.getText(ast).replace(/\s+/g, ' '),
    "import.meta.env.MODE === 'cloudflare' && import.meta.env.VITE_SYNTHETIC_ADVISOR_DEMO === 'true' && window.location.pathname === '/'")
  const welcome = gate.parent.parent
  assert.ok(ts.isJsxElement(welcome))
  assert.equal(attr(welcome.openingElement, 'className'), 'welcome-screen')
})

test('both Advisor entries are native same-origin links in primary then secondary order', () => {
  const links = entry().children.filter(ts.isJsxElement)
  assert.deepEqual(links.map((link) => [
    link.openingElement.tagName.getText(ast),
    attr(link.openingElement, 'href'),
    link.children.map((child) => child.getText(ast).trim()).join(''),
  ]), [
    ['a', '/advisor-workspace', 'Solution Advisor'],
    ['a', '/advisor-demo', 'View examples'],
  ])
  for (const [i, link] of links.entries()) {
    const opening = link.openingElement
    assert.deepEqual(opening.attributes.properties.map((prop) => prop.name.getText(ast)), ['className', 'href'])
    assert.match(attr(opening, 'className'), i === 0 ? /^button-primary / : /^button-quiet /)
    assert.match(attr(opening, 'className'), /\bfocus-visible:outline-2\b/)
  }
})
