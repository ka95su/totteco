import { apiFetch, resolveTargetUrl, truncate } from './shared.js'

const MENU_ID = 'totteco-download'
const TERMINAL = new Set(['COMPLETED', 'FAILED', 'CANCELLED'])

/** @type {Map<number, { tabId: number|null, title: string|null }>} */
const watchedJobs = new Map()
let pollTimer = null

function ensureContextMenu() {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: MENU_ID,
      title: 'Totteco でダウンロード',
      contexts: ['link', 'page', 'selection'],
    })
  })
}

chrome.runtime.onInstalled.addListener(ensureContextMenu)
ensureContextMenu()

chrome.action.onClicked.addListener(() => {
  chrome.runtime.openOptionsPage()
})

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== MENU_ID) return
  const tabId = tab?.id ?? null
  const url = resolveTargetUrl(info)
  if (!url) {
    await showToast(tabId, {
      variant: 'error',
      title: '追加できませんでした',
      subtitle: '有効な URL が見つかりません',
    })
    return
  }
  await openPicker(url, tabId)
})

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === 'download_queued') {
    handleQueued(message).then(() => sendResponse({ ok: true })).catch((err) => {
      sendResponse({ ok: false, error: String(err) })
    })
    return true
  }
  return false
})

async function openPicker(url, tabId) {
  const pickerUrl =
    chrome.runtime.getURL('picker.html') +
    `?url=${encodeURIComponent(url)}&tabId=${tabId ?? ''}`

  await chrome.windows.create({
    url: pickerUrl,
    type: 'popup',
    width: 420,
    height: 560,
    focused: true,
  })
}

async function handleQueued({ job, tabId }) {
  const title = job?.title || job?.url || ''
  await showToast(tabId, {
    variant: 'success',
    title: 'キューに追加しました',
    subtitle: truncate(title, 72),
  })

  if (job?.id != null) {
    watchedJobs.set(job.id, { tabId: tabId ?? null, title: job.title || null })
    ensurePolling()
  }
}

function ensurePolling() {
  if (pollTimer || watchedJobs.size === 0) return
  pollTimer = setInterval(pollJobs, 3000)
}

function stopPollingIfIdle() {
  if (watchedJobs.size === 0 && pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

async function pollJobs() {
  if (watchedJobs.size === 0) {
    stopPollingIfIdle()
    return
  }

  for (const [id, meta] of [...watchedJobs.entries()]) {
    try {
      const job = await apiFetch(`/api/downloads/${id}`)
      if (!TERMINAL.has(job.status)) continue
      watchedJobs.delete(id)

      if (job.status === 'COMPLETED') {
        await showToast(meta.tabId, {
          variant: 'success',
          title: 'ダウンロード完了',
          subtitle: truncate(job.title || meta.title || '', 72),
          icon: 'done',
        })
      } else {
        await showToast(meta.tabId, {
          variant: 'error',
          title: 'ダウンロードに失敗しました',
          subtitle: truncate(job.error_message || job.title || meta.title || job.status, 72),
        })
      }
    } catch {
      // keep watching; transient errors
    }
  }
  stopPollingIfIdle()
}

async function ensureContentScript(tabId) {
  try {
    await chrome.tabs.sendMessage(tabId, { type: 'totteco_ping' })
    return true
  } catch {
    try {
      await chrome.scripting.insertCSS({ target: { tabId }, files: ['toast.css'] })
      await chrome.scripting.executeScript({ target: { tabId }, files: ['content.js'] })
      return true
    } catch {
      return false
    }
  }
}

async function showToast(tabId, payload) {
  if (tabId != null) {
    const ok = await ensureContentScript(tabId)
    if (ok) {
      try {
        await chrome.tabs.sendMessage(tabId, { type: 'totteco_toast', ...payload })
        return
      } catch {
        // fall through to notification
      }
    }
  }
  await notifyFallback(payload)
}

async function notifyFallback(payload) {
  const iconUrl = chrome.runtime.getURL('icons/icon128.png')
  await chrome.notifications.create({
    type: 'basic',
    iconUrl,
    title: payload.title,
    message: payload.subtitle || '',
  })
}
