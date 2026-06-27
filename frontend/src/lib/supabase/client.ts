import { createBrowserClient } from '@supabase/ssr';

/**
 * Creates a Supabase client for use in browser / Client Components.
 *
 * Reads the public Supabase URL and anon key from environment variables
 * injected at build time via NEXT_PUBLIC_* prefixes.
 */
export function createClient() {
  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  if (!supabaseUrl || !supabaseAnonKey) {
    throw new Error(
      'Missing Supabase environment variables. ' +
        'Ensure NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY are set.',
    );
  }

  return createBrowserClient(supabaseUrl, supabaseAnonKey);
}
