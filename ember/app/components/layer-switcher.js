import { action } from '@ember/object';
import { inject as service } from '@ember/service';
import Component from '@glimmer/component';
import { tracked } from '@glimmer/tracking';

import { BASE_LAYERS, OVERLAY_LAYERS } from '../services/map-settings';

export default class LayerSwitcher extends Component {
  @service mapSettings;

  @tracked _open = false;

  BASE_LAYERS = BASE_LAYERS;
  OVERLAY_LAYERS = OVERLAY_LAYERS;

  _mapClickHandler = null;
  _escapeHandler = null;

  get open() {
    return this._open;
  }

  set open(value) {
    if (value && !this._open) {
      this._addEscapeListener();
    } else if (!value && this._open) {
      this._removeEscapeListener();
    }
    this._open = value;
  }

  @action toggle() {
    this.open = !this.open;
  }

  @action close() {
    this.open = false;
  }

  _addEscapeListener() {
    this._escapeHandler = event => {
      if (event.key === 'Escape') {
        this.open = false;
      }
    };
    document.addEventListener('keydown', this._escapeHandler);
  }

  _removeEscapeListener() {
    if (this._escapeHandler) {
      document.removeEventListener('keydown', this._escapeHandler);
      this._escapeHandler = null;
    }
  }

  @action setupMapClickListener() {
    let map = this.args.map;
    if (map) {
      this._mapClickHandler = () => {
        this.open = false;
      };
      map.on('singleclick', this._mapClickHandler);
    }
  }

  @action teardownMapClickListener() {
    let map = this.args.map;
    if (map && this._mapClickHandler) {
      map.un('singleclick', this._mapClickHandler);
      this._mapClickHandler = null;
    }
    this._removeEscapeListener();
  }
}
