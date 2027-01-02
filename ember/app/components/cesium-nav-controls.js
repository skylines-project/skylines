import { action } from '@ember/object';
import { inject as service } from '@ember/service';
import Component from '@glimmer/component';

import { orbit, pan, resetView, zoom } from 'skylines/utils/cesium-camera';

const PAN = 0.15;
const ANGLE = 10;
const ZOOM = 0.2;

// Buttons are in display order, three per row. Zoom stays keyboard-only (`+`/`-`);
// Cesium already supports scroll and pinch. `step` is smaller while a key is held down.
const CONTROLS = [
  ['rotate-left', 'Shift+ArrowLeft', 'rotate-left', '', (scene, step) => orbit(scene, ANGLE * step, 0)],
  ['pan-up', 'ArrowUp', 'chevron-up', '', (scene, step) => pan(scene, 0, PAN * step)],
  ['rotate-right', 'Shift+ArrowRight', 'rotate-right', '', (scene, step) => orbit(scene, -ANGLE * step, 0)],
  ['pan-left', 'ArrowLeft', 'chevron-up', 'rotate-270', (scene, step) => pan(scene, -PAN * step, 0)],
  ['reset', 'Home', null, '', scene => resetView(scene)],
  ['pan-right', 'ArrowRight', 'chevron-down', 'rotate-270', (scene, step) => pan(scene, PAN * step, 0)],
  ['tilt-up', 'Shift+ArrowUp', 'long-arrow-right', 'rotate-270', (scene, step) => orbit(scene, 0, ANGLE * step)],
  ['pan-down', 'ArrowDown', 'chevron-down', '', (scene, step) => pan(scene, 0, -PAN * step)],
  ['tilt-down', 'Shift+ArrowDown', 'long-arrow-right', 'rotate-90', (scene, step) => orbit(scene, 0, -ANGLE * step)],
  ['zoom-in', '+', 'plus', '', (scene, step) => zoom(scene, ZOOM * step)],
  ['zoom-out', '-', 'minus', '', (scene, step) => zoom(scene, -ZOOM * step)],
].map(([id, key, icon, iconClass, run]) => ({ id, key, icon, iconClass, run, label: `map-3d.${id}` }));

export default class CesiumNavControls extends Component {
  @service intl;

  controls = CONTROLS.filter(({ id }) => id !== 'zoom-in' && id !== 'zoom-out');

  constructor() {
    super(...arguments);

    let { canvas } = this.args.scene;
    canvas.tabIndex = 0;
    canvas.style.outlineOffset = '-2px';
    canvas.setAttribute('role', 'application');
    canvas.setAttribute('aria-label', this.intl.t('map-3d.map'));
    canvas.addEventListener('keydown', this.handleKeyDown);
    // Cesium cancels `pointerdown`, which also cancels the browser's own focus handling.
    canvas.addEventListener('pointerdown', () => canvas.focus({ preventScroll: true }));
  }

  @action handleClick(control) {
    control.run(this.args.scene, 1);
  }

  @action handleKeyDown(event) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;

    let key = event.shiftKey && event.key.startsWith('Arrow') ? `Shift+${event.key}` : event.key;
    let control = CONTROLS.find(it => it.key === key);
    if (control) {
      event.preventDefault();
      control.run(this.args.scene, event.repeat ? 0.25 : 1);
    }
  }
}
