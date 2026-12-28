import Component from '@glimmer/component';

import VectorLayer from 'ol/layer/Vector';
import VectorSource from 'ol/source/Vector';

export default class extends Component {
  // A `TileLayer` without a source makes the `OLCesium` constructor throw.
  layer = new VectorLayer({
    source: new VectorSource(),
    visible: false,
  });

  constructor() {
    super(...arguments);

    this.layer.setProperties({
      name: 'Empty',
      id: 'Empty',
      base_layer: true,
      display_in_layer_switcher: true,
    });

    this.args.map.addLayer(this.layer);
  }

  willDestroy() {
    this.args.map.removeLayer(this.layer);
  }
}
