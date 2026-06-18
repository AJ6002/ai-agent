import React from 'react';
import type { AssetSelectorWidget, MultiAssetSelectorWidget } from '../../types/widgets';

interface AssetSelectorProps {
  widget: AssetSelectorWidget | MultiAssetSelectorWidget;
  value: string[];
  onChange: (value: string[]) => void;
  disabled?: boolean;
}

export const AssetSelector: React.FC<AssetSelectorProps> = ({
  widget,
  value,
  onChange,
  disabled = false,
}) => {
  const isMulti = widget.widget_type === 'multi_asset_selector';
  const options = widget.options || [];

  const handleSelect = (optionId: string) => {
    if (disabled) return;
    if (isMulti) {
      if (value.includes(optionId)) {
        onChange(value.filter((id) => id !== optionId));
      } else {
        onChange([...value, optionId]);
      }
    } else {
      onChange([optionId]);
    }
  };

  return (
    <div className="form-section">
      <label className="form-label">
        Select Asset{isMulti ? 's' : ''} {widget.required && <span style={{ color: 'red' }}>*</span>}
      </label>
      <div className="radio-status-list">
        {options.map((option) => {
          const isSelected = value.includes(option.id);
          return (
            <button
              key={option.id}
              type="button"
              disabled={disabled}
              className={`radio-status-item ${isSelected ? 'selected' : ''}`}
              onClick={() => handleSelect(option.id)}
              style={{
                width: '100%',
                textAlign: 'left',
                cursor: disabled ? 'not-allowed' : 'pointer',
                opacity: disabled && !isSelected ? 0.6 : 1,
              }}
            >
              <div className="radio-dot" />
              <div>
                <div className="item-label" style={{ fontWeight: 600 }}>{option.label}</div>
                {option.description && (
                  <div className="item-meta" style={{ fontSize: '0.75rem', opacity: 0.8 }}>
                    {option.description}
                  </div>
                )}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
};
