import React from 'react';
import { X, FileText } from 'lucide-react';
import type { DeliveryCitation } from '../types';

interface CitationWidgetProps {
  citation: DeliveryCitation;
  citationIndex: number;
  onClose: () => void;
}

export const CitationWidget: React.FC<CitationWidgetProps> = ({ citation, citationIndex, onClose }) => {
  return (
    <div style={{
      border: '1px solid var(--accent-purple)',
      borderRadius: '10px',
      padding: '12px 14px',
      background: 'var(--accent-purple-bg)',
      marginTop: '10px',
      position: 'relative',
      boxShadow: '0 4px 6px -1px rgba(124, 58, 237, 0.05)',
      animation: 'fadeIn 0.2s ease-out'
    }}>
      <button 
        onClick={onClose} 
        style={{
          position: 'absolute',
          top: '8px',
          right: '8px',
          background: 'none',
          border: 'none',
          color: 'var(--accent-purple)',
          cursor: 'pointer',
          padding: '2px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          borderRadius: '50%',
          transition: 'background-color 0.15s'
        }}
        className="close-hover-circle"
      >
        <X style={{ width: '14px', height: '14px' }} />
      </button>

      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.8rem', fontWeight: 700, color: 'var(--accent-purple)', marginBottom: '6px' }}>
        <FileText style={{ width: '13px', height: '13px' }} />
        <span>Citation Details [{citationIndex + 1}]</span>
      </div>

      <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', lineHeight: 1.45 }}>
        <p style={{ marginBottom: '6px' }}>
          <b>Verified Statement:</b> "{citation.statement}"
        </p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', fontSize: '0.7rem', borderTop: '1px dashed rgba(124, 58, 237, 0.2)', paddingTop: '6px', marginTop: '6px' }}>
          <span><b>Source Agent:</b> <code style={{ color: 'var(--accent-purple)', background: 'rgba(124, 58, 237, 0.05)', padding: '1px 4px', borderRadius: '4px' }}>{citation.source_agent}</code></span>
          <span><b>Confidence:</b> <b>{Math.round(citation.confidence * 100)}%</b></span>
          {citation.evidence_ids && citation.evidence_ids.length > 0 && (
            <span style={{ display: 'flex', alignItems: 'center', gap: '3px' }}>
              <b>Evidence IDs:</b>
              {citation.evidence_ids.map(eid => (
                <span key={eid} className="pill-tag blue" style={{ fontSize: '0.6rem', padding: '0px 4px', margin: '0 1px' }}>{eid}</span>
              ))}
            </span>
          )}
        </div>
      </div>
    </div>
  );
};
