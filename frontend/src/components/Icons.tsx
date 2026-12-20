import type { ReactNode } from 'react';
const glyphs: Record<string, string> = { Overview:'â—«', 'Miscellaneous Tables':'▦', 'Dak Register':'â–¤', Documents:'â–§', 'Search & OCR':'âŒ•', 'Drafts & Notes':'âœŽ', 'Work Tasks':'â˜·', Approvals:'âœ“', Dispatch:'âž¤', Reports:'â–¥', 'Users & Sections':'â™™', 'Audit Trail':'â—ˆ', 'Master Data':'âš™', 'Office Files':'⊞', Upload:'â†‘', Search:'âŒ•', Bell:'â™§', Settings:'âš™', Shield:'â—ˆ', File:'â–§', Clock:'â—·', Plus:'ï¼‹', Download:'â†“', Filter:'â˜·', More:'Â·Â·Â·', Chevron:'â€º', Close:'Ã—', Scan:'â–¦', Check:'âœ“' };
export function Icon({ name, className = '' }: { name: string; className?: string }): ReactNode { return <span aria-hidden="true" className={`icon ${className}`}>{glyphs[name] ?? 'â€¢'}</span>; }

