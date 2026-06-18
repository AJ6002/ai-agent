import React from 'react';
import type { DeliveryPanel } from '../types';

interface TableWidgetProps {
  panel: DeliveryPanel;
}

export const TableWidget: React.FC<TableWidgetProps> = ({ panel }) => {
  const title = panel.title || 'Data List';
  const options = panel.options || [];

  const getSeverityStyle = (severity: string) => {
    const sev = severity.toUpperCase();
    if (sev === 'CRITICAL' || sev === 'HIGH' || sev === 'FAILED') {
      return {
        background: 'var(--accent-red-bg)',
        color: 'var(--accent-red)',
        border: '1px solid rgba(239, 68, 68, 0.25)',
      };
    } else if (sev === 'WARNING' || sev === 'MEDIUM') {
      return {
        background: 'rgba(245, 158, 11, 0.08)',
        color: '#b45309',
        border: '1px solid rgba(245, 158, 11, 0.25)',
      };
    } else {
      return {
        background: 'var(--accent-green-bg)',
        color: 'var(--accent-green)',
        border: '1px solid rgba(22, 163, 74, 0.25)',
      };
    }
  };

  return (
    <div className="panel-card" style={{ border: '1px solid var(--border-clean)', borderRadius: '12px', padding: '16px', background: 'var(--bg-card)', marginTop: '12px', boxShadow: '0 4px 6px -1px rgba(0, 0, 0, 0.05)' }}>
      <div style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--text-primary)', fontFamily: 'var(--font-display)', marginBottom: '12px', borderBottom: '1px solid var(--border-clean)', paddingBottom: '8px' }}>
        {title}
      </div>
      <div style={{ overflowX: 'auto', maxHeight: '200px', overflowY: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}>
          <thead>
            <tr style={{ borderBottom: '2px solid var(--border-clean)', color: 'var(--text-muted)', fontSize: '0.65rem', textTransform: 'uppercase', fontWeight: 800 }}>
              <th style={{ padding: '6px 8px' }}>ID</th>
              <th style={{ padding: '6px 8px' }}>Description</th>
              <th style={{ padding: '6px 8px', textAlign: 'right' }}>Status</th>
            </tr>
          </thead>
          <tbody>
            {options.length === 0 ? (
              <tr>
                <td colSpan={3} style={{ textAlign: 'center', color: 'var(--text-secondary)', fontStyle: 'italic', fontSize: '0.75rem', padding: '16px' }}>
                  No active records found.
                </td>
              </tr>
            ) : (
              options.map((item: any, idx: number) => {
                const sev = item.severity || 'OK';
                const code = item.id || item.code || `item-${idx + 1}`;
                const desc = item.description || item.message || item.rule || 'No details provided';
                const badgeStyle = getSeverityStyle(sev);

                return (
                  <tr key={idx} style={{ borderBottom: '1px solid var(--border-clean)', transition: 'background-color 0.15s' }} className="table-hover-row">
                    <td style={{ padding: '10px 8px', fontWeight: 700, fontSize: '0.75rem', fontFamily: 'var(--font-display)', color: 'var(--text-primary)' }}>
                      {code}
                    </td>
                    <td style={{ padding: '10px 8px', fontSize: '0.75rem', color: 'var(--text-secondary)', maxWidth: '240px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {desc}
                    </td>
                    <td style={{ padding: '10px 8px', textAlign: 'right' }}>
                      <span style={{ fontSize: '0.65rem', fontWeight: 800, padding: '2px 8px', borderRadius: '4px', display: 'inline-block', ...badgeStyle }}>
                        {sev}
                      </span>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
