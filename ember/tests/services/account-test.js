import { module, test } from 'qunit';

import { setupTest } from '../test-helpers';

module('Service | account', function (hooks) {
  setupTest(hooks);

  test('setClub writes through to sessionData without clobbering the computed getter', function (assert) {
    let account = this.owner.lookup('service:account');
    account._sessionData = { id: 1, name: 'John Doe', club: null };

    account.setClub({ id: 42, name: 'SFZ Aachen' });
    assert.deepEqual(account.club, { id: 42, name: 'SFZ Aachen' });
    assert.deepEqual(account._sessionData.club, { id: 42, name: 'SFZ Aachen' });

    // a later settings reload must still update club (no clobbering)
    account._sessionData = { id: 1, name: 'John Doe', club: { id: 7, name: 'Other Club' } };
    assert.deepEqual(account.club, { id: 7, name: 'Other Club' });

    account.setClub(null);
    assert.strictEqual(account.club, null);

    account.clear();
    assert.ok(!account.club, 'club is falsy after clear()');
    assert.strictEqual(account.user, undefined);
  });

  test('setClub does not fabricate sessionData when settings have not loaded', function (assert) {
    let account = this.owner.lookup('service:account');
    assert.strictEqual(account._sessionData, null);

    account.setClub({ id: 42, name: 'SFZ Aachen' });

    assert.strictEqual(account._sessionData, null, 'no phantom sessionData object');
    assert.strictEqual(account.user, undefined, 'user stays undefined, not a truthy phantom');
    assert.ok(!account.club);
  });
});
