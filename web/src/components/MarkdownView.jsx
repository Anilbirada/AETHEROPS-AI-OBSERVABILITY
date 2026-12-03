import React from 'react';

function renderInline(text) {
  const parts = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code
          key={i}
          style={{
            background: '#eef2ff',
            color: '#4338ca',
            padding: '1px 6px',
            borderRadius: 5,
            fontSize: '0.9em',
          }}
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

export default function MarkdownView({ content }) {
  if (!content) return null;
  const lines = String(content).split('\n');
  return (
    <div className="md-view">
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={idx} style={{ height: 6 }} />;
        if (trimmed.startsWith('### ')) {
          return <h4 key={idx} style={{ margin: '12px 0 6px', fontSize: 16, fontWeight: 700, color: '#172033' }}>{renderInline(trimmed.slice(4))}</h4>;
        }
        if (trimmed.startsWith('## ')) {
          return <h3 key={idx} style={{ margin: '14px 0 6px', fontSize: 18, fontWeight: 700, color: '#172033' }}>{renderInline(trimmed.slice(3))}</h3>;
        }
        if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
          return (
            <div key={idx} style={{ display: 'flex', gap: 8, margin: '4px 0', paddingLeft: 6, lineHeight: 1.6 }}>
              <span style={{ color: '#7957E8', fontWeight: 700 }}>•</span>
              <span>{renderInline(trimmed.slice(2))}</span>
            </div>
          );
        }
        if (/^\d+\.\s/.test(trimmed)) {
          const [numPart, ...rest] = trimmed.split(/\.\s(.+)/);
          return (
            <div key={idx} style={{ display: 'flex', gap: 8, margin: '4px 0', paddingLeft: 6, lineHeight: 1.6 }}>
              <span style={{ color: '#397BEE', fontWeight: 700 }}>{numPart}.</span>
              <span>{renderInline(rest.join('. '))}</span>
            </div>
          );
        }
        return <p key={idx} style={{ margin: '4px 0', lineHeight: 1.65 }}>{renderInline(trimmed)}</p>;
      })}
    </div>
  );
}
