import { waitUntil } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { A } from '@ember/array';
import { run } from '@ember/runloop';

import FixCalc from 'skylines/utils/fix-calc';
import Flight from 'skylines/utils/flight';

import { setupTest } from '../test-helpers';

module('Unit | Utility | fix-calc', function (hooks) {
  setupTest(hooks);

  test('playback stops at maxEndTime and keeps the final fix', async function (assert) {
    let units = this.owner.lookup('service:units');
    let fixCalc = FixCalc.create();

    let flight = Flight.create({
      id: 1,
      units,
      geoid: 0,
      fixes: A([
        { time: 1000, latitude: 1, longitude: 1, altitude: 100, enl: 0 },
        { time: 1100, latitude: 1.1, longitude: 1.1, altitude: 200, enl: 0 },
      ]),
      elevations: A([]),
    });

    run(() => fixCalc.flights.pushObject(flight));

    fixCalc.setTime(fixCalc.get('maxEndTime') - 0.1);
    fixCalc.startPlayback();

    await waitUntil(() => !fixCalc.get('isRunning'));

    assert.equal(fixCalc.time, fixCalc.get('maxEndTime'));
    assert.equal(fixCalc.get('fixes.firstObject.t'), fixCalc.get('maxEndTime'));
  });
});
