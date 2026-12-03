/**
 * Downloads a file endpoint through the API client (session cookie, problem+json errors) instead of navigating to
 * it, so a failed export shows a message on the page rather than a raw error document.
 */
import { rawFetch } from '../../api/client'

function filenameFrom(response: Response): string | null {
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const star = /filename\*=UTF-8''([^;]+)/i.exec(disposition)
  if (star) {
    try {
      return decodeURIComponent(star[1])
    } catch {
      /* fall through to the plain filename */
    }
  }
  return /filename="?([^";]+)"?/i.exec(disposition)?.[1] ?? null
}

export async function downloadFile(path: string, fallbackName: string): Promise<string> {
  const response = await rawFetch(path)
  const blob = await response.blob()
  const name = filenameFrom(response) ?? fallbackName
  const url = URL.createObjectURL(blob)
  try {
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = name
    document.body.append(anchor)
    anchor.click()
    anchor.remove()
  } finally {
    // Revoke after the click has been handled.
    setTimeout(() => URL.revokeObjectURL(url), 0)
  }
  return name
}
