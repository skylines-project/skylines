import Component from '@glimmer/component';

import TileLayer from 'ol/layer/Tile';
import XYZSource from 'ol/source/XYZ';

import config from '../../config/environment';

export default class extends Component {
  layer = new TileLayer({
    source: new XYZSource({
      attributions:
        'Airspace data: &copy; <a href="https://www.openaip.net/" target="_blank" rel="noopener">OpenAIP</a> ' +
        '(<a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a>)',
      crossOrigin: 'anonymous',
      url: `${config.SKYLINES_TILE_BASEURL || ''}/tiles/1.0.0/airspace+airports/EPSG3857/{z}/{x}/{y}.png`,
    }),
    visible: false,
    zIndex: 10,
  });

  constructor() {
    super(...arguments);

    this.layer.setProperties({
      name: 'Airspace',
      id: 'Airspace',
      base_layer: false,
      display_in_layer_switcher: true,
    });

    this.args.map.addLayer(this.layer);
  }

  willDestroy() {
    this.args.map.removeLayer(this.layer);
  }
}
