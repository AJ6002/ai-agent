import React from 'react';
import type { DeliveryPanel } from '../types';

interface BarChartWidgetProps {
  panel: DeliveryPanel;
  trendSeries?: Record<string, { timestamps: string[]; values: number[]; unit?: string }>;
}

export const BarChartWidget: React.FC<BarChartWidgetProps> = ({ panel, trendSeries }) => {
  const title = panel.title || 'Comparison';
  const options = panel.options || [];

  // Build bars from options (comparison table data) or from trend averages
  type Bar = { label: string; value: number; unit: string };
  let bars: Bar[] = [];

  if (options.length > 0) {
    // Use pre-built comparison data from planner
    bars = options.map((o: any) => ({
      label: o.asset || o.id || '',
      value: parseFloat(o.vibration_avg) || parseFloat(o.value) || 0,
      unit: '',
    }));
  } else if (trendSeries) {
    // Only use trendSeries for a bar chart if there are multiple series with real values
    const meaningful = Object.entries(trendSeries).filter(([, s]) => s.values.length > 0);
    if (meaningful.length >= 2) {
      bars = meaningful.map(([tag, s]) => {
        const avg = s.values.reduce((a, b) => a + b, 0) / s.values.length;
        return { label: tag, value: Math.round(avg * 100) / 100, unit: s.unit || '' };
      });
    }
  }

  if (bars.length === 0) {
    return (
      <div className="panel-card" style={{ border: '1px solid var(--border-clean)', borderRadius: '12px', padding: '16px', background: 'var(--bg-card)', marginTop: '12px' }}>
        <div style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-display)', marginBottom: '12px' }}>{title}</div>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100px', gap: '8px', border: '1px dashed var(--border-clean)', borderRadius: '8px', background: 'var(--bg-secondary)' }}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="var(--text-muted)" strokeWidth="1.5"><rect x="3" y="10" width="4" height="11"/><rect x="10" y="6" width="4" height="15"/><rect x="17" y="3" width="4" height="18"/></svg>
          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontWeight: 600 }}>Insufficient comparison data</span>
          <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', opacity: 0.7 }}>Need multiple assets or tags to render a comparison chart</span>
        </div>
      </div>
    );
  }

  const maxVal = Math.max(...bars.map(b => b.value), 1);

  return (
    <div className="panel-card" style={{ border: '1px solid var(--border-clean)', borderRadius: '12px', padding: '16px', background: 'var(--bg-card)', marginTop: '12px' }}>
      <div style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-display)', marginBottom: '14px' }}>{title}</div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
        {bars.map((bar, i) => (
          <div key={i} style={{ display: 'flex', alignItems: 'center', gap: '10px', fontSize: '0.75rem' }}>
            <div style={{ width: '90px', textAlign: 'right', color: 'var(--text-secondary)', flexShrink: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {bar.label}
            </div>
            <div style={{ flex: 1, background: 'var(--bg-secondary)', borderRadius: '4px', height: '20px', position: 'relative', overflow: 'hidden' }}>
              <div style={{
                width: `${(bar.value / maxVal) * 100}%`,
                height: '100%',
                background: 'var(--accent-purple)',
                borderRadius: '4px',
                transition: 'width 0.4s ease',
              }} />
            </div>
            <div style={{ width: '60px', flexShrink: 0, color: 'var(--text-primary)', fontWeight: 700 }}>
              {bar.value} {bar.unit}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
