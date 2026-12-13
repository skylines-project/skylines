import { module, test } from 'qunit';

import { A } from '@ember/array';
import { run } from '@ember/runloop';

import Flight from 'skylines/utils/flight';

import { setupTest } from '../test-helpers';

module('Unit | Component | tracking-page', function (hooks) {
  setupTest(hooks);

  test('timeInterval expands when new fixes arrive during live tracking', function (assert) {
    let component = this.owner.factoryFor('component:tracking-page').create();
    let units = this.owner.lookup('service:units');

    let flight = Flight.create({
      id: 1,
      units,
      geoid: 0,
      fixes: A([{ time: 1000, latitude: 1, longitude: 1, altitude: 100, enl: 0 }]),
      elevations: A([]),
    });

    run(() => component.fixCalc.flights.pushObject(flight));
    component.set('mapExtent', [0, 0, 200000, 200000]);
    component.set('cesiumEnabled', false);

    assert.deepEqual(component.timeInterval, [1000, 1000], 'initial interval covers the first fix');

    run(() => flight.get('fixes').pushObject({ time: 2000, latitude: 1, longitude: 1, altitude: 100, enl: 0 }));

    assert.deepEqual(component.timeInterval, [1000, 2000], 'interval expands after pushObjects (live update)');
  });
});
