import { ja } from '../i18n/ja'

export type DownloadStatusKey = keyof typeof ja.status

export interface StatusConfig {
  label: string
  textClass: string
  bgClass: string
  icon: 'clock' | 'arrow-down' | 'link' | 'check' | 'alert' | 'ban' | 'refresh'
}

export const STATUS_CONFIG: Record<string, StatusConfig> = {
  QUEUED: {
    label: ja.status.QUEUED,
    textClass: 'text-amber-400',
    bgClass: 'bg-amber-400/10',
    icon: 'clock',
  },
  WAITING: {
    label: ja.status.WAITING,
    textClass: 'text-orange-400',
    bgClass: 'bg-orange-400/10',
    icon: 'clock',
  },
  DOWNLOADING: {
    label: ja.status.DOWNLOADING,
    textClass: 'text-emerald-400',
    bgClass: 'bg-emerald-400/10',
    icon: 'arrow-down',
  },
  MERGING: {
    label: ja.status.MERGING,
    textClass: 'text-violet-400',
    bgClass: 'bg-violet-400/10',
    icon: 'link',
  },
  COMPLETED: {
    label: ja.status.COMPLETED,
    textClass: 'text-sky-400',
    bgClass: 'bg-sky-400/10',
    icon: 'check',
  },
  FAILED: {
    label: ja.status.FAILED,
    textClass: 'text-red-400',
    bgClass: 'bg-red-400/10',
    icon: 'alert',
  },
  CANCELLED: {
    label: ja.status.CANCELLED,
    textClass: 'text-slate-400',
    bgClass: 'bg-slate-400/10',
    icon: 'ban',
  },
  RETRYING: {
    label: ja.status.RETRYING,
    textClass: 'text-amber-400',
    bgClass: 'bg-amber-400/10',
    icon: 'refresh',
  },
  RETRY_WAIT: {
    label: ja.status.RETRY_WAIT,
    textClass: 'text-amber-400',
    bgClass: 'bg-amber-400/10',
    icon: 'refresh',
  },
  CANCEL_REQUESTED: {
    label: ja.status.CANCEL_REQUESTED,
    textClass: 'text-slate-400',
    bgClass: 'bg-slate-400/10',
    icon: 'ban',
  },
}

export function getStatusConfig(status: string): StatusConfig {
  return (
    STATUS_CONFIG[status] ?? {
      label: status,
      textClass: 'text-slate-300',
      bgClass: 'bg-slate-400/10',
      icon: 'clock' as const,
    }
  )
}

export const ACTIVE_STATUSES = new Set([
  'DOWNLOADING',
  'MERGING',
  'QUEUED',
  'WAITING',
  'RETRYING',
  'RETRY_WAIT',
  'CANCEL_REQUESTED',
])

export const IN_PROGRESS_STATUSES = new Set(['DOWNLOADING', 'MERGING'])
