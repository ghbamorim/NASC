// Renderização mínima de markdown (mesmo subconjunto do simulador original):
// **negrito**, *itálico*, `código`, blocos ```, títulos # e listas -/*.

import type { ReactNode } from "react";

function inline(text: string, keyPrefix: string | number) {
  const pattern = /(\*\*[^*\n]+\*\*|`[^`\n]+`|\*[^*\n]+\*)/g;
  const out: ReactNode[] = [];
  let position = 0;
  let i = 0;
  for (const match of text.matchAll(pattern)) {
    out.push(text.slice(position, match.index));
    const token = match[0];
    const key = `${keyPrefix}-${i++}`;
    if (token.startsWith("**")) out.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    else if (token.startsWith("`")) out.push(<code key={key}>{token.slice(1, -1)}</code>);
    else out.push(<em key={key}>{token.slice(1, -1)}</em>);
    position = match.index + token.length;
  }
  out.push(text.slice(position));
  return out;
}

export default function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  // Atualizado dentro do forEach: a asserÃ§Ã£o evita que o TS estreite para null.
  let code = null as string[] | null;
  text.split("\n").forEach((line, index) => {
    if (line.startsWith("```")) {
      if (code) {
        blocks.push(<pre key={`c${index}`}>{code.join("\n")}</pre>);
        code = null;
      } else {
        code = [];
      }
      return;
    }
    if (code) {
      code.push(line);
      return;
    }
    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      blocks.push(<h3 key={index}>{inline(heading[2], index)}</h3>);
      return;
    }
    blocks.push(
      <div key={index}>{line.trim() ? inline(line.replace(/^[-*]\s+/, "• "), index) : " "}</div>,
    );
  });
  if (code) blocks.push(<pre key="c-end">{code.join("\n")}</pre>);
  return <>{blocks}</>;
}
