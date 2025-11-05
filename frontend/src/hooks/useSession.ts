import { useEffect, useState } from "react";
import type { Session, AuthChangeEvent } from "@supabase/supabase-js";
import { supabase } from "../lib/supabase";


export function useSession() {
  const [session, setSession] = useState<
    Awaited<ReturnType<typeof supabase.auth.getSession>>["data"]["session"]>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
// 1) 초기 세션 수화
    (async () => {
      const { data } = await supabase.auth.getSession();
      if (!alive) return;
      setSession(data.session ?? null);
      setLoading(false);
    })();
 // 2) 이후 세션 변경 구독
    const { data: listener } = supabase.auth.onAuthStateChange(
      (_event: AuthChangeEvent, sess: Session | null) => {
        if (!alive) return;
        setSession(sess);
        setLoading(false);
      }
    );

  return () => {
      alive = false;
      listener.subscription.unsubscribe();
    };
  }, []);

  return { session, loading };
}