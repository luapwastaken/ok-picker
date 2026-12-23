// A touch screen keeps :hover on whatever was tapped last, so every button would stay highlighted after a tap. Hover
// styles apply only where there is a real pointer: each :hover rule moves under (hover: hover).

/** `css` is flat, as esbuild leaves it (nesting lowered), so walking from brace to brace is enough */
export function hoverOnly(css) {
  let result = '';
  let at = 0;
  while (at < css.length) {
    const brace = css.indexOf('{', at);
    const semicolon = css.indexOf(';', at);
    const isStatement = css[at] === '@' && semicolon !== -1 && (brace === -1 || semicolon < brace); // @import, @charset
    if (isStatement) {
      result += css.slice(at, semicolon + 1);
      at = semicolon + 1;
      continue;
    }
    if (brace === -1) return result + css.slice(at);
    const end = closingBrace(css, brace);
    result += rule(css.slice(at, brace), css.slice(brace + 1, end));
    at = end + 1;
  }
  return result;
}

function rule(head, body) {
  if (head.startsWith('@')) {
    const holdsRules = /^@(media|supports|layer|container)/.test(head);
    return `${head}{${holdsRules ? hoverOnly(body) : body}}`;
  }
  const selectors = splitSelectors(head);
  const hover = selectors.filter((selector) => selector.includes(':hover'));
  const rest = selectors.filter((selector) => !selector.includes(':hover'));
  const plain = rest.length ? `${rest.join(',')}{${body}}` : '';
  return hover.length ? `${plain}@media (hover:hover){${hover.join(',')}{${body}}}` : plain;
}

function closingBrace(css, open) {
  let depth = 0;
  for (let at = open; at < css.length; at++) {
    if (css[at] === '{') depth++;
    else if (css[at] === '}' && --depth === 0) return at;
  }
  return css.length - 1;
}

/** at the commas, but not at those inside :is(…) or [title="…"] */
function splitSelectors(head) {
  const selectors = [];
  let depth = 0;
  let from = 0;
  for (let at = 0; at < head.length; at++) {
    if ('(['.includes(head[at])) depth++;
    else if (')]'.includes(head[at])) depth--;
    else if (head[at] === ',' && depth === 0) {
      selectors.push(head.slice(from, at));
      from = at + 1;
    }
  }
  return [...selectors, head.slice(from)];
}
