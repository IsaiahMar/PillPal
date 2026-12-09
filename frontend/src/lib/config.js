export const API_URL = import.meta.env.PUBLIC_API_URL ?? 'http://localhost:8000'
// LOCAL DEMOS ONLY: sign in with built-in demo accounts instead of Supabase.
export const DEV_LOGIN = import.meta.env.PUBLIC_DEV_LOGIN === 'true'
// Show the "Use rose@example.com" quick-fill buttons on the sign-in pages. On in local demo mode;
// on a hosted site set PUBLIC_DEMO_ACCOUNTS=true once those accounts exist in Supabase with the
// demo password. The password is public, so only do this with made-up data.
export const DEMO_ACCOUNTS = DEV_LOGIN || import.meta.env.PUBLIC_DEMO_ACCOUNTS === 'true'
