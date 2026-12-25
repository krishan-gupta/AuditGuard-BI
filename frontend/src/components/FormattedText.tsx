import { Fragment, type ReactNode } from 'react';

interface FormattedTextProps {
  text: string;
  className?: string;
}

/**
 * Safely render lightweight inline Markdown (**bold**, *italic*, `code`)
 * into native React JSX nodes without dangerouslySetInnerHTML.
 */
export function FormattedText({ text, className }: FormattedTextProps) {
  if (!text) return null;

  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  const parts = text.split(tokenRegex);

  const nodes: ReactNode[] = parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-zinc-100">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={idx}
          className="px-1 py-0.5 rounded bg-zinc-800/90 font-mono text-[11px] text-cyan-300"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={idx} className="italic text-zinc-200">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <Fragment key={idx}>{part}</Fragment>;
  });

  return <span className={className}>{nodes}</span>;
}
