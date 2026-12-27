const warnedModes = new Set()

export function resolveWorkspaceMode(env = import.meta.env) {
  const raw = env.VITE_WORKSPACE_MODE
  const value = typeof raw === 'string' ? raw.trim().toLowerCase() : ''
  if (value === 'local' || value === 'open') return value
  if (value && value !== 'hosted' && !warnedModes.has(value)) {
    warnedModes.add(value)
    console.error(`Unrecognized VITE_WORKSPACE_MODE "${raw}"; treating as hosted (sign-in required).`)
  }
  return value ? 'hosted' : 'local'
}

// Open deployments skip sign-in but keep every hosted limit.
export const isHostedWorkspace = (env = import.meta.env) => resolveWorkspaceMode(env) !== 'local'
