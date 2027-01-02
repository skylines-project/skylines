import { render } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import * as MockFlight from 'skylines/mirage/vcr/flights/87296';

import { setupRenderingTest } from '../../test-helpers';

module('Component | FlightDetailsTable | IGC download', function (hooks) {
  setupRenderingTest(hooks);

  hooks.beforeEach(async function () {
    await this.owner.lookup('service:intl').loadAndSetLocale('en');
  });

  test('public flights keep the plain /files link', async function (assert) {
    this.flight = deepClone(MockFlight.EXTENDED.flight);
    this.flight.privacyLevel = 0;

    await render(hbs`<FlightDetailsTable @flight={{this.flight}} />`);
    assert.dom(`a[href="/files/${this.flight.igcFile.filename}"]`).exists();
    assert.dom('[data-test-igc-download]').doesNotExist();
  });

  test('private flights use the authenticated download button', async function (assert) {
    this.flight = deepClone(MockFlight.EXTENDED.flight);
    this.flight.privacyLevel = 2;

    await render(hbs`<FlightDetailsTable @flight={{this.flight}} />`);
    assert.dom('[data-test-igc-download]').exists();
    assert.dom(`a[href="/files/${this.flight.igcFile.filename}"]`).doesNotExist();
  });
});

function deepClone(obj) {
  return JSON.parse(JSON.stringify(obj));
}
