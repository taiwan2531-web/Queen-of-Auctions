// Cloudflare Pages 對靜態檔不支援分段下載（Range 一律回 200），
// iPhone／iPad 的 Safari 因此播不出 <audio>。這裡只接管 /wNNN/voice.mp3，補上 206 回應。
// 其他檔案不經過這裡，不耗用 Functions 額度（免費版每天 10 萬次）。
export async function onRequest({ request, env }) {
  const plain = new Request(request.url, { method: 'GET' });   // 不帶 Range／If-None-Match，拿完整檔
  const asset = await env.ASSETS.fetch(plain);
  const type = asset.headers.get('content-type') || '';
  if (!asset.ok || type.includes('text/html')) return new Response('Not found', { status: 404 });

  const buf = await asset.arrayBuffer();
  const size = buf.byteLength;
  const headers = new Headers({
    'Content-Type': 'audio/mpeg',
    'Accept-Ranges': 'bytes',
    'Cache-Control': 'public, max-age=0, must-revalidate',
  });
  const etag = asset.headers.get('etag');
  if (etag) headers.set('ETag', etag);
  const send = (body, status) => {
    headers.set('Content-Length', String(body.byteLength));
    return new Response(request.method === 'HEAD' ? null : body, { status, headers });
  };

  const m = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get('range') || '');
  if (!m || (!m[1] && !m[2])) return send(buf, 200);
  let start = m[1] ? Number(m[1]) : Math.max(0, size - Number(m[2]));
  let end = m[1] && m[2] ? Math.min(Number(m[2]), size - 1) : size - 1;
  if (start > end || start >= size) {
    return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${size}` } });
  }
  headers.set('Content-Range', `bytes ${start}-${end}/${size}`);
  return send(buf.slice(start, end + 1), 206);
}
