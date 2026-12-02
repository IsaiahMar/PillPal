import { createClient } from '@supabase/supabase-js'
import { DEV_LOGIN } from './config'
import { devAuthClient } from './devAuth'

const url = import.meta.env.PUBLIC_SUPABASE_URL
const key = import.meta.env.PUBLIC_SUPABASE_ANON_KEY

export const supabaseConfigured = DEV_LOGIN || Boolean(url && key)
export const supabase = DEV_LOGIN ? devAuthClient : url && key ? createClient(url, key) : null
