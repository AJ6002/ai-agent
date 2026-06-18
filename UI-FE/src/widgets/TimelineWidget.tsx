import React from 'react';
import type { DeliveryPanel } from '../types';

interface TimelineWidgetProps {
  panel: DeliveryPanel;
}

export const TimelineWidget: React.FC<TimelineWidgetProps> = ({ panel }) => {
  const title = panel.title || 'Alarm Timeline';
  const options = panel.options || [];

  const sevColor = (sev: string) => {
    const s = (sev || '').toUpperCase();
    if (s === 'CRITICAL') return 'var(--accent-red)';
    if (s === 'WARNING') return '#b45309';
    return 'var(--accent-green)';
  };

  return (
    <div className="panel-card" style={{ border: '1px solid var(--border-clean)', borderRadius: '12px', padding: '16px', background: 'var(--bg-card)', marginTop: '12px' }}>
      <div style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-display)', marginBottom: '14px' }}>{title}</div>
      {options.length === 0 ? (
        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontStyle: 'italic' }}>No alarm events to display.</div>
      ) : (
        <div style={{ position: 'relative', paddingLeft: '20px' }}>
          {/* Vertical spine */}
          <div style={{ position: 'absolute', left: '7px', top: '8px', bottom: '8px', width: '2px', background: 'var(--border-clean)' }} />
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            {options.map((event: any, i: number) => (
              <div key={i} style={{ display: 'flex', alignItems: 'flex-start', gap: '12px', position: 'relative' }}>
                {/* Dot */}
                <div style={{
                  width: '12px', height: '12px', borderRadius: '50%',
                  background: sevColor(event.severity),
                  flexShrink: 0, marginTop: '2px',
                  border: '2px solid var(--bg-card)',
                  boxShadow: `0 0 0 2px ${sevColor(event.severity)}`,
                }} />
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                    {event.id} — {event.description}
                  </div>
                  {event.timestamp && (
                    <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)', marginTop: '2px' }}>
                      {new Date(event.timestamp).toLocaleTimeString()}
                    </div>
                  )}
                </div>
                <span style={{
                  fontSize: '0.6rem', fontWeight: 800, padding: '2px 6px', borderRadius: '4px',
                  color: sevColor(event.severity),
                  border: `1px solid ${sevColor(event.severity)}`,
                  flexShrink: 0,
                }}>
                  {event.severity}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
