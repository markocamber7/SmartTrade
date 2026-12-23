/** SmartTrade znak: zlatna linija rasta preko diskretnih svijeća na tamnoj pločici. */
export function LogoMark({ size = 30, title }: { size?: number; title?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      data-testid="logo-mark"
    >
      <defs>
        <linearGradient id="st-bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#1A2433" />
          <stop offset="1" stopColor="#06080D" />
        </linearGradient>
        <linearGradient id="st-au" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#D98A22" />
          <stop offset=".55" stopColor="#F0B45A" />
          <stop offset="1" stopColor="#FFE0A3" />
        </linearGradient>
        <radialGradient id="st-glow" cx=".78" cy=".3" r=".5">
          <stop offset="0" stopColor="#F0B45A" stopOpacity=".28" />
          <stop offset="1" stopColor="#F0B45A" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect x="1" y="1" width="62" height="62" rx="16" fill="url(#st-bg)" />
      <rect x="1" y="1" width="62" height="62" rx="16" fill="url(#st-glow)" />
      <rect x="1.5" y="1.5" width="61" height="61" rx="15.5" fill="none" stroke="#FFFFFF" strokeOpacity=".12" />
      <g fill="#FFFFFF" fillOpacity=".14">
        <rect x="17.3" y="33" width="1.4" height="19" rx=".7" />
        <rect x="15" y="37" width="6" height="11" rx="1.6" />
        <rect x="31.3" y="27" width="1.4" height="21" rx=".7" />
        <rect x="29" y="31" width="6" height="12" rx="1.6" />
        <rect x="45.3" y="22" width="1.4" height="20" rx=".7" />
        <rect x="43" y="26" width="6" height="11" rx="1.6" />
      </g>
      <path
        d="M12.5 43.5 L24 33 L32.5 39 L48.5 21.5"
        fill="none"
        stroke="url(#st-au)"
        strokeWidth="4.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="48.5" cy="21.5" r="7" fill="#F0B45A" fillOpacity=".18" />
      <circle cx="48.5" cy="21.5" r="4" fill="url(#st-au)" />
    </svg>
  );
}
