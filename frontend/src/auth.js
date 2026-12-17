const runtimeConfig = window.__JUSTICE_CONFIG__ || {}
const supabaseUrl = (runtimeConfig.supabaseUrl || import.meta.env.VITE_SUPABASE_URL || '').trim()
const supabaseAnonKey = (runtimeConfig.supabaseAnonKey || import.meta.env.VITE_SUPABASE_ANON_KEY || '').trim()

export const authConfigured = Boolean(supabaseUrl && supabaseAnonKey)

let clientPromise

export const getAuthClient = () => {
  if (!authConfigured) return Promise.resolve(null)
  if (!clientPromise) {
    clientPromise = import('@supabase/supabase-js')
      .then(({ createClient }) => createClient(supabaseUrl, supabaseAnonKey))
  }
  return clientPromise
}
