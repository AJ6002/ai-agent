import React from 'react';
import type { TimeRangeSelectorWidget } from '../../types/widgets';

interface TimeRangeSelectorProps {
  widget: TimeRangeSelectorWidget;
  value: { from: string; to: string } | null;
  onChange: (value: { from: string; to: string } | null) => void;
  disabled?: boolean;
}

export const TimeRangeSelector: React.FC<TimeRangeSelectorProps> = ({
  widget,
  value,
  onChange,
  disabled = false,
}) => {
  const presets = [
    { label: 'Yesterday', value: 'yesterday' },
    { label: 'Last 24 Hours', value: 'last_24_hours' },
    { label: 'Last 7 Days', value: 'last_7_days' },
    { label: 'Last 30 Days', value: 'last_30_days' },
  ];

  const getPresetRange = (preset: string) => {
    const to = new Date();
    const from = new Date();
    if (preset === 'yesterday') {
      from.setDate(to.getDate() - 1);
      from.setHours(0, 0, 0, 0);
      to.setDate(to.getDate() - 1);
      to.setHours(23, 59, 59, 999);
    } else if (preset === 'last_24_hours') {
      from.setHours(to.getHours() - 24);
    } else if (preset === 'last_7_days') {
      from.setDate(to.getDate() - 7);
    } else if (preset === 'last_30_days') {
      from.setDate(to.getDate() - 30);
    }
    return { from: from.toISOString(), to: to.toISOString() };
  };

  const handlePresetSelect = (presetVal: string) => {
    if (disabled) return;
    const range = getPresetRange(presetVal);
    onChange(range);
  };

  const handleCustomChange = (field: 'from' | 'to', val: string) => {
    if (disabled) return;
    const current = value || { from: new Date().toISOString(), to: new Date().toISOString() };
    const dateStr = val ? new Date(val).toISOString() : new Date().toISOString();
    onChange({
      ...current,
      [field]: dateStr,
    });
  };

  // Helper to format ISO to datetime-local string format
  const formatToLocalDatetime = (isoStr?: string) => {
    if (!isoStr) return '';
    const date = new Date(isoStr);
    const tzoffset = date.getTimezoneOffset() * 60000; //offset in milliseconds
    const localISOTime = new Date(date.getTime() - tzoffset).toISOString().slice(0, 16);
    return localISOTime;
  };

  return (
    <div className="form-section">
      <label className="form-label">
        Select Time Range {widget.required && <span style={{ color: 'red' }}>*</span>}
      </label>
      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '12px' }}>
        {presets.map((preset) => (
          <button
            key={preset.value}
            type="button"
            disabled={disabled}
            className="footer-btn"
            style={{
              padding: '6px 12px',
              fontSize: '0.75rem',
              cursor: disabled ? 'not-allowed' : 'pointer',
              border: '1px solid var(--border-clean)',
              borderRadius: '6px',
            }}
            onClick={() => handlePresetSelect(preset.value)}
          >
            {preset.label}
          </button>
        ))}
      </div>
      <div className="form-grid-2">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <span style={{ fontSize: '0.7rem', fontWeight: 600, color: 'var(--text-secondary)' }}>FROM</span>
          <input
            type="datetime-local"
            disabled={disabled}
            value={formatToLocalDatetime(value?.from)}
            onChange={(e) => handleCustomChange('from', e.target.value)}
            style={{
              padding: '8px 12px',
              border: '1px solid var(--border-clean)',
              borderRadius: '8px',
              fontSize: '0.8rem',
              outline: 'none',
              background: 'var(--bg-card)',
              color: 'var(--text-primary)',
            }}
          />
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          <span style={{ fontSize: '0.7rem', fontWeight: 600, color: 'var(--text-secondary)' }}>TO</span>
          <input
            type="datetime-local"
            disabled={disabled}
            value={formatToLocalDatetime(value?.to)}
            onChange={(e) => handleCustomChange('to', e.target.value)}
            style={{
              padding: '8px 12px',
              border: '1px solid var(--border-clean)',
              borderRadius: '8px',
              fontSize: '0.8rem',
              outline: 'none',
              background: 'var(--bg-card)',
              color: 'var(--text-primary)',
            }}
          />
        </div>
      </div>
    </div>
  );
};
