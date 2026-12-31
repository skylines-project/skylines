import { click, render, settled } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import { isNone } from '@ember/utils';
import { resolve } from 'rsvp';

import { setupRenderingTest } from '../test-helpers';

module('Component | change pilot form', function (hooks) {
  setupRenderingTest(hooks);

  hooks.beforeEach(async function () {
    await this.owner.lookup('service:intl').loadAndSetLocale('en');

    this.captured = null;
    let ajax = this.owner.lookup('service:ajax');
    ajax.request = (url, options) => {
      this.captured = options.json;
      return resolve({});
    };
  });

  test('nulls the pilot name when a known pilot is selected', async function (assert) {
    this.set('flight', {
      id: 87296,
      pilot: { id: 5, name: 'Known Pilot' },
      pilotName: 'Old Free Text',
      copilot: null,
      copilotName: null,
    });

    await render(hbs`<ChangePilotForm @flightId={{87296}} @flight={{this.flight}} />`);

    await click('.panel-body form button[type=submit]');
    await settled();

    assert.equal(this.captured.pilotId, 5);
    assert.strictEqual(this.captured.pilotName, null, 'stale free-text name must not be submitted');
  });

  test('keeps the free-text name when no pilot is selected', async function (assert) {
    this.set('flight', {
      id: 87296,
      pilot: null,
      pilotName: 'Free Text Name',
      copilot: null,
      copilotName: null,
    });

    await render(hbs`<ChangePilotForm @flightId={{87296}} @flight={{this.flight}} />`);

    await click('.panel-body form button[type=submit]');
    await settled();

    assert.ok(isNone(this.captured.pilotId));
    assert.equal(this.captured.pilotName, 'Free Text Name');
  });
});
