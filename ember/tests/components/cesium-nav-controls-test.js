import { click, render, triggerKeyEvent } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import { setupRenderingTest } from '../test-helpers';

const toRadians = degrees => (degrees * Math.PI) / 180;
const round = value => (typeof value === 'number' ? Number(value.toFixed(3)) : value);
const button = id => `[data-test-cesium-nav-button="${id}"]`;

module('Integration | Component | cesium-nav-controls', function (hooks) {
  setupRenderingTest(hooks);

  hooks.beforeEach(async function () {
    // Minimal Cesium stand-in: the ground is 1000 m from the camera.
    window.Cesium = {
      Cartesian2: class {},
      Cartesian3: class {
        static distance = () => 1000;
        static magnitude = () => 10000;
        static cross = () => 'forward';
        static UNIT_Z = 'up';
      },
      HeadingPitchRange: class {
        constructor(...args) {
          this.args = args;
        }
      },
      Math: {
        PI_OVER_TWO: Math.PI / 2,
        toRadians,
        clamp: (value, min, max) => Math.min(Math.max(value, min), max),
      },
      Matrix4: { IDENTITY: 'globe' },
      Transforms: { eastNorthUpToFixedFrame: target => target },
    };

    this.calls = [];
    let record = (...call) => this.calls.push(call.map(round));

    let canvas = document.createElement('canvas');
    document.querySelector('#ember-testing').append(canvas);

    this.scene = {
      canvas,
      globe: { pick: () => 'center' },
      camera: {
        right: 'right',
        position: {},
        positionCartographic: { height: 1000 },
        getPickRay() {},
        pickEllipsoid() {},
        lookAt: (target, { args }) => record('lookAt', target, ...args),
        lookAtTransform() {},
        rotate: (axis, angle) => record('rotate', axis, angle),
        setView: ({ orientation }) => record('setView', orientation.heading, orientation.pitch),
        zoomIn: distance => record('zoomIn', distance),
      },
    };

    this.setPitch = degrees => {
      this.scene.camera.position.z = 10000 * Math.sin(toRadians(-degrees));
    };
    this.setPitch(-45);

    await render(hbs`<CesiumNavControls @scene={{this.scene}} />`);
  });

  hooks.afterEach(function () {
    this.scene.canvas.remove();
    delete window.Cesium;
  });

  test('buttons move the camera', async function (assert) {
    assert.dom('[data-test-cesium-nav] button').exists({ count: 9 });
    assert.dom(button('zoom-in')).doesNotExist();
    assert.dom(button('zoom-out')).doesNotExist();

    let expected = {
      'pan-up': ['rotate', 'right', 0.015],
      'pan-right': ['rotate', 'forward', -0.015],
      reset: ['lookAt', 'center', 0, round(toRadians(-90)), 1000],
    };

    for (let [id, call] of Object.entries(expected)) {
      this.calls.length = 0;
      await click(button(id));
      assert.deepEqual(this.calls, [call], id);
    }

    this.calls.length = 0;
    await click(button('rotate-left'));
    assert.deepEqual(this.calls[0], ['rotate', 'up', round(toRadians(10))]);
  });

  test('tilting stops before the camera flips over or reaches the ground', async function (assert) {
    let tilt = async (id, pitch) => {
      this.calls.length = 0;
      this.setPitch(pitch);
      await click(button(id));
      return this.calls[1];
    };

    assert.deepEqual(await tilt('tilt-up', -45), ['rotate', 'right', round(toRadians(-10))]);
    assert.deepEqual(await tilt('tilt-up', -15), ['rotate', 'right', round(toRadians(-5))]);
    assert.deepEqual(await tilt('tilt-down', -85), ['rotate', 'right', round(toRadians(5))]);
  });

  test('turns the camera in place when looking at the sky', async function (assert) {
    this.scene.globe.pick = () => undefined;
    await click(button('reset'));

    assert.deepEqual(this.calls, [['setView', 0, round(toRadians(-90))]]);
  });

  test('keyboard works on the focused map', async function (assert) {
    let { canvas } = this.scene;
    canvas.dispatchEvent(new Event('pointerdown'));
    assert.dom(canvas).isFocused();

    await triggerKeyEvent(canvas, 'keydown', 'ArrowUp', { ctrlKey: true });
    assert.deepEqual(this.calls, [], 'leaves browser shortcuts alone');

    await triggerKeyEvent(canvas, 'keydown', 'ArrowUp');
    assert.deepEqual(this.calls, [['rotate', 'right', 0.015]]);

    await triggerKeyEvent(canvas, 'keydown', 'ArrowUp', { shiftKey: true });
    assert.deepEqual(this.calls[2], ['rotate', 'right', round(toRadians(-10))]);

    await triggerKeyEvent(canvas, 'keydown', '+');
    assert.deepEqual(this.calls[3], ['zoomIn', 200]);

    await triggerKeyEvent(canvas, 'keydown', '-');
    assert.deepEqual(this.calls[4], ['zoomIn', -200]);
  });
});
