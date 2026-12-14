// Tollgate's auto-cleanup switch (Sdomit/claude-tollgate bundles this copy). Pure.

/** Whether Claude Code's installed_plugins.json lists a Tollgate install. */
export function tollgateInstalled(registryText: string): boolean {
  try {
    const plugins = JSON.parse(registryText)?.plugins
    return plugins !== null && typeof plugins === 'object' && Object.keys(plugins).some(k => k.startsWith('tollgate@'))
  } catch {
    return false
  }
}

/** tollgate.json as an object; a missing or unreadable file counts as empty. */
function configOf(text: string): Record<string, unknown> {
  try {
    const v = JSON.parse(text)
    return v !== null && typeof v === 'object' && !Array.isArray(v) ? v : {}
  } catch {
    return {}
  }
}

/** On only for `"auto_cleanup": true`, as Tollgate's Stop hook reads it. */
export function autoCleanupOn(configText: string): boolean {
  return configOf(configText).auto_cleanup === true
}

/** The config with auto-cleanup flipped; every other key, cleanup_threshold included, kept. */
export function toggledConfig(configText: string): string {
  const cfg = configOf(configText)
  return JSON.stringify({ ...cfg, auto_cleanup: cfg.auto_cleanup !== true }, null, 2) + '\n'
}
