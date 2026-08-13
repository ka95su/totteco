import { DEFAULT_BASE_URL, getBaseUrl } from './shared.js'

const form = document.getElementById('form')
const input = document.getElementById('baseUrl')
const testBtn = document.getElementById('testBtn')
const statusEl = document.getElementById('status')

function setStatus(message, ok) {
  statusEl.hidden = !message
  statusEl.textContent = message || ''
  statusEl.classList.toggle('ok', !!ok)
  statusEl.classList.toggle('err', !!message && !ok)
}

async function load() {
  input.value = await getBaseUrl()
}

form.addEventListener('submit', async (e) => {
  e.preventDefault()
  const baseUrl = input.value.trim().replace(/\/+$/, '')
  await chrome.storage.sync.set({ baseUrl })
  setStatus('保存しました', true)
})

testBtn.addEventListener('click', async () => {
  const baseUrl = input.value.trim().replace(/\/+$/, '') || DEFAULT_BASE_URL
  testBtn.disabled = true
  setStatus('接続中…', true)
  try {
    const res = await fetch(`${baseUrl}/api/health`)
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    if (data.status !== 'ok') throw new Error('Unexpected response')
    setStatus('接続成功', true)
  } catch (err) {
    setStatus(`接続失敗: ${err instanceof Error ? err.message : String(err)}`, false)
  } finally {
    testBtn.disabled = false
  }
})

load()
