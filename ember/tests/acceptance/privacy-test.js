import { visit, currentURL, click } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { setupApplicationTest } from '../test-helpers';
import { authenticateAs } from '../test-helpers/auth';

module('Acceptance | privacy', function (hooks) {
  setupApplicationTest(hooks);

  test('renders the privacy policy', async function (assert) {
    await visit('/privacy');

    assert.equal(currentURL(), '/privacy');
    assert.dom('h1').exists({ count: 1 });
    assert.dom('[data-test-privacy-content]').includesText('Test privacy policy');
    assert.dom('[data-test-privacy-content]').includesText('Philipp Wollschlegel');
  });

  test('footer links to the privacy policy', async function (assert) {
    await visit('/');
    await click('[data-test-footer-privacy]');

    assert.equal(currentURL(), '/privacy');
  });

  test('login and registration forms link to the privacy policy', async function (assert) {
    await visit('/login');
    assert.dom('[data-test-login-privacy="main"]').hasAttribute('href', '/privacy');

    await visit('/users/new');
    assert.dom('[data-test-register-privacy]').hasAttribute('href', '/privacy');
  });

  test('upload form links to the privacy policy', async function (assert) {
    let user = this.server.create('user');
    await authenticateAs(user);
    await visit('/flights/upload');

    assert.dom('[data-test-upload-privacy]').hasAttribute('href', '/privacy');
  });
});
