// src/lib/supabase.ts
import { createClient } from '@supabase/supabase-js';

const url = import.meta.env.VITE_SUPABASE_URL;
const anon = import.meta.env.VITE_SUPABASE_ANON_KEY;

if (import.meta.env.DEV) {
  // 값 자체는 노출하지 말고 앞자리만 체크
  // (배포 빌드에서는 이 블록이 tree-shake 됩니다)
  console.log('[ENV check]', {
    hasUrl: !!url,
    hasKey: !!anon,
    urlPrefix: (url || '').slice(0, 12) + '…',
    keyPrefix: (anon || '').slice(0, 8) + '…',
  });
}

if (!url || !anon) {
  throw new Error('Missing env: VITE_SUPABASE_URL or VITE_SUPABASE_ANON_KEY');
}
if (!/^https:\/\/.+\.supabase\.co\/?$/.test(url)) {
  throw new Error('VITE_SUPABASE_URL must be the HTTPS project URL like https://xxxxx.supabase.co');
}

export const supabase = createClient(url, anon, {
  auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
});
