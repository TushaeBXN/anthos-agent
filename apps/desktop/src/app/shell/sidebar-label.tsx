import type * as React from 'react'

import { cn } from '@/lib/utils'

interface SidebarPanelLabelProps extends React.ComponentProps<'span'> {
  dotClassName?: string
  glyph?: 'default' | 'flower' | 'pinned'
}

export function SidebarPanelLabel({
  children,
  className,
  dotClassName,
  glyph = 'default',
  ...props
}: SidebarPanelLabelProps) {
  return (
    <span
      className={cn(
        'flex min-w-0 items-center gap-2 pl-2 text-[0.64rem] font-semibold uppercase tracking-[0.16em] text-(--theme-primary)',
        className
      )}
      {...props}
    >
      {glyph === 'flower' ? (
        <svg
          aria-hidden="true"
          className="size-3.5 shrink-0"
          fill="none"
          viewBox="0 0 64 64"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="anthos-hdr-flower" x1="32" x2="32" y1="6" y2="58" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#E6CFA0" />
              <stop offset="55%" stopColor="#C9A84C" />
              <stop offset="100%" stopColor="#8A6E2F" />
            </linearGradient>
          </defs>
          <path d="M32 58V42C32 33 38 26 48 19" stroke="url(#anthos-hdr-flower)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="5" />
          <path d="M41 18.5L49 18L48.5 26" stroke="url(#anthos-hdr-flower)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="5" />
          <path d="M32 45C42 44 49 38 50 29" stroke="url(#anthos-hdr-flower)" strokeLinecap="round" strokeWidth="4.8" />
          <path d="M32 41C25 32 25 20 32 10C37 16 39 22 38 27" stroke="url(#anthos-hdr-flower)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="4.8" />
          <path d="M31 43C20 42 14 34 15 21C21 21 26 24 29 29" stroke="url(#anthos-hdr-flower)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="4.8" />
        </svg>
      ) : glyph === 'pinned' ? (
        <svg
          aria-hidden="true"
          className="size-3.5 shrink-0"
          fill="none"
          viewBox="0 0 24 24"
          xmlns="http://www.w3.org/2000/svg"
        >
          <defs>
            <linearGradient id="anthos-hdr-pin" x1="12" x2="12" y1="2" y2="22" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#E6CFA0" />
              <stop offset="55%" stopColor="#C9A84C" />
              <stop offset="100%" stopColor="#8A6E2F" />
            </linearGradient>
          </defs>
          <path d="M12 2L14.6 9.4L22 12L14.6 14.6L12 22L9.4 14.6L2 12L9.4 9.4L12 2Z" fill="url(#anthos-hdr-pin)" />
          <circle cx="12" cy="12" fill="#0A0800" fillOpacity="0.45" r="2" />
        </svg>
      ) : (
        <span aria-hidden="true" className={cn('dither inline-block size-2 shrink-0 rounded-[1px]', dotClassName)} />
      )}
      <span className="min-w-0 truncate leading-none">{children}</span>
    </span>
  )
}
