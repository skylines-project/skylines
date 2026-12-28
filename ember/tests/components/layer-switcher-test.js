import { click, render, settled } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import Service from '@ember/service';

import { setupRenderingTest } from '../test-helpers';

module('Integration | Component | layer-switcher', function (hooks) {
  setupRenderingTest(hooks);

  hooks.beforeEach(function () {
    this.owner.register(
      'service:map-settings',
      class extends Service {
        baseLayer = 'OpenTopoMap';
        overlayLayers = ['Airspace'];
        setBaseLayer() {}
        toggleOverlayLayer() {}
      },
    );

    this.singleclickHandler = null;
    this.set('map', {
      on: (event, handler) => {
        if (event === 'singleclick') {
          this.singleclickHandler = handler;
        }
      },
      un: () => {},
    });
  });

  test('opens panel when button is clicked', async function (assert) {
    await render(hbs`<LayerSwitcher @map={{this.map}} />`);

    assert.dom('#GraphicLayerSwitcher-open').doesNotExist('panel is closed initially');
    assert.dom('#GraphicLayerSwitcher-toggle button').exists('toggle button exists');

    await click('#GraphicLayerSwitcher-toggle button');

    assert.dom('#GraphicLayerSwitcher-open').exists('panel opens after click');
  });

  test('closes panel when button is clicked again', async function (assert) {
    await render(hbs`<LayerSwitcher @map={{this.map}} />`);

    await click('#GraphicLayerSwitcher-toggle button');
    assert.dom('#GraphicLayerSwitcher-open').exists('panel is open');

    await click('#GraphicLayerSwitcher-toggle button');
    assert.dom('#GraphicLayerSwitcher-open').doesNotExist('panel closes after second click');
  });

  test('closes panel when Escape is pressed on document', async function (assert) {
    await render(hbs`<LayerSwitcher @map={{this.map}} />`);

    await click('#GraphicLayerSwitcher-toggle button');
    assert.dom('#GraphicLayerSwitcher-open').exists('panel is open');

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await settled();

    assert.dom('#GraphicLayerSwitcher-open').doesNotExist('panel closes on Escape');
  });

  test('closes panel when map is clicked', async function (assert) {
    await render(hbs`<LayerSwitcher @map={{this.map}} />`);

    await click('#GraphicLayerSwitcher-toggle button');
    assert.dom('#GraphicLayerSwitcher-open').exists('panel is open');
    assert.ok(this.singleclickHandler, 'singleclick handler was registered');

    this.singleclickHandler();
    await settled();

    assert.dom('#GraphicLayerSwitcher-open').doesNotExist('panel closes on map click');
  });

  test('toggle button remains visible when panel is open', async function (assert) {
    await render(hbs`<LayerSwitcher @map={{this.map}} />`);

    await click('#GraphicLayerSwitcher-toggle button');

    assert.dom('#GraphicLayerSwitcher-toggle button').exists('toggle button still visible');
    assert.dom('#GraphicLayerSwitcher-open').exists('panel is open');
  });
});
