import { render } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import { setupRenderingTest } from '../test-helpers';

module('Component | tracking table row', function (hooks) {
  setupRenderingTest(hooks);

  hooks.beforeEach(async function () {
    await this.owner.lookup('service:intl').loadAndSetLocale('en');
  });

  test('shows altitude AGL when the elevation is known', async function (assert) {
    this.set('track', {
      time: '2026-12-31T10:00:00Z',
      pilot: { id: 1, name: 'John Doe' },
      altitude: 1000,
      elevation: 250,
    });

    await render(hbs`<TrackingTableRow @track={{this.track}} />`);

    assert.dom('td.numeric small').hasText('AGL');
    assert.dom('td.numeric').includesText('750');
  });

  test('falls back to MSL when the elevation is unknown', async function (assert) {
    this.set('track', {
      time: '2026-12-31T10:00:00Z',
      pilot: { id: 1, name: 'John Doe' },
      altitude: 1000,
      elevation: null,
    });

    await render(hbs`<TrackingTableRow @track={{this.track}} />`);

    assert.dom('td.numeric small').hasText('MSL');
  });
});
