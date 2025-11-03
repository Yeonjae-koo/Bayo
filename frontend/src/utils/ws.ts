// ws:// 또는 wss:// 자동 선택
export function makeWS(path: string) {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const host = window.location.host; // ex) localhost:5173, app.com
  // path 앞/뒤 슬래시 정리
  const p = path.replace(/^\/+/, "");
  return new WebSocket(`${proto}//${host}/${p}`);
}
