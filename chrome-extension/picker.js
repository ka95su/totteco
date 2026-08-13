import {
  DEFAULT_FORMAT,
  DEFAULT_FORMAT_ID,
  DEFAULT_FORMAT_LABEL,
  apiFetch,
  getBaseUrl,
} from './shared.js'

const params = new URLSearchParams(location.search)
const targetUrl = params.get('url') || ''
const tabId = Number(params.get('tabId') || '0') || null

const els = {
  configError: document.getElementById('configError'),
  openOptions: document.getElementById('openOptions'),
  previewCard: document.getElementById('previewCard'),
  thumbWrap: document.getElementById('thumbWrap'),
  titleEl: document.getElementById('titleEl'),
  badgeEl: document.getElementById('badgeEl'),
  previewWarn: document.getElementById('previewWarn'),
  formError: document.getElementById('formError'),
  formatSelect: document.getElementById('formatSelect'),
  pathSelect: document.getElementById('pathSelect'),
  liveCard: document.getElementById('liveCard'),
  waitCard: document.getElementById('waitCard'),
  liveFromStart: document.getElementById('liveFromStart'),
  waitForLive: document.getElementById('waitForLive'),
  startsInEl: document.getElementById('startsInEl'),
  cancelBtn: document.getElementById('cancelBtn'),
  submitBtn: document.getElementById('submitBtn'),
}

/** @type {any} */
let preview = null
/** @type {any} */
let settings = null
let previewFailed = false
let submitting = false

const FALLBACK_PRESETS = [
  {
    format_id: 'preset_1080',
    label: '1080p以下 最高画質（推奨）',
    ytdlp_format: 'bv*[height<=1080]+ba/b',
    category: 'preset',
  },
  {
    format_id: 'preset_720',
    label: '720p以下 最高画質',
    ytdlp_format: 'bv*[height<=720]+ba/b',
    category: 'preset',
  },
  {
    format_id: DEFAULT_FORMAT_ID,
    label: DEFAULT_FORMAT_LABEL,
    ytdlp_format: DEFAULT_FORMAT,
    category: 'preset',
  },
  {
    format_id: 'preset_combined',
    label: '一体型ベスト',
    ytdlp_format: 'b',
    category: 'preset',
  },
  {
    format_id: 'preset_audio_mp3',
    label: '音声のみ MP3',
    ytdlp_format: 'audio_mp3',
    category: 'preset',
  },
]

function setFormError(msg) {
  els.formError.hidden = !msg
  els.formError.textContent = msg || ''
}

function formatStartsIn(ts) {
  if (ts == null) return ''
  const ms = Number(ts) * 1000 - Date.now()
  if (ms <= 0) return 'まもなく開始'
  const mins = Math.round(ms / 60000)
  if (mins < 60) return `約 ${mins} 分後`
  const hours = Math.round(mins / 60)
  if (hours < 48) return `約 ${hours} 時間後`
  const days = Math.round(hours / 24)
  return `約 ${days} 日後`
}

function allFormats() {
  if (!preview) return FALLBACK_PRESETS
  return [...(preview.presets || []), ...(preview.formats || [])]
}

function fillFormats() {
  const groups = {
    preset: 'プリセット',
    combined: '映像+音声',
    video: '映像のみ',
    audio: '音声のみ',
  }
  const list = allFormats()
  els.formatSelect.innerHTML = ''
  for (const [cat, label] of Object.entries(groups)) {
    const opts = list.filter((o) => o.category === cat)
    if (!opts.length) continue
    const og = document.createElement('optgroup')
    og.label = label
    for (const opt of opts) {
      const o = document.createElement('option')
      o.value = opt.format_id
      o.textContent = opt.label
      og.appendChild(o)
    }
    els.formatSelect.appendChild(og)
  }
  if (!els.formatSelect.options.length) {
    for (const opt of FALLBACK_PRESETS) {
      const o = document.createElement('option')
      o.value = opt.format_id
      o.textContent = opt.label
      els.formatSelect.appendChild(o)
    }
  }
  els.formatSelect.value = DEFAULT_FORMAT_ID
  if (els.formatSelect.selectedIndex < 0) els.formatSelect.selectedIndex = 0
  els.formatSelect.disabled = false
}

function fillPaths() {
  const paths = settings?.allowed_output_paths?.length
    ? settings.allowed_output_paths
    : [settings?.default_output_path || '/downloads'].filter(Boolean)
  els.pathSelect.innerHTML = ''
  for (const p of paths) {
    const o = document.createElement('option')
    o.value = p
    o.textContent = p
    els.pathSelect.appendChild(o)
  }
  const def = settings?.default_output_path
  if (def && paths.includes(def)) els.pathSelect.value = def
  els.pathSelect.disabled = false
}

function renderPreviewSuccess() {
  els.thumbWrap.classList.remove('skeleton')
  els.titleEl.classList.remove('skeleton-text')
  els.titleEl.textContent = preview?.title || targetUrl

  els.thumbWrap.replaceChildren()
  if (preview?.thumbnail) {
    const img = document.createElement('img')
    img.src = preview.thumbnail
    img.alt = ''
    els.thumbWrap.appendChild(img)
  } else {
    els.thumbWrap.style.background = '#020617'
  }

  const isUpcoming = preview?.live_status === 'is_upcoming'
  els.badgeEl.hidden = !(preview?.is_live || isUpcoming)
  els.badgeEl.innerHTML = ''
  if (preview?.is_live) {
    els.badgeEl.innerHTML = '<span class="pill live">LIVE</span>'
  } else if (isUpcoming) {
    els.badgeEl.innerHTML = '<span class="pill upcoming">プレミア予定</span>'
  }

  els.liveCard.hidden = !preview?.is_live
  els.liveFromStart.checked = !!preview?.is_live

  els.waitCard.hidden = !isUpcoming
  els.waitForLive.checked = isUpcoming
  const starts = formatStartsIn(preview?.release_timestamp)
  els.startsInEl.hidden = !starts
  els.startsInEl.textContent = starts

  els.previewWarn.hidden = true
  els.submitBtn.disabled = false
}

function renderPreviewFallback() {
  previewFailed = true
  els.thumbWrap.classList.remove('skeleton')
  els.titleEl.classList.remove('skeleton-text')
  els.titleEl.textContent = targetUrl
  els.thumbWrap.textContent = ''
  els.badgeEl.hidden = true
  els.liveCard.hidden = true
  els.waitCard.hidden = true
  els.previewWarn.hidden = false
  fillFormats()
  els.submitBtn.disabled = false
}

function selectedFormat() {
  const id = els.formatSelect.value
  return allFormats().find((o) => o.format_id === id) || FALLBACK_PRESETS[0]
}

async function load() {
  if (!targetUrl) {
    setFormError('URL がありません')
    return
  }

  try {
    await getBaseUrl()
    await apiFetch('/api/health')
  } catch {
    els.configError.hidden = false
    els.submitBtn.disabled = true
    return
  }

  try {
    const [previewRes, settingsRes] = await Promise.all([
      apiFetch('/api/preview', { method: 'POST', body: JSON.stringify({ url: targetUrl }) }),
      apiFetch('/api/settings').catch(() => null),
    ])
    preview = previewRes
    settings = settingsRes
    fillPaths()
    fillFormats()
    renderPreviewSuccess()
  } catch {
    try {
      settings = await apiFetch('/api/settings')
    } catch {
      settings = null
    }
    fillPaths()
    renderPreviewFallback()
  }
}

async function submit() {
  if (submitting) return
  const format = selectedFormat()
  if (!format) return

  submitting = true
  els.submitBtn.disabled = true
  els.submitBtn.textContent = '追加中…'
  setFormError('')

  const isUpcoming = preview?.live_status === 'is_upcoming'
  const body = {
    url: targetUrl,
    format: format.ytdlp_format,
    format_label: format.label,
    live_from_start: !!preview?.is_live && els.liveFromStart.checked,
    wait_for_live: !!isUpcoming && els.waitForLive.checked,
    output_path: els.pathSelect.value || undefined,
    title: preview?.title || undefined,
    thumbnail: preview?.thumbnail || undefined,
    release_timestamp: preview?.release_timestamp ?? undefined,
  }

  try {
    const job = await apiFetch('/api/downloads', {
      method: 'POST',
      body: JSON.stringify(body),
    })
    await chrome.runtime.sendMessage({
      type: 'download_queued',
      job,
      tabId,
      previewFailed,
    })
    window.close()
  } catch (err) {
    setFormError(err instanceof Error ? err.message : '追加に失敗しました')
    submitting = false
    els.submitBtn.disabled = false
    els.submitBtn.textContent = 'ダウンロード開始'
  }
}

els.cancelBtn.addEventListener('click', () => window.close())
els.submitBtn.addEventListener('click', submit)
els.openOptions.addEventListener('click', () => chrome.runtime.openOptionsPage())

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') window.close()
  if (e.key === 'Enter' && !els.submitBtn.disabled) {
    e.preventDefault()
    submit()
  }
})

load()
