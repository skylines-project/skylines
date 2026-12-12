import { render } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import { setupRenderingTest } from '../test-helpers';

module('Integration | Component | whats-new', function (hooks) {
  setupRenderingTest(hooks);

  hooks.beforeEach(async function () {
    await this.owner.lookup('service:intl').loadAndSetLocale('en');
  });

  test('renders latest release title, bullets, and changelog link', async function (assert) {
    this.set('latest', {
      title: '0.2.2 — Unreleased',
      items: ['First item', 'Second item'],
    });

    await render(hbs`<WhatsNew @latest={{this.latest}} />`);

    assert.dom('[data-test-whats-new]').exists();
    assert.dom('[data-test-whats-new-title]').hasText('0.2.2 — Unreleased');
    assert.dom('[data-test-whats-new-items] li').exists({ count: 2 });
    assert.dom('[data-test-whats-new-items] li:nth-child(1)').hasText('First item');
    assert.dom('[data-test-whats-new-link]').hasText('Full changelog');
  });

  test('renders nothing without items', async function (assert) {
    this.set('latest', { title: '0.2.2', items: [] });

    await render(hbs`<WhatsNew @latest={{this.latest}} />`);

    assert.dom('[data-test-whats-new]').doesNotExist();
  });
});
