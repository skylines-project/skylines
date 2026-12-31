import { render, settled } from '@ember/test-helpers';
import hbs from 'htmlbars-inline-precompile';
import { module, test } from 'qunit';

import { t } from 'ember-intl/test-support';

import { setupRenderingTest } from '../test-helpers';

module('Component | performance tables', function (hooks) {
  setupRenderingTest(hooks);

  hooks.beforeEach(async function () {
    await this.owner.lookup('service:intl').loadAndSetLocale('en');
  });

  test('cruise performance table renders the glides count', async function (assert) {
    this.set('perf', {
      duration: 3600,
      fraction: 0.5,
      altDiff: 100,
      distance: 50,
      vario: 1.5,
      speed: 100,
      glideRate: 20,
      count: 42,
    });

    await render(hbs`<CruisePerformanceTable @perf={{this.perf}} />`);

    assert.dom('tbody tr:last-child th').hasText(t('glides'));
    assert.dom('tbody tr:last-child td').hasText('42');
  });

  test('circling performance table renders a row per direction and reacts to arg replacement', async function (assert) {
    this.set('perf', [{ circlingDirection: 'total', count: 4, vario: 1.2, duration: 600, altDiff: 300 }]);

    await render(hbs`<CirclingPerformanceTable @perf={{this.perf}} />`);
    // each data row has two cells; the header row inside tbody has none
    assert.dom('tbody td').exists({ count: 2 });

    this.set('perf', [
      { circlingDirection: 'total', count: 4, vario: 1.2, duration: 600, altDiff: 300 },
      { circlingDirection: 'left', count: 2, vario: 1.0, duration: 300, altDiff: 150 },
      { circlingDirection: 'right', count: 2, vario: 1.1, duration: 300, altDiff: 150 },
    ]);
    await settled();

    assert.dom('tbody td').exists({ count: 6 });
  });
});
