import { visit, currentURL, waitFor, click } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { setupApplicationTest } from '../test-helpers';

module('Acceptance | changelog', function (hooks) {
  setupApplicationTest(hooks);

  test('renders the changelog page', async function (assert) {
    await visit('/about/changelog');

    assert.equal(currentURL(), '/about/changelog');
    assert.dom('[data-test-changelog-content]').includesText('Changelog');
    assert.dom('[data-test-changelog-content]').includesText('Test changelog entry');
  });

  test('footer version links to the changelog page', async function (assert) {
    await visit('/');
    await waitFor('[data-test-footer-version]');

    assert.dom('[data-test-footer-version]').hasText('0.2.2-test');

    await click('[data-test-footer-version]');
    assert.equal(currentURL(), '/about/changelog');
  });

  test('about page links to the changelog', async function (assert) {
    await visit('/');

    assert.dom('a[href="/about/changelog"]').exists();
  });

  test("home page shows a What's New summary from the changelog", async function (assert) {
    await visit('/');

    assert.dom('[data-test-whats-new]').exists();
    assert.dom('[data-test-whats-new-title]').hasText('0.2.2 — Unreleased');
    assert.dom('[data-test-whats-new-items] li').exists({ count: 2 });
    assert.dom('[data-test-whats-new-link]').hasText('Full changelog');

    await click('[data-test-whats-new-link]');
    assert.equal(currentURL(), '/about/changelog');
  });
});
