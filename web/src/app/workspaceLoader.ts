/**
 * The workspace's code, loaded on demand (lazyRoots) or ahead of a navigation into it (preloadWorkspace: the sign-in
 * page calls it as a sign-in starts, so the code is there when its exit ends, decision 60).
 */
type WorkspaceModule = typeof import('../workspace/WorkspaceRoot')

let workspaceModule: WorkspaceModule | null = null

function load(): Promise<WorkspaceModule> {
  return import('../workspace/WorkspaceRoot').then((m) => (workspaceModule = m))
}

/**
 * lazy()'s loader for the workspace root. Once the code is here it is handed over as an already settled thenable:
 * React reads a thenable that calls back at once without suspending, so the workspace renders straight away and its
 * loading splash (which React holds for at least 300 ms once shown) never comes between the sign-in exit and the
 * shell. Not loaded yet: it loads as before.
 */
export function loadWorkspaceRoot(): Promise<WorkspaceModule> {
  const loaded = workspaceModule
  if (!loaded) return load()
  return { status: 'fulfilled', value: loaded, then: (resolve: (m: WorkspaceModule) => void) => resolve(loaded) } as unknown as Promise<WorkspaceModule>
}

/** Starts loading the workspace's code. A failed load is retried, and reported, when the route renders it. */
export function preloadWorkspace(): Promise<void> {
  return load().then(
    () => undefined,
    () => undefined,
  )
}
