import Component from '@glimmer/component';

import TileLayer from 'ol/layer/Tile';
import XYZSource from 'ol/source/XYZ';

export default class extends Component {
  layer = new TileLayer({
    source: new XYZSource({
      attributions:
        'Map data: &copy; <a href="https://openstreetmap.org/copyright" target="_blank" rel="noopener">' +
        'OpenStreetMap</a> contributors, ' +
        '<a href="http://viewfinderpanoramas.org" target="_blank" rel="noopener">SRTM</a> | ' +
        'Map style: &copy; <a href="https://opentopomap.org" target="_blank" rel="noopener">OpenTopoMap</a> ' +
        '(<a href="https://creativecommons.org/licenses/by-sa/3.0/" target="_blank" rel="noopener">CC-BY-SA</a>)',
      crossOrigin: 'anonymous',
      url: 'https://{a-c}.tile.opentopomap.org/{z}/{x}/{y}.png',
      maxZoom: 17,
    }),
    visible: false,
    zIndex: 2,
  });

  constructor() {
    super(...arguments);

    this.layer.setProperties({
      name: 'OpenTopoMap',
      id: 'OpenTopoMap',
      base_layer: true,
      display_in_layer_switcher: true,
    });

    this.args.map.addLayer(this.layer);
  }

  willDestroy() {
    this.args.map.removeLayer(this.layer);
  }
}
