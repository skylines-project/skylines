import { render, settled } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import { run } from '@ember/runloop';

import { fromLonLat } from 'ol/proj';

import { setupRenderingTest } from '../test-helpers';

function createMap() {
  let listeners = {};
  return {
    on(type, fn) {
      listeners[type] = listeners[type] || [];
      listeners[type].push(fn);
    },
    click(event) {
      (listeners.click || []).forEach(fn => fn(event));
    },
    addOverlay() {},
    removeOverlay() {},
    getPixelFromCoordinate() {
      return [0, 0];
    },
  };
}

function createFlights({ closestPoint = [10, 20, 100, 43275], hit = true } = {}) {
  return {
    source: {
      getClosestFeatureToCoordinate() {
        if (!hit) {
          return null;
        }

        return {
          getGeometry: () => ({ getClosestPoint: () => closestPoint }),
          get: key => (key === 'sfid' ? 1 : undefined),
        };
      },
    },
    findBy() {
      return { id: 1 };
    },
  };
}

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

  test('3D track clicks seek to the closest fix', async function (assert) {
    this.set('map', createMap());
    this.set('flights', createFlights());
    this.set('cesiumEnabled', true);
    this.set('seekTime', null);
    this.set('onTimeChange', time => this.set('seekTime', time));

    await render(hbs`
      <MapClickHandler
        @map={{this.map}}
        @flights={{this.flights}}
        @cesiumEnabled={{this.cesiumEnabled}}
        @onTimeChange={{this.onTimeChange}}
      />
    `);

    this.map.click({ coordinate: [10, 20] });
    await settled();

    assert.strictEqual(this.seekTime, 43275, 'seeks to the clicked track time');
  });

  test('2D track clicks leave hover seeking unchanged', async function (assert) {
    this.set('map', createMap());
    this.set('flights', createFlights());
    this.set('cesiumEnabled', false);
    this.set('seekTime', null);
    this.set('onTimeChange', time => this.set('seekTime', time));

    await render(hbs`
      <MapClickHandler
        @map={{this.map}}
        @flights={{this.flights}}
        @cesiumEnabled={{this.cesiumEnabled}}
        @onTimeChange={{this.onTimeChange}}
      />
    `);

    this.map.click({ coordinate: [10, 20] });
    await settled();

    assert.strictEqual(this.seekTime, null, 'does not seek from the 2D click handler');
  });
});
