import { render, settled } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import { run } from '@ember/runloop';

import { fromLonLat } from 'ol/proj';

import { setupRenderingTest } from '../test-helpers';

module('Integration | Component | map-click-handler', function (hooks) {
  setupRenderingTest(hooks);

  test('renders "Open in Maps" link with geo: URI of the clicked location', async function (assert) {
    let clickHandler;
    let overlayElement;
    this.set('map', {
      on: (event, handler) => {
        if (event === 'click') {
          clickHandler = handler;
        }
      },
      // ol/Overlay moves the element into its own container div
      addOverlay: overlay => {
        overlayElement = overlay.getElement();
      },
      removeOverlay: () => {},
    });

    await render(hbs`<MapClickHandler @map={{this.map}} />`);

    run(() => clickHandler({ coordinate: fromLonLat([8.5, 50]) }));
    await settled();

    let link = overlayElement.querySelector('a');
    assert.dom(link).hasText('Open in Maps');

    let [lat, lon] = link.getAttribute('href').slice(4).split(',').map(Number);
    assert.ok(Math.abs(lat - 50) < 1e-9, `latitude in geo: URI (${lat})`);
    assert.ok(Math.abs(lon - 8.5) < 1e-9, `longitude in geo: URI (${lon})`);
  });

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
