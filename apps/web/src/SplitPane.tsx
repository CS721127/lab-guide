import { useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';

export function useLayoutChoice<T extends string>(name: string, initial: T, choices: readonly T[]) {
  const key = 'labguide.layout.' + name;
  const [value, setValue] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(key);
      return choices.find(choice => choice === saved) ?? initial;
    } catch { return initial; }
  });
  return [value, (next: T) => {
    setValue(next);
    try { localStorage.setItem(key, next); } catch { /* Layout still works in this tab. */ }
  }] as const;
}

export default function SplitPane({ name, label, vertical, initial, first, second, className = '' }: {
  name: string; label: string; vertical?: boolean; initial: number;
  first: ReactNode; second: ReactNode; className?: string;
}) {
  const key = 'labguide.layout.split.' + name;
  const min = vertical ? 35 : 32;
  const max = vertical ? 78 : 72;
  const clamp = (number: number) => Math.min(max, Math.max(min, Math.round(number)));
  const [size, setSize] = useState(() => {
    try {
      const saved = Number(localStorage.getItem(key));
      return saved && Number.isFinite(saved) ? clamp(saved) : initial;
    } catch { return initial; }
  });
  const currentSize = clamp(size);
  function move(next: number) {
    const value = clamp(next);
    setSize(value);
    try { localStorage.setItem(key, String(value)); } catch { /* Layout still works in this tab. */ }
  }
  return <div className={'split-pane ' + className} data-axis={vertical ? 'row' : 'column'}
    style={{ '--split': currentSize + '%' } as CSSProperties}>
    <div className="split-content">{first}</div>
    <div className="split-handle" role="separator" tabIndex={0} aria-label={label}
      aria-orientation={vertical ? 'horizontal' : 'vertical'}
      aria-valuenow={currentSize} aria-valuemin={min} aria-valuemax={max}
      onPointerDown={event => {
        if (event.button !== 0) return;
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={event => {
        if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
        const bounds = event.currentTarget.parentElement!.getBoundingClientRect();
        move(vertical ? 100 * (event.clientY - bounds.top) / bounds.height
          : 100 * (event.clientX - bounds.left) / bounds.width);
      }}
      onKeyDown={event => {
        const step = vertical
          ? { ArrowUp: -3, ArrowDown: 3 }
          : { ArrowLeft: -3, ArrowRight: 3 };
        const delta = step[event.key as keyof typeof step];
        if (event.key !== 'Home' && event.key !== 'End' && delta === undefined) return;
        event.preventDefault();
        move(event.key === 'Home' ? min : event.key === 'End' ? max : currentSize + delta!);
      }} />
    <div className="split-content">{second}</div>
  </div>;
}
