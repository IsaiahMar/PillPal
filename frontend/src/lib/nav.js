import { navigate } from 'astro:transitions/client'

/** Client-side page change that keeps Astro's view transition. */
export const go = (path) => navigate(path)

/** Replace the current history entry (used for auth redirects). */
export const redirect = (path) => navigate(path, { history: 'replace' })

export const isCurrent = (href, exact = false) => {
  const here = window.location.pathname.replace(/\/$/, '') || '/'
  return exact ? here === href : here === href || here.startsWith(href + '/')
}
