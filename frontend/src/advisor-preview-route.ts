export function previewRoute(pathname: string): 'demo' | 'workspace' | null {
  if (pathname === '/advisor-demo' || pathname === '/advisor-demo/') return 'demo'
  if (pathname === '/advisor-workspace' || pathname === '/advisor-workspace/') return 'workspace'
  return null
}
