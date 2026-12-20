import type { ReactNode } from 'react';
import { Icon } from './Icons';
export function Modal({ title, onClose, children, wide = false }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  return <div className="modal-backdrop" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}><section className={`modal ${wide ? 'wide' : ''}`} role="dialog" aria-modal="true" aria-label={title}><header className="modal-head"><div><small>SMARTDMS WORKSPACE</small><h2>{title}</h2></div><button className="icon-button" onClick={onClose} aria-label="Close"><Icon name="Close" /></button></header><div className="modal-body">{children}</div></section></div>;
}
