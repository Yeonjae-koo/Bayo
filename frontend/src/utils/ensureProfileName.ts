import { supabase } from "../lib/supabase";

export async function ensureProfileNameToLocalStorage() {
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) return;
  const name = user.user_metadata?.name ?? user.email ?? "사용자";
  localStorage.setItem("userName", name);
}
