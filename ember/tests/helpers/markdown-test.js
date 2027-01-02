import { module, test } from 'qunit';

import { markdown } from 'skylines/helpers/markdown';

module('Unit | Helper | markdown', function () {
  test('renders markdown formatting', function (assert) {
    assert.strictEqual(
      String(markdown(['**bold** and *italic*'])),
      '<p><strong>bold</strong> and <em>italic</em></p>\n',
    );
  });

  test('escapes raw HTML in the source text', function (assert) {
    assert.strictEqual(
      String(markdown(['<script>alert(1)</script>'])),
      '<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>\n',
    );
    assert.strictEqual(
      String(markdown(['<img src=x onerror=alert(1)>'])),
      '<p>&lt;img src=x onerror=alert(1)&gt;</p>\n',
    );
  });

  test('does not render `javascript:` links', function (assert) {
    assert.strictEqual(String(markdown(['[click](javascript:alert(1))'])), '<p>[click](javascript:alert(1))</p>\n');
  });
});
