import React, { useState } from 'react';
import { Lock, Play, Check } from 'lucide-react';
import type { DeliveryPanel } from '../types';

interface ActionWidgetProps {
  panel: DeliveryPanel;
  role: string;
}

export const ActionWidget: React.FC<ActionWidgetProps> = ({ panel, role }) => {
  const title = panel.title || 'Control Panel';
  const panelId = panel.id;
  const isManager = role === 'Manager';

  // Value states for widgets
  const [sliderVal, setSliderVal] = useState<number>(panel.default_value ?? 50);
  const [switchChecked, setSwitchChecked] = useState<boolean>(panel.default_value === true);
  const [transientSuccess, setTransientSuccess] = useState<string | null>(null);

  const triggerSuccessMsg = (msg: string) => {
    setTransientSuccess(msg);
    setTimeout(() => {
      setTransientSuccess(null);
    }, 3000);
  };

  const handleApplySlider = () => {
    triggerSuccessMsg(`Command Accepted: Setpoint changed to ${sliderVal} on unit ${panelId}.`);
  };

  const handleToggleSwitch = (e: React.ChangeEvent<HTMLInputElement>) => {
    const checked = e.target.checked;
    setSwitchChecked(checked);
    triggerSuccessMsg(`Command Accepted: Switch ${panelId} set to ${checked ? 'ON' : 'OFF'}.`);
  };

  const handleButtonClick = () => {
    triggerSuccessMsg(`Command Accepted: Trigger action '${panel.label || 'Execute'}' completed successfully.`);
  };

  const renderWidgetBody = () => {
    switch (panel.widget_type) {
      case 'setpoint_slider': {
        const min = panel.min ?? 0;
        const max = panel.max ?? 100;
        const step = panel.step ?? 1;

        return (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            <div style={{ display: 'flex', justifyItems: 'center', justifyContent: 'space-between', fontSize: '0.75rem', fontWeight: 600 }}>
              <span style={{ color: 'var(--text-secondary)' }}>Range: {min} - {max}</span>
              {isManager ? (
                <span style={{ color: 'var(--accent-purple)', fontWeight: 700 }}>Current: {sliderVal}</span>
              ) : (
                <span style={{ fontSize: '0.65rem', fontWeight: 800, padding: '2px 6px', borderRadius: '4px', background: 'var(--accent-red-bg)', color: 'var(--accent-red)', display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
                  <Lock style={{ width: '10px', height: '10px' }} /> LOCKED
                </span>
              )}
            </div>
            <input
              type="range"
              min={min}
              max={max}
              step={step}
              value={sliderVal}
              disabled={!isManager}
              onChange={(e) => setSliderVal(Number(e.target.value))}
              style={{
                width: '100%',
                accentColor: isManager ? 'var(--accent-purple)' : 'var(--text-muted)',
                cursor: isManager ? 'pointer' : 'not-allowed',
                height: '5px',
                borderRadius: '5px',
                background: 'var(--border-clean)',
                outline: 'none',
              }}
            />
            {isManager && (
              <button
                onClick={handleApplySlider}
                style={{
                  width: '100%',
                  border: '1px solid var(--accent-purple)',
                  color: 'var(--accent-purple)',
                  background: 'var(--accent-purple-bg)',
                  fontSize: '0.75rem',
                  fontWeight: 700,
                  padding: '8px',
                  borderRadius: '8px',
                  marginTop: '6px',
                  cursor: 'pointer',
                  transition: 'all 0.2s',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  gap: '4px',
                }}
              >
                <span>Apply Setpoint Change</span>
              </button>
            )}
          </div>
        );
      }

      case 'control_switch': {
        return (
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>Switch Status</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              {isManager ? (
                <label style={{ position: 'relative', display: 'inline-block', width: '38px', height: '22px' }}>
                  <input
                    type="checkbox"
                    checked={switchChecked}
                    onChange={handleToggleSwitch}
                    style={{ opacity: 0, width: 0, height: 0 }}
                  />
                  <span
                    style={{
                      position: 'absolute',
                      cursor: 'pointer',
                      top: 0,
                      left: 0,
                      right: 0,
                      bottom: 0,
                      backgroundColor: switchChecked ? 'var(--accent-purple)' : '#ccc',
                      borderRadius: '20px',
                      transition: '0.3s',
                    }}
                  >
                    <span
                      style={{
                        position: 'absolute',
                        content: '""',
                        height: '16px',
                        width: '16px',
                        left: '3px',
                        bottom: '3px',
                        backgroundColor: 'white',
                        borderRadius: '50%',
                        transition: '0.3s',
                        transform: switchChecked ? 'translateX(16px)' : 'none',
                      }}
                    />
                  </span>
                </label>
              ) : (
                <span style={{ fontSize: '0.65rem', fontWeight: 800, padding: '2px 6px', borderRadius: '4px', background: 'var(--accent-red-bg)', color: 'var(--accent-red)', display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
                  <Lock style={{ width: '10px', height: '10px' }} /> LOCKED
                </span>
              )}
            </div>
          </div>
        );
      }

      case 'command_button': {
        const btnLabel = panel.label || 'Execute Action';
        return (
          <div>
            <button
              disabled={!isManager}
              onClick={handleButtonClick}
              style={{
                width: '100%',
                border: 'none',
                color: isManager ? 'white' : 'var(--text-muted)',
                background: isManager ? 'var(--accent-blue)' : 'var(--border-clean)',
                fontSize: '0.75rem',
                fontWeight: 700,
                padding: '10px',
                borderRadius: '8px',
                cursor: isManager ? 'pointer' : 'not-allowed',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '6px',
                transition: 'all 0.2s',
                boxShadow: isManager ? '0 2px 4px rgba(59, 130, 246, 0.15)' : 'none',
              }}
            >
              {isManager ? (
                <Play style={{ width: '12px', height: '12px', fill: 'white' }} />
              ) : (
                <Lock style={{ width: '12px', height: '12px' }} />
              )}
              <span>{btnLabel}</span>
            </button>
          </div>
        );
      }

      default:
        return null;
    }
  };

  return (
    <div className="panel-card" style={{ border: '1px solid var(--border-clean)', borderRadius: '12px', padding: '16px', background: 'var(--bg-card)', marginTop: '12px', boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.05)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
        <span style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>
          {title}
        </span>
        <span style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}>ID: {panelId}</span>
      </div>

      {renderWidgetBody()}

      {transientSuccess && (
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.7rem', color: 'var(--accent-green)', fontWeight: 600, marginTop: '8px', background: 'var(--accent-green-bg)', padding: '6px 10px', borderRadius: '6px', border: '1px solid rgba(22, 163, 74, 0.15)' }}>
          <Check style={{ width: '12px', height: '12px' }} />
          <span>{transientSuccess}</span>
        </div>
      )}
    </div>
  );
};
