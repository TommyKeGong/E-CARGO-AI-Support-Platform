import { readFileSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import path from 'node:path'

const REQUIRED_SECRETS = [
  'ECARGO_API_ACCESS_CLIENT_ID',
  'ECARGO_API_ACCESS_CLIENT_SECRET',
]

export function parseJsonc(source) {
  let output = ''
  let inString = false
  let escaped = false

  for (let index = 0; index < source.length; index += 1) {
    const current = source[index]
    const next = source[index + 1]

    if (inString) {
      output += current
      if (escaped) escaped = false
      else if (current === '\\') escaped = true
      else if (current === '"') inString = false
      continue
    }

    if (current === '"') {
      inString = true
      output += current
      continue
    }

    if (current === '/' && next === '/') {
      index += 2
      while (index < source.length && source[index] !== '\n') index += 1
      output += '\n'
      continue
    }

    if (current === '/' && next === '*') {
      index += 2
      while (index < source.length && !(source[index] === '*' && source[index + 1] === '/')) {
        if (source[index] === '\n') output += '\n'
        index += 1
      }
      if (index >= source.length) throw new Error('Unterminated JSONC comment.')
      index += 1
      continue
    }

    output += current
  }

  let normalized = ''
  inString = false
  escaped = false
  for (let index = 0; index < output.length; index += 1) {
    const current = output[index]
    if (inString) {
      normalized += current
      if (escaped) escaped = false
      else if (current === '\\') escaped = true
      else if (current === '"') inString = false
      continue
    }
    if (current === '"') {
      inString = true
      normalized += current
      continue
    }
    if (current === ',') {
      let lookahead = index + 1
      while (/\s/.test(output[lookahead] ?? '')) lookahead += 1
      if (output[lookahead] === '}' || output[lookahead] === ']') continue
    }
    normalized += current
  }

  return JSON.parse(normalized)
}

function collectVars(value, location = 'root', result = []) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return result
  if (value.vars && typeof value.vars === 'object' && !Array.isArray(value.vars)) {
    result.push({ location: `${location}.vars`, vars: value.vars })
  }
  if (value.env && typeof value.env === 'object' && !Array.isArray(value.env)) {
    for (const [name, environment] of Object.entries(value.env)) {
      collectVars(environment, `${location}.env.${name}`, result)
    }
  }
  return result
}

export function validateConfig(config) {
  const problems = []
  const variables = collectVars(config)

  if (config.name !== 'ecargo-rag-dev') problems.push('Worker target must be ecargo-rag-dev.')
  if (config.workers_dev !== false) problems.push('workers_dev must remain disabled.')
  if (config.preview_urls !== false) problems.push('preview_urls must remain disabled.')
  if (config.assets?.binding !== 'ASSETS') problems.push('The existing ASSETS binding must be preserved.')
  if (!config.routes?.some((route) => route.pattern === 'ecargoragdev.kegong.dev' && route.custom_domain === true)) {
    problems.push('The existing frontend custom domain must be preserved.')
  }

  for (const { location, vars } of variables) {
    for (const secretName of REQUIRED_SECRETS) {
      if (Object.hasOwn(vars, secretName)) {
        problems.push(`${location} must not declare ${secretName}; configure it only as a Worker Secret.`)
      }
    }
  }

  if (config.vars?.API_ORIGIN !== 'https://ecargo-api-dev.kegong.dev') {
    problems.push('API_ORIGIN must remain the protected development API hostname.')
  }
  if (config.vars?.SITE_ACCESS_READY !== 'false') {
    problems.push('SITE_ACCESS_READY must remain false.')
  }
  if (!['false', 'true'].includes(config.vars?.API_ACCESS_READY)) {
    problems.push('API_ACCESS_READY must be the string "false" or "true".')
  }

  const required = config.secrets?.required
  if (!Array.isArray(required) || REQUIRED_SECRETS.some((name) => !required.includes(name))) {
    problems.push('Both required Cloudflare Service Token secret names must be declared under secrets.required.')
  }

  return problems
}

export function runPreflight(configPath) {
  const config = parseJsonc(readFileSync(configPath, 'utf8'))
  const problems = validateConfig(config)
  if (problems.length > 0) {
    for (const problem of problems) console.error(`Cloudflare dev preflight: ${problem}`)
    return false
  }
  console.log('Cloudflare dev preflight passed; credential values were not read.')
  return true
}

const invokedPath = process.argv[1] ? path.resolve(process.argv[1]) : ''
if (invokedPath && pathToFileURL(invokedPath).href === import.meta.url) {
  const configPath = path.resolve(import.meta.dirname, '../frontend/wrangler.dev.jsonc')
  if (!runPreflight(configPath)) process.exitCode = 1
}
