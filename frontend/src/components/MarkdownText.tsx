import { Fragment, ReactNode } from 'react';

function renderInline(text: string): ReactNode[] {
  const parts: ReactNode[] = [];
  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith('**') && token.endsWith('**')) {
      parts.push(<strong key={match.index}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith('`') && token.endsWith('`')) {
      parts.push(<code key={match.index}>{token.slice(1, -1)}</code>);
    }
    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

export function MarkdownText({ content }: { content: string }) {
  const lines = content.replace(/\r\n/g, '\n').split('\n');
  const blocks: ReactNode[] = [];
  let listItems: Array<{ ordered: boolean; text: string }> = [];

  const flushList = (keyBase: number) => {
    if (listItems.length === 0) return;
    const isOrdered = listItems[0].ordered;
    const Tag = isOrdered ? 'ol' : 'ul';
    blocks.push(
      <Tag className="md-list" key={`list-${keyBase}`}>
        {listItems.map((item, idx) => (
          <li key={idx}>{renderInline(item.text)}</li>
        ))}
      </Tag>
    );
    listItems = [];
  };

  lines.forEach((rawLine, index) => {
    const line = rawLine.trim();
    if (!line) {
      flushList(index);
      return;
    }

    const bulletMatch = /^[-*•]\s+(.*)$/.exec(line);
    const orderedMatch = /^(\d+)[.、)]\s+(.*)$/.exec(line);

    if (bulletMatch) {
      if (listItems.length > 0 && listItems[0].ordered) flushList(index);
      listItems.push({ ordered: false, text: bulletMatch[1] });
      return;
    }

    if (orderedMatch) {
      if (listItems.length > 0 && !listItems[0].ordered) flushList(index);
      listItems.push({ ordered: true, text: orderedMatch[2] });
      return;
    }

    flushList(index);

    const headingMatch = /^#{1,4}\s+(.*)$/.exec(line);
    if (headingMatch) {
      blocks.push(
        <h4 className="md-heading" key={`h-${index}`}>
          {renderInline(headingMatch[1])}
        </h4>
      );
      return;
    }

    blocks.push(
      <p className="md-paragraph" key={`p-${index}`}>
        {renderInline(line)}
      </p>
    );
  });

  flushList(lines.length);

  return <div className="md-content">{blocks.map((block, idx) => <Fragment key={idx}>{block}</Fragment>)}</div>;
}
