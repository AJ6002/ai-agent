import React from 'react';
import type { DeliveryPanel } from '../types';

interface ChartWidgetProps {
  panel: DeliveryPanel;
  trendSeries?: Record<string, { timestamps: string[]; values: number[]; unit?: string }>;
}

export const ChartWidget: React.FC<ChartWidgetProps> = ({ panel, trendSeries }) => {
  const title = panel.title || 'Trend Chart';
  const config = panel.config || {};
  const chartSpec = (panel as any).chart_spec || {};
  const seriesKeys: string[] = chartSpec.series || [];

  const width = 500;
  const height = 180;
  const padding = 30;

  // Pick the first matching series from real data
  const firstKey = seriesKeys.find(k => trendSeries?.[k]) || Object.keys(trendSeries || {})[0];
  const realSeries = trendSeries && firstKey ? trendSeries[firstKey] : null;
  const unit = realSeries?.unit || '';

  type Point = { x: number; y: number; val: number };
  let points: Point[] = [];
  let minVal = 0;
  let maxVal = 1;

  const hasData = !!(realSeries && realSeries.values.length > 0);

  if (hasData) {
    const vals = realSeries!.values;
    minVal = Math.min(...vals);
    maxVal = Math.max(...vals);
    const range = maxVal - minVal || 1;
    points = vals.map((v, i) => ({
      x: padding + (i * (width - 2 * padding)) / Math.max(vals.length - 1, 1),
      y: height - padding - ((v - minVal) / range) * (height - 2 * padding),
      val: v,
    }));
  }

  const colorScheme = config.color_scheme || chartSpec.color_scheme || 'purple';
  const strokeColor = colorScheme === 'warning_red_blue' ? 'var(--accent-red)' : 'var(--accent-purple)';
  const fillColor = colorScheme === 'warning_red_blue' ? 'rgba(239,68,68,0.04)' : 'rgba(124,58,237,0.04)';

  // Insufficient data state — don't render a fake chart
  if (!hasData) {
    return (
      <div className="panel-card" style={{ border: '1px solid var(--border-clean)', borderRadius: '12px', padding: '16px', background: 'var(--bg-card)', marginTop: '12px', boxShadow: '0 4px 6px -1px rgba(0,0,0,0.05)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
          <span style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>{title}</span>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: `${height}px`, gap: '8px', border: '1px dashed var(--border-clean)', borderRadius: '8px', background: 'var(--bg-secondary)' }}>
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="var(--text-muted)" strokeWidth="1.5"><path d="M3 3v18h18"/><path d="M7 16l4-4 4 4 4-4"/></svg>
          <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontWeight: 600 }}>Insufficient trend data</span>
          <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', opacity: 0.7 }}>No historian series returned for {seriesKeys.join(', ') || 'this query'}</span>
        </div>
      </div>
    );
  }

  let pathD = `M ${points[0].x} ${points[0].y}`;
  for (let i = 1; i < points.length; i++) {
    const cpX = (points[i - 1].x + points[i].x) / 2;
    pathD += ` S ${cpX} ${points[i - 1].y}, ${points[i].x} ${points[i].y}`;
  }
  const fillPathD = `${pathD} L ${points[points.length - 1].x} ${height - padding} L ${points[0].x} ${height - padding} Z`;
  const lastPoint = points[points.length - 1];

  return (
    <div className="panel-card" style={{ border: '1px solid var(--border-clean)', borderRadius: '12px', padding: '16px', background: 'var(--bg-card)', marginTop: '12px', boxShadow: '0 4px 6px -1px rgba(0,0,0,0.05)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
        <span style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>
          {title}
        </span>
        <span className="pill-tag purple" style={{ fontSize: '0.65rem', padding: '2px 8px', borderRadius: '6px' }}>
          {firstKey}
        </span>
      </div>

      <div style={{ position: 'relative', width: '100%', height: `${height}px`, overflow: 'visible' }}>
        <svg width="100%" height="100%" viewBox={`0 0 ${width} ${height}`} style={{ overflow: 'visible' }}>
          <line x1={padding} y1={padding} x2={width - padding} y2={padding} stroke="var(--border-clean)" strokeDasharray="3 3" />
          <line x1={padding} y1={height / 2} x2={width - padding} y2={height / 2} stroke="var(--border-clean)" strokeDasharray="3 3" />
          <line x1={padding} y1={height - padding} x2={width - padding} y2={height - padding} stroke="var(--border-clean)" strokeDasharray="3 3" />
          <path d={fillPathD} fill={fillColor} />
          <path d={pathD} fill="none" stroke={strokeColor} strokeWidth="2.5" />
          <circle cx={lastPoint.x} cy={lastPoint.y} r="5" fill={strokeColor} stroke="#ffffff" strokeWidth="1.5" />
        </svg>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: '8px', borderTop: '1px solid var(--border-clean)', paddingTop: '8px' }}>
        <span>Min: {minVal.toFixed(2)} {unit}</span>
        <span style={{ color: strokeColor, fontWeight: 700 }}>
          Last: {lastPoint.val.toFixed(2)} {unit}
        </span>
        <span>Max: {maxVal.toFixed(2)} {unit}</span>
      </div>
    </div>
  );
};
