export const API_URL = import.meta.env.PUBLIC_API_URL ?? 'http://localhost:8000'
// LOCAL DEMOS ONLY: sign in with built-in demo accounts instead of Supabase.
export const DEV_LOGIN = import.meta.env.PUBLIC_DEV_LOGIN === 'true'
