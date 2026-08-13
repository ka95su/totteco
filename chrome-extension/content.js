;(() => {
  if (window.__tottecoToastInstalled) return
  window.__tottecoToastInstalled = true

  const MAX_TOASTS = 3

  function ensureRoot() {
    let root = document.getElementById('totteco-toast-root')
    if (!root) {
      root = document.createElement('div')
      root.id = 'totteco-toast-root'
      document.documentElement.appendChild(root)
    }
    return root
  }

  function iconSvg(variant, icon) {
    if (variant === 'error') {
      return `<svg class="totteco-toast__icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="10" stroke="#ef4444" stroke-width="2"/>
        <path d="M12 7v6" stroke="#ef4444" stroke-width="2" stroke-linecap="round"/>
        <circle cx="12" cy="17" r="1.2" fill="#ef4444"/>
      </svg>`
    }
    if (icon === 'done') {
      return `<svg class="totteco-toast__icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="10" stroke="#059669" stroke-width="2"/>
        <path d="M8 12.5l2.5 2.5L16 9.5" stroke="#059669" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>`
    }
    return `<svg class="totteco-toast__icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 3v10" stroke="#059669" stroke-width="2" stroke-linecap="round"/>
      <path d="M8 10l4 4 4-4" stroke="#059669" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M5 18h14" stroke="#059669" stroke-width="2" stroke-linecap="round"/>
    </svg>`
  }

  function showToast({ variant = 'success', title, subtitle, icon }) {
    const root = ensureRoot()
    while (root.children.length >= MAX_TOASTS) {
      root.lastElementChild?.remove()
    }

    const el = document.createElement('div')
    el.className = `totteco-toast ${variant === 'error' ? 'error' : 'success'}`
    el.setAttribute('role', 'status')
    el.innerHTML = `
      ${iconSvg(variant, icon)}
      <div class="totteco-toast__body">
        <p class="totteco-toast__title"></p>
        ${subtitle ? '<p class="totteco-toast__sub"></p>' : ''}
      </div>
    `
    el.querySelector('.totteco-toast__title').textContent = title || ''
    const sub = el.querySelector('.totteco-toast__sub')
    if (sub) sub.textContent = subtitle || ''

    const ttl = variant === 'error' ? 6000 : 4500
    let closed = false
    const close = () => {
      if (closed) return
      closed = true
      el.classList.remove('is-in')
      el.classList.add('is-out')
      setTimeout(() => el.remove(), 160)
    }

    el.addEventListener('click', close)
    root.prepend(el)
    requestAnimationFrame(() => el.classList.add('is-in'))
    setTimeout(close, ttl)
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === 'totteco_ping') {
      sendResponse({ ok: true })
      return false
    }
    if (message?.type === 'totteco_toast') {
      showToast(message)
      sendResponse({ ok: true })
      return false
    }
    return false
  })
})()
