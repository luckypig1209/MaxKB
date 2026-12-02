// These console pages are temporarily unavailable in the review build.
const hiddenManagementPaths = [
  '/application',
  '/tool',
  '/trigger',
  '/system/authorization/application',
  '/system/authorization/tool',
  '/system/resource-management/application',
  '/system/resource-management/tool',
  '/system/shared/tool',
]

export function isDemoHiddenPage(path: string): boolean {
  const normalized = path.toLowerCase()
  return hiddenManagementPaths.some(
    (prefix) => normalized === prefix || normalized.startsWith(`${prefix}/`),
  )
}
