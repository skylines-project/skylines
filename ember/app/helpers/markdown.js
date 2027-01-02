import { helper } from '@ember/component/helper';
import { htmlSafe } from '@ember/string';

import { Remarkable } from 'remarkable';

// Output is marked `htmlSafe`, so raw HTML must stay disabled (stored XSS).
let remarkable = new Remarkable({ html: false });

export function markdown([text]) {
  return htmlSafe(remarkable.render(text));
}

export default helper(markdown);
