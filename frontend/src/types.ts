export interface Download {
  id: number
  url: string
  title: string | null
  thumbnail: string | null
  status: string
  progress: number
  downloaded_bytes: number
  total_bytes: number | null
  speed: number
  eta: number | null
  format: string
  format_label: string | null
  live_from_start: boolean
  wait_for_live?: boolean
  release_timestamp?: number | null
  filename: string | null
  filepath: string | null
  custom_filename?: string | null
  width?: number | null
  height?: number | null
  vcodec?: string | null
  acodec?: string | null
  fps?: number | null
  vbr?: number | null
  abr?: number | null
  tbr?: number | null
  output_path: string
  error_message: string | null
  retry_count: number
  auto_retry_count?: number
  auto_retry_max?: number
  next_retry_at?: string | null
  created_at: string
  started_at: string | null
  completed_at: string | null
}

export interface DuplicateCheck {
  exists: boolean
  downloads: Download[]
}

export interface AppSettings {
  max_concurrent_jobs: number
  fragment_concurrency: number
  auto_retry_enabled: boolean
  auto_retry_max: number
  default_output_path: string
  allowed_output_paths: string[]
  youtube_cookies_uploaded: boolean
  youtube_cookies_updated_at: string | null
  bilibili_cookies_uploaded: boolean
  bilibili_cookies_updated_at: string | null
}

export interface FormatOption {
  format_id: string
  label: string
  ytdlp_format: string
  category: string
}

export interface PreviewResponse {
  title: string | null
  thumbnail: string | null
  duration: number | null
  is_live: boolean
  live_status: string | null
  release_timestamp: number | null
  presets: FormatOption[]
  formats: FormatOption[]
}

export interface Metadata {
  title: string | null
  thumbnail: string | null
  duration: number | null
}

export interface LogEntry {
  ts: string
  level: string
  source: string
  message: string
  job_id?: number | null
}

export interface YtdlpInfo {
  version: string
  active_jobs: boolean
}

export interface YtdlpUpdateResult {
  before: string
  after: string
  updated: boolean
}
