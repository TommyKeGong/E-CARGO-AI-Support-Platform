// Deliberately separate from the Cloudflare Advisor and release modes.
export function mcpOnboardingEnabled(mode: string, flag: string | undefined): boolean {
  return mode === 'mcp-preview' && flag === 'true'
}

export function isMcpOnboardingPath(pathname: string): boolean {
  return pathname === '/connect-your-ai' || pathname === '/connect-your-ai/'
}
