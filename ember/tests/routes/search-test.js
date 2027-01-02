import { module, test } from 'qunit';

import { setupTest } from '../test-helpers';

module('Route | search', function (hooks) {
  setupTest(hooks);

  test('URL-encodes the search text', async function (assert) {
    let route = this.owner.lookup('route:search');
    let requestedUrl;
    route.ajax.request = url => {
      requestedUrl = url;
      return Promise.resolve({ results: [] });
    };

    await route.model({ text: 'foo&bar' });
    assert.equal(requestedUrl, '/api/search?text=foo%26bar');
  });
});
