import React, { useState } from 'react';
import type { AnyWidget } from '../../types/widgets';
import { AssetSelector } from './AssetSelector';
import { TimeRangeSelector } from './TimeRangeSelector';

interface ClarificationCardProps {
  clarificationId: string;
  widgets: AnyWidget[];
  isResolved?: boolean;
  onSubmit: (clarificationId: string, answers: Record<string, any>) => void;
  resolvedAnswers?: Record<string, any>;
}

export const ClarificationCard: React.FC<ClarificationCardProps> = ({
  clarificationId,
  widgets,
  isResolved = false,
  onSubmit,
  resolvedAnswers,
}) => {
  const [answers, setAnswers] = useState<Record<string, any>>(resolvedAnswers || {});

  const handleValueChange = (parameter: string, val: any) => {
    setAnswers((prev) => ({
      ...prev,
      [parameter]: val,
    }));
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isResolved) return;
    onSubmit(clarificationId, answers);
  };

  if (isResolved) {
    return (
      <div
        className="step-detail-card"
        style={{
          marginTop: '12px',
          padding: '16px',
          border: '1px solid var(--border-clean)',
          borderRadius: '12px',
          background: 'var(--bg-primary)',
          width: '100%',
          maxWidth: '500px',
        }}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
          {widgets.map((widget) => {
            const val = answers[widget.target_parameter] || resolvedAnswers?.[widget.target_parameter];
            let displayVal = 'N/A';
            
            if (widget.widget_type === 'asset_selector' || widget.widget_type === 'multi_asset_selector') {
              const selectedIds = Array.isArray(val) ? val : val ? [val] : [];
              const labels = selectedIds.map(id => {
                const opt = widget.options?.find(o => o.id === id);
                return opt ? opt.label : id;
              });
              displayVal = labels.join(', ') || 'N/A';
            } else if (widget.widget_type === 'time_range_selector') {
              displayVal = val ? `${val.from} to ${val.to}` : 'N/A';
            } else if (widget.widget_type === 'dropdown' || widget.widget_type === 'radio_group') {
              const opt = widget.options?.find(o => o.id === val);
              displayVal = opt ? opt.label : String(val || 'N/A');
            } else {
              displayVal = String(val || 'N/A');
            }
            
            return (
              <div 
                key={widget.target_parameter} 
                style={{ 
                  display: 'flex', 
                  alignItems: 'center', 
                  gap: '8px', 
                  fontSize: '0.8rem', 
                  color: 'var(--text-secondary)' 
                }}
              >
                <span style={{ color: 'var(--accent-green)', fontWeight: 'bold', fontSize: '1.15rem' }}>✓</span>
                <span style={{ fontWeight: 700, textTransform: 'capitalize' }}>
                  {widget.target_parameter.replace('_', ' ')}:
                </span>
                <span style={{ color: 'var(--text-primary)', fontWeight: 500 }}>{displayVal}</span>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  const isFormValid = () => {
    // Check if required widgets are filled
    for (const widget of widgets) {
      if (widget.required) {
        const val = answers[widget.target_parameter];
        if (val === undefined || val === null || val === '') {
          return false;
        }
        if (Array.isArray(val) && val.length === 0) {
          return false;
        }
      }
    }
    return true;
  };

  return (
    <div
      className="step-detail-card"
      style={{
        marginTop: '12px',
        padding: '16px',
        border: '1px solid var(--border-clean)',
        borderRadius: '12px',
        background: 'var(--bg-card)',
        boxShadow: 'var(--card-shadow)',
        width: '100%',
        maxWidth: '500px',
      }}
    >
      <form onSubmit={handleFormSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
        <div className="step-detail-header" style={{ borderBottom: '1px solid var(--border-clean)', paddingBottom: '10px' }}>
          <h4 style={{ margin: 0, fontSize: '0.95rem', fontWeight: 700, color: 'var(--text-primary)' }}>
            Clarification Required
          </h4>
          <p style={{ margin: '4px 0 0 0', fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
            Please provide the following details to proceed.
          </p>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {widgets.map((widget) => {
            const val = answers[widget.target_parameter];

            if (widget.widget_type === 'asset_selector' || widget.widget_type === 'multi_asset_selector') {
              return (
                <AssetSelector
                  key={widget.target_parameter}
                  widget={widget}
                  value={val || []}
                  onChange={(newVal) => handleValueChange(widget.target_parameter, newVal)}
                  disabled={isResolved}
                />
              );
            }

            if (widget.widget_type === 'time_range_selector') {
              return (
                <TimeRangeSelector
                  key={widget.target_parameter}
                  widget={widget}
                  value={val || null}
                  onChange={(newVal) => handleValueChange(widget.target_parameter, newVal)}
                  disabled={isResolved}
                />
              );
            }

            // unit_selector, site_selector, tag_selector — all rendered as a radio/option list
            if (
              widget.widget_type === 'unit_selector' ||
              widget.widget_type === 'site_selector' ||
              widget.widget_type === 'tag_selector'
            ) {
              const labelMap: Record<string, string> = {
                unit_selector: 'Select Unit',
                site_selector: 'Select Site',
                tag_selector: 'Select Tag / KPI',
              };
              return (
                <div key={widget.target_parameter} className="form-section">
                  <label className="form-label">
                    {labelMap[widget.widget_type]}{widget.required && <span style={{ color: 'red' }}> *</span>}
                  </label>
                  <div className="radio-status-list">
                    {(widget.options || []).map((opt) => {
                      const isSelected = val === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          disabled={isResolved}
                          className={`radio-status-item ${isSelected ? 'selected' : ''}`}
                          onClick={() => handleValueChange(widget.target_parameter, opt.id)}
                          style={{ width: '100%', textAlign: 'left', cursor: isResolved ? 'not-allowed' : 'pointer' }}
                        >
                          <div className="radio-dot" />
                          <span style={{ fontSize: '0.8rem' }}>{opt.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            }

            if (widget.widget_type === 'dropdown') {
              return (
                <div key={widget.target_parameter} className="form-section">
                  <label className="form-label">
                    {widget.target_parameter} {widget.required && <span style={{ color: 'red' }}>*</span>}
                  </label>
                  <select
                    disabled={isResolved}
                    value={val || ''}
                    onChange={(e) => handleValueChange(widget.target_parameter, e.target.value)}
                    style={{
                      width: '100%',
                      padding: '8px 12px',
                      border: '1px solid var(--border-clean)',
                      borderRadius: '8px',
                      fontSize: '0.8rem',
                      background: 'var(--bg-card)',
                      color: 'var(--text-primary)',
                      outline: 'none',
                    }}
                  >
                    <option value="">Select an option...</option>
                    {(widget.options || []).map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              );
            }

            if (widget.widget_type === 'radio_group') {
              return (
                <div key={widget.target_parameter} className="form-section">
                  <label className="form-label">
                    {widget.target_parameter} {widget.required && <span style={{ color: 'red' }}>*</span>}
                  </label>
                  <div className="radio-status-list">
                    {(widget.options || []).map((opt) => {
                      const isSelected = val === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          disabled={isResolved}
                          className={`radio-status-item ${isSelected ? 'selected' : ''}`}
                          onClick={() => handleValueChange(widget.target_parameter, opt.id)}
                          style={{
                            width: '100%',
                            textAlign: 'left',
                            cursor: isResolved ? 'not-allowed' : 'pointer',
                          }}
                        >
                          <div className="radio-dot" />
                          <span style={{ fontSize: '0.8rem' }}>{opt.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            }

            if (widget.widget_type === 'free_text') {
              return (
                <div key={widget.target_parameter} className="form-section">
                  <label className="form-label">
                    {widget.target_parameter} {widget.required && <span style={{ color: 'red' }}>*</span>}
                  </label>
                  <input
                    type="text"
                    disabled={isResolved}
                    placeholder={widget.placeholder || 'Type here...'}
                    value={val || ''}
                    onChange={(e) => handleValueChange(widget.target_parameter, e.target.value)}
                    style={{
                      width: '100%',
                      padding: '8px 12px',
                      border: '1px solid var(--border-clean)',
                      borderRadius: '8px',
                      fontSize: '0.8rem',
                      background: 'var(--bg-card)',
                      color: 'var(--text-primary)',
                      outline: 'none',
                    }}
                  />
                </div>
              );
            }

            if (widget.widget_type === 'confirmation') {
              return (
                <div key={widget.target_parameter} className="form-section" style={{ flexDirection: 'row', alignItems: 'center', gap: '8px' }}>
                  <input
                    type="checkbox"
                    disabled={isResolved}
                    checked={!!val}
                    onChange={(e) => handleValueChange(widget.target_parameter, e.target.checked)}
                    style={{ cursor: isResolved ? 'not-allowed' : 'pointer' }}
                  />
                  <span style={{ fontSize: '0.8rem', color: 'var(--text-primary)' }}>{widget.message}</span>
                </div>
              );
            }

            return null;
          })}
        </div>

        {!isResolved && (
          <button
            type="submit"
            disabled={!isFormValid()}
            className="send-btn"
            style={{
              marginTop: '10px',
              padding: '10px',
              justifyContent: 'center',
              width: '100%',
              background: isFormValid() ? 'var(--accent-blue)' : 'var(--text-muted)',
              cursor: isFormValid() ? 'pointer' : 'not-allowed',
            }}
          >
            Submit Parameters
          </button>
        )}
      </form>
    </div>
  );
};
