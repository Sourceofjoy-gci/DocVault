import { useEffect, useRef } from 'react';

export interface ContextMenuItem {
  label: string;
  icon?: string;
  danger?: boolean;
  disabled?: boolean;
  onClick: () => void;
}

interface ContextMenuProps {
  x: number;
  y: number;
  items: ContextMenuItem[];
  onClose: () => void;
}

export default function ContextMenu({ x, y, items, onClose }: ContextMenuProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    const handleClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    };
    document.addEventListener('keydown', handleKey);
    document.addEventListener('mousedown', handleClick);
    return () => {
      document.removeEventListener('keydown', handleKey);
      document.removeEventListener('mousedown', handleClick);
    };
  }, [onClose]);

  // Adjust position to keep menu in viewport
  let left = x;
  let top = y;
  if (typeof window !== 'undefined') {
    if (left + 160 > window.innerWidth) left = window.innerWidth - 164;
    if (top + items.length * 36 > window.innerHeight) top = window.innerHeight - items.length * 36 - 8;
  }

  return (
    <div
      ref={ref}
      style={{
        position: 'fixed',
        left,
        top,
        background: '#fff',
        border: '1px solid #e5e7eb',
        borderRadius: 8,
        boxShadow: '0 4px 16px rgba(0,0,0,0.12)',
        zIndex: 200,
        minWidth: 160,
        padding: '4px 0',
        animation: 'contextMenuIn 0.1s ease-out',
      }}
    >
      <style>{`
        @keyframes contextMenuIn {
          from { opacity: 0; transform: scale(0.95); }
          to { opacity: 1; transform: scale(1); }
        }
      `}</style>
      {items.map((item, i) => (
        <div
          key={i}
          onClick={!item.disabled ? item.onClick : undefined}
          style={{
            padding: '8px 12px',
            fontSize: 13,
            cursor: item.disabled ? 'not-allowed' : 'pointer',
            color: item.danger ? '#dc2626' : item.disabled ? '#cbd5e1' : '#1e293b',
            display: 'flex',
            alignItems: 'center',
            gap: 8,
            background: 'none',
            border: 'none',
            width: '100%',
            textAlign: 'left',
          }}
          onMouseEnter={(e) => { if (!item.disabled) (e.target as HTMLElement).style.background = item.danger ? '#fef2f2' : '#f8fafc'; }}
          onMouseLeave={(e) => { (e.target as HTMLElement).style.background = 'none'; }}
        >
          {item.icon && <span style={{ fontSize: 14 }}>{item.icon}</span>}
          {item.label}
        </div>
      ))}
    </div>
  );
}