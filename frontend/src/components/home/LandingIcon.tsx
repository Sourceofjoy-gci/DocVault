export type LandingIconName =
  | 'archive'
  | 'audit'
  | 'backup'
  | 'building'
  | 'clock'
  | 'close'
  | 'cloud'
  | 'drive'
  | 'file'
  | 'folder'
  | 'grid'
  | 'legal'
  | 'lock'
  | 'mail'
  | 'metadata'
  | 'phone'
  | 'pin'
  | 'retention'
  | 'scan'
  | 'search'
  | 'shield'
  | 'upload'
  | 'users';

interface LandingIconProps {
  name: LandingIconName;
  size?: number;
  className?: string;
}

export default function LandingIcon({ name, size = 22, className = '' }: LandingIconProps) {
  const common = {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.8,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    className,
    'aria-hidden': true,
  };

  switch (name) {
    case 'archive':
      return (
        <svg {...common}>
          <path d="M4 7.5h16" />
          <path d="M5.5 7.5v11h13v-11" />
          <path d="M7 4h10l2 3.5H5L7 4Z" />
          <path d="M9.5 11h5" />
        </svg>
      );
    case 'audit':
      return (
        <svg {...common}>
          <path d="M8 5.5h8" />
          <path d="M8 10h8" />
          <path d="M8 14.5h4" />
          <path d="M6.5 21h8.2a3 3 0 0 0 2.1-.87l2.33-2.33A3 3 0 0 0 20 15.68V4.5A1.5 1.5 0 0 0 18.5 3h-13A1.5 1.5 0 0 0 4 4.5v15A1.5 1.5 0 0 0 5.5 21Z" />
          <path d="M15 21v-4a1 1 0 0 1 1-1h4" />
        </svg>
      );
    case 'backup':
      return (
        <svg {...common}>
          <path d="M4 13a8 8 0 1 0 2.35-5.65" />
          <path d="M4 5v5h5" />
          <path d="M12 8v4l3 2" />
        </svg>
      );
    case 'building':
      return (
        <svg {...common}>
          <path d="M4 20h16" />
          <path d="M6 17h12" />
          <path d="M7 10h10" />
          <path d="M8 10v7M12 10v7M16 10v7" />
          <path d="M5 8.5 12 4l7 4.5H5Z" />
        </svg>
      );
    case 'clock':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 7.5V12l3 2" />
        </svg>
      );
    case 'close':
      return (
        <svg {...common}>
          <path d="m7 7 10 10" />
          <path d="m17 7-10 10" />
        </svg>
      );
    case 'cloud':
      return (
        <svg {...common}>
          <path d="M7 18h10.2a4.3 4.3 0 0 0 .9-8.5A6.3 6.3 0 0 0 6 11.7 3.2 3.2 0 0 0 7 18Z" />
          <path d="M12 15V9" />
          <path d="m9.5 11.5 2.5-2.5 2.5 2.5" />
        </svg>
      );
    case 'drive':
      return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden>
          <path d="M9.4 3.5h5.2L21 14.4l-2.6 4.1H5.6L3 14.4 9.4 3.5Z" fill="#16a34a" />
          <path d="M9.4 3.5 3 14.4l2.6 4.1L12 7.8 9.4 3.5Z" fill="#fbbf24" />
          <path d="M14.6 3.5 21 14.4h-6.2L12 7.8l2.6-4.3Z" fill="#2563eb" />
          <path d="M5.6 18.5h12.8l2.6-4.1h-6.2L12 18.5H5.6Z" fill="#15803d" />
        </svg>
      );
    case 'file':
      return (
        <svg {...common}>
          <path d="M7 3.5h6.5L18 8v12.5H7Z" />
          <path d="M13.5 3.5V8H18" />
          <path d="M9.5 13h5" />
          <path d="M9.5 16h3" />
        </svg>
      );
    case 'folder':
      return (
        <svg {...common}>
          <path d="M3.5 6.5A1.5 1.5 0 0 1 5 5h5l2 2.5h7A1.5 1.5 0 0 1 20.5 9v8A1.5 1.5 0 0 1 19 18.5H5A1.5 1.5 0 0 1 3.5 17Z" />
          <path d="M3.5 9h17" />
        </svg>
      );
    case 'grid':
      return (
        <svg {...common}>
          <rect x="4" y="4" width="5" height="5" rx="1" />
          <rect x="15" y="4" width="5" height="5" rx="1" />
          <rect x="4" y="15" width="5" height="5" rx="1" />
          <path d="M16 15h4v4" />
          <path d="M20 15 15 20" />
        </svg>
      );
    case 'legal':
      return (
        <svg {...common}>
          <path d="M12 3v18" />
          <path d="M5 7h14" />
          <path d="m6 7-3 6h6Z" />
          <path d="m18 7-3 6h6Z" />
          <path d="M8 21h8" />
        </svg>
      );
    case 'lock':
      return (
        <svg {...common}>
          <rect x="5" y="10" width="14" height="10" rx="2" />
          <path d="M8 10V7a4 4 0 0 1 8 0v3" />
          <path d="M12 14.5v2" />
        </svg>
      );
    case 'mail':
      return (
        <svg {...common}>
          <rect x="4" y="6" width="16" height="12" rx="2" />
          <path d="m5 7.5 7 5.2 7-5.2" />
        </svg>
      );
    case 'metadata':
      return (
        <svg {...common}>
          <path d="M4 6h16" />
          <path d="M4 12h16" />
          <path d="M4 18h10" />
          <path d="M8 4v4" />
          <path d="M15 10v4" />
          <path d="M11 16v4" />
        </svg>
      );
    case 'phone':
      return (
        <svg {...common}>
          <path d="M7.5 4.5 10 8l-1.6 2a10.5 10.5 0 0 0 5.6 5.6l2-1.6 3.5 2.5-1 2.8c-.3.8-1.1 1.3-2 1.1C9.9 19.5 4.5 14.1 3.6 7.5c-.1-.9.4-1.7 1.2-2l2.7-1Z" />
        </svg>
      );
    case 'pin':
      return (
        <svg {...common}>
          <path d="M19 10.5c0 5-7 10-7 10s-7-5-7-10a7 7 0 1 1 14 0Z" />
          <circle cx="12" cy="10.5" r="2.2" />
        </svg>
      );
    case 'retention':
      return (
        <svg {...common}>
          <path d="M5 4h14" />
          <path d="M7 4v5.2a4 4 0 0 0 1.17 2.83L12 16l3.83-3.97A4 4 0 0 0 17 9.2V4" />
          <path d="M7 20h10" />
          <path d="M7 20v-5.2a4 4 0 0 1 1.17-2.83" />
          <path d="M17 20v-5.2a4 4 0 0 0-1.17-2.83" />
        </svg>
      );
    case 'scan':
      return (
        <svg {...common}>
          <path d="M5 7V5h4" />
          <path d="M15 5h4v2" />
          <path d="M19 17v2h-4" />
          <path d="M9 19H5v-2" />
          <path d="M7 12h10" />
          <path d="M8.5 9h7" />
          <path d="M8.5 15h4" />
        </svg>
      );
    case 'search':
      return (
        <svg {...common}>
          <circle cx="10.5" cy="10.5" r="5.5" />
          <path d="m15 15 5 5" />
          <path d="M8 10.5h5" />
        </svg>
      );
    case 'shield':
      return (
        <svg {...common}>
          <path d="M12 21s7-3.5 7-10V5.5L12 3 5 5.5V11c0 6.5 7 10 7 10Z" />
          <path d="m9 12 2 2 4-4" />
        </svg>
      );
    case 'upload':
      return (
        <svg {...common}>
          <path d="M12 15V4" />
          <path d="m8 8 4-4 4 4" />
          <path d="M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3" />
        </svg>
      );
    case 'users':
      return (
        <svg {...common}>
          <circle cx="12" cy="8" r="3" />
          <path d="M6.5 19a5.5 5.5 0 0 1 11 0" />
          <path d="M5.5 10.2a2.2 2.2 0 0 0 0 4.3" />
          <path d="M18.5 10.2a2.2 2.2 0 0 1 0 4.3" />
          <path d="M3 19a4 4 0 0 1 4-4" />
          <path d="M21 19a4 4 0 0 0-4-4" />
        </svg>
      );
    default:
      return null;
  }
}
