// Nur vom lokalen Python-Host vor board.js geladen.
(() => {
  const demo = document.currentScript.dataset.mode === 'demo'
  document.documentElement.dataset.pythonBoard = demo ? 'demo' : 'live'
  const key = 'mailboard-browser-session'
  const token = location.hash.slice(1) || sessionStorage.getItem(key)
  if (location.hash) {
    history.replaceState(null, '', location.pathname)
    sessionStorage.setItem(key, token)
  }
  if (demo) return
  async function post(path, payload) {
    const response = await fetch(path, {method: 'POST', credentials: 'omit',
      headers: {'Content-Type': 'application/json', Authorization: 'Bearer ' + token},
      body: JSON.stringify(payload)})
    if (!response.ok) throw Error('Browser-Sitzung ungültig. Bitte Mail-Board.cmd erneut starten.')
    const reply = await response.json()
    if ('error' in reply) throw Error(reply.error)
    return reply.value
  }
  let session
  window.__TAURI__ = {core: {async invoke(command, args = {}) {
    session ??= post('/session', {})
    return post('/invoke', {page: await session, command, args})
  }}}
})()
