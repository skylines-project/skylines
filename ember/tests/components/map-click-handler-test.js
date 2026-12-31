import { render } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import { setupRenderingTest } from '../test-helpers';

module('Integration | Component | map-click-handler', function (hooks) {
  setupRenderingTest(hooks);

  test('3D hides original overlays but not the synchronized clone', async function (assert) {
    await render(hbs`
      <div class="ol-viewport">
        <div class="ol-overlaycontainer" id="standard-container">
          <div class="ol-overlay-container" id="standard-overlay">Airspaces</div>
        </div>
        <div class="ol-overlaycontainer-stopevent">
          <div class="ol-overlay-container" id="stop-event-overlay">Airspaces</div>
        </div>
        <div class="ol-overlay-container" id="cesium-overlay">Airspaces</div>
      </div>
    `);

    let standardContainer = document.getElementById('standard-container');
    let standardOverlay = document.getElementById('standard-overlay');
    let stopEventOverlay = document.getElementById('stop-event-overlay');
    let cesiumOverlay = document.getElementById('cesium-overlay');

    assert.strictEqual(getComputedStyle(stopEventOverlay).visibility, 'visible', 'original overlay is visible in 2D');

    standardContainer.classList.add('olcs-hideoverlay');

    assert.strictEqual(getComputedStyle(standardOverlay).visibility, 'hidden', 'standard overlay is hidden in 3D');
    assert.strictEqual(getComputedStyle(stopEventOverlay).visibility, 'hidden', 'stop-event overlay is hidden in 3D');
    assert.strictEqual(
      getComputedStyle(cesiumOverlay).visibility,
      'visible',
      'synchronized clone remains visible in 3D',
    );

    standardContainer.classList.remove('olcs-hideoverlay');

    assert.strictEqual(getComputedStyle(stopEventOverlay).visibility, 'visible', 'original overlay is restored in 2D');
  });
});
