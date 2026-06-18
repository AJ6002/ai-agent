import React from 'react';
import type { DeliveryPanel } from '../types';

interface KPIWidgetProps {
  panel: DeliveryPanel;
}

export const KPIWidget: React.FC<KPIWidgetProps> = ({ panel }) => {
  const title = panel.title || 'KPI Summary';
  const options = panel.options || [];

  return (
    <div className="panel-card" style={{ border: '1px solid var(--border-clean)', borderRadius: '12px', padding: '16px', background: 'var(--bg-card)', marginTop: '12px' }}>
      <div style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-display)', marginBottom: '14px' }}>{title}</div>
      {options.length === 0 ? (
        <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontStyle: 'italic' }}>No KPI data available.</div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(140px, 1fr))', gap: '10px' }}>
          {options.map((kpi: any, i: number) => (
            <div key={i} style={{
              border: '1px solid var(--border-clean)',
              borderRadius: '10px',
              padding: '12px',
              background: 'var(--bg-primary)',
              display: 'flex',
              flexDirection: 'column',
              gap: '4px',
            }}>
              <div style={{ fontSize: '0.65rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                {kpi.description || kpi.id}
              </div>
              <div style={{ fontSize: '1.1rem', fontWeight: 800, color: 'var(--accent-purple)', fontFamily: 'var(--font-display)' }}>
                {kpi.value ?? 'N/A'}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
